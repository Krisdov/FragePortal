"""Zimmer 1:1 in Blender – erzeugt zimmer.blend (+ optionale Renderings).

Aufruf:  blender -b -P zimmer.py -- [--render] [--samples N]
   oder: python3 zimmer.py [--render]      (mit pip-Modul "bpy")

Koordinaten (Meter): Tuerwand bei y = W, Fensterwand bei x = L,
weisse Wand bei x = 0, gegenueberliegende Paneelwand bei y = 0.
"""
import bpy, bmesh, math, os, sys
from mathutils import Vector

# ----------------------------------------------------------------- Masse
L = 3.44          # Tuerwand (gemessen)
W = 2.80          # Fensterwand (gemessen)
L_OPP, W_OPP = L, W         # Grundriss wird als Rechteck gebaut und am Ende zum Trapez verzogen
W_PLAIN = 2.91              # weisse Wand (gemessen): parallel zur Fensterwand, je Seite 5,5 cm laenger
H = 2.50          # Deckenhoehe (GESCHAETZT)
WAIN = 1.24       # Paneelhoehe (gemessen)
SILL = 0.90       # Fensterbank-Oberkante (gemessen)
N_HI, N_LO = W - 0.79, 0.84      # Fensternische: 79 cm / 84 cm von den Ecken
ND, T = 0.25, 0.40               # Nischentiefe / Wandstaerke (geschaetzt)
SP = (N_HI - N_LO - 0.90) / 2    # Schraege der Laibung (Fensterrahmen 90 cm breit, geschaetzt)
WY0, WY1 = N_LO + SP, N_HI - SP
WZ1 = 2.14
D_X0, D_X1 = 0.62, 1.56          # Tuerzarge aussen: 62 cm von Ecke, 1,88 m Paneel
DT = 0.15                        # Staerke Tuerwand
DOOR_OPEN = math.radians(25)
HERE = os.path.dirname(os.path.abspath(__file__))

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


# ------------------------------------------------------------ Materialien
def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    return m, nt, bsdf


def paint(name, col, rough, bump_scale=0.0, bump_strength=0.0):
    m, nt, b = new_mat(name)
    b.inputs['Base Color'].default_value = (*col, 1)
    b.inputs['Roughness'].default_value = rough
    if bump_strength:
        tc = nt.nodes.new('ShaderNodeTexCoord')
        nz = nt.nodes.new('ShaderNodeTexNoise')
        nz.inputs['Scale'].default_value = bump_scale
        nz.inputs['Detail'].default_value = 3
        bp = nt.nodes.new('ShaderNodeBump')
        bp.inputs['Strength'].default_value = bump_strength
        bp.inputs['Distance'].default_value = 0.002
        nt.links.new(tc.outputs['Object'], nz.inputs['Vector'])
        nt.links.new(nz.outputs[0], bp.inputs['Height'])
        nt.links.new(bp.outputs['Normal'], b.inputs['Normal'])
    return m


