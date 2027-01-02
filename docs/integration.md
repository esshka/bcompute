# Integrating bcompute

## Write a compute kernel

Module generation requires `bcompute` and `bnaga`, both with `caps: []`. Shader expression handles carry their own types. Here the builder creates the constant 2.0 while constructing the module. The device loads, multiplies and stores each value.

```blood
namespace example

pub fn double(n: u32) -> bnaga.Module {
    let k = bcompute.Kernel.new("double_values")
    let src = k.input("src", n)
    let dst = k.output("dst", n)
    let i = k.lane()
    let count = k.u(n)
    let outside = k.at_least(i, count)
    k.return_if(outside)
    let x = k.load(src, i)
    let factor = k.f(2.0)
    let y = k.mul(x, factor)
    k.store(dst, i, y)
    k.finish()
}
```

Use a positive size within device limits. Compute bindings all belong to group 0. Storage and uniform declarations take consecutive slots in declaration order. Workgroup memory takes none. Pass buffers to `bind` in the same order. This kernel needs two distinct STORAGE buffers of at least 4n bytes each.

To run the kernel, add `bcompute_gpu`, `bgpu` and `bgpu_types` as in [the simulator manifest](../apps/sim/package.blood). The entry point supplies graphics services through `provide { std.Unsafe } { provide { bgpu.Gpu, std.Log.Null } { ... } }`. Only the dependencies declare system symbols.

```blood
pub fn prepare(d: bgpu.Device, mut scope: bgpu.Scope, src: bgpu.Buffer,
               dst: bgpu.Buffer, n: u32) -> bcompute_gpu.Dispatch
    needs { bgpu.Gpu, std.Log } fails { bgpu.Error } {
    let pipeline = bcompute_gpu.Pipeline.compile(d, mut scope, double(n))?
    pipeline.bind(d, mut scope, [src, dst], n)?
}
```

Create a `bgpu.Scope.new()` during setup and call `scope.close(d)` after its last use. Each set of bindings on a pipeline gives you a ready-to-record `Dispatch`. Pass an open compute pass to `dispatch.record(mut pass)`. The group count rounds up, so guard memory accesses in the final group. If the kernel uses a barrier, guard work with `when` and keep the barrier at top level so every lane reaches it.

Inputs (`ReadF`, `Read4`, `ReadU`), outputs (`WriteF`, `Write4`, `WriteU`) and atomic buffers have distinct types. `storage4` exposes both sides of a single binding. You must prevent races in that case. `choose` evaluates both operands, so use `branch` or `when` for conditional loads. Keep branch-local values inside their scope. The bnaga validator also checks control flow and barriers.

## Embed the simulation

A typical loop uses `mpm`, `mpm_gpu`, `bgpu` and `bgpu_types`. Add `bcompute_gpu` for the submission helper. See the [viewer](../apps/view/window.blood) and [headless simulator](../apps/sim/main.blood).

```blood
pub fn simulate(adapter: bgpu.Adapter) -> Vec<mpm.Particle>
    needs { bgpu.Gpu, std.Log } fails { mpm.Invalid, bgpu.Error } {
    let mode = mpm_gpu.preferred(adapter)
    let d = adapter.request_device(required_features: mpm_gpu.required(mode))?
    defer d.close()
    let base = mpm.Plan.new(side: 32, particles: 16384, accumulation: mode, material: .Sand)?
    let plan = base.tune_drop(true)
    let field = mpm.Field.sphere(plan)?
    let initial = plan.drop_scene()
    let solver = mpm_gpu.Solver.open(d, plan, initial, .Some(field))?
    defer solver.close()
    solver.advance(4)?
    solver.snapshot()?
}
```

Keep `solver` alive across frames. Simulation and rendering can share a command encoder.

```blood
let encoder = d.create_command_encoder()
let pass = encoder.begin_compute_pass()
solver.record(mut pass, 4)
pass.end(mut encoder)
// Record rendering here using solver.particle_buffer().
let _ = bcompute_gpu.submit(d, move encoder)?
```

