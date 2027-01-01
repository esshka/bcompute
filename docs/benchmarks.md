# Apple M1 Max benchmarks

January 1, 2027 · macOS arm64 · 32 GB unified memory · Metal · Blood 0.0.30 · Apple Clang 21. The measurements below describe this machine running a release build of `sim.main` and the viewer.

## One million particles per material

`make bench-materials` builds both programs and runs all three materials in sequence. A block falls onto a static SDF sphere. Each rectangular cell of the block contains one point with up to 30% jitter, using seed 42 for every material. The runs share a 128³ grid, 1/240 s step, 32 lanes, `subgroup` accumulation, 4³ tiles and scale 256. Rebinning starts after 430 steps and repeats every 32. The baked field occupies 140 blocks of 8³ nodes.

### Physics

After eight warmup steps, each run starts from a reset. Results are medians of three runs of 3,000 substeps, 16 per command buffer. Hardware timestamps bracket compute passes including rebinning. Compilation, seeding, reset and particle or history readback fall outside the interval. Synchronous timing includes command recording, submission and waiting for the queue.

| Material | GPU ms/step | vs. water | GPU ms/4 steps | Sync ms/step | Million updates/s (host) |
|---|---:|---:|---:|---:|---:|
| Water | 2.30221 | — | 9.20885 | 2.30568 | 433.71 |
| Sand | 2.41821 | +5.04% | 9.67283 | 2.42167 | 412.94 |
| Snow | 2.36347 | +2.66% | 9.45388 | 2.36691 | 422.49 |

The first 26 full batches capture free fall, when similar block shapes help isolate the cost of history and material response. Later, density, active node count and tile misses diverge. Each phase has its own median.

| Material | First 416 steps, ms/step | vs. water | Remaining 2.584 steps, ms/step | vs. water |
|---|---:|---:|---:|---:|
| Water | 1.61272 | — | 2.41331 | — |
| Sand | 1.94558 | +20.64% | 2.49337 | +3.32% |
| Snow | 1.92733 | +19.51% | 2.43322 | +0.83% |

Center-of-mass height fell from 92.25 cells to 7.64 for water, 10.55 for sand and 15.22 for snow. Snow had mean Jp of 0.7728, with 936,378 particles below 0.99 and 55,122 above 1.01. J reached a safety clamp for 2,854 water particles, 9,307 sand particles and zero snow particles. These counts depend on the scene and integrator limits.

### Physics and rendering

Each material ran once for 750 frames with a fixed camera after two warmup frames and a reset. Each frame advances four steps and draws particles, shadows, floor, sphere and selector. The viewer renderer targets a 1280×960 GPU texture. Timing excludes presentation, VSync, pixel readback and encoding.

| Material | Elapsed ms/frame | FPS | Mean GPU latency, ms | Median interval, ms | p95 interval, ms | Interval ≤ 16.67 ms |
|---|---:|---:|---:|---:|---:|---:|
| Water | 11.748 | 85.12 | 15.267 | 11.879 | 15.565 | 734 / 749 |
| Sand | 11.997 | 83.35 | 15.727 | 12.094 | 15.467 | 735 / 749 |
| Snow | 11.817 | 84.62 | 15.801 | 11.955 | 15.138 | 737 / 749 |

Throughput divides frame count by elapsed time from recording to queue completion. GPU latency spans physics through rendering for one frame. Intervals measure time between consecutive frame completions. Metal overlaps frames, and timing calls can affect scheduling. A single run cannot establish repeatable sub-FPS differences. Windowed results vary with VSync, resolution and step count.

To measure one material, run these commands from the repository root.

```sh
./build/sim --material snow -n 1000000 --side 128 --sphere --steps 3000 --batch 16 --repeat 3
./build/viewer --material snow -n 1000000 --side 128 --benchmark --frames 750
```

### Regression checks

