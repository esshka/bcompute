<h1 align="center"><img src="site/mark.svg" width="32" alt=""> bcompute</h1>

<p align="center">
  <strong>Typed GPU kernels and a 3D material simulator in <a href="https://github.com/anomalyco/blood">Blood</a></strong>
</p>

<p align="center">
  <a href="https://github.com/anomalyco/blood/releases/tag/v0.0.30"><img alt="Blood 0.0.30" src="https://img.shields.io/badge/Blood-0.0.30-b51d39?style=flat-square"></a>
  <a href="docs/design.md"><img alt="Solver MLS-MPM" src="https://img.shields.io/badge/Solver-MLS--MPM-146882?style=flat-square"></a>
  <a href="#shader-export"><img alt="Export Metal and SPIR-V" src="https://img.shields.io/badge/Export-Metal_%2B_SPIR--V-37465d?style=flat-square"></a>
</p>

<p align="center">
  <a href="https://esshka.github.io/bcompute/"><strong>Website</strong></a> ·
  <a href="https://esshka.github.io/bphysics/live/"><strong>Try the water live</strong></a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="docs/integration.md">Kernel API</a> ·
  <a href="docs/materials.md">Materials</a> ·
  <a href="docs/benchmarks.md">Benchmarks</a> ·
  <a href="site/drop.mp4">Watch the drop</a>
</p>

![Water spreads, sand piles up and snow compacts around the same sphere](site/materials.jpg)

<p align="center"><strong>Water &nbsp; · &nbsp; Sand &nbsp; · &nbsp; Snow</strong><br>One million particles per scene on a 128³ grid.</p>

bcompute builds typed shader expressions directly into bnaga IR. Run the modules through bgpu or export them as Metal and SPIR-V. The solver and renderer use the same particle buffer and contain no handwritten shaders or direct FFI calls.

The demo drops the same block onto a sphere under three material laws. Water spreads under volume pressure. Sand resists shear as pressure rises. Snow retains plastic compaction and withstands more compression on the next load.

