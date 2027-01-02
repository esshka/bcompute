# Changelog

All notable changes for users of the packages in `pkg/`. They share one version.

Versions follow [SemVer](https://semver.org). While the major version is 0, a breaking change
raises the minor number and everything else raises the patch number.

## [0.2.3] - 2027-01-02

### Added

- Use `Plan.fit_tile` to budget workgroup storage before generating a custom transfer. Inspect the chosen layout, size and fallback with `Plan.tile_layout()`.

### Fixed

- Packed transfers now include the 16-byte anchor in the storage check for each material. When packed copies exceed the device limit, the solver uses plain 32-bit sums and preserves tile size, scale, particle IDs and sorting order.
- `Solver.open_configured` preserves the supplied custom tile layout and checks the combined tile and callback storage, including per-variable alignment, before allocating GPU buffers.

## [0.2.2] - 2027-01-02

### Added

- Use `Solver.snapshot_with_history` to read particles and material history together. `Solver.readback_stats` reports transfer counts and sizes.
- Simulator and viewer benchmarks report timing distributions and support per-pass measurements with `--phases`.

### Changed

- Benchmarks keep two GPU submissions outstanding by default. Set `--in-flight 0` to restore unlimited queuing.
- Repeated snapshots of unchanged solver state reuse previous readbacks. Live-field updates combine contiguous and overlapping writes.

### Fixed

- GPU timing now spans multiple query sets, including runs beyond 2,048 simulator batches or 1,024 viewer frames.

## [0.2.1] - 2027-01-01

### Fixed

- On Vulkan, `fixed` gives the same bits as `tiled` and `packed`. NVIDIA's driver fused products and sums in one shader and not in another. The last bits of results on Vulkan differ from 0.2.0.

## [0.2.0] - 2027-01-01

### Added

- `mpm.Field.live` bakes a contact field that can change while a solver holds it. `Field.update` bakes again only the blocks that touch a box.
- `mpm_gpu.Solver.patch_field` uploads those blocks between two submissions.
- `bgpu_window` holds the mouse in browsers through pointer lock.

### Changed

- **Breaking** for WebAssembly builds with `bgpu_window`: the module imports `bgpu_window_hold`, even if it never holds the mouse. Serve `vendor/bgpu-window/web.js` with it. An older `web.js` ends in a `LinkError`.

## [0.1.0] - 2027-01-01

First tagged release of `bcompute`, `bcompute_gpu`, `mpm` and `mpm_gpu`.

### Added

- `mpm.Plan.g2p2g_with` takes a callback that edits each particle between advection and the grid deposit.
- `mpm_gpu.Solver.open_configured` runs such a module with extra buffers, for one material.
- `mpm_gpu.preferred` picks the transfer mode in browsers on Apple and NVIDIA GPUs.

### Changed

- **Breaking:** the namespaces `bcompute.gpu` and `mpm.gpu` are now `bcompute_gpu` and `mpm_gpu`.
  Blood lets a fetched package declare names only under its own package name.
