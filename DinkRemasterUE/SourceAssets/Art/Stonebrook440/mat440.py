"""Materials for the SCR_440 kit.

* Tiling building materials load the numpy PBR sets (and reuse two existing Stonebrook sets by path).
* Prop source materials are procedural Cycles node trees driven by per-part mesh attributes
  (grain frame, polish, edge, bark).  They are baked to one unique BC/N/ORM set per prop.
"""
import bpy, math
import numpy as np
from pathlib import Path

NORMAL_PREVIEW_STRENGTH = 1.0


# --------------------------------------------------------------------------- image based
def image_material(name, tex_paths, normal_strength=NORMAL_PREVIEW_STRENGTH, two_sided=False):
    mat = bpy.data.materials.new(name); mat.use_nodes = True
    nt = mat.node_tree; bs = nt.nodes['Principled BSDF']
    for suffix, path in tex_paths.items():
        img = bpy.data.images.load(str(path), check_existing=True)
        img.colorspace_settings.name = 'sRGB' if suffix == 'BC' else 'Non-Color'
        node = nt.nodes.new('ShaderNodeTexImage'); node.image = img; node.label = suffix; node.name = 'TEX_' + suffix
        if suffix == 'BC':
            nt.links.new(node.outputs['Color'], bs.inputs['Base Color'])
        elif suffix == 'N':
            nm = nt.nodes.new('ShaderNodeNormalMap'); nm.inputs['Strength'].default_value = normal_strength
            nt.links.new(node.outputs['Color'], nm.inputs['Color']); nt.links.new(nm.outputs['Normal'], bs.inputs['Normal'])
        elif suffix == 'ORM':
            sep = nt.nodes.new('ShaderNodeSeparateColor'); nt.links.new(node.outputs['Color'], sep.inputs[0])
            nt.links.new(sep.outputs['Green'], bs.inputs['Roughness']); nt.links.new(sep.outputs['Blue'], bs.inputs['Metallic'])
    return mat


# --------------------------------------------------------------------------- procedural node helpers
class NB:
    def __init__(self, mat):
        self.nt = mat.node_tree; self.n = self.nt.nodes; self.l = self.nt.links

    def node(self, typ, **inputs):
        nd = self.n.new(typ)
        for k, v in inputs.items():
            if k.startswith('_'):
                setattr(nd, k[1:], v)
            else:
                self.set(nd.inputs[k], v)
        return nd

    def set(self, sock, v):
        if hasattr(v, 'is_output') or isinstance(v, bpy.types.NodeSocket):
            self.l.new(v, sock)
        else:
            if isinstance(v, (tuple, list)) and len(v) == 3 and getattr(sock, 'type', '') == 'RGBA':
                v = tuple(v) + (1.0,)
            if isinstance(v, (int, float)) and getattr(sock, 'type', '') == 'RGBA':
                v = (v, v, v, 1.0)
            sock.default_value = v

    def attr(self, name):
        a = self.node('ShaderNodeAttribute', _attribute_name=name, _attribute_type='GEOMETRY')
        return a

    def math(self, op, a, b=None, clamp=False):
        m = self.node('ShaderNodeMath', _operation=op, _use_clamp=clamp)
        self.set(m.inputs[0], a)
        if b is not None:
            self.set(m.inputs[1], b)
        return m.outputs[0]

    def vmath(self, op, a, b=None):
        m = self.node('ShaderNodeVectorMath', _operation=op)
        self.set(m.inputs[0], a)
        if b is not None:
            self.set(m.inputs[1], b)
        return m.outputs['Value'] if op in ('LENGTH', 'DOT_PRODUCT', 'DISTANCE') else m.outputs['Vector']

    def mix(self, fac, a, b, blend='MIX'):
        m = self.node('ShaderNodeMix', _data_type='RGBA', _blend_type=blend)
        self.set(m.inputs['Factor'], fac); self.set(m.inputs[6], a); self.set(m.inputs[7], b)
        return m.outputs[2]

    def fmix(self, fac, a, b):
        m = self.node('ShaderNodeMix', _data_type='FLOAT')
        self.set(m.inputs['Factor'], fac); self.set(m.inputs[2], a); self.set(m.inputs[3], b)
        return m.outputs[0]

    def maprange(self, v, a, b, c=0.0, d=1.0, interp='SMOOTHSTEP'):
        m = self.node('ShaderNodeMapRange', _interpolation_type=interp, _clamp=True)
        self.set(m.inputs['Value'], v); m.inputs['From Min'].default_value = a; m.inputs['From Max'].default_value = b
        m.inputs['To Min'].default_value = c; m.inputs['To Max'].default_value = d
        return m.outputs['Result']

    def noise(self, vec, scale, detail=4, rough=.5, dist=0.0, dims='3D', w=None):
        m = self.node('ShaderNodeTexNoise', _noise_dimensions=dims)
        self.set(m.inputs['Vector'], vec); m.inputs['Scale'].default_value = scale
        m.inputs['Detail'].default_value = detail; m.inputs['Roughness'].default_value = rough
        m.inputs['Distortion'].default_value = dist
        return m

    def voronoi(self, vec, scale, feature='F1', randomness=1.0):
        m = self.node('ShaderNodeTexVoronoi', _feature=feature)
        self.set(m.inputs['Vector'], vec); m.inputs['Scale'].default_value = scale
        m.inputs['Randomness'].default_value = randomness
        return m

    def scale_vec(self, vec, sx, sy, sz):
        return self.vmath('MULTIPLY', vec, (sx, sy, sz))

    def sep(self, vec):
        s = self.node('ShaderNodeSeparateXYZ'); self.set(s.inputs[0], vec); return s

    def comb(self, x, y, z):
        c = self.node('ShaderNodeCombineXYZ'); self.set(c.inputs[0], x); self.set(c.inputs[1], y); self.set(c.inputs[2], z)
        return c.outputs[0]

    def ao(self, dist, inside=False, local=True):
        a = self.node('ShaderNodeAmbientOcclusion', _inside=inside, _only_local=local, _samples=8)
        a.inputs['Distance'].default_value = dist
        return a.outputs['AO']


