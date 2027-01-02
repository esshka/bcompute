"""Hardware regression probes for release builds on a timestamp-capable GPU."""
import argparse
import os
from pathlib import Path
import re
import subprocess


def check_samples(output, names, count):
    for name in names:
        matches = re.findall(
            rf"^GPU {name} samples (\d+) +median ([\d.]+) ms +p95 ([\d.]+) ms$",
            output, re.M)
        if (len(matches) != 1 or int(matches[0][0]) != count
                or not 0 <= float(matches[0][1]) <= float(matches[0][2])):
            raise ValueError(f"expected {count} valid {name} samples\n{output}")


def check_waits(output, limit, expected):
    waits = re.findall(
        rf"^(?:phases )?CPU in-flight {limit} +waits (\d+) +total [\d.]+ ms"
        r" +max [\d.]+ ms +drain [\d.]+ ms$", output, re.M)
    if list(map(int, waits)) != expected:
        raise ValueError(f"expected wait counts {expected} at limit {limit}\n{output}")


def run(binary, *args):
    cmd = [str(binary), *map(str, args)]
    print(*cmd, flush=True)
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, check=False)
    print(result.stdout, flush=True)
    result.check_returncode()
    return result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    ext = ".exe" if os.name == "nt" else ""
    parser.add_argument("--sim", type=Path, default=Path("build/sim" + ext))
    parser.add_argument("--viewer", type=Path, default=Path("build/viewer" + ext))
    parser.add_argument("--phases", action="store_true",
                        help="also check inside-pass timestamps at maximum counts")
    args = parser.parse_args()
    scene = ["-n", 1000000, "--side", 128, "--material", "water"]
    sim = [args.sim, *scene, "--sphere"]
    view = [args.viewer, *scene, "--benchmark"]
    for limit in (0, 1, 2, 4, 8, 16):
        # Seven submissions per run, including a partial final batch.
        waits = max(0, 7 - limit) if limit else 0
        out = run(*sim, "--steps", 97, "--batch", 16, "--repeat", 2,
                  "--in-flight", limit)
        check_waits(out, limit, [2 * waits])
        check_samples(out, ["batch"], 14)
        out = run(*view, "--frames", 7, "--in-flight", limit)
        check_waits(out, limit, [waits])
        check_samples(out, ["compute", "render", "latency"], 7)

    for count in (2047, 2048, 2049):
        out = run(*sim, "--steps", count, "--batch", 1)
        check_waits(out, 2, [count - 2])
        check_samples(out, ["batch"], count)
    # Reuse both sets on reset and include a partially filled final batch.
    out = run(*sim, "--steps", 4095, "--batch", 1, "--repeat", 2, "--warmup", 0)
    check_samples(out, ["batch"], 8190)
    out = run(*sim, "--steps", 33, "--batch", 16, "--repeat", 2)
    check_samples(out, ["batch"], 6)

    for count in (1, 1023, 1024, 1025, 2048):
        out = run(*view, "--frames", count, "--warmup", 3, "--steps", 4)
        check_samples(out, ["compute", "render", "latency"], count)
        check_waits(out, 2, [max(0, count - 2)])
        intervals = re.findall(r"within 16.67 ms \d+/(\d+)", out)
        if intervals != ([str(count - 1)] if count > 1 else []):
            raise ValueError(f"wrong completion count\n{out}")
    if args.phases:
        out = run(*sim, "--steps", 4096, "--batch", 1, "--phases")
        check_waits(out, 2, [4094, 4094])
        check_samples(out, ["batch", "rebin", "grid", "transfer"], 4096)
        out = run(*view, "--frames", 2048, "--phases")
        check_waits(out, 2, [2046])
        check_samples(out, ["compute", "render", "latency", "floor",
                            "shadow", "particles", "selector"], 2048)
    for cmd in ([*sim, "--steps", 17], [*view, "--frames", 2]):
        out = run(*cmd, "--wall-only")
        if "GPU timestamps disabled" not in out or " samples " in out:
            raise ValueError(f"expected wall timing only\n{out}")


if __name__ == "__main__":
    main()
