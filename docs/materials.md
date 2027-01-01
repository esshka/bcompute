# Plasticity in MLS-MPM

Each simulation uses one material law. The CPU selects shader code and bindings from `mpm.Material`, avoiding per-particle dispatch on the GPU. Switching materials in the viewer restarts the drop from the saved initial state.

| Property | Water | Sand | Snow |
|---|---|---|---|
| Stress | Murnaghan pressure | Hencky elasticity and Drucker–Prager cone | Hencky elasticity and closed Cam–Clay surface |
| Tension | Allows negative pressure | Stress vanishes under dilation | Limit depends on compaction |
| Irreversible change | None | Shear and void volume | Compaction, dilation and shear |
| Wall / sphere friction | 0 / 0 | 0.55 / 0.33 | 0.38 / 0.228 |
| Storage per particle | 32 bytes | 64 bytes | 64 bytes |

## Persistent state

Water needs position, velocity and relative volume J. Sand and snow use [two additional f32 vectors](../pkg/mpm/material/response.blood) per slot. The first stores Hxx, Hyy, Hzz and ℓ. The second stores Hyz, Hzx, Hxy and accumulated plastic strain q. H is symmetric elastic logarithmic strain in world coordinates. Six independent components suffice for isotropic laws. After lane permutation, stable particle IDs index this state. Packed plans move it together with the particle records.

A fresh block at J = 1 starts with zero H, ℓ and q. An uploaded J becomes isotropic trial strain (ln J) I / 3 and immediately passes through the material law. On reset, `seed` rewrites all live particle history. The solver clears the grid and restores ID order and rebin delay.

## Trial strain and stress

The [tensor update](../pkg/mpm/material/tensor.blood) uses velocity gradient C from G2P. Define D = Δt (C+Cᵀ)/2 and W = Δt (C−Cᵀ)/2. Both include the time step. The commutator [A,B] means AB−BA.

    Ω = W + [D,H] / 3
    Hmid = H + (D + [Ω,H]) / 2
    Htrial = H + D + [Ω,Hmid]

This explicit midpoint update holds Ω fixed. The [logarithmic spin](https://msp.org/jomms/2008/3-2/jomms-v3-n2-p03-p.pdf) approximation keeps the leading term of 1/x − coth x = −x/3 + O(x³), where x is a principal strain difference. The commutator has zero trace, so rotation alone creates no volumetric strain. Pure rotation from an unloaded state keeps H zero. Large elastic strain differences and large rotations per step increase error.

Projection onto the admissible region gives H, θ = tr H and Kirchhoff stress τ = K θ I + 2G dev H, with dev H = H − θ I / 3. P2G receives C − 4 Δt τ. The factor 4 comes from the inverse second moment of the quadratic stencil with unit mass, initial volume and grid spacing. Clamping J = exp(θ+ℓ) to [0.5, 1.5] prevents reconstruction of the full history from J.

## Sand

The [sand kernel](../pkg/mpm/material/sand.blood) uses the non-associated flow rule of [Klar et al.](https://www.math.ucla.edu/~cffjiang/research/sand/paper.pdf) with bulk modulus K = 2400, shear modulus G = 1200 and internal friction angle φ = 35°. Tensor norms below are Frobenius norms unless specified.

    v = tr Htrial + ℓold
    θ = clamp(v, −0.21, 0)
    ℓ = clamp(v, 0, ln 1.5)
    α = √(2/3) · 2 sin φ / (3 − sin φ)
    B = dev Htrial
    f = min(1, 3 α (−K θ) / (2 G ‖B‖))
    H = θ I / 3 + f B

Positive ℓ tracks opening. Recompression closes that gap first, limiting artificial volume gain during cycles of dilation and compression as discussed by [Pradhana, 2017](https://escholarship.org/uc/item/52b8b82q). Shear stress vanishes at zero pressure and its limit rises with compression. The increment to q is (1−f) ‖B‖, zero for pure opening. The reciprocal norm adds 10⁻²⁴ under the square root.

## Snow

In the [snow model](../pkg/mpm/material/snow.blood), ℓ = ln Jp. Values of Jp below 1 indicate plastic compaction. The compression cap p₀ = min(620, 70 exp(−6ℓ)) uses history at the start of the step. It rises under compaction and falls with dilation. Constant elastic moduli limit wave speeds in the explicit integrator.

The cohesive elliptical yield surface follows [Gaume et al.](https://math.ucdavis.edu/~jteran/papers/GGTVJ18.pdf) with K = 3200, β = 0.10, M = 1.20, γ² = 2M² / (3(1+2β)) = 0.8 and 2G = K γ². For p = −tr τ / 3, admissible states satisfy

    ‖dev τ‖² ≤ γ² (p + β p₀) (p₀ − p).

The paper uses associated flow. For interactive simulation we project radially from zero stress. Substituting f Htrial into the ellipse at fixed p₀ and taking the positive root gives the following expressions for t = tr Htrial and c = p₀/K.

    A = (1+β)² t² + 4 β γ² ‖dev Htrial‖²
    f = min(1, 2 β c / (√A + (1−β) t))
    H = f Htrial
    ℓ = clamp(ℓold + (1−f)t, −0.48, ln 1.4).

The denominator includes 10⁻¹⁶. The kernel uses ‖dev H‖² = ‖H‖² − t²/3 and adds (1−f) ‖Htrial‖ to q. Pure shear has t = 0 and preserves plastic volume. Hydrostatic compression bounds the elastic trace below by −c and tension bounds it above by βc. Before safety clamps, projection preserves the sum of elastic and plastic log volumes. Dissipation is nonnegative because τ : (Htrial − H) = f(1−f)(K t² + 2G ‖dev Htrial‖²) ≥ 0.

In a floor drop with 16,384 particles, an earlier [Stomakhin et al.](https://alexey.stomakhin.com/research/siggraph2013_snow.pdf) principal stretch clamp produced mean Jp = 1.183 at step 1,200. Radial projection gave 0.818 in the same scene. This demonstration preset lacks experimental calibration and omits ice formation, explicit cracks and individual grain contacts.

## Bounds and cost

Both plastic models use the fused G2P2G pass without extra dispatches, SVD or per-step allocations. History takes 32,000,000 bytes (about 30.5 MiB) at one million particles. The viewer keeps one additional initial copy of the same size shared by all three presets.

Both presets require Δt ≤ 1/240 s. For sand at p ≤ 504 the spectral norm of τ is bounded by p(1+√(2/3)·3α) < 981. For snow use ‖dev τ‖₂ ≤ √(2/3) ‖dev τ‖. The ellipse gives p₀ (0.45 + 0.55√(1+2γ²/3)) < 702. A common bound of 1000 suffices for the [overflow analysis](design.md). These parameters use grid units. Increasing `--side` at fixed gravity and unit spacing increases both physical block size and load on lower layers.