def finish_procedural(mat, nb, base, rough, metal, height, bump_strength=1.0, bump_dist=1.0):
    """Expose channels under fixed names for the baker and wire a preview BSDF."""
    bs = mat.node_tree.nodes['Principled BSDF']
    for nm, sock in (('OUT_BC', base), ('OUT_R', rough), ('OUT_M', metal)):
        r = nb.n.new('NodeReroute'); r.name = nm; nb.l.new(sock, r.inputs[0])
    nb.l.new(base, bs.inputs['Base Color']); nb.l.new(rough, bs.inputs['Roughness']); nb.l.new(metal, bs.inputs['Metallic'])
    bump = nb.node('ShaderNodeBump'); bump.name = 'BUMP'
    bump.inputs['Strength'].default_value = bump_strength; bump.inputs['Distance'].default_value = bump_dist
    nb.l.new(height, bump.inputs['Height']); nb.l.new(bump.outputs['Normal'], bs.inputs['Normal'])
    em = nb.n.new('ShaderNodeEmission'); em.name = 'BAKE_EMIT'
    mat['dink_procedural'] = 1
    return mat


def crosscut(nb, g, logr, r, angle, rn, endness, block):
    """Split billets and elm end grain. Use each log's radius as a stable variation seed."""
    def mul(a, b):
        return nb.math('MULTIPLY', a, b)

    def add(a, b):
        return nb.math('ADD', a, b)

    def noise(vec, scale):
        return nb.noise(vec, scale, detail=3, rough=.57).outputs[0]

    seed = nb.math('FRACT', mul(logr, 219.3))
    coord = nb.vmath('ADD', g, nb.comb(seed, seed, 0))
    wave = noise(nb.scale_vec(coord, 16, 16, 1.5), 1.0)
    grit = noise(coord, 203)
    fibres = noise(nb.scale_vec(coord, 135, 135, 7), 1.0)
    # Slow changes of ring spacing and a narrower latewood band. Keep the
    # smallest rings large enough to survive the mip used from the path.
    if block:
        phase = add(mul(r, nb.fmix(seed, 71, 99)), mul(wave, .66))
    else:
        # Billets split off-centre. Bend the rings around the offset
        # heartwood, separate from the true radius used for the bark.
        xy = nb.sep(g).outputs
        wander = noise(nb.comb(seed, r, 0), 12)
        x = add(xy[0], mul(logr, nb.fmix(seed, -.13, .11)))
        y = add(xy[1], mul(logr, nb.fmix(wander, -.16, .19)))
        radius = nb.vmath('LENGTH', nb.comb(mul(x, 1.08), y, 0))
        phase = add(mul(radius, nb.fmix(seed, 86, 143)), add(mul(wave, 1.05), mul(wander, .65)))
    band = nb.maprange(nb.math('COSINE', mul(phase, math.tau)), -.4, .98)
    sap = nb.maprange(add(rn, mul(wave, .13)), .75, .89)
    if block:
        wood = nb.mix(sap, (.102, .054, .029), (.163, .104, .055))
    else:
        wood = nb.mix(seed, (.105, .052, .028), (.282, .191, .10))
        wood = nb.mix(mul(sap, .46), wood, (.343, .244, .138))
    wood = nb.mix(mul(band, .53 if block else .42), wood, (.022, .011, .006))
    wood = nb.mix(nb.maprange(wave, .32, .66, 0, .33), wood, (.055, .039, .027))
    texture = nb.fmix(endness, fibres, grit)
    wood = nb.mix(nb.maprange(texture, .37, .66, 0, .39), wood, (.018, .012, .008))

    # Taper the drying splits towards the pith and vary their lengths.
    direction = add(mul(angle, 3.0), add(mul(seed, 4.6), mul(wave, .22)))
    gap = nb.math('ABSOLUTE', nb.math('SINE', direction))
    depth = noise(nb.comb(nb.math('COSINE', angle), nb.math('SINE', angle), seed), 2.2)
    run = nb.maprange(add(rn, mul(depth, 2.1)), 1.49, 1.92)
    checks = mul(endness, mul(run, nb.maprange(gap, .074 if block else .125, .009)))
    height = add(mul(texture, .55), mul(band, -.33))
    if block:
        # The central blows follow the embedded blade. Shorter cuts at an
        # angle cross the first set, with bruising along the lips.
        strikes = 0.0
        for i, a in enumerate((.02, .31, -.16, 1.22, -.54)):
            xy = nb.vmath('DOT_PRODUCT', g, (-math.sin(a), math.cos(a), 0))
            off = nb.vmath('ADD', g, (i * 1.63, 3.83, 0))
            mask = mul(nb.maprange(noise(off, 9), .41, .62), nb.maprange(rn, .93, .27))
            cut = add(mul(xy, 44 + 8 * i), add(i * .74, mul(grit, .13)))
            line = nb.maprange(nb.math('ABSOLUTE', nb.math('SINE', cut)), .29, .025)
            strikes = nb.math('MAXIMUM', strikes, mul(mask, line))
        marks = mul(nb.attr('chop').outputs[0], strikes)
        wood = nb.mix(mul(marks, .91), wood, (.012, .006, .003))
        height = add(height, mul(marks, -2.1))
    wood = nb.mix(mul(checks, .96), wood, (.004, .003, .002))
    return wood, add(height, mul(checks, -2.9)), seed


