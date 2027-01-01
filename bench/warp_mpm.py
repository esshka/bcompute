"""NVIDIA Warp port of the bcompute water solver. Variants as in taichi_mpm.py.

Steps are recorded into CUDA graphs, Warp's way of avoiding Python launch cost.
"""
import warp as wp
import common as c

wp.config.quiet = True
wp.set_module_options({"enable_backward": False, "fast_math": True})
DT, G, K, S = (wp.constant(float(v)) for v in (c.DT, c.GRAVITY * c.DT, c.DT * c.BULK, c.SPEED))
A4 = wp.array(dtype=wp.vec4)
AI = wp.array(dtype=wp.int32)


@wp.func
def clamp3(v: wp.vec3, lo: float, hi: float):
    return wp.vec3(wp.clamp(v[0], lo, hi), wp.clamp(v[1], lo, hi), wp.clamp(v[2], lo, hi))


@wp.func
def xyz(v: wp.vec4):
    return wp.vec3(v[0], v[1], v[2])


@wp.func
def base_of(x: wp.vec3):
    return wp.vec3i(int(wp.floor(x[0] - 0.5)), int(wp.floor(x[1] - 0.5)), int(wp.floor(x[2] - 0.5)))


@wp.func
def frac(x: wp.vec3, b: wp.vec3i):
    return wp.vec3(x[0] - float(b[0]) - 1.0, x[1] - float(b[1]) - 1.0, x[2] - float(b[2]) - 1.0)


@wp.func
def weights(t: wp.vec3):
    l = wp.vec3(0.5) - t
    r = wp.vec3(0.5) + t
    return wp.matrix_from_rows(0.5 * wp.cw_mul(l, l), wp.vec3(0.75) - wp.cw_mul(t, t), 0.5 * wp.cw_mul(r, r))