`make compare` tested direct and local accumulation on 20,003 particles for each material. After 600 steps with the sphere, each PLY matched its reference byte for byte. `pkg/mpm-gpu/material_tests.blood` checked hydrostatic limits and history reset on the GPU. In a water → sand → snow → water sequence, both water frames matched byte for byte after 790 steps.

## Comparison with Taichi and Warp on an RTX 4080 SUPER

January 1, 2027 · Windows 11 · driver 621.47 · Vulkan for bcompute · Taichi 1.7.4 · Warp 1.20.1. These numbers come from a different machine and must not be compared with the M1 Max tables.

`bench/` ports the water solver to both frameworks with the same equations, 27-node stencil, clamps and two-level SDF. Every engine starts from the particles written by `sim --dump-initial`. On the small scene after 300 steps with contact, every port stayed within 3 × 10⁻⁵ cells of `--mode float` for every particle.

Synchronous wall time in ms/step, lower is better. Each cell shows two separate passes, each the median of three runs. Scenes use 32³, 64³ and 128³ nodes and 1,200, 1,800 and 3,000 steps with the sphere.

| Engine | Variant | 16,384 | 100,000 | 1,000,000 |
|---|---|---:|---:|---:|
| bcompute vulkan | packed (NVIDIA default) | 0.019 / 0.018 | 0.048 / 0.044 | 0.260 / 0.247 |
| bcompute vulkan | fixed | 0.065 / 0.064 | 0.294 / 0.257 | 2.883 / 2.718 |
| bcompute vulkan | float | 0.060 / 0.063 | 0.293 / 0.263 | 2.879 / 2.745 |
| bcompute vulkan | tiled + rebin | 0.045 / 0.047 | 0.225 / 0.199 | 2.107 / 2.255 |
| bcompute vulkan | subgroup | 0.024 / 0.027 | 0.083 / 0.083 | 0.711 / 0.708 |
| bcompute vulkan | subgroup + rebin | 0.021 / 0.020 | 0.074 / 0.070 | 0.809 / 0.729 |
| taichi 1.7.4 cuda | classic | 0.147 / 0.177 | 0.330 / 0.330 | 2.396 / 2.416 |
| taichi 1.7.4 cuda | g2p2g | 0.109 / 0.117 | 0.276 / 0.275 | 2.668 / 2.333 |
| taichi 1.7.4 cuda | sorted | 0.126 / 0.106 | 0.304 / 0.301 | 2.841 / 2.591 |
| taichi 1.7.4 vulkan | classic | 0.113 / 0.116 | 0.269 / 0.269 | 2.944 / 2.599 |
| taichi 1.7.4 vulkan | g2p2g | 0.075 / 0.083 | 0.255 / 0.254 | 2.685 / 2.361 |
| taichi 1.7.4 vulkan | sorted | 0.087 / 0.103 | 0.259 / 0.287 | 2.469 / 2.425 |
| warp 1.20.1 cuda | classic | 0.051 / 0.052 | 0.250 / 0.259 | 2.468 / 2.444 |
| warp 1.20.1 cuda | g2p2g | 0.051 / 0.052 | 0.248 / 0.257 | 2.444 / 2.457 |
| warp 1.20.1 cuda | sorted | 0.054 / 0.057 | 0.258 / 0.267 | 2.558 / 2.568 |

`classic` runs P2G and G2P separately and stores C. `g2p2g` uses the two passes of bcompute. `sorted` adds a physical particle sort on the schedule of `Plan.tune_drop`.