CUT_TOOLS = ("SM_ChoppingBlock_Axe_01", "SM_Axe_Felling_01", "SM_Hatchet_01",
             "SM_Tongs_Iron_01", "SM_Woodpile_Split_01")


PLANK_PROPS = ('SM_Wheelbarrow_Oak_01', 'SM_WaterTrough_Oak_01')


def plank_materials(trough):
    return {
        'oak': yard_oak('SRC_S440_TroughOak' if trough else 'SRC_S440_CartOak', trough),
        'iron': iron_material('SRC_S440_Straps', base=(.11, .115, .118), rust_amount=.91),
        'water': trough_water('SRC_S440_Water'),
    }


def yard_materials():
    return {
        'elm': wood_material('SRC_S440_Elm', (.13, .08, .04), (.05, .03, .01),
                             rough=.79, cut='block', bark_dark=(.024, .016, .012), bark_light=(.093, .068, .043)),
        'firewood': wood_material('SRC_S440_Firewood', (.40, .27, .16), (.22, .14, .08),
                                  rough=.82, cut='logs', bark_dark=(.085, .065, .042), bark_light=(.39, .31, .22)),
        'ash': wood_material('SRC_S440_Haft', (.158, .075, .027), (.051, .024, .011),
                             rings_per_m=171, rough=.61, fibre=.48),
        'oak': wood_material('SRC_S440_Wedge', (.20, .16, .115), (.10, .075, .05),
                             rings_per_m=200, rough=.74, weather=.75),
        'iron': iron_material('SRC_S440_Blades', worn=True),
    }