def wood_floor(name, dark, light, plank_w, plank_l, along_y=True):
    m, nt, b = new_mat(name)
    N, Lk = nt.nodes.new, nt.links.new
    tc = N('ShaderNodeTexCoord')
    sep = N('ShaderNodeSeparateXYZ')
    comb = N('ShaderNodeCombineXYZ')
    Lk(tc.outputs['Object'], sep.inputs[0])
    Lk(sep.outputs['Y' if along_y else 'X'], comb.inputs['X'])
    Lk(sep.outputs['X' if along_y else 'Y'], comb.inputs['Y'])
    brick = N('ShaderNodeTexBrick')
    brick.offset = 0.37
    brick.inputs['Color1'].default_value = (0.82, 0.82, 0.82, 1)
    brick.inputs['Color2'].default_value = (1.08, 1.08, 1.08, 1)
    brick.inputs['Mortar'].default_value = (0.25, 0.25, 0.25, 1)
    brick.inputs['Scale'].default_value = 1
    brick.inputs['Mortar Size'].default_value = 0.0012
    brick.inputs['Brick Width'].default_value = plank_l
    brick.inputs['Row Height'].default_value = plank_w
    Lk(comb.outputs[0], brick.inputs['Vector'])
    # Maserung: entlang der Diele gestrecktes Rauschen, je Diele versetzt
    off = N('ShaderNodeVectorMath'); off.operation = 'SCALE'
    off.inputs['Scale'].default_value = 23.0
    Lk(brick.outputs['Color'], off.inputs[0])
    add = N('ShaderNodeVectorMath'); add.operation = 'ADD'
    Lk(comb.outputs[0], add.inputs[0]); Lk(off.outputs[0], add.inputs[1])
    mp = N('ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (2.5, 28, 1)
    Lk(add.outputs[0], mp.inputs['Vector'])
    grain = N('ShaderNodeTexNoise')
    grain.inputs['Scale'].default_value = 1.0
    grain.inputs['Detail'].default_value = 8
    grain.inputs['Roughness'].default_value = 0.65
    Lk(mp.outputs[0], grain.inputs['Vector'])
    ramp = N('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (*dark, 1)
    ramp.color_ramp.elements[1].position = 0.80
    ramp.color_ramp.elements[1].color = (*light, 1)
    Lk(grain.outputs[0], ramp.inputs[0])
    mul = N('ShaderNodeMix'); mul.data_type = 'RGBA'; mul.blend_type = 'MULTIPLY'
    mul.inputs[0].default_value = 1.0
    Lk(ramp.outputs['Color'], mul.inputs[6]); Lk(brick.outputs['Color'], mul.inputs[7])
    Lk(mul.outputs[2], b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = 0.42
    bp = N('ShaderNodeBump')
    bp.inputs['Strength'].default_value = 0.12
    bp.inputs['Distance'].default_value = 0.001
    Lk(grain.outputs[0], bp.inputs['Height'])
    Lk(bp.outputs['Normal'], b.inputs['Normal'])
    return m


def glass_mat():
    m = bpy.data.materials.new('Glas')
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.type != 'OUTPUT_MATERIAL':
            nt.nodes.remove(n)
    out = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL')
    g = nt.nodes.new('ShaderNodeBsdfGlass'); g.inputs['Roughness'].default_value = 0
    t = nt.nodes.new('ShaderNodeBsdfTransparent')
    lp = nt.nodes.new('ShaderNodeLightPath')
    mx = nt.nodes.new('ShaderNodeMixShader')
    nt.links.new(lp.outputs['Is Shadow Ray'], mx.inputs[0])
    nt.links.new(g.outputs[0], mx.inputs[1]); nt.links.new(t.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs['Surface'])
    return m


def emit_mat(name, col, strength):
    m, nt, b = new_mat(name)
    b.inputs['Base Color'].default_value = (*col, 1)
    b.inputs['Emission Color'].default_value = (*col, 1)
    b.inputs['Emission Strength'].default_value = strength
    return m


GREIGE = (0.62, 0.555, 0.485)
M_WALL = paint('Wand_Raufaser', (0.86, 0.86, 0.84), 0.92, 260, 0.55)
M_PANEL = paint('Paneel_Lack_greige', GREIGE, 0.38, 60, 0.05)
M_CEIL = paint('Decke_Profilholz', (0.80, 0.76, 0.70), 0.5, 60, 0.05)
M_DOOR = paint('Tuerblatt_Lack', (0.72, 0.69, 0.64), 0.35, 60, 0.04)
M_PVC = paint('Fenster_PVC', (0.88, 0.88, 0.88), 0.25)
M_WHITE = paint('Kunststoff_weiss', (0.85, 0.85, 0.83), 0.35)
M_DARK = paint('Dunkel', (0.02, 0.02, 0.02), 0.6)
M_CREAM = paint('Gurtwickler', (0.80, 0.74, 0.50), 0.4)
M_STRAP = paint('Rollladengurt', (0.45, 0.45, 0.43), 0.8)
M_BRASS, _nt, _b = new_mat('Messing')
_b.inputs['Base Color'].default_value = (0.78, 0.60, 0.28, 1)
_b.inputs['Metallic'].default_value = 1.0
_b.inputs['Roughness'].default_value = 0.3
M_OAK = wood_floor('Sockelleiste_Eiche', (0.26, 0.13, 0.035), (0.45, 0.25, 0.07), 0.5, 2.4)
M_FLOOR = wood_floor('Boden_Vinyl_Eiche', (0.25, 0.125, 0.032), (0.50, 0.29, 0.085), 0.185, 1.22)
M_HALL = wood_floor('Flur_Parkett', (0.30, 0.15, 0.05), (0.55, 0.33, 0.12), 0.07, 0.35, along_y=False)
M_GLASS = glass_mat()
M_SHADE = emit_mat('Lampenschirm', (1.0, 0.93, 0.82), 4.5)


# ------------------------------------------------------------- Geometrie
class Builder:
    """Sammelt Quader/Prismen und baut daraus ein Objekt."""

    def __init__(self):
        self.v, self.f = [], []

    def _hexa(self, c):
        n = len(self.v)
        self.v += c
        for q in ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            self.f.append([n + i for i in q])

    def box(self, a, b):
        (x0, y0, z0), (x1, y1, z1) = a, b
        self._hexa([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                    (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)])

    def obox(self, p, d, n, s, t, z):
        """Quader im Wand-Koordinatensystem: s entlang d, t entlang n (in den Raum)."""
        c = []
        for zz in z:
            for ss, tt in ((s[0], t[0]), (s[1], t[0]), (s[1], t[1]), (s[0], t[1])):
                c.append((p[0] + d[0] * ss + n[0] * tt, p[1] + d[1] * ss + n[1] * tt, zz))
        self._hexa(c)

    def prism(self, poly, plane, rng):
        """Extrudiert 2D-Polygon. plane: 'xy' (rng=z), 'yz' (rng=x), 'xz' (rng=y)."""
        n, k = len(self.v), len(poly)
        for r in rng:
            for u, v in poly:
                self.v.append({'xy': (u, v, r), 'yz': (r, u, v), 'xz': (u, r, v)}[plane])
        self.f.append([n + i for i in range(k)])
        self.f.append([n + k + i for i in range(k)])
        for i in range(k):
            j = (i + 1) % k
            self.f.append([n + i, n + j, n + k + j, n + k + i])

    def build(self, name, mat, bevel=0.0, smooth=False, parent_tf=None):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.v, [], self.f)
        bm = bmesh.new(); bm.from_mesh(me)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me); bm.free()
        if smooth:
            for p in me.polygons:
                p.use_smooth = len(p.vertices) == 4
        me.materials.append(mat)
        ob = bpy.data.objects.new(name, me)
        scene.collection.objects.link(ob)
        if bevel:
            md = ob.modifiers.new('Bevel', 'BEVEL')
            md.width, md.segments, md.limit_method = bevel, 2, 'ANGLE'
        if parent_tf:
            ob.location, ob.rotation_euler = parent_tf
        return ob


def circle(cu, cv, r, n=48):
    return [(cu + r * math.cos(2 * math.pi * i / n), cv + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def simple(name, mat, a, b, bevel=0.0):
    B = Builder(); B.box(a, b); return B.build(name, mat, bevel)


# --- Grundriss (Viereck aus den vier gemessenen Wandlaengen) ------------
# Annahme: rechter Winkel in der Ecke Tuerwand/Fensterwand. Ecke A (weisse Wand/Paneelwand)
# ergibt sich aus den Abstaenden L_OPP zu B=(L,0) und W_OPP zu D=(0,W).
_dx, _dy = -L, W
_dist = math.hypot(_dx, _dy)
_a = (L_OPP ** 2 - W_OPP ** 2 + _dist ** 2) / (2 * _dist)
_h = math.sqrt(L_OPP ** 2 - _a ** 2)
A = (L + _a * _dx / _dist - _h * _dy / _dist, _a * _dy / _dist + _h * _dx / _dist)
B, D = (L, 0.0), (0.0, W)
print('Ecke A:', A)


def unit(dx, dy):
    k = math.hypot(dx, dy); return (dx / k, dy / k)


D_OPP = unit(A[0] - B[0], A[1] - B[1]); N_OPP = (D_OPP[1], -D_OPP[0])      # Paneelwand ab B
D_PLN = unit(D[0] - A[0], D[1] - A[1]); N_PLN = (D_PLN[1], -D_PLN[0])      # weisse Wand ab A


def along(p, d, s):
    return (p[0] + d[0] * s, p[1] + d[1] * s)


# --- Rohbau -----------------------------------------------------------
walls = Builder()
walls.prism([(-0.3, -0.4), A, D, (0, W + DT), (-0.3, W + DT)], 'xy', (-0.1, H + 0.12))   # weisse Wand
walls.prism([(-0.3, -0.4), (L + T, -0.4), (L + T, 0), B, A], 'xy', (-0.1, H + 0.12))       # Paneelwand
walls.box((0, W, -0.1), (D_X0 + 0.08, W + DT, H + 0.12))             # Tuerwand links
walls.box((D_X1 - 0.08, W, -0.1), (L, W + DT, H + 0.12))             # Tuerwand rechts
walls.box((D_X0 + 0.08, W, 2.00), (D_X1 - 0.08, W + DT, H + 0.12))   # Sturz
# Fensterwand mit schraeger Laibung
walls.prism([(L, -0.2), (L, N_LO), (L + ND, WY0), (L + T, WY0), (L + T, -0.2)], 'xy', (-0.1, H + 0.12))
walls.prism([(L, N_HI), (L, W + DT), (L + T, W + DT), (L + T, WY1), (L + ND, WY1)], 'xy', (-0.1, H + 0.12))
walls.prism([(L, N_LO), (L, N_HI), (L + ND, WY1), (L + T, WY1), (L + T, WY0), (L + ND, WY0)], 'xy', (-0.1, SILL - 0.03))
walls.box((L + ND, WY0, WZ1), (L + T, WY1, H + 0.12))                # ueber dem Fenster
arch_z, arch_rise, mid, half = 2.12, 0.10, (N_LO + N_HI) / 2, (N_HI - N_LO) / 2
R = (half ** 2 + arch_rise ** 2) / (2 * arch_rise)
a0 = math.asin(half / R)
arc = [(mid + R * math.sin(a), arch_z + arch_rise - R + R * math.cos(a))
       for a in [-a0 + 2 * a0 * i / 24 for i in range(25)]]
walls.prism(arc + [(N_HI, H + 0.12), (N_LO, H + 0.12)], 'yz', (L, L + ND))   # Segmentbogen
# Flur hinter der Tuer
walls.box((-0.1, W + DT, -0.1), (0, W + 2.0, H + 0.12))
walls.box((2.6, W + DT, -0.1), (2.7, W + 2.0, H + 0.12))
walls.box((-0.1, W + 1.9, -0.1), (2.7, W + 2.0, H + 0.12))
walls.box((-0.1, W + DT, H), (2.7, W + 2.0, H + 0.12))
walls.build('Waende', M_WALL)

simple('Boden', M_FLOOR, (-0.3, -0.4, -0.1), (L + T, W + DT, 0))
simple('Flurboden', M_HALL, (-0.1, W + DT, -0.1), (2.7, W + 2.0, 0))

# --- Decke: Profilbretter parallel zur Fensterwand ---------------------
ceil = Builder()
ceil.box((-0.3, -0.4, H + 0.014), (L + T, W + DT, H + 0.12))
x = 0.0
while x < L - 1e-6:
    ceil.box((x + 0.003, -0.15, H), (min(x + 0.095, L) - 0.003, W, H + 0.014)); x += 0.095
ceil.box((0, W - 0.02, H - 0.02), (L, W, H))
ceil.box((L - 0.02, 0, H - 0.02), (L, W - 0.02, H))
ceil.obox(B, D_OPP, N_OPP, (0.02, L_OPP), (0, 0.02), (H - 0.0203, H))
ceil.obox(A, D_PLN, N_PLN, (0.02, W_OPP - 0.02), (0, 0.02), (H - 0.0206, H))
ceil.build('Decke', M_CEIL, bevel=0.0015)

# --- Wandpaneele (Stabbretter mit Perlstab, Fries, Abdeckleiste) --------
panel, oak = Builder(), Builder()


def wainscot(p, d, n, length, z0=0.0, top=WAIN, skirting=True, frieze=True, cap_len=None, end_stile=None, eps=0.0):
    top += eps
    pz0 = z0 + (0.09 + eps if skirting else 0.0)
    pz1 = top - (0.135 if frieze else 0.0)
    panel.obox(p, d, n, (0, length), (0, 0.004), (z0, top - 0.001))         # Rueckwand
    s = 0.0
    while s < length - 1e-6:                                                # Brett + Perlstab
        e = min(s + 0.088, length)
        panel.obox(p, d, n, (s + 0.0015, e - 0.0015), (0.004, 0.016), (pz0, pz1))
        if e + 0.010 <= length:
            panel.obox(p, d, n, (e + 0.0015, e + 0.0085), (0.004, 0.0145), (pz0, pz1))
        s = e + 0.010
    if skirting:
        panel.obox(p, d, n, (0, length), (0, 0.024), (z0, pz0))
        oak.obox(p, d, n, (0, length), (0.024, 0.038), (z0, z0 + 0.014 + eps))
    if frieze:
        cl = length if cap_len is None else cap_len
        panel.obox(p, d, n, (0, length), (0, 0.024), (pz1, top - 0.028))
        panel.obox(p, d, n, (0, cl), (0, 0.032), (top - 0.046, top - 0.028))
        panel.obox(p, d, n, (0, cl), (0, 0.046), (top - 0.028, top))
    if end_stile is not None:
        panel.obox(p, d, n, (end_stile, end_stile + 0.06), (0, 0.026), (z0, top))


SHELF = 0.60
wainscot((D_X1, W), (1, 0), (0, -1), L - D_X1, cap_len=L - D_X1 - SHELF, end_stile=0.0)   # Tuerwand 1,88 m
wainscot((L, W), (0, -1), (-1, 0), W - N_HI, eps=0.0005)                                             # Fensterwand 79 cm
wainscot((L, N_HI), (0, -1), (-1, 0), N_HI - N_LO, top=SILL - 0.03, frieze=False, eps=0.0005)         # unter der Fensterbank
wainscot((L, N_LO), (0, -1), (-1, 0), N_LO, eps=0.0005)                                              # Fensterwand 84 cm
wainscot(B, D_OPP, N_OPP, L_OPP)                                                     # Wand y=0
rl = math.hypot(ND, SP)                                                                # Laibungen
wainscot((L, N_HI), unit(ND, -SP), unit(-SP, -ND), rl - 0.07, z0=SILL, skirting=False, eps=0.001)
wainscot((L, N_LO), unit(ND, SP), unit(-SP, ND), rl - 0.07, z0=SILL, skirting=False, eps=0.001)

# Ablagebrett mit Konsolen in der Ecke Tuerwand/Fensterwand
panel.box((L - SHELF, W - 0.20, WAIN - 0.012), (L - 0.024, W, WAIN + 0.012))
for bx in (L - SHELF + 0.05, L - 0.09):
    y0 = W - 0.024
    curve = [(y0 - 0.15 + 0.13 * (1 - math.cos(a)), WAIN - 0.035 - 0.15 * math.sin(a))
             for a in [math.pi / 2 * i / 10 for i in range(11)]]
    panel.prism([(y0, WAIN - 0.012), (y0 - 0.17, WAIN - 0.012), (y0 - 0.17, WAIN - 0.035)] + curve +
                [(y0, WAIN - 0.19)], 'yz', (bx, bx + 0.025))

# Fensterbank
panel.prism([(L - 0.05, N_LO - 0.08), (L - 0.05, N_HI + 0.08), (L, N_HI + 0.08), (L, N_HI),
             (L + ND, WY1), (L + ND, WY0), (L, N_LO), (L, N_LO - 0.08)], 'xy', (SILL - 0.03, SILL))

# Tuerzarge (Bekleidung + Futter)
panel.box((D_X0, W - 0.022, 0), (D_X0 + 0.08, W, 2.00))
panel.box((D_X1 - 0.08, W - 0.022, 0), (D_X1, W, 2.00))
panel.box((D_X0, W - 0.022, 2.00), (D_X1, W, 2.08))
panel.box((D_X0 + 0.08, W, 0), (D_X0 + 0.10, W + DT, 2.0))
panel.box((D_X1 - 0.10, W, 0), (D_X1 - 0.08, W + DT, 2.0))
panel.box((D_X0 + 0.10, W, 1.98), (D_X1 - 0.10, W + DT, 2.0))

# Wandschraenkchen links vom Fenster (Rahmen + Kassettentuer)
CY0, CY1, CZ0, CZ1 = W - 0.70, W - 0.18, 1.12, 1.97
for a, b in (((CY0, CZ0), (CY0 + 0.05, CZ1)), ((CY1 - 0.05, CZ0), (CY1, CZ1)),
             ((CY0 + 0.05, CZ1 - 0.05), (CY1 - 0.05, CZ1)), ((CY0 + 0.05, CZ0 + 0.008), (CY1 - 0.05, CZ0 + 0.05))):
    panel.box((L - 0.028, a[0], a[1]), (L, b[0], b[1]))
panel.box((L - 0.045, CY0 - 0.01, CZ0 - 0.012), (L, CY1 + 0.01, CZ0 - 0.0005))          # Sims
ky0, ky1, kz0, kz1 = CY0 + 0.035, CY1 - 0.035, CZ0 + 0.04, CZ1 - 0.035
panel.box((L - 0.036, ky0, kz0), (L - 0.028, ky1, kz1))                                # Fuellung
km = (kz0 + kz1) / 2
for a, b in (((ky0, kz0), (ky0 + 0.07, kz1)), ((ky1 - 0.07, kz0), (ky1, kz1)), ((ky0 + 0.07, kz0), (ky1 - 0.07, kz0 + 0.07)),
             ((ky0 + 0.07, kz1 - 0.07), (ky1 - 0.07, kz1)), ((ky0 + 0.07, km - 0.035), (ky1 - 0.07, km + 0.035))):
    panel.box((L - 0.048, a[0], a[1]), (L - 0.028, b[0], b[1]))
panel.build('Paneele_Zargen', M_PANEL, bevel=0.0012)

# Eichen-Sockelleisten an den weissen Waenden
oak.obox(A, D_PLN, N_PLN, (0, W_OPP), (0, 0.014), (0, 0.06))
oak.box((0, W - 0.014, 0), (D_X0, W, 0.06))
oak.build('Sockelleisten', M_OAK, bevel=0.002)

# --- Tuerblatt (oeffnet in den Flur, Band links) -----------------------
hinge = ((D_X0 + 0.10, W + DT, 0), (0, 0, DOOR_OPEN))
LW = D_X1 - D_X0 - 0.20
door = Builder()
door.box((0, -0.032, 0.006), (LW, -0.008, 1.978))
for fy in ((-0.040, -0.032), (-0.008, 0.0)):
    for a, b in (((0, 0.006), (0.11, 1.978)), ((LW - 0.11, 0.006), (LW, 1.978)), ((0.11, 0.006), (LW - 0.11, 0.17)),
                 ((0.11, 0.80), (LW - 0.11, 0.95)), ((0.11, 1.70), (LW - 0.11, 1.74)), ((0.11, 1.86), (LW - 0.11, 1.978))):
        door.box((a[0], fy[0], a[1]), (b[0], fy[1], b[1]))
door.build('Tuerblatt', M_DOOR, bevel=0.0015, parent_tf=hinge)
hd = Builder()
for fy, s in ((-0.040, -1), (0.0, 1)):
    hd.box((LW - 0.075, min(fy, fy + s * 0.004), 0.93), (LW - 0.035, max(fy, fy + s * 0.004), 1.15))
    hd.box((LW - 0.063, min(fy, fy + s * 0.05), 1.075), (LW - 0.047, max(fy, fy + s * 0.05), 1.091))
    hd.box((LW - 0.17, min(fy + s * 0.036, fy + s * 0.05), 1.074), (LW - 0.047, max(fy + s * 0.036, fy + s * 0.05), 1.092))
hd.build('Tuerdruecker', M_BRASS, bevel=0.003, parent_tf=hinge)

# --- Fenster -----------------------------------------------------------
def ring(B, x0, x1, y0, y1, z0, z1, w):
    B.box((x0, y0, z0), (x1, y0 + w, z1)); B.box((x0, y1 - w, z0), (x1, y1, z1))
    B.box((x0, y0 + w, z0), (x1, y1 - w, z0 + w)); B.box((x0, y0 + w, z1 - w), (x1, y1 - w, z1))


win = Builder()
xf = L + ND
ring(win, xf, xf + 0.07, WY0, WY1, SILL, WZ1, 0.05)
ring(win, xf - 0.018, xf + 0.055, WY0 + 0.035, WY1 - 0.035, SILL + 0.035, WZ1 - 0.035, 0.075)
win.box((xf - 0.03, WY1 - 0.085, 1.42), (xf - 0.018, WY1 - 0.06, 1.49))               # Griffrosette
win.box((xf - 0.05, WY1 - 0.082, 1.33), (xf - 0.03, WY1 - 0.063, 1.475))              # Griff
win.build('Fenster', M_PVC, bevel=0.003)
simple('Fensterglas', M_GLASS, (xf + 0.02, WY0 + 0.10, SILL + 0.10), (xf + 0.026, WY1 - 0.10, WZ1 - 0.10))
strap = Builder()
strap.obox((L, N_HI), unit(ND, -SP), unit(-SP, -ND), (0.185, 0.20), (0.001, 0.003), (WAIN + 0.06, 2.08))
strap.build('Rollladengurt', M_STRAP)
bx = Builder()
bx.obox((L, N_HI), unit(ND, -SP), unit(-SP, -ND), (0.165, 0.215), (0.016, 0.05), (1.00, 1.14))
bx.build('Gurtwickler', M_CREAM, bevel=0.006)

# --- Elektrik, Lueftung, Kleinteile ------------------------------------
white, dark = Builder(), Builder()


def socket(B, D, p, d, n, zc, switch=False):
    """Steckdose (optional mit Schalter darueber) an Wandpunkt p."""
    top = zc + (0.111 if switch else 0.04)
    B.obox(p, d, n, (-0.04, 0.04), (0, 0.009), (zc - 0.04, top))
    B.obox(p, d, n, (-0.022, 0.022), (0.009, 0.0105), (zc - 0.022, zc + 0.022))
    for s in (-0.0095, 0.0095):
        D.obox(p, d, n, (s - 0.0025, s + 0.0025), (0.0105, 0.011), (zc - 0.0025, zc + 0.0025))
    if switch:
        B.obox(p, d, n, (-0.028, 0.028), (0.009, 0.013), (zc + 0.043, zc + 0.099))


socket(white, dark, (D_X1 + 0.10, W), (1, 0), (0, -1), 1.35, switch=True)   # neben der Tuer
socket(white, dark, (L - SHELF - 0.10, W), (1, 0), (0, -1), 1.33)           # vor dem Ablagebrett
socket(white, dark, along(B, D_OPP, 1.05), D_OPP, N_OPP, 1.33)              # Paneelwand, einzeln
for k in (-0.0355, 0.0355):                                                 # Paneelwand, Doppelsteckdose
    socket(white, dark, along(B, D_OPP, 1.90 + k), D_OPP, N_OPP, 1.33)
socket(white, dark, along(A, D_PLN, 0.95), D_PLN, N_PLN, 0.30)              # weisse Wand, tief
dark.obox(along(B, D_OPP, 2.15), D_OPP, N_OPP, (-0.02, 0.02), (0, 0.0006), (2.18, 2.215))   # Loch in der Wand
white.prism(circle(0.24, 2.05, 0.075), 'xz', (W - 0.008, W))                # Lueftungsgitter
white.prism(circle(N_HI + 0.06, 1.33, 0.04), 'yz', (L - 0.005, L))          # Blinddeckel
for i in range(9):
    z = 2.05 - 0.052 + i * 0.013
    hw = math.sqrt(max(0.066 ** 2 - (z - 2.05) ** 2, 0))
    dark.box((0.24 - hw, W - 0.0085, z - 0.002), (0.24 + hw, W - 0.008, z + 0.002))
dark.box((L - 0.0485, ky0 + 0.02, km + 0.005), (L - 0.048, ky0 + 0.026, km + 0.02))   # Schluesselloch
white.build('Elektrik_Lueftung', M_WHITE, bevel=0.0015)
dark.build('Details_dunkel', M_DARK)

# --- Deckenleuchte (Stofftrommel) + Licht ------------------------------
lamp = Builder()
lamp.prism(circle(L / 2, W / 2, 0.25, 64), 'xy', (H - 0.15, H - 0.02))
ob = lamp.build('Deckenleuchte', M_SHADE, smooth=True)
base = Builder(); base.prism(circle(L / 2, W / 2, 0.06, 32), 'xy', (H - 0.02, H))
base.build('Leuchte_Baldachin', M_WHITE)

ld = bpy.data.lights.new('Flurlicht', 'POINT'); ld.energy = 12; ld.shadow_soft_size = 0.1
lo = bpy.data.objects.new('Flurlicht', ld); lo.location = (1.3, W + 1.0, 2.2)
scene.collection.objects.link(lo)
sd = bpy.data.lights.new('Sonne', 'SUN'); sd.energy = 4.0; sd.angle = math.radians(1.5)
sd.color = (1.0, 0.93, 0.82)
so = bpy.data.objects.new('Sonne', sd)
so.rotation_euler = Vector((-1.0, 0.25, -0.75)).to_track_quat('-Z', 'Y').to_euler()
scene.collection.objects.link(so)

world = bpy.data.worlds.new('Himmel'); world.use_nodes = True
bg = next(n for n in world.node_tree.nodes if n.type == 'BACKGROUND')
bg.inputs['Color'].default_value = (0.50, 0.68, 1.0, 1)
bg.inputs['Strength'].default_value = 2.5
scene.world = world

# --- Kameras -----------------------------------------------------------
def camera(name, pos, target, lens=17):
    cd = bpy.data.cameras.new(name); cd.lens = lens; cd.clip_start = 0.05
    co = bpy.data.objects.new(name, cd); co.location = pos
    co.rotation_euler = (Vector(target) - Vector(pos)).to_track_quat('-Z', 'Y').to_euler()
    scene.collection.objects.link(co)
    return co


cams = [camera('Kam_Fensterecke', (0.22, 0.25, 1.50), (L, W - 0.4, 1.05)),
        camera('Kam_Tuer', (L - 0.25, 0.25, 1.50), (0.6, W, 1.10)),
        camera('Kam_Fenster', (0.25, W - 0.3, 1.50), (L, 0.9, 1.05)),
        camera('Kam_Paneelwand', (1.3, W - 0.2, 1.50), (1.5, 0, 1.05))]
scene.camera = cams[0]

# --- Trapez: Fensterwand und weisse Wand parallel, Ueberstand symmetrisch ---
# Bilineare Verzerrung: bei x = L unveraendert, bei x = 0 wird y um die Raummitte
# auf W_PLAIN gestreckt. Tuerwand und Paneelwand laufen dadurch leicht schraeg.
def warp(w):
    t = max(0.0, 1.0 - w.x / L)
    w.y = W / 2 + (w.y - W / 2) * (1.0 + t * (W_PLAIN / W - 1.0))
    return w


for o in scene.objects:
    if o.type == 'MESH':
        bpy.context.view_layer.update()
        mw = o.matrix_world.copy(); inv = mw.inverted()
        for v in o.data.vertices:
            v.co = inv @ warp(mw @ v.co)

# --- Render-Einstellungen ----------------------------------------------
args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
samples = int(args[args.index('--samples') + 1]) if '--samples' in args else 256
scene.render.engine = 'CYCLES'
scene.cycles.samples = samples
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 8
scene.render.resolution_x, scene.render.resolution_y = 1600, 1200
scene.view_settings.exposure = 0.6
scene.unit_settings.system = 'METRIC'

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'zimmer.blend'))
if '--glb' in args:
    import base64
    glb = os.path.join(HERE, 'viewer', 'zimmer.glb')
    bpy.ops.export_scene.gltf(filepath=glb, export_format='GLB', export_apply=False, export_cameras=False,
                              export_lights=False, export_yup=True, export_texcoords=False)
    with open(glb, 'rb') as f, open(os.path.join(HERE, 'viewer', 'zimmer.b64.txt'), 'w') as g:
        g.write(base64.b64encode(f.read()).decode())
print('gespeichert: zimmer.blend')

if '--render' in args:
    if '--res' in args:
        scene.render.resolution_percentage = int(args[args.index('--res') + 1])
    os.makedirs(os.path.join(HERE, 'renders'), exist_ok=True)
    for c in cams:
        scene.camera = c
        scene.render.filepath = os.path.join(HERE, 'renders', c.name + '.png')
        bpy.ops.render.render(write_still=True)
