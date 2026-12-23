"""Seth: close-up corrections on the assembled, grown file (after seth_build.py, before export_char.py). 23 Dec 2026.

    blender -b -t 4 <Characters>/NPC/Seth/SK_Seth_Photoreal.blend --python seth_refine.py [-- nosave]

On every LOD, the same way:
  - the zigzag lace ribbon on each bracer goes (at his size it read as a gold zigzag trim; the 1997 forearms are plain);
  - the lower eyelash cards go (grown 1.8 times they hung under the lid as a few fat black spikes);
  - the eyeballs turn a little outward and up: the irises sat towards the nose in the lid opening (cross-eyed up close);
  - the open edges of jerkin and mail shirt (necklines, armholes, hem) are smoothed along their length: the cut left
    a saw-tooth edge that showed as a torn collar and a ragged hem.
Runs once (Armature property `seth_refine`); assemble and seth_build.py again before a second run."""
import bpy, bmesh, sys, math
from collections import defaultdict
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
EYE_OUT, EYE_UP = math.radians(7.0), math.radians(5.0)
LASH_SPLIT = -0.0068          # lash cards whose centre lies lower than this under the eyeball centre are the lower lashes (m)
# open edges to smooth: name, test on the loop's bounding box (lo, hi), passes at LOD0
def is_jerkin_neck(lo, hi): return hi.z > 1.50 and lo.z < 1.36 and hi.x - lo.x > .2
def is_shirt_neck(lo, hi): return lo.z > 1.44 and hi.z > 1.51 and hi.x - lo.x < .22 and hi.x - lo.x > .12
def is_hem(lo, hi): return .85 < lo.z and hi.z < .93 and hi.x - lo.x > .3
def is_armhole(lo, hi): return lo.z > 1.29 and hi.z < 1.50 and hi.x - lo.x < .03 and abs(lo.x) > .15
EDGES = (('jerkin neck', is_jerkin_neck, 5), ('shirt neck', is_shirt_neck, 6), ('hem', is_hem, 5), ('armhole', is_armhole, 3))

arm = bpy.data.objects['Armature']
if arm.get('seth_refine'):
    raise SystemExit('seth_refine: this file is already refined; assemble and run seth_build.py again first')
if not arm.get('seth_head_scale'):
    raise SystemExit('seth_refine: run seth_build.py first')
lods = sorted((o for o in bpy.data.objects if o.type == 'MESH' and '_LOD' in o.name), key=lambda o: o.name)
assert len(lods) == 4, [o.name for o in lods]


def components(faces):
    seen = set()
    for f0 in faces:
        if f0 in seen:
            continue
        comp = []; stack = [f0]; seen.add(f0)
        while stack:
            f = stack.pop(); comp.append(f)
            for e in f.edges:
                for g in e.link_faces:
                    if g not in seen and g.material_index == f0.material_index:
                        seen.add(g); stack.append(g)
        yield comp


for level, o in enumerate(lods):
    me = o.data
    slot = {m.name.split('_PR_')[-1]: i for i, m in enumerate(me.materials)}
    bm = bmesh.new(); bm.from_mesh(me); uv = bm.loops.layers.uv.active
    count = defaultdict(int)
    # ---- bracer lace
    doomed = []
    for comp in components([f for f in bm.faces if f.material_index == slot['Gear']]):
        vs = {v for f in comp for v in f.verts}
        if len(vs) > 80 or min(l[uv].uv.x for f in comp for l in f.loops) < .985:
            continue
        if all(.40 < abs(v.co.x) < .52 and 1.04 < v.co.z < 1.17 for v in vs):
            doomed += comp; count['lace pieces'] += 1
    assert count['lace pieces'] == 2, (o.name, count['lace pieces'])
    # ---- eyes: centre of each ball, lower lashes, gaze
    for sgn in (1, -1):
        faces = [f for f in bm.faces if f.material_index == slot['Eyes'] and f.calc_center_median().x * sgn > 0]
        vs = {v for f in faces for v in f.verts}
        lo = Vector((min(v.co.x for v in vs), min(v.co.y for v in vs), min(v.co.z for v in vs)))
        hi = Vector((max(v.co.x for v in vs), max(v.co.y for v in vs), max(v.co.z for v in vs)))
        ctr = (lo + hi) * .5
        for f in bm.faces:
            if f.material_index != slot['Hair']:
                continue
            c = f.calc_center_median()
            if c.x * sgn <= 0 or max(l[uv].uv.y for l in f.loops) > .26 or sum(l[uv].uv.x for l in f.loops) / len(f.loops) < .5:
                continue
            if c.z - ctr.z < LASH_SPLIT:
                doomed.append(f); count['lower lash faces'] += 1
        turn = Matrix.Rotation(sgn * EYE_OUT, 4, 'Z') @ Matrix.Rotation(-EYE_UP, 4, 'X')
        for v in vs:
            v.co = ctr + turn @ (v.co - ctr)
    bmesh.ops.delete(bm, geom=list(set(doomed)), context='FACES')
    # ---- open cloth edges
    adj = defaultdict(list)
    for e in bm.edges:
        if e.is_boundary and e.link_faces[0].material_index == slot['Outfit']:
            a, b = e.verts; adj[a].append(b); adj[b].append(a)
    seen = set()
    for start in list(adj):
        if start in seen:
            continue
        loop = []; stack = [start]
        while stack:
            v = stack.pop()
            if v in seen:
                continue
            seen.add(v); loop.append(v); stack += adj[v]
        lo = Vector((min(v.co.x for v in loop), min(v.co.y for v in loop), min(v.co.z for v in loop)))
        hi = Vector((max(v.co.x for v in loop), max(v.co.y for v in loop), max(v.co.z for v in loop)))
        for name, test, passes in EDGES:
            if not test(lo, hi):
                continue
            passes = max(1, round(passes * (len(loop) / 150) ** .5)) if level else passes
            moved = {v: v.co.copy() for v in loop}
            for _ in range(passes):
                new = {}
                for v in loop:
                    if len(adj[v]) != 2:
                        continue
                    new[v] = v.co * .5 + (adj[v][0].co + adj[v][1].co) * .25
                for v, p in new.items():
                    v.co = p
            # the first ring of cloth behind the edge follows by half, so the border faces do not fold
            ring = defaultdict(lambda: Vector())
            ring_n = defaultdict(int)
            inloop = set(loop)
            for v in loop:
                d = v.co - moved[v]
                for e in v.link_edges:
                    w = e.other_vert(v)
                    if w not in inloop:
                        ring[w] += d; ring_n[w] += 1
            for w, d in ring.items():
                w.co += d / ring_n[w] * .5
            count[name] += 1
            break
    bm.to_mesh(me); bm.free(); me.update()
    print('SETH REFINE', o.name, dict(count), 'faces', len(me.polygons))
    assert count['jerkin neck'] == 1 and count['shirt neck'] == 1 and count['hem'] == 1 and count['armhole'] == 2, dict(count)
arm['seth_refine'] = 1
if 'nosave' not in argv:
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_mainfile(compress=True, relative_remap=True)
    print('SETH REFINE saved')