def wood_material(name, early, late, rings_per_m=180, late_lo=.55, late_hi=.92, rough=.62, weather=0.0,
                  bark_dark=(.06, .05, .04), bark_light=(.20, .18, .15), fibre=.12, cut=None):
    mat = bpy.data.materials.new(name); mat.use_nodes = True; nb = NB(mat)
    g = nb.attr('grain').outputs['Vector']
    pol = nb.attr('polish').outputs[0]; bark_f = nb.attr('bark').outputs[0]; logr = nb.attr('logr').outputs[0]
    gaxis = nb.attr('gaxis').outputs['Vector']
    geo = nb.node('ShaderNodeNewGeometry')
    endness = nb.maprange(nb.math('ABSOLUTE', nb.vmath('DOT_PRODUCT', geo.outputs['Normal'], gaxis)), .55, .85)
    # gently wandering growth rings around the pith (part-local XY origin)
    dn = nb.noise(nb.scale_vec(g, 2.2, 2.2, .35), 1.0, detail=3)
    off = nb.vmath('MULTIPLY', nb.vmath('SUBTRACT', dn.outputs['Color'], (.5, .5, .5)), (.012, .012, 0))
    gs = nb.sep(nb.vmath('ADD', g, off))
    r = nb.vmath('LENGTH', nb.comb(gs.outputs[0], gs.outputs[1], 0.0))
    ringn = nb.noise(nb.scale_vec(g, 30, 30, 2), 1.0, detail=2)
    ring = nb.math('FRACT', nb.math('ADD', nb.math('MULTIPLY', r, rings_per_m), nb.math('MULTIPLY', ringn.outputs[0], .35)))
    late_b = nb.maprange(ring, late_lo, late_hi)
    fib = nb.noise(nb.scale_vec(g, 260, 260, 6), 1.0, detail=2)
    pores = nb.maprange(nb.noise(nb.scale_vec(g, 700, 700, 25), 1.0, detail=0).outputs[0], .62, .70)
    broad = nb.noise(nb.scale_vec(g, 3, 3, .6), 1.0, detail=3)
    col = nb.mix(late_b, early, late)
    col = nb.mix(nb.math('MULTIPLY', nb.math('SUBTRACT', fib.outputs[0], .5), fibre * 2), col, (0, 0, 0), 'MIX')
    col = nb.mix(nb.math('MULTIPLY', pores, .25), col, (.02, .015, .01))
    col = nb.mix(nb.math('MULTIPLY', nb.math('SUBTRACT', broad.outputs[0], .5), .5), col, (.6, .55, .48), 'OVERLAY')
    # ---- end grain: uneven ring widths, sapwood/heartwood, radial drying checks, axe marks
    angle = nb.math('ARCTAN2', gs.outputs[1], gs.outputs[0])
    has_log = nb.math('GREATER_THAN', logr, .001)
    rn = nb.math('DIVIDE', r, nb.math('MAXIMUM', logr, .05))                 # 0 pith .. 1 bark
    if cut:
        col, cut_height, seed = crosscut(nb, g, logr, r, angle, rn, endness, cut == 'block')
    else:
        cn = nb.noise(nb.comb(nb.math('MULTIPLY', angle, 1.3), nb.math('MULTIPLY', r, 4.0), 7.0), 1.0, detail=3)
        crack_line = nb.math('ABSOLUTE', nb.math('SINE', nb.math('ADD', nb.math('MULTIPLY', angle, 3.5), nb.math('MULTIPLY', cn.outputs[0], 2.6))))
        crack_w = nb.math('ADD', .008, nb.math('MULTIPLY', rn, .05))
        keep = nb.maprange(nb.noise(nb.comb(nb.math('MULTIPLY', angle, 2.0), 3.0, 1.0), 1.0, detail=1).outputs[0], .45, .55)
        checks = nb.math('MULTIPLY', nb.math('MULTIPLY', nb.math('LESS_THAN', crack_line, crack_w), keep),
                         nb.math('MULTIPLY', endness, nb.maprange(rn, .15, .45)))
        sap = nb.math('MULTIPLY', nb.maprange(rn, .62, .78), has_log)
        col = nb.mix(nb.math('MULTIPLY', endness, .30), col, (0, 0, 0))
        col = nb.mix(nb.math('MULTIPLY', nb.math('MULTIPLY', endness, nb.math('SUBTRACT', 1.0, sap)), nb.math('MULTIPLY', has_log, .25)), col, (.05, .03, .015))
        col = nb.mix(nb.math('MULTIPLY', nb.math('MULTIPLY', endness, sap), .35), col, (.55, .45, .32))
        col = nb.mix(nb.math('MULTIPLY', checks, .9), col, (.008, .006, .005))
        chop = nb.attr('chop').outputs[0]
        cuts = None
        for k, (ang, sc) in enumerate(((.35, 9.0), (1.45, 11.0), (2.5, 7.5), (3.6, 13.0))):
            rot = nb.node('ShaderNodeVectorRotate', _rotation_type='Z_AXIS'); nb.set(rot.inputs['Vector'], g); rot.inputs['Angle'].default_value = ang
            wv = nb.node('ShaderNodeTexWave', _wave_type='BANDS', _bands_direction='X', _wave_profile='SAW')
            nb.set(wv.inputs['Vector'], rot.outputs[0]); wv.inputs['Scale'].default_value = sc; wv.inputs['Distortion'].default_value = 1.5
            wv.inputs['Detail'].default_value = 1.0
            line = nb.maprange(wv.outputs[1], .93, .99)
            mask = nb.maprange(nb.noise(nb.vmath('ADD', g, (k * 3.1, k * 1.7, 0)), 7.0, detail=2).outputs[0], .55, .62)
            c = nb.math('MULTIPLY', line, mask)
            cuts = c if cuts is None else nb.math('MAXIMUM', cuts, c)
        cuts = nb.math('MULTIPLY', cuts, chop)
        worn = nb.math('MULTIPLY', chop, .35)
        col = nb.mix(worn, col, (.32, .25, .17))
        col = nb.mix(nb.math('MULTIPLY', cuts, .7), col, (.05, .035, .02))
        if weather:
            wn = nb.noise(nb.scale_vec(g, 1.5, 1.5, .4), 1.0, detail=4)
            wf = nb.math('MULTIPLY', nb.maprange(wn.outputs[0], .3, .7), weather)
            col = nb.mix(wf, col, (.13, .12, .105))
    # ---- bark: irregular plates split by deep furrows, moss in the crevices, crustose lichen on plates
    bw = nb.noise(nb.scale_vec(g, 9, 9, 2), 1.0, detail=4, rough=.6)
    gb = nb.vmath('ADD', g, nb.vmath('MULTIPLY', nb.vmath('SUBTRACT', bw.outputs['Color'], (.5, .5, .5)), (.03, .03, .09)))
    # interlacing vertical furrows: ridged noise stretched along the grain, two scales
    n1 = nb.noise(nb.scale_vec(gb, 34, 34, 2.6), 1.0, detail=3, rough=.55, dist=.4)
    n2 = nb.noise(nb.scale_vec(gb, 75, 75, 6), 1.0, detail=2, rough=.5)
    r1 = nb.math('MULTIPLY', nb.math('ABSOLUTE', nb.math('SUBTRACT', n1.outputs[0], .5)), 2.0)
    r2 = nb.math('MULTIPLY', nb.math('ABSOLUTE', nb.math('SUBTRACT', n2.outputs[0], .5)), 2.0)
    fw = nb.noise(nb.scale_vec(g, 20, 20, 3), 1.0, detail=3)
    furrow = nb.math('MAXIMUM', nb.maprange(r1, .16, .02), nb.math('MULTIPLY', nb.maprange(r2, .10, .01), .75))
    # occasional cross-checks break the plates into irregular blocks
    vk = nb.voronoi(nb.scale_vec(gb, 22, 22, 9), 1.0, feature='DISTANCE_TO_EDGE')
    furrow = nb.math('MAXIMUM', furrow, nb.math('MULTIPLY', nb.maprange(vk.outputs['Distance'], .05, .0), nb.maprange(fw.outputs[0], .5, .65)))
    vc = nb.voronoi(nb.scale_vec(gb, 22, 22, 9), 1.0, feature='F1')
    plate_tone = nb.sep(vc.outputs['Color']).outputs[0]
    fibre_b = nb.noise(nb.scale_vec(g, 220, 220, 22), 1.0, detail=3)
    plate_col = nb.mix(nb.math('MULTIPLY', plate_tone, .8), bark_dark, bark_light)
    plate_col = nb.mix(nb.math('MULTIPLY', nb.math('SUBTRACT', fibre_b.outputs[0], .5), .8), plate_col, (.6, .55, .48), 'OVERLAY')
    bark_col = nb.mix(nb.math('MULTIPLY', furrow, .92), plate_col, (.014, .011, .008))
    mossm = nb.math('MULTIPLY', furrow, nb.maprange(nb.noise(nb.scale_vec(g, 11, 11, 4), 1.0, detail=4).outputs[0], .48, .66))
    mossn = nb.noise(nb.scale_vec(g, 400, 400, 120), 1.0, detail=2)
    bark_col = nb.mix(nb.math('MULTIPLY', mossm, .9), bark_col, nb.mix(mossn.outputs[0], (.020, .035, .010), (.07, .095, .025)))
    lichm = nb.math('MULTIPLY', nb.math('SUBTRACT', 1.0, furrow), nb.maprange(nb.noise(nb.scale_vec(g, 26, 26, 9), 1.0, detail=6, rough=.7).outputs[0], .60, .66))
    bark_col = nb.mix(nb.math('MULTIPLY', lichm, .85), bark_col, (.26, .28, .21))
    orange = nb.math('MULTIPLY', lichm, nb.maprange(nb.noise(nb.scale_vec(g, 60, 60, 60), 1.0, detail=1).outputs[0], .70, .74))
    bark_col = nb.mix(orange, bark_col, (.30, .17, .04))
    ring_edge = nb.math('MULTIPLY', has_log, nb.math('GREATER_THAN', r, nb.math('SUBTRACT', logr, .012)))
    barkm = nb.math('MAXIMUM', bark_f, ring_edge)
    if cut:
        # Ends of different billets meet the bark at different radii.
        edge_r = nb.math('ADD', rn, nb.math('MULTIPLY', r2, .055))
        rim = nb.maprange(edge_r, .934, .984) if cut == 'block' else nb.maprange(edge_r, .855, .922)
        barkm = nb.math('MAXIMUM', bark_f, rim)
        if cut == 'logs':
            bark_col = nb.mix(nb.maprange(seed, .1, .9, .05, .56), bark_col, (.042, .025, .017))
            bark_col = nb.mix(nb.math('MULTIPLY', endness, .72), bark_col, (.036, .022, .013))
        else:
            foot = nb.maprange(nb.sep(g).outputs[2], .18, .0, .0, .70)
            bark_col = nb.mix(foot, bark_col, (.019, .022, .012))
    col = nb.mix(barkm, col, bark_col)
    # hand polish (oiled, darker, glossy) on handles
    col = nb.mix(nb.math('MULTIPLY', pol, .45), col, nb.mix(.5, col, (.12, .07, .035), 'MULTIPLY'))
    cav = nb.ao(.04)
    col = nb.mix(nb.math('MULTIPLY', nb.math('SUBTRACT', 1.0, cav), .5), col, (0, 0, 0))
    rgh = nb.math('ADD', rough, nb.math('MULTIPLY', nb.math('SUBTRACT', fib.outputs[0], .5), .12))
    rgh = nb.fmix(nb.math('MULTIPLY', endness, .7), rgh, .9)
    rgh = nb.fmix(barkm, rgh, nb.math('ADD', .86, nb.math('MULTIPLY', mossm, .1)))
    rgh = nb.fmix(pol, rgh, .30)
    metal = nb.math('MULTIPLY', r, 0.0)
    if cut:
        h = cut_height
    else:
        h = nb.math('ADD', nb.math('MULTIPLY', late_b, -.25), nb.math('MULTIPLY', fib.outputs[0], .25))
        h = nb.math('ADD', h, nb.math('MULTIPLY', checks, -2.5))
        h = nb.math('ADD', h, nb.math('MULTIPLY', cuts, -2.0))
    hb = nb.math('ADD', nb.math('MULTIPLY', nb.math('SUBTRACT', 1.0, furrow), 5.0), nb.math('MULTIPLY', fibre_b.outputs[0], .8))
    h = nb.math('ADD', nb.math('MULTIPLY', h, nb.math('SUBTRACT', 1.0, nb.math('MULTIPLY', pol, .8))), nb.math('MULTIPLY', hb, barkm))
    return finish_procedural(mat, nb, col, rgh, metal, h, bump_strength=1.0, bump_dist=.0012)


