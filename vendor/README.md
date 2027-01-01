# bgpu sources

This workspace carries the runtime packages and one shared bnaga from
[Joseluk/bgpu at 8e119a6](https://github.com/Joseluk/bgpu/tree/8e119a6d297e3e5075228fcfee26cb394f091a5d/pkg).
See [LICENSE](LICENSE) and [third-party notices](THIRD-PARTY-NOTICES.md).

The snapshot contains the `*.blood` and `*.md` files of bgpu, bgpu-core, bgpu-types,
bgpu-hal, bgpu-vk, bgpu-metal, bgpu-gl, bgpu-d3d12, bgpu-window and bnaga, excluding
`*_tests.blood`. The original archive also had copies of both notices in bnaga.
`bgpu-window/web.js` comes with the local changes below.
Keep the packages on one revision. The bnaga IR passed into bgpu must match
the one produced by bcompute. No build-time download or system-wide package
installation is necessary.

Local compatibility change for Blood 0.0.30 in `bgpu-vk/loader.blood` —
Lookup owns the first missing symbol's text instead of storing a borrowed
C string. No change to the native API, successful lookup path or generated
function tables. The plain table builder otherwise fails with view_escapes.

Local change for equal results in `bnaga/spv/{expr,math,writer,spirv}.blood` —
float sums, differences, products, quotients and dot products get the SPIR-V
decoration `NoContraction`. Without it a driver may fuse a product and a sum
in one shader and not in the next, and the same expression has other bits.

Local changes for browsers

- `bgpu-hal/web/instance.blood` passes the optional WebGPU feature
  `subgroups` through as `Features.SUBGROUP`.
- `bgpu-hal/web/pipeline.blood` writes the `enable subgroups;` directive
  that browsers require. naga omits it.
- `bgpu-window/web.blood` and `mouse.blood` hold the mouse through pointer
  lock. `bgpu-window/web.js` is the file of the same bgpu revision plus this,
  fingers, and keys of other alphabets. A page has to serve this one, because
  the module imports `bgpu_window_hold` from it.
