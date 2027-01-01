"""Taichi port of the bcompute water solver.

g2p2g   same two passes as bcompute, global f32 atomics
sorted  g2p2g plus a physical particle sort on bcompute's rebin schedule
classic separate P2G and G2P with C stored per particle, as in the Taichi examples
"""
import taichi as ti
import common as c

V3, V4, M3 = ti.math.vec3, ti.math.vec4, ti.math.mat3


@ti.data_oriented
class Sim:
    def __init__(s, a, pa, pb, table, samples):
        ti.init(arch=getattr(ti, a.arch), log_level=ti.ERROR)
        s.n, s.np, s.variant = a.side, len(pa), a.variant
        s.pa0, s.pb0 = pa, pb
        s.a, s.b = V4.field(shape=s.np), V4.field(shape=s.np)
        s.mom, s.vel = V4.field(shape=s.n**3), V4.field(shape=s.n**3)
        s.table = ti.field(ti.i32, len(table))
        s.samples = V4.field(shape=len(samples))
        s.table.from_numpy(table)
        s.samples.from_numpy(samples)
        if a.variant == "classic":
            s.C = M3.field(shape=s.np)
        if a.variant == "sorted":
            s.blocks = (s.n + 3) // 4
            s.bins = ti.field(ti.i32, s.blocks**3 * 8)
            s.ta, s.tb = V4.field(shape=s.np), V4.field(shape=s.np)
            s.scan = ti.algorithms.PrefixSumExecutor(s.blocks**3 * 8)

    def reset(s):
        s.a.from_numpy(s.pa0)
        s.b.from_numpy(s.pb0)
        s.mom.fill(0)
        if s.variant == "classic":
            s.C.fill(0)
        else:
            s.seed()
        s.until = c.rebin_delay(s.n)

    def run(s, steps):
        for _ in range(steps):
            if s.variant == "classic":
                s.p2g()
                s.grid()
                s.g2p()
                continue
            if s.variant == "sorted":
                if s.until == 0:
                    s.count()
                    s.scan.run(s.bins)
                    s.permute()
                    s.until = c.REBIN
                s.until -= 1
            s.grid()
            s.g2p2g()

    def sync(s):
        ti.sync()

    def state(s):
        return s.a.to_numpy(), s.b.to_numpy()

    @ti.func
    def weights(s, x):
        base = ti.floor(x - 0.5)
        t = x - base - 1.0
        w = ti.Matrix.rows([0.5 * (0.5 - t) ** 2, 0.75 - t**2, 0.5 * (0.5 + t) ** 2])
        return ti.cast(base, ti.i32), t, w

    @ti.func
    def node(s, i):
        return i.x + s.n * (i.y + s.n * i.z)

    @ti.func
    def sdf(s, i):
        b, l, d = i // 8, i % 8, (s.n + 7) // 8
        return s.samples[s.table[b.x + d * (b.y + d * b.z)] + l.x + 8 * (l.y + 8 * l.z)]

    @ti.func
    def deposit(s, x, J, v, C):
        base, t, w = s.weights(x)
        A = C + c.DT * c.BULK * (1.0 / (J * J * J) - J) * ti.Matrix.identity(ti.f32, 3)
        for o in ti.static(ti.ndrange(3, 3, 3)):
            r = V3(o[0], o[1], o[2]) - 1.0 - t
            m = w[o[0], 0] * w[o[1], 1] * w[o[2], 2]
            s.mom[s.node(base + ti.Vector(o))] += V4(m * (v + A @ r), m)

    @ti.func
    def gather(s, x):
        base, t, w = s.weights(x)
        v, C = V3(0), ti.Matrix.zero(ti.f32, 3, 3)
        for o in ti.static(ti.ndrange(3, 3, 3)):
            r = V3(o[0], o[1], o[2]) - 1.0 - t
            q = w[o[0], 0] * w[o[1], 1] * w[o[2], 2] * s.vel[s.node(base + ti.Vector(o))].xyz
            v += q
            C += 4.0 * q.outer_product(r)
        return base, t, v, C

    @ti.func
    def integrate(s, p):
        a = s.a[p]
        base, t, v, C = s.gather(a.xyz)
        J = ti.math.clamp(a.w * (1.0 + c.DT * C.trace()), 0.5, 1.5)
        nxt = a.xyz + c.DT * v
        f = s.sdf(base + 1)
        depth = 0.01 - (f.w + (t + c.DT * v).dot(f.xyz))
        if depth > 0:
            nxt += f.xyz * ti.min(depth, float(s.n))
            v -= f.xyz * ti.math.clamp(v.dot(f.xyz), -2 * c.SPEED, 0.0)
        v = ti.math.clamp(v, -c.SPEED, c.SPEED)
        x = ti.math.clamp(nxt, 1.0, s.n - 2.0)
        for k in ti.static(range(3)):
            if x[k] != nxt[k]:
                v[k] = 0.0
        s.a[p] = V4(x, J)
        s.b[p] = V4(v, s.b[p].w)
        return x, J, v, C

    @ti.kernel
    def seed(s):
        for p in s.a:
            s.deposit(s.a[p].xyz, s.a[p].w, s.b[p].xyz, ti.Matrix.zero(ti.f32, 3, 3))

    @ti.func
    def update(s, q, I):
        out = V4(0)
        if q.w > 0:
            v = q.xyz / q.w
            v.y += c.GRAVITY * c.DT
            v = ti.math.clamp(v, -c.SPEED, c.SPEED)
            f = s.sdf(I)
            if f.w < 0.5:
                v -= f.xyz * ti.math.clamp(v.dot(f.xyz), -2 * c.SPEED, 0.0)
                v = ti.math.clamp(v, -c.SPEED, c.SPEED)
            for k in ti.static(range(3)):
                if (I[k] < 2 and v[k] < 0) or (I[k] >= s.n - 2 and v[k] > 0):
                    v[k] = 0.0
            out = V4(v, 0.0)
        return out

    @ti.kernel
    def grid(s):
        for i in s.mom:
            q = s.mom[i]
            s.mom[i] = V4(0)
            s.vel[i] = s.update(q, ti.Vector([i % s.n, i // s.n % s.n, i // (s.n * s.n)]))

    @ti.kernel
    def g2p2g(s):
        for p in s.a:
            x, J, v, C = s.integrate(p)
            s.deposit(x, J, v, C)

    @ti.kernel
    def p2g(s):
        for p in s.a:
            s.deposit(s.a[p].xyz, s.a[p].w, s.b[p].xyz, s.C[p])

    @ti.kernel
    def g2p(s):
        for p in s.a:
            x, J, v, C = s.integrate(p)
            s.C[p] = C

    @ti.func
    def key(s, x):
        b = ti.cast(x - 0.5, ti.i32)
        k, h = b // 4, b % 4 // 2
        return 8 * (k.x + s.blocks * (k.y + s.blocks * k.z)) + h.x + 2 * h.y + 4 * h.z

    @ti.kernel
    def count(s):
        for i in s.bins:
            s.bins[i] = 0
        for p in s.a:
            s.bins[s.key(s.a[p].xyz)] += 1

    @ti.kernel
    def permute(s):
        for p in s.a:  # inclusive scan, fill each bin from its end
            j = ti.atomic_sub(s.bins[s.key(s.a[p].xyz)], 1) - 1
            s.ta[j], s.tb[j] = s.a[p], s.b[p]
        for p in s.a:
            s.a[p], s.b[p] = s.ta[p], s.tb[p]


if __name__ == "__main__":
    c.main(Sim, f"taichi {ti.__version__[0]}.{ti.__version__[1]}.{ti.__version__[2]}")