def iron_material(name, base=(.085, .082, .078), rust_amount=.72, polish_col=(.30, .295, .285), worn=False):
    mat = bpy.data.materials.new(name); mat.use_nodes = True; nb = NB(mat)
    pos = nb.node('ShaderNodeTexCoord').outputs['Object']
    g = nb.attr('grain').outputs['Vector']
    p = nb.vmath('ADD', pos, nb.vmath('MULTIPLY', g, (.37, .37, .37)))
    edge_attr = nb.attr('edge').outputs[0]; pol = nb.attr('polish').outputs[0]
    # forging hammer marks
    ham = nb.voronoi(p, 60.0, 'F1')
    rn = nb.noise(p, 7.0, detail=10, rough=.62)
    cav = nb.ao(.03)
    edges = nb.math('SUBTRACT', 1.0, nb.ao(.0025, inside=True))
    rust = nb.maprange(nb.math('ADD', rn.outputs[0], nb.math('MULTIPLY', nb.math('SUBTRACT', 1.0, cav), .35)), 1 - rust_amount * .5, 1.02 - rust_amount * .38)
    rust = nb.math('MULTIPLY', rust, nb.math('SUBTRACT', 1.0, nb.math('MAXIMUM', edge_attr, nb.math('MULTIPLY', pol, .8))))
    wear = nb.math('MAXIMUM', nb.math('MULTIPLY', nb.maprange(edges, .45, .85), .7), edge_attr)
    rf = nb.noise(p, 90.0, detail=3)
    rust_col = nb.mix(rf.outputs[0], (.20, .075, .025), (.36, .15, .05))
    metal_col = nb.mix(nb.math('MULTIPLY', nb.math('SUBTRACT', ham.outputs['Distance'], .3), .4), base, (.10, .10, .095))
    metal_col = nb.mix(wear, metal_col, polish_col)
    col = nb.mix(rust, metal_col, rust_col)
    scratch = nb.noise(nb.scale_vec(p, 400, 6, 6), 1.0, detail=2)
    rgh = nb.fmix(wear, nb.math('ADD', .52, nb.math('MULTIPLY', nb.math('SUBTRACT', ham.outputs['Distance'], .3), .15)),
                  nb.math('ADD', .20, nb.math('MULTIPLY', scratch.outputs[0], .12)))
    rgh = nb.fmix(rust, rgh, .88)
    metal = nb.fmix(rust, 1.0, 0.0)
    h = nb.math('ADD', nb.math('MULTIPLY', ham.outputs['Distance'], .6), nb.math('MULTIPLY', nb.math('MULTIPLY', rust, rf.outputs[0]), 1.4))
    h = nb.math('ADD', h, nb.math('MULTIPLY', nb.math('MULTIPLY', scratch.outputs[0], edge_attr), .3))
    if worn:
        # Blackened cheeks, patchy oxide and a fresh ground bevel. Raise
        # the grind above the line where the bit disappears into the elm.
        blade = nb.maprange(nb.sep(g).outputs[1], -.078, -.116)
        sheen = nb.math('MAXIMUM', blade, nb.maprange(edges, .14, .49))
        scale = nb.noise(p, 32, detail=5, rough=.63).outputs[0]
        pits = nb.maprange(nb.math('ADD', scale, nb.math('MULTIPLY', rf.outputs[0], .4)), .76, .91)
        steel = nb.mix(nb.maprange(scale, .32, .68), (.041, .051, .060), (.172, .182, .187))
        steel = nb.mix(pits, steel, (.125, .048, .016))
        grind = nb.mix(scratch.outputs[0], (.18, .193, .20), (.47, .47, .46))
        col = nb.mix(sheen, steel, grind)
        rgh = nb.fmix(sheen, nb.fmix(pits, .56, .83), nb.fmix(scratch.outputs[0], .21, .42))
        metal = nb.fmix(sheen, nb.fmix(pits, .83, .03), .97)
        h = nb.math('ADD', h, nb.math('MULTIPLY', pits, -.41))
    return finish_procedural(mat, nb, col, rgh, metal, h, bump_dist=.0006)


