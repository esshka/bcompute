# Sprint 1 validation against v0.2.1

2 January 2027 · Windows x64 · GeForce RTX 4080 SUPER · NVIDIA 621.47 · Blood 0.0.30 release

Across 18 ordinary 1,024-frame runs per build, the highest process working set fell from **758.62 to 259.45 MiB** (65.8% lower). The paired change was **+0.78% [-1.74, +3.38]** for FPS and **+0.34% [-1.22, +1.93]** for simulator steps/s. Brackets give 95% intervals.

These results cover an isolated combination of [#7](https://github.com/esshka/bcompute/pull/7), [#8](https://github.com/esshka/bcompute/pull/8) and [#9](https://github.com/esshka/bcompute/pull/9). They apply to the tree below. Recheck if the final merge changes that code.

| Sprint 1 criterion | Verdict | Evidence |
|---|---:|---:|
| Timestamp limits | Pass | 4,096 one-step batches and 2,048 frames, including detailed timings. Boundary and reset probes passed. |
| Peak at 1,024 frames | Pass | 259.45 MiB vs 450 MiB limit. 190.55 MiB headroom. |
| No measurable throughput loss | Pass within sensitivity | No 95% interval lies wholly below zero. Small losses remain possible. |
| Exact integer results and tests | Pass | 18/18 particle files, both solid history checks and all 20 tests passed. |
| Transfer evidence | Pass | Paired snapshot probes and seven upload patterns include counts, payloads, timings and content checks. |

## Interleaved throughput

A is release 0454a0a. B is the combined candidate with two outstanding submissions. Each row shows six adjacent pairs. Rates are arithmetic means ± sample SD. Positive paired changes favor B.

### Viewer · 1,024 frames

| Material | A FPS | B FPS | Paired % [95% CI] | A peak MiB | B peak MiB |
|---|---:|---:|---:|---:|---:|
| water | 308.32 ± 19.45 | 315.26 ± 16.06 | +2.31% [-3.95, +8.98] | 756.41 | 258.30 |
| sand | 289.67 ± 13.26 | 292.74 ± 11.76 | +1.08% [-1.71, +3.94] | 757.71 | 259.45 |
| snow | 272.12 ± 19.92 | 269.64 ± 23.40 | -1.01% [-3.41, +1.46] | 758.62 | 258.20 |
| All materials | — | — | +0.78% [-1.74, +3.38] | — | — |

### Viewer · 750 frames

| Material | A FPS | B FPS | Paired % [95% CI] | A peak MiB | B peak MiB |
|---|---:|---:|---:|---:|---:|
| water | 309.63 ± 17.51 | 314.96 ± 14.73 | +1.77% [-0.98, +4.59] | 628.62 | 267.20 |
| sand | 292.80 ± 13.08 | 292.63 ± 11.72 | -0.04% [-0.78, +0.70] | 621.29 | 259.55 |
| snow | 270.71 ± 18.60 | 273.16 ± 16.88 | +0.94% [-0.17, +2.07] | 620.89 | 258.12 |
| All materials | — | — | +0.89% [-0.27, +2.05] | — | — |

### Simulator · 3,000 steps

| Material | A steps/s | B steps/s | Paired % [95% CI] | A peak MiB | B peak MiB |
|---|---:|---:|---:|---:|---:|
| water | 4364.83 ± 235.29 | 4394.95 ± 149.80 | +0.77% [-1.52, +3.11] | 461.11 | 369.02 |
| sand | 3224.79 ± 164.60 | 3239.50 ± 143.75 | +0.48% [-0.34, +1.32] | 484.25 | 390.59 |
| snow | 3267.44 ± 182.48 | 3259.98 ± 188.65 | -0.24% [-2.40, +1.98] | 484.46 | 390.56 |
| All materials | — | — | +0.34% [-1.22, +1.93] | — | — |

At 1,024 frames the median [within-pair changes](deltas.csv) were +0.02% for water, +0.07% for sand and -0.10% for snow. The largest swings included water round 3 (+15.60%) and snow round 2 (−5.61%). Both remain in the analysis. The small overall increase is inconclusive.

The nine additional instrumented runs peaked at 258.23 MiB. These are separate from the 18 ordinary runs used for the memory comparison.

### Simulator GPU timing

GPU timestamps omit host waits. Changes use reciprocal GPU ms/step. The acceptance comparison above uses reciprocal wall ms/step.

| Material | A GPU ms/step | B GPU ms/step | GPU rate change [95% CI] |
|---|---:|---:|---:|
| water | 0.22534 ± 0.01001 | 0.22403 ± 0.00585 | +0.53% [-1.31, +2.41] |
| sand | 0.30647 ± 0.01424 | 0.30510 ± 0.01182 | +0.42% [-0.40, +1.25] |
| snow | 0.30157 ± 0.01455 | 0.30243 ± 0.01483 | -0.28% [-2.11, +1.58] |

Six serial rounds use every material permutation once. Workload order reverses each round, with three AB and three BA pairs per cell. Both builds use fresh processes and the same GPU and arguments. No timing samples were removed. WGPU_BACKEND was unset. The simulator reported Vulkan. The viewer identified the same adapter model. Desktop load and clocks were uncontrolled.

Each interval uses a two-sided Student t calculation on six log rate ratios (5 degrees of freedom), exponentiated to percent change. Each all-material estimate averages the three material log ratios within each round before calculating the interval. This gives six independent-round observations under the model. Intervals are pointwise. A result spanning zero does not establish equivalence. No noninferiority margin was specified.

Windows GetProcessMemoryInfo supplied the process peak working set in MiB (2²⁰ bytes), polled at 10 ms waits and once at exit. A failed exit query can miss a final allocation. Peak commit is separate. Neither measures VRAM. [Samples](samples.csv) and [variance](variance.csv) include both. Sample variance uses n−1 across processes. [Paired intervals](paired.csv) retain full precision.

## Rendering priorities

Three additional 1,024-frame profiles per material used --phases. Values are the median of the three frame medians / median of their p95s in milliseconds. Ranking uses median cost across materials.

| Rank and pass | water | sand | snow |
|---|---:|---:|---:|
| 1. shadow | 1.619968 / 1.959936 | 1.612800 / 1.939456 | 1.772544 / 1.975296 |
| 2. particles | 0.506880 / 0.671744 | 0.506880 / 0.683008 | 0.506880 / 0.686080 |
| 3. floor | 0.002976 / 0.003072 | 0.004096 / 0.005120 | 0.004000 / 0.004992 |
| 4. selector | 0.001024 / 0.001024 | 0.001024 / 0.001024 | 0.001024 / 0.001024 |

Start with shadows, then particles. Both intervals include their sphere draws. Floor includes setup and selector includes the pass tail. Tiny intervals approach timestamp resolution. Component percentiles do not add to total render percentiles. [Raw profiles](passes.csv) include total render, compute and latency. Sprint 2 FPS goals are outside this verdict.

## Transfers

### Snapshots of one million solid particles

Six adjacent pairs each for sand and snow, with three pairs per order. Timed after the simulation drained. Both reads return owned CPU results. The repeat has no intervening mutation. Latencies include staging, synchronization, decoding and ordering, with serialization outside the timer.

| Read | Copies | Submissions | Payload bytes | Sand ms | Snow ms | Both ms |
|---|---:|---:|---:|---:|---:|---:|
| A first | 3 | 3 | 96,000,000 | 81.73 | 82.42 | 82.22 |
| B first | 2 | 1 | 64,000,000 | 53.16 | 53.24 | 53.16 |
| A repeat | 3 | 3 | 96,000,000 | 81.28 | 83.44 | 81.98 |
| B repeat | 0 | 0 | 0 | 6.20 | 6.19 | 6.20 |

Across both solids the median first-read latency changed by -35.4%. Cached reads still pay for owned CPU copies.

A uses snapshot() and plastic_state(). Counts come from the release path, which downloads the 32-byte records twice and history once for sorted solids. B uses snapshot_with_history() and reports deltas of readback_stats(). Sizes exclude driver overhead. Separate exports compare the initial and repeated PLYs against fixed v0.2.1 and each 32 MB history against the first packed v0.2.1 read. [Snapshot timings](snapshot.csv) · [Export hashes](history.csv)

### Live field uploads

Control → batched. Ten measured pairs per pattern after two warm-up pairs on separate buffers. Queue time includes preparation, serialization and writes. Completion adds an empty submission and a wait. Both are host times. Each test compares whole buffers after the final pair.

| Edit | Writes | Bytes | Median queue µs | Median through completion µs |
|---|---:|---:|---:|---:|
| 4³ bricks | 64 → 16 | 524,288 → 524,288 | 91.10 → 72.15 | 248.00 → 186.75 |
| 8³ bricks | 512 → 64 | 4,194,304 → 4,194,304 | 636.30 → 561.80 | 1,616.55 → 915.00 |
| Full 16³ | 4,096 → 1 | 33,554,432 → 33,554,432 | 5,567.30 → 7,561.70 | 11,109.70 → 7,928.85 |
| Empty | 0 → 0 | 0 → 0 | 0.00 → 0.00 | 53.50 → 54.20 |
| 64 isolated | 64 → 64 | 524,288 → 524,288 | 72.15 → 70.15 | 180.20 → 189.80 |
| Overlapping | 9 → 1 | 73,728 → 49,152 | 11.35 → 6.30 | 85.60 → 70.45 |
| Opposite corners | 2 → 2 | 16,384 → 16,384 | 3.40 → 3.25 | 68.00 → 72.75 |

The full upload finished 28.6% sooner even though CPU queueing took 1.99 ms longer. The payload stayed at 32 MiB. The two smaller cubes also finished sooner. Scattered and corner edits retained their write counts and their median completion times rose slightly.

The control is the original per-brick loop run alongside the new uploader. Combining adjacent ranges reduces calls. Overlaps also remove duplicate bytes. Disjoint edits still require separate writes. [Raw upload pairs](uploads.csv) · [Variance](upload-stats.csv)

## Correctness and build

For each material, the 1M-particle fixed, tiled, subgroup and auto-selected packed outputs were compared byte for byte with the archived v0.2.1 fixed PLY. Tiled and subgroup rebin every 32 steps. Auto uses delayed rebinning. A second case checks fixed and tiled at 20,003 particles over 600 steps, including the incomplete group. PLY includes x, y, z, J and three velocity components in original order. Plastic history is checked separately. [Exact comparisons](exact.csv)

Blood check and lint exited successfully. The existing Timestamps size advisory remains. All 20 release tests ran with no failures or skips, including replay, live edits, snapshot invalidation and packed integer behavior. [Test inventory](inventory.txt) · [Test output](test.txt) · [Timing probes](boundaries.txt) · [Command exits](checks.jsonl)

### Reproduction

Use the v0.2.1 release at 0454a0ac3a755646b0afb715e76c59fcce6998f5 as A. The combined source for B is Git tree 5f85f5fb7417043b7def6998979054e640d1b658. Both tips share 1b7faa5, which contains c55fa4c. With the PR commits fetched, generate the exact tree without updating a branch.

```sh
git merge-tree --write-tree 947746cf83179a279b6084287337bc4e657584b1 41d1acbf9c6674e78342d65b1b1e3b3309ab3acb
git archive --format=zip --output=source.zip 5f85f5fb7417043b7def6998979054e640d1b658
```

Build both extracted trees with Blood 0.0.30 (#29ac5249), default strict floating point, no CPU or backend override. Run blood build sim.main --release -o ../bin/sim.exe and the equivalent for viewer.main. Use the old- prefix for A. The packed kernel is unchanged.

One million particles, 128³ grid, seed 42, sphere, auto packed i32 scale 256, rebin 32 after 430, four steps per 1280×960 offscreen frame. The simulator resets after eight warm-up steps. The viewer replays after two warm-up frames. No preroll, presentation or image readback. Repeat with sand and snow, and with 750 frames.

```sh
sim --material water -n 1000000 --side 128 --sphere --steps 3000 --batch 16 --warmup 8 --repeat 1 --mode auto
viewer --material water -n 1000000 --side 128 --benchmark --frames 1024
viewer --material water -n 1000000 --side 128 --benchmark --frames 1024 --phases
blood test pkg apps --release --timeout 240 --show-output
python bench/check_timing.py --sim ../bin/sim.exe --viewer ../bin/viewer.exe --phases
```

The run index in samples.csv preserves launch order. Rates use the printed CLI values. For viewer cadence use cadence_p95_ms in samples.csv, parsed directly from the completion line. The generic p95_ms in the collector log takes the first printed p95 and can refer to different series.