Commands run in submission order. `advance` creates and submits its own command buffer. Both `advance` and `record` leave state on the GPU. Submit every recorded pass before inspecting the solver. A cache miss waits for the GPU. `reset(initial)` reuses pipelines, clears the grid, seeds the transfer and restarts the rebin schedule. Use the same device and ordered queue for all solver and buffer access. Release the buffers with `solver.close()`.

## Add a grid pass

For moving bodies, pass `mpm_gpu.Integration { keep_mass: true, cache_initial: true }` as the last argument to `Solver.open`. With `cache_initial` you can `replay` the same material without preparing extra pipelines.

Bind the solver-owned `solver.velocity_buffer()` as storage with `plan.nodes()` vec4 entries. The first three components hold velocity. With `keep_mass` enabled, the fourth holds node mass in particle units after accounting for accumulator scale. Empty nodes contain zeros.

```blood
solver.record_with_grid(mut pass, 4) { mut grid_pass, index =>
    contacts[index.to_u64()].record_groups(mut grid_pass, tile_count)
}
```

The callback records commands on every substep after normalization and static contact, before particle interpolation. The index starts at zero on each call. Use one writer per node, preserve mass and clamp each velocity component to ±`mpm.SPEED`. Compute body impulse from the actual change in node velocity across contact. `record_groups` accepts zero through the bound group count. `Kernel.for_range` emits a barrier-free loop over a half-open interval.

Water supports normalized steps up to 1/16 time unit with `dt * bulk <= 4`. This bounds representation and transfer. Check equation-of-state stability separately for your scene. Rescale acceleration, velocity and bulk modulus when changing time units. `Field.bake` widens the band for longer travel and `Field.covers` tests whether a field can be reused.

## Select a material

`Options.material` accepts `.Water` (default), `.Sand` or `.Snow`. Only water uses `bulk`. Plastic materials allow at most 1/240 s per step. See [material models](materials.md) for elastic constants and yield limits. The earlier `Solver.open` example builds only the required kernels.

For runtime switching, replace the solver setup and advance calls with the following code.

```blood
let solver = mpm_gpu.Solver.open(d, plan, initial, .Some(field), true)?
defer solver.close()
solver.advance(4)?
solver.replay(.Snow)?
solver.advance(4)?
let state = solver.snapshot_with_history()?
assert state.history.len() == initial.len()
state.particles
```

The `switchable` flag prepares all three pipeline sets and one GPU copy of the initial block. `replay(material)` restores that copy and runs `seed` to initialize history and the accumulator. Switch between submissions, keeping prior commands ahead of `replay` in the queue. Switching reuses buffers and shaders without uploading particles again. `solver.plan()` reflects the active material. `reset(initial)` leaves the original replay copy intact.

Use `snapshot_with_history()` for export. It copies the missing live buffers in one submission and restores both with the same particle IDs. `snapshot()` reads particles alone. `plastic_state()` reads only history for unsorted solids. Sorted solids also need particles for their IDs, so either call order downloads each buffer at most once.

Repeated reads return independent CPU copies. A nonzero advance or recording, a reset, or a replay invalidates the cache. A field patch affects the next simulation step and leaves the current snapshot valid. Treat `particle_buffer()` as read-only. Cache hits do not wait for unrelated queue work. Use `bcompute_gpu.wait(d)` for a queue barrier.

`readback_stats()` counts submitted copies, payload bytes and submissions over the solver lifetime. A million sorted solids retain about 64 MB of decoded data and IDs until mutation, plus a reusable 64 MB staging buffer until close. The staging buffer is allocated on first inspection. Solvers that only render allocate neither buffer nor decoded data.

`plastic_state()` returns an empty vector for water and entries in `snapshot()` order for sand and snow. `flow` accumulates plastic flow and `log_plastic` stores the log volume ratio. For snow, `log_plastic.exp()` gives Jp. PLY export retains the seven original fields and omits history.

