"""Run bcompute, Taichi and Warp on identical scenes, one process at a time.

    python bench/run.py [--sizes 16384 100000 1000000] [--repeat 3]

Needs build/sim and `pip install taichi warp-lang numpy` in this interpreter.
"""
import argparse, json, pathlib, re, statistics, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "bench"
SIZES = {16384: (32, 1200), 100000: (64, 1800), 1000000: (128, 3000)}
OURS = {
    "packed (NVIDIA default)": ["--mode", "packed", "--rebin", "32"],
    "fixed": ["--mode", "fixed"],
    "float": ["--mode", "float"],
    "tiled + rebin": ["--mode", "tiled", "--rebin", "32"],
    "subgroup": ["--mode", "subgroup"],
    "subgroup + rebin": ["--mode", "subgroup", "--rebin", "32"],
}
OTHERS = [("taichi", v, a) for a in ("cuda", "vulkan") for v in ("classic", "g2p2g", "sorted")]
OTHERS += [("warp", v, "cuda") for v in ("classic", "g2p2g", "sorted")]


def sh(cmd):
    p = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, cwd=ROOT)
    if p.returncode:
        raise SystemExit(f"{cmd} failed:\n{p.stdout}{p.stderr}")
    return p.stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sizes", type=int, nargs="+", default=list(SIZES), choices=list(SIZES))
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--engines", nargs="+", default=["bcompute", "taichi", "warp"], help="subset to run")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    sim = ROOT / "build" / ("sim.exe" if sys.platform == "win32" else "sim")
    for n in a.sizes:
        side, steps = SIZES[n]
        scene, rows = OUT / f"scene-{n}.ply", []
        base = [sim, "-n", n, "--side", side, "--sphere"]
        sh(base + ["--steps", 1, "--dump-initial", scene])

        def add(engine, variant, ms, spread, final):
            rows.append(dict(particles=n, engine=engine, variant=variant, ms=ms, spread=spread, final=final))
            print(f"{n:>8} {engine:<22} {variant:<24} {ms:8.4f} ms/step {n / ms / 1000:8.0f} M/s  {final}", flush=True)

        for name, flags in OURS.items() if "bcompute" in a.engines else ():
            text = sh(base + flags + ["--steps", steps, "--repeat", a.repeat])
            ms = float(re.search(r"wall median ([\d.]+)", text)[1])
            y, J = re.search(r"-> ([\d.]+)  mean J ([\d.]+)", text).groups()
            add("bcompute vulkan", name, ms, None, [float(y), float(J)])
        for engine, variant, arch in OTHERS:
            if engine not in a.engines:
                continue
            out = OUT / f"final-{n}-{engine}-{variant}-{arch}.npy"
            text = sh([sys.executable, "-W", "ignore", ROOT / "bench" / f"{engine}_mpm.py", "--scene", scene,
                       "--side", side, "--steps", steps, "--repeat", a.repeat, "--variant", variant,
                       "--arch", arch, "--out", out])
            r = json.loads(text.split("RESULT ")[1])
            import numpy as np
            f = np.load(out).mean(0, dtype=np.float64)
            add(f"{r['engine']} {arch}", variant, statistics.median(r["runs"]),
                [min(r["runs"]), max(r["runs"])], [round(float(f[1]), 4), round(float(f[3]), 6)])
        (OUT / f"results-{n}.json").write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