def compressed_straw(name):
    """Stalks run along the bale. Cluster them into warped flakes with dark gaps at the ties."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nb = NB(mat)
    p = nb.node('ShaderNodeTexCoord').outputs['Object']
    _, y, z = nb.sep(p).outputs
    add = lambda a,b: nb.math('ADD',a,b)
    mul = lambda a,b: nb.math('MULTIPLY',a,b)
    # Bent strands of different lengths. The two directions cross in
    # patches where one handful of straw overlaps another.
    warp = nb.noise(nb.scale_vec(p, 11, 8, 9), 1., detail=2).outputs['Color']
    q = nb.vmath('ADD',p,nb.scale_vec(nb.vmath('SUBTRACT',warp,(.5,.5,.5)),.038,.022,.027))
    u, v, w = nb.sep(q).outputs
    crossed = nb.comb(u, add(v,mul(u,.39)), add(w,mul(u,-.33)))
    def stems(point, length, width):
        cell = nb.voronoi(nb.scale_vec(point,1./length,1./width,1./width),1.)
        shade = nb.sep(cell.outputs['Color']).outputs[0]
        hollow = nb.maprange(cell.outputs['Distance'],.42,.82)
        return shade, hollow

    a, edge_a = stems(q,.078,.0034)
    b, edge_b = stems(crossed,.049,.0031)
    crossing = nb.maprange(nb.noise(q,24.,detail=2).outputs[0],.37,.62)
    shade = nb.fmix(crossing,a,b)
    crevice = nb.fmix(crossing,edge_a,edge_b)
    # A second veil of fine, oblique fibres breaks up the dense ends.
    loose = nb.comb(u, add(v,mul(u,-.24)), add(w,mul(u,.42)))
    fuzz = nb.noise(nb.scale_vec(loose,38.,370.,370.),1.,detail=2).outputs[0]
    fibre = nb.noise(nb.scale_vec(q,25.,430.,430.),1.,detail=1).outputs[0]
    flake = nb.noise(nb.scale_vec(q,16.,4.,4.),1.,detail=2).outputs[0]
    # Ten pressure ridges and twin binding grooves. Offset the flake
    # break at neighbouring stems to avoid ruler-straight lines.
    ridge = nb.math('COSINE',mul(u,2*math.pi/.092))
    groove = nb.maprange(ridge,.84,1.)
    band = nb.math('ABSOLUTE',add(nb.math('ABSOLUTE',y),-.12))
    tie = nb.maprange(band,.025,.005)
    stack = nb.maprange(z,.008,.27,.65,1.)
    light = add(add(mul(shade,.37),mul(fibre,.42)),add(mul(flake,.30),mul(fuzz,.32)))
    straw = nb.mix(nb.maprange(light,.37,.99),(.052,.021,.005),(.394,.218,.043))
    dark = add(mul(tie,.64),add(mul(groove,.19),mul(crevice,.50)))
    wash = nb.mix(nb.maprange(fuzz,.54,.78),straw,(.53,.36,.135))
    tint = nb.mix(dark,wash,(.042,.018,.005))
    col = nb.mix(mul(stack,nb.ao(.035)),(.023,.01,.003),tint)
    height = add(add(mul(shade,.24),mul(fibre,.27)),add(mul(fuzz,.36),mul(dark,-.48)))
    rough = nb.maprange(light,.3,.98,.95,.74)
    return finish_procedural(mat,nb,col,rough,mul(shade,0.),height,bump_dist=.0024)


def straw_material(name, base=(.42, .32, .13), dark=(.10, .075, .035), green=.0, rough=.82):
    mat = bpy.data.materials.new(name); mat.use_nodes = True; nb = NB(mat)
    g = nb.attr('grain').outputs['Vector']
    pos = nb.node('ShaderNodeTexCoord').outputs['Object']
    p = nb.vmath('ADD', g, nb.vmath('MULTIPLY', pos, (.0, .0, .0)))
    wob = nb.noise(nb.scale_vec(g, 5, 5, 5), 1.0, detail=2)
    pw = nb.vmath('ADD', p, nb.vmath('MULTIPLY', nb.vmath('SUBTRACT', wob.outputs['Color'], (.5, .5, .5)), (.04, .04, .02)))
    s1 = nb.noise(nb.scale_vec(pw, 650, 650, 7), 1.0, detail=3)
    s2 = nb.noise(nb.scale_vec(pw, 180, 180, 2.5), 1.0, detail=3)
    st = nb.math('ADD', nb.math('MULTIPLY', s1.outputs[0], .55), nb.math('MULTIPLY', s2.outputs[0], .45))
    gap = nb.maprange(st, .42, .30)
    col = nb.mix(nb.maprange(st, .35, .7), nb.mix(.5, base, dark), base)
    col = nb.mix(nb.math('MULTIPLY', gap, .35), col, dark)
    if green:
        gr = nb.maprange(nb.noise(nb.scale_vec(g, 7, 7, 3), 1.0, detail=3).outputs[0], .55, .7)
        col = nb.mix(nb.math('MULTIPLY', gr, green), col, (.22, .22, .09))
    bl = nb.noise(nb.scale_vec(g, 30, 30, 30), 1.0, detail=2)
    col = nb.mix(nb.math('MULTIPLY', nb.math('SUBTRACT', bl.outputs[0], .5), .7), col, (.95, .85, .6), 'OVERLAY')
    cav = nb.ao(.05)
    col = nb.mix(nb.math('MULTIPLY', nb.math('SUBTRACT', 1.0, cav), .35), col, (0, 0, 0))
    rgh = nb.math('ADD', rough, nb.math('MULTIPLY', gap, .12))
    metal = nb.math('MULTIPLY', st, 0.0)
    h = nb.math('ADD', st, nb.math('MULTIPLY', gap, -.6))
    return finish_procedural(mat, nb, col, rgh, metal, h, bump_dist=.003)


def yard_oak(name, trough):
    """Grain stays in the board's frame, dirt and water marks follow its position."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nb = NB(mat)
    g = nb.attr('grain').outputs['Vector']
    p = nb.node('ShaderNodeTexCoord').outputs['Object']
    x, y, z = nb.sep(p).outputs
    polished = nb.attr('polish').outputs['Fac']

    def mul(a, b):
        return nb.math('MULTIPLY', a, b)

    def add(a, b):
        return nb.math('ADD', a, b)

    def texture(a, b):
        return nb.noise(nb.scale_vec(g, a, a, b), 1, detail=3, rough=.59).outputs[0]

    fibres = texture(148, 6)
    figure = texture(29, 1.8)
    split = texture(91, 3.6)
    grain = nb.maprange(fibres, .38, .65)
    weather = nb.maprange(texture(9, 1.4), .36, .7)
    pores = nb.maprange(split, .62, .76)
    stain = nb.noise(p, 6.5, detail=5, rough=.62).outputs[0]
    fleck = nb.noise(p, 110, detail=2).outputs[0]
    edge = nb.maprange(nb.ao(.009, inside=True), .91, .49)
    ox = nb.maprange(nb.ao(.046), .92, .40)
    # Sun picks out the splintered edges, dark soil settles under the iron.
    tone = nb.maprange(figure, .28, .7)
    if trough:
        wood = nb.mix(tone, (.038, .021, .012), (.136, .076, .032))
        grey = (.092, .079, .061)
    else:
        wood = nb.mix(tone, (.068, .032, .014), (.201, .109, .046))
        grey = (.125, .108, .082)
    wood = nb.mix(mul(weather, .67), wood, grey)
    wood = nb.mix(mul(grain, .45), wood, (.022, .014, .009))
    wood = nb.mix(mul(edge, .58), wood, (.235, .158, .084))
    wood = nb.mix(mul(pores, .84), wood, (.012, .008, .006))
    wood = nb.mix(mul(polished, .73), wood, (.066, .027, .010))

    dirty = nb.maprange(add(z, mul(stain, .26)), .34, .13)
    wood = nb.mix(mul(dirty, .84), wood, (.022, .017, .012))
    wet = 0.
    if trough:
        # Splash line above the water, drips on the outside of the planks.
        drips = nb.noise(nb.scale_vec(p, 39, 39, 5), 1., detail=4).outputs[0]
        tide = nb.maprange(add(z, mul(fleck, .015)), .449, .411)
        rim = nb.maprange(nb.math('ABSOLUTE', y), .239, .218)
        wet = mul(tide, nb.math('MAXIMUM', rim, nb.maprange(drips, .5, .72, 0, .7)))
        wood = nb.mix(mul(wet, .68), wood, (.019, .015, .009))
        moss = mul(nb.math('MAXIMUM', wet, dirty), nb.maprange(add(stain, mul(fleck, .36)), .64, .89))
        wood = nb.mix(mul(moss, .78), wood, (.043, .048, .013))
    wood = nb.mix(mul(ox, .55), wood, (.009, .007, .004))
    rough = nb.fmix(nb.math('MAXIMUM', polished, wet), nb.fmix(fleck, .69, .9), .39)
    relief = add(add(mul(figure, .91), mul(fibres, .52)), mul(pores, -.56))
    return finish_procedural(mat, nb, wood, rough, mul(z, 0.), relief, bump_dist=.0014)