## Layout and invariants

| Resource | Entry | Count |
|---|---|---:|
| Particles | `[x, y, z, J]`, `[vx, vy, vz, 0]` as two f32 vec4s | `plan.capacity()` |
| Sand and snow history | `[Hxx, Hyy, Hzz, ℓ]`, `[Hyz, Hzx, Hxy, q]` as two f32 vec4s | `plan.capacity()` |
| Initial particles | Replay copy | `plan.capacity()` when cached |
| MLS accumulator | `[qx, qy, qz, m]` as four atomic i32 or f32 values | `plan.nodes()` |
| Velocities | `[vx, vy, vz, mass]` as f32 vec4, mass zero unless retained | `plan.nodes()` |
| SDF table | Pool offset in entries, u32 | `ceil(side / 8)³` |
| SDF pool | `[nx, ny, nz, d]` as f32 vec4 | `(blocks + 1) × 512` |
| Permutation | Original index, u32 | `plan.capacity()` when rebinning |

- `mpm.Particle` uses cells and cells/s. Relative `volume` defaults to 1. `Plan.pack` checks counts and ranges before upload. GPU stride is 32 bytes regardless of CPU layout.
- Draw exactly `plan.options().particles` particles. The solver owns group padding. External edits after seeding require a matching accumulator update.
- `Solver.open` fits each material's tile to the device. Check `solver.plan().tile_layout()` for the local representation, copies, bytes and limit. A true `fallback` means Packed uses plain 32-bit sums to fit the device while keeping the same tile, scale and sorting schedule.
- For a custom transfer, reserve the callback's workgroup storage first. Round each shared variable up to 16 bytes and check their sum fits the device grant. Pass the remaining bytes to `plan.fit_tile`, build the module with `fitted.g2p2g_with` and pass that same fitted plan to `Solver.open_configured`. The solver preserves the supplied layout and checks the complete transfer against the device grant before allocation. An oversized transfer returns `mpm.Invalid` with the required and granted sizes.
- When binding manually, put plastic `history` last in `seed` and `g2p2g` after optional SDF and permutation bindings. Water skips this resource.
- On Metal at 16,384 particles or more, `PointList`, `PointSize` and `PointCoord` use a 32-byte vertex stride. Other paths use a 32-byte instance stride. Both compute sphere depth in the fragment shader.
- `bcompute_gpu.Timestamps.create` reserves a timestamp pair per pass for up to 4,096 passes. Attach `pair(i)` to a compute or render pass and read intervals with `ticks(d)` afterward. This requires `TIMESTAMP_QUERY`. Otherwise use host timing and wait for queue completion. For [detailed profiling](timing.md), `Timestamps.for_marks` reserves up to 16,384 writes. Enable `TIMESTAMP_QUERY_INSIDE_PASSES` for `mark` and `render_mark`. Keep the scope alive until all sets resolve.
- For a custom SDF, use `mpm.Field.bake(plan) { x, y, z => ... }`. Return distance in cells, negative inside. Define it half a cell beyond the domain and match the grid dimensions. Omit the field in `Solver.open` for free motion.
- For rock that changes during a run, implement `mpm.Rock` and bake with `mpm.Field.live(plan, rock)`. After a change, `field.update(lo, hi, rock)` bakes the blocks that touch the box again, in cells, and returns their list for `solver.patch_field(field, blocks)`. Call both between two submissions. Baking runs in parallel, so the caller provides `std.tasks.Tasks`. You can concatenate lists from several edits to the same field before calling `patch_field`. It reads the final samples once per contiguous range, including overlaps, and leaves gaps untouched. An empty list queues no writes. See the [upload measurements](live-uploads.md).
- Set `Options.rebin` and `Options.rebin_delay` yourself for other layouts. `tune_drop` assumes the initial `drop_scene` block.
- The original PIC kernels also use 32-byte particles but put mass before momentum on the grid and use a 12-byte velocity stride. Keep those kernels together.
