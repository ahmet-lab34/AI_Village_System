"""Write low-poly OBJ meshes (pine, oak, bush, rock) in centimetres, Z up. Standard library only.

usage: python make_meshes.py <out_dir>
Each mesh has two material groups where it makes sense (Trunk / Leaves) so the editor can assign
MI_Wood and MI_LeafDark. Canopies start above 2.3 m so 'use complex as simple' collision only
blocks the trunk at character height.
"""
import math
import os
import random
import sys


class Mesh:
    def __init__(self):
        self.v, self.faces = [], []  # faces: (group, [vi...])

    def add_v(self, p):
        self.v.append(p)
        return len(self.v)  # 1-based

    def tri(self, g, a, b, c):
        self.faces.append((g, [a, b, c]))

    def quad(self, g, a, b, c, d):
        self.faces.append((g, [a, b, c, d]))

    def write(self, path):
        lines = ["# Hollowmere generated mesh"]
        for p in self.v:
            lines.append("v {:.3f} {:.3f} {:.3f}".format(*p))
        # flat normals, one per face
        ni = 0
        cur = None
        body = []
        for g, idx in self.faces:
            a, b, c = (self.v[i - 1] for i in idx[:3])
            u = [b[k] - a[k] for k in range(3)]
            w = [c[k] - a[k] for k in range(3)]
            n = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]]
            ln = math.sqrt(sum(x * x for x in n)) or 1.0
            lines.append("vn {:.4f} {:.4f} {:.4f}".format(*(x / ln for x in n)))
            ni += 1
            if g != cur:
                body.append("usemtl " + g)  # one OBJ group per mesh, material slots by usemtl
                cur = g
            body.append("f " + " ".join("{}//{}".format(i, ni) for i in idx))
        name = os.path.splitext(os.path.basename(path))[0]
        with open(path, "w", encoding="ascii") as f:
            f.write("\n".join(lines + ["g " + name] + body) + "\n")


def ring(m, r, z, n, phase=0.0, jitter=0.0, rnd=None):
    out = []
    for i in range(n):
        a = phase + 2 * math.pi * i / n
        rr = r * (1 + (rnd.uniform(-jitter, jitter) if rnd else 0))
        out.append(m.add_v((rr * math.cos(a), rr * math.sin(a), z)))
    return out


def tube(m, g, r0, r1, z0, z1, n, cap_top=False):
    a = ring(m, r0, z0, n)
    b = ring(m, r1, z1, n)
    for i in range(n):
        j = (i + 1) % n
        m.quad(g, a[i], a[j], b[j], b[i])
    if cap_top:
        c = m.add_v((0, 0, z1))
        for i in range(n):
            m.tri(g, b[i], b[(i + 1) % n], c)


def cone(m, g, r, z0, z1, n, rnd=None):
    base = ring(m, r, z0, n, phase=rnd.uniform(0, 1) if rnd else 0, jitter=0.12, rnd=rnd)
    tip = m.add_v((0, 0, z1))
    cb = m.add_v((0, 0, z0))
    for i in range(n):
        j = (i + 1) % n
        m.tri(g, base[i], base[j], tip)
        m.tri(g, base[j], base[i], cb)


def blob(m, g, cx, cy, cz, rx, ry, rz, rnd, rings=5, seg=8, jitter=0.1):
    top = m.add_v((cx, cy, cz + rz))
    bot = m.add_v((cx, cy, cz - rz))
    rows = []
    for k in range(1, rings):
        phi = math.pi * k / rings
        row = []
        for i in range(seg):
            th = 2 * math.pi * i / seg + (0.3 if k % 2 else 0)
            j = 1 + rnd.uniform(-jitter, jitter)
            row.append(m.add_v((cx + rx * j * math.sin(phi) * math.cos(th), cy + ry * j * math.sin(phi) * math.sin(th),
                                cz + rz * j * math.cos(phi))))
        rows.append(row)
    for i in range(seg):
        m.tri(g, rows[0][i], rows[0][(i + 1) % seg], top)
        m.tri(g, rows[-1][(i + 1) % seg], rows[-1][i], bot)
    for k in range(len(rows) - 1):
        for i in range(seg):
            j = (i + 1) % seg
            m.quad(g, rows[k + 1][i], rows[k + 1][j], rows[k][j], rows[k][i])


def pine(seed):
    rnd = random.Random(seed)
    m = Mesh()
    tube(m, "Trunk", 28, 18, -20, 320, 7)
    z = 230
    for r, h in ((230, 330), (175, 290), (120, 250), (70, 200)):
        cone(m, "Leaves", r * rnd.uniform(0.9, 1.1), z, z + h, 9, rnd)
        z += h * 0.55
    return m


def oak(seed):
    rnd = random.Random(seed)
    m = Mesh()
    tube(m, "Trunk", 40, 26, -20, 380, 8)
    blob(m, "Leaves", 0, 0, 560, 300, 280, 230, rnd)
    blob(m, "Leaves", 120, 60, 470, 170, 160, 140, rnd)
    blob(m, "Leaves", -110, -70, 480, 160, 170, 130, rnd)
    return m


def bush(seed):
    rnd = random.Random(seed)
    m = Mesh()
    blob(m, "Leaves", 0, 0, 50, 120, 100, 75, rnd, rings=4, seg=7, jitter=0.18)
    blob(m, "Leaves", 60, 30, 40, 70, 60, 50, rnd, rings=4, seg=6, jitter=0.18)
    return m


def rock(seed):
    rnd = random.Random(seed)
    m = Mesh()
    blob(m, "Rock", 0, 0, 30, 120, 90, 70, rnd, rings=4, seg=7, jitter=0.25)
    return m


if __name__ == "__main__":
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    for name, fn, seed in (("SM_Pine", pine, 3), ("SM_Oak", oak, 7), ("SM_Bush", bush, 11), ("SM_Rock", rock, 5)):
        fn(seed).write(os.path.join(out, name + ".obj"))
        print("wrote", name)
