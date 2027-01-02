# GPU timing and controls

Build release binaries with `make sim viewer`. Use the same device, material, particle count, grid, frame count and camera for each comparison.

```sh
./build/sim -n 1000000 --side 128 --sphere --steps 3000 --batch 16 --warmup 8 --phases
./build/viewer -n 1000000 --side 128 --benchmark --frames 750 --warmup 2 --phases
python bench/check_timing.py --phases
```

Both benchmarks use hardware timestamps when available. Omit `--phases` for normal throughput runs. Replace it with `--wall-only` for the uninstrumented control. Devices without timestamp support report wall time only. Detailed profiling requires support for timestamps inside passes. An incomplete readback or invalid timing sequence fails the run.

The simulator excludes warm-up and resets before measuring. The viewer replays the scene and applies any requested preroll after warm-up. The wall clock starts after the queue drains and includes recording through the final wait. Query resolution, readback, sorting and output are outside that interval. Each query set holds at most 4,096 writes. Full sets resolve to consecutive 32 KiB regions of one buffer, with only the used tail reserved in the last set.

## Outstanding submissions

Both programs default to two outstanding submissions per measured run. Each submission holds one simulator batch or one offscreen frame. The CPU records the next command buffer, waits for the oldest submission ID when the ring is full, then submits. The final wait still drains the queue. The live window and capture paths keep their own synchronization.

Use `--in-flight 0` to queue all work before the final wait. To compare depths, use fresh processes and rotate or reverse the order over multiple rounds. Keep the backend environment identical. For example, for each of water, sand and snow run the following with `N` set to 2, 4, 8, 16 and 0.

```sh
./build/sim --material "$material" -n 1000000 --side 128 --sphere --steps 3000 --batch 16 --in-flight "$N"
./build/viewer --material "$material" -n 1000000 --side 128 --benchmark --frames 1024 --in-flight "$N"
```

`CPU in-flight` reports the configured cap. `waits` counts calls to wait for a slot, including already completed work. `total` and `max` measure elapsed host time in those calls, including resource retirement. `drain` separately times final waits. These durations overlap GPU execution and are already included in wall time. Counts and times accumulate across simulator repeats, with the ring emptied after each run. The extra phase run reports its own totals. Warm-up and preroll are excluded.

## Reading the output

- Each series reports its sample count, median and nearest-rank p95 in milliseconds. The simulator's batch series pools all measured repeats and includes a short last batch. Its original GPU ms/step remains the median of whole-run averages.
- Simulator `--phases` adds one reset run. Rebin, grid and transfer each contribute one interval per step. Rebin includes empty intervals on steps without regrouping, so use its mean for amortized cost. The additional run uses the same submission limit and resolves timestamps after completion. Use the `phases wall` line for its elapsed cost.
- The viewer reports compute, render and end-to-end GPU latency per frame. Completion cadence has one fewer sample than the frame count. It spans query sets. A single frame has no cadence.
- Viewer `--phases` inserts three marks in the existing render pass. Floor includes initial setup, shadows and particles include their sphere draws, and selector includes the pass tail. Very small intervals include marker cost and timestamp quantization. Percentiles of the parts need not sum to the percentile of the total.

## Regression checks

`bench/check_timing.py` checks 2,047, 2,048 and 2,049 one-step batches, plus 1,023, 1,024 and 1,025 frames. It also exercises reset and reuse, partial batches, warm-up, preroll, single-frame behavior, wall-only controls and the 2,048-frame ceiling. With `--phases` it verifies every detailed series at the CLI maxima of 4,096 steps and 2,048 frames. Supply `--sim PATH --viewer PATH` to select alternate release binaries.

## RTX 4080 SUPER measurements

Windows, NVIDIA driver 621.47, Vulkan, Blood 0.0.30 release builds, 2 January 2027. One million particles, 128³, packed i32, sphere, default seed. Each cell is **median / p95 in ms** for one run per material using the commands above. The viewer renders 1280×960 offscreen with four steps per frame.

| Program | GPU interval | Samples | Water | Sand | Snow |
|---|---|---:|---:|---:|---:|
| sim | batch | 188 | 3.582496 / 4.135584 | 5.038064 / 6.385696 | 5.292880 / 6.229696 |
| sim | rebin | 3000 | 0.001024 / 0.001024 | 0.001024 / 0.001024 | 0.001024 / 0.001024 |
| sim | grid | 3000 | 0.024576 / 0.030720 | 0.080896 / 0.109568 | 0.075776 / 0.142336 |
| sim | transfer | 3000 | 0.192512 / 0.215040 | 0.211968 / 0.396288 | 0.207872 / 0.407552 |
| viewer | compute | 750 | 0.849536 / 1.201696 | 1.051040 / 1.669312 | 1.143472 / 1.747424 |
| viewer | render | 750 | 2.185216 / 2.791424 | 2.309040 / 2.934784 | 2.408448 / 2.778112 |
| viewer | latency | 750 | 3.085856 / 3.680128 | 3.290112 / 4.014816 | 3.459056 / 4.357312 |
| viewer | floor | 750 | 0.003008 / 0.003072 | 0.003936 / 0.005088 | 0.003968 / 0.004096 |
| viewer | shadow | 750 | 1.660928 / 2.220032 | 1.767936 / 2.260992 | 1.882112 / 2.145280 |
| viewer | particles | 750 | 0.506880 / 0.686080 | 0.506880 / 0.691200 | 0.506880 / 0.706560 |
| viewer | selector | 750 | 0.001024 / 0.001024 | 0.001024 / 0.001024 | 0.001024 / 0.001024 |

## Timestamp overhead

Six fresh-process water trials used all six orders of the three timing modes. Wall columns give median ms per step or frame. Overhead is the median of six within-trial differences in wall time relative to the wall-only control, with the full range in parentheses. Positive values indicate slower execution.

| Workload | Wall only | Default | Detailed | Default overhead | Detailed overhead |
|---|---:|---:|---:|---:|---:|
| Sim step | 0.233395 | 0.226895 | 0.245415 | -0.53% (-6.26 to +4.51%) | +6.97% (-1.88 to +13.59%) |
| Viewer frame | 3.166500 | 3.279000 | 3.204500 | +4.14% (-1.56 to +10.67%) | +1.07% (-2.50 to +5.08%) |

Detailed simulator timing always follows its normal run within the same process. Its wall time excludes the cost of that first run, and clocks or cache state may differ. Viewer runs start separately. The display was active and clocks were uncontrolled. Negative differences can reflect run variation. These comparisons measure timing modes within one build and cannot establish a throughput change against a prior release.