- At one million particles `packed` ran 11 times as fast as `fixed`, the default before it, and 9.2 to 9.4 times as fast as the best port. The factors over the best port are 5.1 to 5.7 at 100,000 and 2.6 to 2.8 at 16,384.
- The bcompute rows were measured later the same day than the ports. `fixed` was up to 16% slower at one million particles than in the earlier passes, so the comparison does not favor bcompute.
- Variants using global atomics land close together. The gain comes from memory access, not from the language or API. See [packed transfers](design.md#packed-transfers).
- The ports do not use workgroup memory. Taichi offers `ti.block_local` for this, but our attempt failed in its compiler ("BLS analysis failed"). A tuned port or handwritten CUDA may close the gap.
- Passes differed by up to 15% at one million particles and 21% at 16,384. Treat smaller differences as ties. On the small scene Taichi mostly measures Python kernel launches. Warp records steps into CUDA graphs.
- Only water is compared. Compilation is excluded for all engines.

### Materials at one million particles

GPU ms/step over 3,000 steps with the sphere. `packed` is the median of three runs, `fixed` a single run.

| Material | `fixed` | `packed` | Speedup | First 416 steps | Remaining 2,584 steps |
|---|---:|---:|---:|---:|---:|
| Water | 2.519 | 0.222 | 11.4× | 0.175 | 0.230 |
| Sand | 2.553 | 0.321 | 8.0× | 0.244 | 0.334 |
| Snow | 2.556 | 0.299 | 8.5× | 0.239 | 0.309 |

Sand and snow read and write 64 MB of state per step, as much as the whole L2 cache. At 400,000 particles, where everything fits, the grid pass of sand costs the same as that of water. `--phases` shows the split into rebinning, grid and transfer.

With rendering and four steps per frame, the viewer reaches 322.3 FPS for water, 300.6 for sand and 287.6 for snow. These are medians of three runs of 750 frames. With `fixed`, single runs gave 71.9 FPS for water and 71.4 for sand.

### Agreement between modes

`packed` matched `tiled` byte for byte in particles and plastic history for all three materials, including one million particles and a dense scene at the speed limit. Run `blood test pkg/mpm-gpu/packed_tests.blood --release` to repeat this. After 0.2.0, `fixed` and `subgroup` match them too, so `make compare` passes on this adapter.

Up to 0.2.0, `fixed` differed here. NVIDIA's driver fused products and sums into one rounding, in one shader and not in another. The first bits changed in the second step. After 600 steps of `make compare`, positions were up to 4 × 10⁻⁴ cells apart for water and snow and 3 × 10⁻³ for sand. The SPIR-V now forbids this with `NoContraction`. Water takes about 2% longer per step after the impact, snow 1%, and sand and the rendering did not change measurably. The timings in this section are from before. Browsers and Metal compile their own shaders, without this rule.

```sh
pip install taichi warp-lang numpy
blood build sim.main --release -o build/sim    # build/sim.exe on Windows
python bench/run.py
```

## Earlier water runs on a regular lattice

The following measurements refer to `3ba1515`. Add `--lattice` to the `sim` commands below to reproduce the original geometry today.

A block falls onto a fixed sphere using quadratic MLS-MPM, APIC transfer, a 1/240 s step, Murnaghan pressure with exponent 4, 32 lanes per particle group and 128 per node group. Times in milliseconds are medians of whole-run averages per substep.

| Particles | Grid | Steps × runs | Mode | GPU/step | Sync/step | GPU/4 steps |
|---:|---:|---:|---|---:|---:|---:|
| 16 384 | 32³ | 1 200 × 5 | fixed | 0.32545 | 0.32706 | 1.30179 |
| 16 384 | 32³ | 1 200 × 5 | auto | 0.07667 | 0.07807 | 0.30669 |
| 100 000 | 64³ | 1 800 × 5 | fixed | 1.76499 | 1.76653 | 7.05997 |
| 100 000 | 64³ | 1 800 × 5 | auto | 0.31039 | 0.31188 | 1.24157 |
| 1 000 000 | 128³ | 3 000 × 3 | auto | 2.42017 | 2.42344 | 9.68069 |

1. `fixed` makes 108 global atomic additions per particle. On this adapter `auto` selects `subgroup` with a 4³ tile and 6³ footprint. Rebinning starts after 125, 242 and 430 steps respectively and repeats every 32.
2. GPU speedups for the first two pairs were 4.24× and 5.69×. The million-particle run has no direct baseline.
3. GPU timing includes all compute passes and index updates. Devices lacking `TIMESTAMP_QUERY` report host time only. Synchronous time covers recording through queue completion, including submission and waiting. Device creation, IR generation, compilation, seeding, warmup, reset, query resolution, particle readback and PLY output are excluded.
4. The CPU does not wait between batches. Four average steps represent 1/60 s of physics, excluding rendering, input and game logic. Individual frame latency and worst-case step time may be higher.
5. Motion matters at one million particles. A 64-step segment without obstacles took 1.57908 ms/step. The long run with contact and deformation took 2.42017 ms/step. GPU frequency and other workloads also affect results.

### Reproduce the earlier comparison

Run from the repository root with a hardware adapter.

```sh
make sim
./build/sim --mode fixed --sphere --steps 1200 --repeat 5 --dump build/small-fixed.ply
./build/sim --mode auto  --sphere --steps 1200 --repeat 5 --dump build/small-auto.ply
cmp build/small-fixed.ply build/small-auto.ply

./build/sim --mode fixed -n 100000 --side 64 --sphere --steps 1800 --repeat 5 --dump build/large-fixed.ply
./build/sim --mode auto  -n 100000 --side 64 --sphere --steps 1800 --repeat 5 --dump build/large-auto.ply
cmp build/large-fixed.ply build/large-auto.ply

./build/sim -n 1000000 --side 128 --sphere --steps 3000 --repeat 3 --batch 16
```

Each case warms up for eight steps. The default batch holds 32 steps. Each repeat starts with identical particles, zero C and a freshly seeded accumulator. PLY stores the last state of the last repeat. Both `cmp` checks matched all seven fields (x, y, z, J, vx, vy, vz). Other backends may select different modes.

### Why these defaults

- Direct f32 addition took longer than integer addition in initial M1 Max profiling. Support for `SHADER_FLOAT32_ATOMIC` alone predicts little about speed.
- On the small scene, 32 lanes beat 64, 128 and 256. Parallel tile clearing shares the tile-origin barrier, eliminating a serial loop on lane zero on Metal. See [Apple’s guidance on group size and GPU occupancy](https://developer.apple.com/videos/play/wwdc2022/10159/).
- Original 4³ bins slowed the long million-particle run. Eight adjacent 2³ bins per 4³ block keep particles in the tile longer. At 100,000 particles over 1,800 steps, disabling rebinning took 0.39811 ms/step, a period of 64 took 0.33631 ms and a period of 32 took 0.31280 ms. Each case used three repeats without initial delay.
- Signed i32 transfer selects scale by total particle count. The three scenes use 16,384, 2,048 and 256 respectively. For quantization-sensitive workloads, compare `--mode float` on supported hardware and expect bit differences.

### Validation limits

The five original CPU tests execute a subset of PIC kernel IR. A separate one-off comparison against direct f64 MLS on the CPU used 65 particles on a 12³ grid. After three steps, the maximum absolute difference across seven components was 2.12 × 10⁻⁶. Long-run error remains unmeasured.

`make compare` included a partial workgroup at 20,003 particles. Both GPU outputs matched after 600 steps. The minimum particle-center distance to the sphere surface was 0.026 cells in the final snapshot. Contact accuracy can change with another SDF, under-resolved geometry or a different time step.

[Khronos SPIRV-Tools](https://github.com/KhronosGroup/SPIRV-Tools/tree/vulkan-sdk-1.4.321.0) v2025.3 accepted all 18 original modules and eight sand and snow modules with `spirv-val --target-env vulkan1.2`. Four modules violated VUID-StandaloneSpirv-None-10684 before separating storage and workgroup types. The exporter uses `separate_layouts` like the bgpu Vulkan backend. Vulkan execution has since been tested for all three materials on one NVIDIA adapter. The `packed` modules passed bnaga validation and ran there, but not spirv-val or Metal. D3D12 execution remains untested. The Metal driver compiled active modules during pipeline creation.
