# GPU solver design

## Package boundaries

- `bcompute` builds one bnaga entry point without driver or filesystem access. Input, output and atomic buffers have distinct types. Handles carry a builder ID and expression index so foreign handles fail during construction, before GPU upload.
- `mpm` chooses a [material law](materials.md), transfer, domain size and accumulation method on the CPU. Configuration-only branches disappear from the shader. The package supports offline export.
- `bcompute-gpu` binds a module to buffers, checks layout and creates a pipeline via `Device.create_shader_module_from_naga`. bgpu handles native APIs.
- `mpm-gpu` owns simulation state. Applications can record several steps in their encoder and use the particle buffer directly on the GPU.
- `apps` handles arguments, device selection, measurement and files. The exporter and bgpu share one vendored bnaga.

## Two transfers

The original eight-neighbor PIC kernels provide a small numerical reference. For smoother motion we use [MLS-MPM and APIC](https://www.cs.jhu.edu/~misha/ReadingSeminar/Papers/Hu18.pdf). Grid spacing, mass and initial particle volume are one. On each axis take the nearest node c = floor(x + 1/2) and t = x − c. Nodes c−1, c, c+1 have weights ½(½−t)², ¾−t², ½(½+t)². Multiply the three axis weights to get w. Weights sum to one, with zero first moment about the particle and second moment I/4.

For water, let r point from particle to node and u denote node velocity.

- G2P — v = Σ w u, C = 4 Σ w u rᵀ.
- Integrate — J ← J (1 + Δt tr C), x ← x + Δt v.
- P2G on the new stencil — Δm = w, Δq = w [v + (C + Δt K(J⁻³−J) I) r].

MLS uses the [Murnaghan equation of state](https://raymondyfei.github.io/asflip/main_reduced.pdf) with exponent 4. For p = K(J⁻⁴−1)/4 we have 4 Δt J p = Δt K(J⁻³−J). The pressure slope at J = 1 matches linear PIC. Resistance increases under compression and J above one permits tension.

The columns of C are ∂v/∂x, ∂v/∂y, ∂v/∂z. Water is compressible with volumetric pressure. Sand and snow also track elastic strain and plastic history. Their momentum transfer is Δq = w [v + (C − 4 Δt τ) r] with Kirchhoff stress τ. Safety clamps on J and velocity can change energy.

## Dispatch order

Following [G2P2G](https://www.math.ucla.edu/~cffjiang/research/wang2020multigpu/wang2020multigpu.pdf), upload seeds P2G once with C = 0. At every step boundary the particle buffer holds current state and the accumulator holds its grid transfer including affine velocity and pressure.

1. Each node reads mass and momentum, clears its accumulator and writes velocity after gravity and contact. Empty nodes write zero.
2. Each particle reads its own record and node velocities, updates its record and atomically contributes to the cleared accumulator. C lives only within this invocation.

Writes must become visible across the GPU between phases. bgpu dispatch boundaries provide this for tracked storage resources. Workgroup barriers cover only one group. Atomic and ordinary views of shared storage run in separate dispatches. After seeding, N steps take 2N dispatches plus three per optional rebin. This avoids separate clears and particle ping-pong buffers. Exact continuation also requires the accumulator because a snapshot of positions, J and velocities omits C.

## Measurement

IR generation and pipeline creation belong to setup. Substep time includes reads, transfer, normalization and grid clearing. Compare the same scene, step and model. Eight-neighbor PIC and 27-neighbor MLS perform different work. Benchmark group sizes and accumulation on warmed-up hardware, timing CPU readback separately.

## Integer transfer bound

Each node velocity component is bounded by V = 8. For any target offset r on the **new** stencil, the old stencil gives v + C r = Σ wᵢ uᵢ (1 + 4 rᵢ·r). Weighted Cauchy–Schwarz and second moment I/4 give |v + C r| ≤ V √(1 + 4 |r|²) componentwise. Zeroing a velocity component at a wall only reduces this bound.

For quadratic shape function B, the maximum of B(t) √(1 + 4 t²) is 4/(3√3) at t² = 1/12. Since 1 + 4 |r|² ≤ ∏ (1 + 4 rⱼ²), we have

    w |v + C r| ≤ V [4/(3√3)]³ < 0.457 V.

SDF projection can change v independently of C. Then |v′| ≤ V componentwise and |C r| ≤ 2 V |r|. Using 1 + 2 |r| ≤ √2 √(1 + 4 |r|²) gives w |v′ + C r| < 0.65 V.

In one dimension max |t B(t)| = 1/4, hence w |rⱼ| ≤ 9/64. For water with J ∈ [0.5, 1.5], the coefficient of r has magnitude at most 7.5 Δt K. With margin take Bmax = 0.65 V + 1.06 Δt K. This also covers mass bounded by 27/64.

Sand and snow need a stress vector bound. In the center B(t) = ¾ − t² ≤ ¾ exp(−4t²/3). From ½ to 3/2 the logarithmic derivative −2/(1.5−t) is at most −8t/3, extending the bound. Symmetry covers negative t. Thus 4w|r| ≤ 4 (27/64) √(3/(8e)) < 0.63. The [stress limits](materials.md) give Bmax = 0.65 V + 0.63 Δt · 1000. At one million particles and Δt = 1/240 s all materials use S = 256.

Quantize 26 neighbors independently per particle. For the center, whose weight is at least 1/8, subtract those 26 integer vectors from the rounded total. Central error is at most 27/2 quanta. Choose the largest power of two S ≤ 2²² satisfying N (S Bmax + 14) ≤ 2³¹ − 1. Assume all N particles can reach one node. The bound covers partial sums during local accumulation and tile flushing. Allowed parameters give S ≥ 128, keeping residual central mass positive.

These analytic bounds include margin for typical f32 error. Integer contributions per particle sum to (round(S v), S) in P2G. Normalizing nodes with zero quantized mass, limiting speed, resolving contacts and interpolating can change momentum afterward.

## Accumulation modes

- `fixed` performs 27 × 4 global additions per particle. Integer addition order leaves the result unchanged.
- `float` uses the same stencil with f32, skipping quantization and compensation. It requires `SHADER_FLOAT32_ATOMIC`. Addition order affects low bits.
- `tiled` uses the first particle to anchor a 4³ block of possible stencil bases. Two extra nodes per axis bring local storage to 6³ × 16 = 3,456 bytes plus 16 for the origin. Lanes clear 864 integers in parallel and share the origin publication barrier. Outliers write globally. After a barrier the group flushes only nonzero nodes. When all 32 particles fit, at most 864 global additions replace 3,456. Local atomics, initialization, branching and barriers still cost time. Gains depend on density and tile coverage.
- `subgroup` takes componentwise minima of base coordinates in the hardware subgroup containing lane zero. That lane publishes the origin through shared memory. Subgroup width may differ from group size. Outliers write directly.

- `packed` is a variant of `subgroup` for GPUs where shared-memory atomics and grid sweeps dominate. See the next section.

A partial final group uses safe padding in the solver buffer. Inactive lanes contribute no mass and reach both barriers. Live coordinates stay in [1, side−2], keeping all three neighbors per axis in bounds.

## Packed transfers

`packed` evaluates the same expressions as `tiled` and adds the same integers, so both give identical grids. Five changes affect speed only.

1. **Skipped blocks.** Transfers mark each 4³ node block they can touch. The grid pass updates marked blocks, zeroes a block once after its last use and skips the rest. Both grid buffers therefore equal those of a dense pass. External grid passes should leave nodes without mass alone.
2. **Two sums per atomic.** A tile copy collects lanes / copies particles. With the bound from the integer transfer, S Bmax + 14 per particle, each sum stays below 2¹⁵ for 16 lanes at S = 256. Two copies then hold all four components in the memory of one plain tile, with half the atomics. The sum high · 2¹⁶ + low is decoded by rounding at the field boundary, which undoes borrows from negative low fields. S = 512 uses four copies. Finer scales, hence smaller scenes, keep one word per component.
3. **Flush by words.** Adjacent lanes add adjacent words of the grid, so one instruction covers whole cache lines.
4. **Elected origin.** The tile starts from an actual particle and extends towards neighbors within reach. A minimum over all lanes can land between two clusters and fit neither.
5. **Hilbert bins and moved records.** Bins hold single cells in Hilbert order within each 4³ parent. The curve leaves a parent next to the entry of the following one. With 2³ bins 43% of the groups contained at least one particle outside the tile after 32 steps in a mixed scene, with the curve 7 to 10%. One such particle costs its whole group 108 global additions. After binning, two passes sort the particle records themselves through spare buffers.

Records carry −(ID + 1) in their last float. Snapshots, plastic state and the viewer use it to recover the original order.

## Rebinning with stable particle IDs

This section describes `tiled` and `subgroup`.

Deformation can separate particles stored next to each other. A single index array reunites nearby particles in workgroups through three GPU passes.

1. `histogram` bins stencil bases into 2³ cells. Eight adjacent bins in a 4³ block have consecutive IDs. Each particle increments one counter. The first lane clears the global allocation pointer.
2. `allocate_bins` computes an inclusive scan over 256 counters per group. Two alternating shared arrays separate reads and writes across rounds. The last lane atomically adds the group total once and broadcasts the allocated start. Each bin offset equals its prefix minus its size. Lanes clear used counters. Padding to a whole group adds only zero counters.
3. `permute` recomputes each key and atomically claims the next slot in its bin. Particles remain stationary throughout all three passes. Allocated slots match record count exactly, without overlaps. Each ID occurs once. Order within bins and between large ranges may vary.

Transfer lanes read IDs through this array while state keeps its original order. Extra storage costs four bytes per particle slot, eight per bin and one four-byte pointer. Disabling rebinning removes these kernels, buffers and index reads.

`Plan.tune_drop` assumes the demo geometry. It subtracts two cells from initial clearance, estimates free fall at initial speed 1 and accounts for the speed limit. Short runs skip rebinning. Longer runs delay it until the estimate and repeat every 32 steps. Contact still runs every step. Custom scenes can specify delay and period.

## Contact

`Field.bake` computes node normals near and inside the surface, sampling across block boundaries. Table entries point into a pool of 8³ blocks. Empty entries reference a reserved zero block. Zero normals disable correction. Within half a cell of the surface and inside, subtract min(0, n·v) n. Skip undefined gradient normals. This pass samples MPM nodes directly without another trilinear interpolation.

`Field.live` gives every block its own slot from the start, 32 MiB at side 128. A change then rewrites samples and never the table, and the kernels stay the same. It divides distances by the local slope, so an approximate distance is good enough near the surface.

After interpolation we [check particle positions](https://www.cs.ucr.edu/~craigs/papers/2016-mpm-course/mpmcourse.pdf). Distance d and normal n at the nearest old stencil node define a tangent-plane estimate d + n·(t + Δt v). Below 0.01 cells, push the prediction out to that clearance and remove inward velocity. A bake band of max(1.25, 1.733 (0.5 + 8 Δt) + 0.011) cells covers travel from nearest node to prediction. Strong concavity, sharp corners, undefined normals and coarse sampling can still allow penetration.

Contact is unilateral. Water slips freely. Sand and snow use Coulomb friction at nodes. After removing inward velocity, multiply tangential velocity vₜ by max(0, 1 − μ |v−vₜ| / |vₜ|), guarding a zero denominator. Corners use combined wall normal impulse. Additional particle SDF projection applies friction only to residual inward velocity.
