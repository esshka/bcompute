# Changelog

All notable changes for users of the packages in `pkg/`. They share one version.

Versions follow [SemVer](https://semver.org). While the major version is 0, a breaking change
raises the minor number and everything else raises the patch number.

## [0.1.0] - 2027-01-01

First tagged release of `bcompute`, `bcompute_gpu`, `mpm` and `mpm_gpu`.

### Added

- `mpm.Plan.g2p2g_with` takes a callback that edits each particle between advection and the grid deposit.
- `mpm_gpu.Solver.open_configured` runs such a module with extra buffers, for one material.
- `mpm_gpu.preferred` picks the transfer mode in browsers on Apple and NVIDIA GPUs.

### Changed

- **Breaking:** the namespaces `bcompute.gpu` and `mpm.gpu` are now `bcompute_gpu` and `mpm_gpu`.
  Blood lets a fetched package declare names only under its own package name.