@wp.func
def sdf(x: int, y: int, z: int, n: int, table: AI, samples: A4):
    d = (n + 7) // 8
    page = table[x // 8 + d * (y // 8 + d * (z // 8))]
    return samples[page + x % 8 + 8 * (y % 8 + 8 * (z % 8))]


@wp.func
def deposit(x: wp.vec3, J: float, v: wp.vec3, C: wp.mat33, n: int, mom: A4):
    b = base_of(x)
    t = frac(x, b)
    w = weights(t)
    A = C + K * (1.0 / (J * J * J) - J) * wp.identity(n=3, dtype=float)
    for k in range(3):
        for j in range(3):
            for i in range(3):
                r = wp.vec3(float(i) - 1.0, float(j) - 1.0, float(k) - 1.0) - t
                m = w[i, 0] * w[j, 1] * w[k, 2]
                q = m * (v + A * r)
                wp.atomic_add(mom, b[0] + i + n * (b[1] + j + n * (b[2] + k)), wp.vec4(q[0], q[1], q[2], m))


@wp.struct
class Motion:
    x: wp.vec3
    J: float
    v: wp.vec3
    C: wp.mat33


@wp.func
def advance(p: int, n: int, pa: A4, pb: A4, vel: A4, table: AI, samples: A4):
    a = pa[p]
    x0 = xyz(a)
    b = base_of(x0)
    t = frac(x0, b)
    w = weights(t)
    v = wp.vec3(0.0)
    C = wp.mat33(0.0)
    for k in range(3):
        for j in range(3):
            for i in range(3):
                r = wp.vec3(float(i) - 1.0, float(j) - 1.0, float(k) - 1.0) - t
                m = w[i, 0] * w[j, 1] * w[k, 2]
                q = m * xyz(vel[b[0] + i + n * (b[1] + j + n * (b[2] + k))])
                v = v + q
                C = C + 4.0 * wp.outer(q, r)
    o = Motion()
    o.J = wp.clamp(a[3] * (1.0 + DT * wp.trace(C)), 0.5, 1.5)
    nxt = x0 + DT * v
    f = sdf(b[0] + 1, b[1] + 1, b[2] + 1, n, table, samples)
    nrm = xyz(f)
    depth = 0.01 - (f[3] + wp.dot(t + DT * v, nrm))
    if depth > 0.0:
        nxt = nxt + nrm * wp.min(depth, float(n))
        v = v - nrm * wp.clamp(wp.dot(v, nrm), -2.0 * S, 0.0)
    v = clamp3(v, -S, S)
    x = clamp3(nxt, 1.0, float(n) - 2.0)
    o.v = wp.vec3(wp.where(x[0] != nxt[0], 0.0, v[0]), wp.where(x[1] != nxt[1], 0.0, v[1]),
                  wp.where(x[2] != nxt[2], 0.0, v[2]))
    o.x = x
    o.C = C
    pa[p] = wp.vec4(x[0], x[1], x[2], o.J)
    pb[p] = wp.vec4(o.v[0], o.v[1], o.v[2], pb[p][3])
    return o


@wp.func
def wall(i: int, n: int, v: float):
    if (i < 2 and v < 0.0) or (i >= n - 2 and v > 0.0):
        return 0.0
    return v


@wp.kernel
def grid(n: int, mom: A4, vel: A4, table: AI, samples: A4):
    i = wp.tid()
    q = mom[i]
    mom[i] = wp.vec4(0.0)
    out = wp.vec4(0.0)
    if q[3] > 0.0:
        v = clamp3(xyz(q) / q[3] + wp.vec3(0.0, G, 0.0), -S, S)
        x = i % n
        y = i // n % n
        z = i // (n * n)
        f = sdf(x, y, z, n, table, samples)
        if f[3] < 0.5:
            v = clamp3(v - xyz(f) * wp.clamp(wp.dot(v, xyz(f)), -2.0 * S, 0.0), -S, S)
        out = wp.vec4(wall(x, n, v[0]), wall(y, n, v[1]), wall(z, n, v[2]), 0.0)
    vel[i] = out


@wp.kernel
def seed(n: int, a: A4, b: A4, mom: A4):
    p = wp.tid()
    deposit(xyz(a[p]), a[p][3], xyz(b[p]), wp.mat33(0.0), n, mom)


@wp.kernel
def g2p2g(n: int, a: A4, b: A4, vel: A4, table: AI, samples: A4, mom: A4):
    o = advance(wp.tid(), n, a, b, vel, table, samples)
    deposit(o.x, o.J, o.v, o.C, n, mom)


@wp.kernel
def g2p(n: int, a: A4, b: A4, vel: A4, table: AI, samples: A4, C: wp.array(dtype=wp.mat33)):
    p = wp.tid()
    o = advance(p, n, a, b, vel, table, samples)
    C[p] = o.C


@wp.kernel
def p2g(n: int, a: A4, b: A4, C: wp.array(dtype=wp.mat33), mom: A4):
    p = wp.tid()
    deposit(xyz(a[p]), a[p][3], xyz(b[p]), C[p], n, mom)


@wp.func
def key(a: wp.vec4, d: int):
    b = base_of(xyz(a))
    return 8 * (b[0] // 4 + d * (b[1] // 4 + d * (b[2] // 4))) + b[0] % 4 // 2 + 2 * (b[1] % 4 // 2) + 4 * (b[2] % 4 // 2)


@wp.kernel
def count(d: int, a: A4, bins: AI):
    wp.atomic_add(bins, key(a[wp.tid()], d), 1)


@wp.kernel
def permute(d: int, a: A4, b: A4, bins: AI, ta: A4, tb: A4):
    p = wp.tid()
    j = wp.atomic_add(bins, key(a[p], d), 1)
    ta[j] = a[p]
    tb[j] = b[p]


class Sim:
    def __init__(s, a, pa, pb, table, samples):
        wp.init()
        wp.set_device("cuda:0")
        s.n, s.np, s.variant = a.side, len(pa), a.variant
        s.a0, s.b0 = wp.array(pa, dtype=wp.vec4), wp.array(pb, dtype=wp.vec4)
        s.a, s.b = wp.clone(s.a0), wp.clone(s.b0)
        s.mom, s.vel = wp.zeros(s.n**3, dtype=wp.vec4), wp.zeros(s.n**3, dtype=wp.vec4)
        s.sdf = [wp.array(table, dtype=wp.int32), wp.array(samples, dtype=wp.vec4)]
        s.C = wp.zeros(s.np if a.variant == "classic" else 1, dtype=wp.mat33)
        if a.variant == "sorted":
            s.d = (s.n + 3) // 4
            s.bins = wp.zeros(s.d**3 * 8, dtype=wp.int32)
            s.ta, s.tb = wp.zeros_like(s.a), wp.zeros_like(s.b)
            with wp.ScopedCapture() as cap:
                s.sort()
            s.sorter = cap.graph
        wp.load_module()
        s.graphs = {}

    def sort(s):
        s.bins.zero_()
        wp.launch(count, s.np, [s.d, s.a, s.bins])
        wp.utils.array_scan(s.bins, s.bins, inclusive=False)
        wp.launch(permute, s.np, [s.d, s.a, s.b, s.bins, s.ta, s.tb])
        wp.copy(s.a, s.ta)
        wp.copy(s.b, s.tb)

    def step(s):
        if s.variant == "classic":
            wp.launch(p2g, s.np, [s.n, s.a, s.b, s.C, s.mom])
        wp.launch(grid, s.n**3, [s.n, s.mom, s.vel, *s.sdf])
        if s.variant == "classic":
            wp.launch(g2p, s.np, [s.n, s.a, s.b, s.vel, *s.sdf, s.C])
        else:
            wp.launch(g2p2g, s.np, [s.n, s.a, s.b, s.vel, *s.sdf, s.mom])

    def play(s, k):
        if k not in s.graphs:
            with wp.ScopedCapture() as cap:
                for _ in range(k):
                    s.step()
            s.graphs[k] = cap.graph
        wp.capture_launch(s.graphs[k])

    def reset(s):
        wp.copy(s.a, s.a0)
        wp.copy(s.b, s.b0)
        s.mom.zero_()
        s.C.zero_()
        if s.variant != "classic":
            wp.launch(seed, s.np, [s.n, s.a, s.b, s.mom])
        s.until = c.rebin_delay(s.n)

    def run(s, steps):
        while steps:
            k = min(steps, 32)
            if s.variant == "sorted":
                if s.until == 0:
                    wp.capture_launch(s.sorter)
                    s.until = c.REBIN
                k = min(k, s.until)
                s.until -= k
            s.play(k)
            steps -= k

    def sync(s):
        wp.synchronize()

    def state(s):
        return s.a.numpy(), s.b.numpy()


if __name__ == "__main__":
    c.main(Sim, f"warp {wp.__version__}")
