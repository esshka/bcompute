# Live-field uploads on the RTX 4080 SUPER

Batching the full 128³ field reduced 4,096 writes to one. Median time through queue completion fell 28%, from 9.85 to 7.13 ms. The caller spent 1.90 ms longer queueing that full write. The smaller cubes improved on both measures.

Each entry shows the per-brick control → batched path. Times are median wall times in microseconds.

| Edit | Calls | Payload bytes | Queue µs | Through completion µs |
|---|---:|---:|---:|---:|
| 4³ bricks | 64 → 16 | 524288 → 524288 | 72.35 → 63.5 | 179.2 → 143.25 |
| 8³ bricks | 512 → 64 | 4194304 → 4194304 | 531.6 → 437.1 | 1137.1 → 631.7 |
| 16³ bricks (full) | 4096 → 1 | 33554432 → 33554432 | 4905.15 → 6807.75 | 9854.85 → 7125.6 |
| Empty | 0 → 0 | 0 → 0 | 0 → 0 | 53.6 → 53.1 |
| 64 isolated bricks | 64 → 64 | 524288 → 524288 | 66.5 → 67.2 | 169.35 → 179.95 |
| Overlapping boxes | 9 → 1 | 73728 → 49152 | 10.15 → 6.05 | 77.05 → 66.25 |
| Opposite corners | 2 → 2 | 16384 → 16384 | 2.8 → 3.3 | 70.6 → 82 |

The full field still sends 32 MiB. A run uses one temporary byte vector for serialization and the native queue stages the write. Large runs can therefore increase transient CPU memory. Two overlapping boxes shared three bricks, saving 24 KiB. Scattered edits and opposite corners still require separate writes. These short timings varied, so the measurements do not establish a speedup for those cases.

## Reproduction

Windows x64, RTX 4080 SUPER, driver 621.47, Vulkan, Blood 0.0.30 release, based on `1b7faa5`. Run from the repository root.

```sh
blood test pkg/mpm-gpu/live_bench_tests.blood --release --show-output
blood test pkg/mpm-gpu/live_tests.blood --release
```

The benchmark alternates control-first and batched-first order on the same device. Each case discards two warm-up pairs and records ten pairs. Each output row begins with `upload` followed by case, pair, turn, batched, calls, bytes, queue_ns and elapsed_ns. Each path uses a separate buffer. Queue time includes range processing, serialization and write calls. Elapsed time starts at the same point and includes submitting an empty command encoder and waiting for completion, even for the empty edit. Both exclude baking and verification readbacks. These are host timings, not GPU timestamps.

## Checks

- Each benchmark case checks calls and bytes and compares the complete GPU buffers after the final pair. The independent sequential CPU reference uses distinct sample values and a sentinel for gaps. Additional cases cover zero lengths, duplicates, nesting, reordered edits, partial overlap, touching ranges, the first and last sample, and out-of-bounds requests that must leave the buffer unchanged.
- `blood check` and `blood lint pkg apps` succeeded. Lint retained the existing size advisory for `Timestamps`. All 18 tests passed with `blood test pkg apps --release --timeout 240`.
- The simulator's fixed-mode PLY files matched the archived v0.2.1 (`0454a0a`) files by SHA-256 for water, sand and snow. Each run used `-n 1000000 --side 128 --sphere --steps 3000 --batch 16 --warmup 8 --repeat 1 --mode fixed`. The packed solver and floating-point settings are unchanged.
