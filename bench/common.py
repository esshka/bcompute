"""Scene, collider and timing shared by the Taichi and Warp ports.

Constants and formulas mirror pkg/mpm (water). Positions are in cells.
"""
import argparse, json, time
import numpy as np

DT, GRAVITY, BULK, SPEED, BRICK = 1 / 240, -9.81, 100.0, 8.0, 8
REBIN = 32


def load_ply(path):
    raw = open(path, "rb").read()
    at = raw.index(b"end_header\n") + len(b"end_header\n")
    return np.frombuffer(raw, "<f4", offset=at).reshape(-1, 7)  # x y z J vx vy vz


def pack(scene):
    """Two vec4: (x, y, z, J) and (v, id). The id fills bcompute's unused slot."""
    a = scene[:, :4].astype(np.float32).copy()
    b = np.zeros_like(a)
    b[:, :3] = scene[:, 4:]
    b[:, 3] = np.arange(len(a))  # exact in f32 below 2^24
    return a, b


def unpack(a, b):
    out = np.empty((len(a), 7), np.float32)
    ids = b[:, 3].astype(np.int64)
    assert np.array_equal(np.sort(ids), np.arange(len(a))), "particles lost or duplicated"
    out[ids, :4] = a
    out[ids, 4:] = b[:, :3]
    return out


def bake_sphere(n):
    """Same two-level 8^3 brick layout as mpm.Field.sphere."""
    mid, r = 0.5 * (n - 1), n * 0.15
    cen = np.array([mid, 0.23 * (n - 1), mid])
    reach = max(1.25, 1.733 * (0.5 + SPEED * DT) + 0.011)
    z, y, x = np.meshgrid(*[np.arange(n, dtype=np.float64)] * 3, indexing="ij")
    p = np.stack([x, y, z], -1)
    dist = lambda q: np.linalg.norm(q - cen, axis=-1) - r
    d = dist(p)
    g = np.stack([dist(p + h) - dist(p - h) for h in np.eye(3) * 0.5], -1)
    norm = np.linalg.norm(g, axis=-1, keepdims=True)
    g = np.where(norm > 1e-6, g / np.maximum(norm, 1e-30), 0)
    dim = (n + BRICK - 1) // BRICK
    table = np.zeros(dim**3, np.int32)
    pages = [np.zeros((BRICK**3, 4), np.float32)]
    for k in range(dim**3):
        bx, by, bz = k % dim, k // dim % dim, k // dim // dim
        s = tuple(slice(8 * b, 8 * b + 8) for b in (bz, by, bx))
        near = d[s] < reach
        if not near.any():
            continue
        page = np.zeros((8, 8, 8, 4), np.float32)
        m = tuple(slice(0, e) for e in near.shape)
        page[m] = np.concatenate([g[s], d[s][..., None]], -1) * near[..., None]
        table[k] = len(pages) * BRICK**3
        pages.append(page.reshape(-1, 4))
    return table, np.concatenate(pages)


def rebin_delay(n):
    """Plan.tune_drop: first regrouping near the estimated impact."""
    gap = max(1 + (n - 3) * 0.51 - (0.23 * (n - 1) + n * 0.15) - 2, 0)
    fall = 2 * gap / (1 + (1 + 2 * -GRAVITY * gap) ** 0.5)
    return max(int(max(fall, gap / SPEED) / DT), REBIN)


def main(make, name):
    ap = argparse.ArgumentParser()
    ap.add_argument("--scene", required=True)
    ap.add_argument("--side", type=int, required=True)
    ap.add_argument("--steps", type=int, required=True)
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--variant", default="g2p2g")
    ap.add_argument("--arch", default="cuda")
    ap.add_argument("--out")
    a = ap.parse_args()
    sim = make(a, *pack(load_ply(a.scene)), *bake_sphere(a.side))
    # Compile everything, including the rebin path, before timing.
    sim.reset()
    sim.run(rebin_delay(a.side) + 2 * REBIN)
    sim.sync()
    runs = []
    for _ in range(a.repeat):
        sim.reset()
        sim.sync()
        t = time.perf_counter()
        sim.run(a.steps)
        sim.sync()
        runs.append((time.perf_counter() - t) * 1000 / a.steps)
    if a.out:
        np.save(a.out, unpack(*sim.state()))
    print("RESULT " + json.dumps(dict(engine=name, arch=a.arch, variant=a.variant, runs=runs)))