def trough_water(name):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nb = NB(mat)
    p = nb.node('ShaderNodeTexCoord').outputs['Object']
    x, y, _ = nb.sep(p).outputs
    side = nb.maprange(nb.math('ABSOLUTE', y), .159, .224)
    end = nb.maprange(nb.math('ABSOLUTE', x), .594, .694)
    edge = nb.math('MAXIMUM', side, end)
    wave = nb.noise(nb.scale_vec(p, 6., 18., 1.), 1.0, detail=2, rough=.42).outputs[0]
    fine = nb.noise(nb.scale_vec(p, 17., 41., 1.), 1.0, detail=1).outputs[0]
    silt = nb.noise(p, 4.7, detail=4).outputs[0]
    skin = nb.maprange(nb.noise(p, 70., detail=1).outputs[0], .65, .77)
    pollen = nb.math('MULTIPLY', skin, edge)
    base = nb.mix(silt, (.004, .011, .012), (.025, .048, .039))
    base = nb.mix(edge, base, (.017, .022, .009))
    base = nb.mix(pollen, base, (.108, .087, .033))
    rough = nb.fmix(pollen, nb.fmix(edge, .065, .18), .65)
    ripple = nb.math('ADD', wave, nb.math('MULTIPLY', .23, fine))
    return finish_procedural(mat, nb, base, rough, nb.math('MULTIPLY', x, 0.), ripple, bump_dist=.0045)