[bphysics](https://github.com/esshka/bphysics) couples this water to rigid bodies. Its [live sluice](https://esshka.github.io/bphysics/live/) runs in the browser on WebGPU.

## Quick start

Install [Blood 0.0.30](https://github.com/anomalyco/blood/releases/tag/v0.0.30) and a compatible Clang. On macOS arm64, use Apple Clang 17+ or Clang 18+. Dependencies are [vendored](vendor/README.md). Run from the repository root.

```sh
make all
./build/viewer
```

The viewer opens with 16,384 particles on a 32³ grid. To reproduce the larger scene, run

```sh
./build/viewer --material sand -n 1000000 --side 128
```

On macOS, `make mac-app` builds `build/bcompute.app` with the million-particle preset. The app is signed ad hoc and has no Apple notarization. GPU execution has been tested on an Apple M1 Max with Metal and an RTX 4080 SUPER with Vulkan on Windows.

| Control | Action |
|---|---|
| **1** · **2** · **3** | Replay as water, sand or snow. You can also click the selector. |
| Drag or arrow keys · scroll | Orbit the camera · zoom |
| **Space** · **N** | Pause or resume · advance one substep |
| **R** · **Esc** | Restart the drop · quit |

The viewer prepares all three shader sets at startup. Switching preserves the camera, zoom and pause state. The orange sphere is a fixed obstacle.

## Performance

**Apple M1 Max · Metal · 1,000,000 particles · 128³ grid · 1/240 s per substep**

| Material | GPU / substep | vs. water | GPU / 4 steps | With rendering |
|---|---:|---:|---:|---:|
| Water | 2.302 ms | — | 9.209 ms | 85.1 FPS |
| Sand | 2.418 ms | +5.0% | 9.673 ms | 83.4 FPS |
| Snow | 2.363 ms | +2.7% | 9.454 ms | 84.6 FPS |

Physics times are medians of three 3,000-step runs. The last column comes from a separate 750-frame run with four substeps per frame, particles, shadows, sphere and controls rendered offscreen at 1280 × 960, excluding VSync, presentation and readback.

Sand and snow cost about 20% more during free fall. After impact, each shape changes memory locality. See [phase timings and measurement limits](docs/benchmarks.md) or run `make bench-materials`.

**RTX 4080 SUPER · Vulkan · same scenes**

| Material | GPU / substep | GPU / 4 steps | With rendering |
|---|---:|---:|---:|
| Water | 0.222 ms | 0.887 ms | 322.3 FPS |
| Sand | 0.321 ms | 1.284 ms | 300.6 FPS |
| Snow | 0.299 ms | 1.197 ms | 287.6 FPS |

NVIDIA adapters default to [packed transfers](docs/design.md#packed-transfers). See the [comparison with Taichi and Warp](docs/benchmarks.md#comparison-with-taichi-and-warp-on-an-rtx-4080-super).

## Run experiments

| Goal | Command after `make all` |
|---|---|
| Run headless | `./build/sim` |
| Compact snow on a flat floor | `./build/viewer --material snow --flat` |
| Cycle every 360 frames | `./build/viewer --cycle 360` |
| Try 100,000 particles | `./build/viewer -n 100000 --side 64` |
| Start paused without the sphere | `./build/viewer --flat --paused` |
| Time physics and rendering | `./build/viewer --benchmark -n 1000000 --side 128 --material snow` |
| [Profile GPU draws](docs/timing.md) | `./build/viewer --benchmark --phases --warmup 2 --frames 1025` |
| Time the sphere drop | `./build/sim --sphere --steps 1200 --repeat 5` |
| Save positions and velocities | `./build/sim --sphere --steps 720 --dump build/drop.ply` |
| Capture a frame with controls | `./build/viewer --controls --material sand --steps 780 --snapshot build/drop.ppm` |
| List options | `./build/sim --help` or `./build/viewer --help` |

You can also run each entry point directly.

```sh
blood run --release viewer.main
blood run --release sim.main -- --sphere --steps 1200 --repeat 5
blood run demo.main
```

### Shader export

`./build/export` validates IR and writes 37 pairs of `.metal` and `.spv` files to `out/` without a GPU. These include both plastic models and the original PIC kernels `p2g`, `grid_update` and `g2p`. The simulation builds its modules in memory. For independent Vulkan 1.2 validation, put [spirv-val](https://github.com/KhronosGroup/SPIRV-Tools) on your PATH and run `make validate-spv`.

### Video capture

`make preview` uses FFmpeg with libx264 to record six seconds at 30 FPS and eight substeps per frame. It preserves existing files. To capture all three drops with the same camera path, choose a fresh output path and run

```sh
make preview FRAMES=1128 VIDEO=out/materials.mp4 ARGS="--cycle 376 --controls -n 1000000 --side 128"
```

## Inside a substep

The solver seeds mass and momentum once. Two GPU passes then repeat.

1. `grid` reads and clears each accumulator, then computes node velocities under gravity, domain boundaries and an optional signed distance field.
2. `g2p2g` gathers velocity and the APIC matrix from 27 nodes, updates position and relative volume, and scatters contributions for the next step. The matrix stays local to the invocation.

Sand and snow add 32 bytes per particle for elastic strain and plastic history. The renderer reads particles directly on the GPU. Metal uses one vertex per particle for spheres and shadows at 16,384 particles and above. Smaller scenes and other backends use instanced quads. CPU readback occurs on explicit requests such as the final headless snapshot.

<details>
<summary><strong>Accumulation and tuning flags</strong></summary>

On Metal, `auto` selects `subgroup` when supported and `tiled` otherwise. NVIDIA adapters on Vulkan use `packed`. Others default to `fixed`. Long drops with local accumulation can regroup indices every 32 steps near and after the estimated impact. Particle records keep their original order except with `packed`, where snapshots restore it. Use `--rebin 0` to disable regrouping.

| Option | Effect |
|---|---|
| `--material water\|sand\|snow` | Choose one material per scene, default water |
| `--lattice` | Use a regular lattice instead of seeded jitter |
| `--mode fixed` | Global i32 additions with central quantization compensation |
| `--mode tiled` | Accumulate in workgroup memory, then flush touched nodes |
| `--mode subgroup` | Use hardware subgroup minima to select the tile origin |
| `--mode packed` | Skip empty grid blocks, pack two sums per atomic and sort particle records |
| `--mode float` | Direct f32 additions with `SHADER_FLOAT32_ATOMIC` |
| `--lanes` · `--tile` | Group width and tile size before adding two neighbors per axis |
| `--phases` | Time rebinning, grid and transfer passes in one more run |
| `--in-flight N` | Limit outstanding simulator batches or offscreen benchmark frames (default 2, 0 for unlimited) |
| `--wall-only` | Disable GPU timestamps for an [overhead comparison](docs/timing.md) |
| `--batch` · `--warmup` · `--repeat` | Steps per command buffer, warmup steps and runs with reset |

</details>

## Use the packages

All packages in this repository share one [SemVer](CHANGELOG.md) version. The two without GPU drivers install from Git.

```sh
blood pkg add github:esshka/bcompute@v0.2.2 --path=pkg/bcompute
blood pkg add github:esshka/bcompute@v0.2.2 --path=pkg/mpm
```

> [!IMPORTANT]
> **`blood pkg add` does not work for the GPU packages `bcompute_gpu` and `mpm_gpu`.** They reach the graphics drivers through bgpu, and Blood refuses that access to fetched packages.
>
> **Add the repository to your workspace as a Git submodule.** It then supplies all four packages, so do not combine it with `blood pkg add`.

```sh
git submodule add https://github.com/esshka/bcompute vendor/bcompute
git -C vendor/bcompute checkout v0.2.2
git add vendor/bcompute
```

```blood
// workspace.blood
Workspace { members: ["app", "vendor/bcompute/pkg/*", "vendor/bcompute/vendor/*"] }

// app/package.blood
Package {
    name: "app"
    entry: "app.main"
    deps: [Dep { name: "mpm_gpu", caps: [.Env], allow_ffi: true }]
    caps: [.Env, .Stdio]
}
```

## Workspace

| Package | Responsibility |
|---|---|
| [bcompute](pkg/bcompute) | Typed scalars, vectors, matrices, buffers, atomics, barriers, prefix sums and shader stages |
| [bcompute-gpu](pkg/bcompute-gpu) | Layout validation, pipelines, bindings and bgpu submission |
| [mpm](pkg/mpm) | Physics generation, particles, fields, material laws, PIC and MLS transfers |
| [mpm-gpu](pkg/mpm-gpu) | GPU resources, uploads, substeps, rebinning and snapshots |
| [export](apps/export) · [sim](apps/sim) · [view](apps/view) | Offline export, headless benchmarks, PLY output, viewer and capture |
| [vendor](vendor/README.md) | Pinned bgpu and bnaga sources, licenses and local patch |

[Write a kernel or embed the solver](docs/integration.md) · [Read the GPU design](docs/design.md) · [Explore material equations](docs/materials.md) · [Make a release](docs/releasing.md)

## Verification and limits

- `make check` checks the workspace, lints first-party packages and tests PIC, tile storage, timestamp paging and queue limits without a physical GPU.
- `make compare` compares MLS accumulation paths on a GPU for all three materials and runs the Packed transfer tests, including partial groups and material switches.
- `blood test pkg/mpm-gpu/material_tests.blood --release` checks yield limits and history reset on the GPU.

The MPM grid is dense and the static obstacle field is sparse. Relative volume is clamped to [0.5, 1.5] and velocity components to ±8 cells/s. At one million particles the i32 scale falls to 256, increasing quantization of small contributions. PLY is for inspection. Exact continuation also needs the seeded accumulator and material history. The presets are demonstrations without experimental calibration.

## GitHub Pages

Open the [live page](https://esshka.github.io/bcompute/) or preview [site/index.html](site/index.html) locally. To publish, select **GitHub Actions** under **Settings → Pages** and run [Deploy GitHub Pages](.github/workflows/pages.yml) on `main`. Changes to `site/` or the workflow on `main` trigger subsequent deployments. Only the contents of `site/` are published.

## License

[MIT](LICENSE). Code in `vendor/` keeps [its own licenses](vendor/README.md).