# --------------------------------------------------------------------------- baking
def _img(name, px, noncolor):
    if name in bpy.data.images:
        bpy.data.images.remove(bpy.data.images[name])
    im = bpy.data.images.new(name, px, px, alpha=False, float_buffer=False)
    im.colorspace_settings.name = 'Non-Color' if noncolor else 'sRGB'
    im.generated_color = (.5, .5, 1, 1) if noncolor else (0, 0, 0, 1)
    return im


def _set_target(ob, img):
    for slot in ob.material_slots:
        nt = slot.material.node_tree
        node = nt.nodes.get('BAKE_TARGET') or nt.nodes.new('ShaderNodeTexImage')
        node.name = 'BAKE_TARGET'; node.image = img
        for n in nt.nodes:
            n.select = False
        node.select = True; nt.nodes.active = node


def _route(ob, channel):
    for slot in ob.material_slots:
        nt = slot.material.node_tree; out = nt.nodes['Material Output']
        if channel is None:
            nt.links.new(nt.nodes['Principled BSDF'].outputs[0], out.inputs['Surface'])
        else:
            em = nt.nodes['BAKE_EMIT']
            nt.links.new(nt.nodes[channel].outputs[0], em.inputs['Color'])
            em.inputs['Strength'].default_value = 1.0
            nt.links.new(em.outputs[0], out.inputs['Surface'])


def _pixels(img):
    a = np.empty(img.size[0] * img.size[1] * 4, np.float32)
    img.pixels.foreach_get(a)
    return a.reshape(img.size[1], img.size[0], 4)


def bake_asset(ob, short, px, tex_dir, samples=6, margin=8):
    """Bake the procedural slots of ob into T_S440_<short>_{BC,N,ORM}.png and replace them by one
    image material MI_S440_<short>.  Returns the new material."""
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'; scene.cycles.device = 'CPU'
    scene.render.bake.margin = margin; scene.render.bake.use_clear = True
    scene.render.bake.use_selected_to_active = False
    bpy.ops.object.select_all(action='DESELECT'); ob.select_set(True); bpy.context.view_layer.objects.active = ob
    out = {}
    for ch, noncolor, kind in (('OUT_BC', False, 'EMIT'), ('OUT_R', True, 'EMIT'), ('OUT_M', True, 'EMIT'), ('AO', True, 'AO'), ('N', True, 'NORMAL')):
        img = _img('BAKE_%s_%s' % (short, ch), px, noncolor)
        _set_target(ob, img)
        _route(ob, ch if kind == 'EMIT' else None)
        scene.cycles.samples = 12 if kind == 'AO' else (1 if kind == 'NORMAL' else samples)
        if kind == 'NORMAL':
            bpy.ops.object.bake(type='NORMAL', normal_space='TANGENT', normal_r='POS_X', normal_g='POS_Y', normal_b='POS_Z', margin=margin)
        else:
            bpy.ops.object.bake(type=kind, margin=margin)
        out[ch] = img
    _route(ob, None)
    names = {}
    bc = out['OUT_BC']; bc.filepath_raw = str(Path(tex_dir) / ('T_S440_%s_BC.png' % short)); bc.file_format = 'PNG'; bc.save()
    nn = out['N']; nn.filepath_raw = str(Path(tex_dir) / ('T_S440_%s_N.png' % short)); nn.file_format = 'PNG'; nn.save()
    ao = _pixels(out['AO'])[..., 0]; r = _pixels(out['OUT_R'])[..., 0]; m = _pixels(out['OUT_M'])[..., 0]
    orm = _img('T_S440_%s_ORM' % short, px, True)
    arr = np.dstack((np.clip(ao * .85 + .15, 0, 1), np.clip(r, .03, 1), np.clip(m, 0, 1), np.ones_like(ao)))
    orm.pixels.foreach_set(arr.ravel().astype(np.float32))
    orm.filepath_raw = str(Path(tex_dir) / ('T_S440_%s_ORM.png' % short)); orm.file_format = 'PNG'; orm.save()
    stats = {'mean_metal': float(m.mean()), 'mean_rough': float(r.mean())}
    for k in ('OUT_BC', 'N', 'OUT_R', 'OUT_M', 'AO'):
        bpy.data.images.remove(out[k])
    bpy.data.images.remove(orm)
    final = image_material('MI_S440_' + short, {s: Path(tex_dir) / ('T_S440_%s_%s.png' % (short, s)) for s in ('BC', 'N', 'ORM')})
    procedural = [s.material for s in ob.material_slots]
    ob.data.materials.clear(); ob.data.materials.append(final)
    for p in ob.data.polygons:
        p.material_index = 0
    for pm in procedural:
        pm.use_fake_user = True   # retained in the .blend for re-baking
    return final, stats
