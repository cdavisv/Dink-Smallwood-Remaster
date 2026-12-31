"""Refit the three screen 439 Blender masters with stable door flags and retained collision.

Run with Blender after stonebrook_build.py. The pitched surface and hazelwork
come from village_thatch. Fire damage is in mesh space, before placement.
"""
from math import hypot, sin, cos
from pathlib import Path
import json
import sys

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from village_thatch import ROOT, FARM, HeightMap, Reed, describe, refit, save

# Ground plan of the three secondary fires in stonebrook_build.burning_hole.
FIRES = ((-7.4, -1.6, .95), (7.6, -2.2, .8), (-3., 1.4, .7))
BREAK = -9.5 + .36*19.


def opening(x, y):
    # Keep the crown whole over the front fire. Stop below the lower hazel rod.
    return hypot((x-1.9)/2.45, (y+2.8)/1.27)


# Each slab follows the path as it bends east from the open door. Measurements
# are centimetres right and out from the centre of the threshold. Keep the same
# stones through the fire, even though each Blender master sampled a new apron.
PAVING = 'MI_Struct_FieldBoulder'
FLAGS = (
    ((-84,55), (-73,46), (-6,46), (4,50), (9,78), (0,87), (-37,90), (-76,84), (-87,72)),
    ((8,50), (18,45), (81,47), (90,56), (86,86), (73,93), (15,88), (12,77)),
    ((-35,96), (-2,90), (21,93), (25,115), (18,132), (-29,135), (-38,123)),
    ((25,94), (75,97), (85,92), (98,100), (101,123), (86,133), (31,127)),
    ((-33,143), (12,136), (21,136), (33,167), (22,178), (-23,179), (-32,169)),
    ((26,132), (74,136), (88,143), (92,161), (80,177), (40,171), (35,161)),
    ((-19,186), (18,183), (42,190), (38,214), (30,225), (-11,221), (-21,207)),
    ((48,182), (68,181), (82,186), (88,205), (71,214), (45,210)),
)


def lay_flags(kit, obj):
    bm = kit.bm
    # The six original blocks are separate shells in slot zero. Never touch
    # the sill, the lowered earth skirt or the collision meshes.
    old = set()
    count = 0
    for v in bm.verts:
        if v in old or v.co.y > -5.02 or v.co.z > .2 or v.link_faces[0].material_index != 0:
            continue
        count += 1
        stack = [v]
        while stack:
            p = stack.pop()
            if p not in old:
                old.add(p)
                stack.extend(e.other_vert(p) for e in p.link_edges)
    if count != 6 or any(v.co.y > -4.88 or v.co.z > .12 for v in old):
        raise ValueError('Unexpected old paving on '+obj.name)
    bmesh.ops.delete(bm, geom=list(old), context='VERTS')
    slot = len(obj.data.materials)
    obj.data.materials.append(bpy.data.materials.get(PAVING) or bpy.data.materials.new(PAVING))

    def weather(v, dirt, moss, wear):
        if kit.burnt:
            # The dark earth and the fallen leaf are on the east side. Carry
            # ash out from the threshold, fading it towards the open track.
            x, y, _ = v.co
            ash = min(.96, max(.22, .82 + .29*(y+5.) + .16*(x-5.) + .10*sin(x*9+y*4)))
            dirt += (1.-dirt)*ash
            wear *= (1.-ash)**2
            moss = 0.
        v[kit.grime] = (dirt, moss, wear, 1.)

    for i, plan in enumerate(FLAGS):
        # Reverse the outward axis for Blender. Project the top in a different
        # part of the same rock map on each flag. Wrap its sides by edge length.
        points = [Vector((5.30+x*.01, -4.50-y*.01, 0)) for x,y in reversed(plan)]
        centre = sum(points, Vector()) / len(points)
        phase = i*3.73
        def corner(p, layer, j):
            # The underside sits in the dirt. A broken bevel below a shallow
            # worn crown catches the light without making a raised step.
            t = sin(phase+j*2.17)
            q = p.lerp(centre, (.04, 0., .073+.026*t)[layer])
            grade = .082 + (q.y+5.)*.020 + .004*cos(phase)
            q.z = (.002, grade-.016+.003*t, grade+.002*t)[layer]
            v = bm.verts.new(q)
            edge = min(1., abs(q.x-5.5)*1.2)
            weather(v, (.94,.45,.10+.05*t)[layer], (.84,.46,.13)[layer]*edge,
                    (.01,.18,.32+.18*cos(phase))[layer])
            return v

        def face(verts, uv=None):
            f = bm.faces.new(verts)
            f.material_index = slot
            if uv is None:
                uv = [(v.co.x/2 + .219*i, v.co.y/2 + .391*i) for v in verts]
            for loop, pair in zip(f.loops, uv):
                loop[kit.uv].uv = pair

        rings = [[corner(p,k,j) for j,p in enumerate(points)]
                 for k in ((0,1,2) if kit.lod < 2 else (0,2))]
        face(rings[0][::-1])
        for a, b in zip(rings, rings[1:]):
            u = i*.173
            for j in range(len(a)):
                end = u + (points[j]-points[j-1]).length/2
                verts = (a[j-1],a[j],b[j],b[j-1])
                face(verts, [(s,v.co.z/2+i*.13) for s,v in zip((u,end,end,u),verts)])
                u = end
        if kit.lod:
            face(rings[-1])
        else:
            middle = bm.verts.new(centre)
            middle.co.z = .079 + (centre.y+5.)*.020 + .004*cos(phase)
            weather(middle, .06, .01, .51+.18*cos(phase))
            for j,v in enumerate(rings[-1]):
                face((rings[-1][j-1],v,middle))


class Home(Reed):
    builder = 'tools/home_thatch.py'
    burning = burnt = False

    def prepare(self, obj):
        if self.lod:
            return
        # Thin only the dense, nearly planar panels. Leave the cut stones,
        # glazing, pegs, roof structure and every collision shape untouched.
        bm = self.bm
        dense = []
        seen = set()
        for v in bm.verts:
            if v in seen or v.link_faces[0].material_index not in (0, 1):
                continue
            stack, part = [v], []
            while stack:
                p = stack.pop()
                if p not in seen:
                    seen.add(p)
                    part.append(p.index)
                    stack.extend(e.other_vert(p) for e in p.link_edges)
            if len(part) >= 96:
                dense.extend(part)
        # Give the decimator just those shells. A weighted modifier on
        # the entire house can collapse the level ground skirt or the leads.
        panels = bm.copy()
        indices = set(dense)
        bmesh.ops.delete(panels, geom=[v for v in panels.verts if v.index not in indices], context='VERTS')
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.index in indices], context='VERTS')
        mesh = bpy.data.meshes.new('Panels')
        panels.to_mesh(mesh)
        panels.free()
        temp = bpy.data.objects.new('Panels', mesh)
        bpy.context.collection.objects.link(temp)
        for mat in obj.data.materials:
            mesh.materials.append(mat)
        mod = temp.modifiers.new('Panels', 'DECIMATE')
        mod.ratio = .39
        deps = bpy.context.evaluated_depsgraph_get()
        bm.from_mesh(temp.evaluated_get(deps).data)
        bpy.data.objects.remove(temp, do_unlink=True)
        bpy.data.meshes.remove(mesh)
        self.uv = bm.loops.layers.uv['UVMap']
        self.grime = bm.verts.layers.float_color['Grime']

    def strip(self, obj, roofs):
        self.prepare(obj)
        bm = self.bm
        # The fire leaves piles of black straw on the floor in the same slot.
        # The standing charred timbers of the ruin also reach the old comb.
        old = set()
        for f in bm.faces:
            z = f.calc_center_median().z
            if (f.material_index == 2 and z > 2) or (
                    not self.burnt and f.material_index == 1 and 6.5 < z < 7.26):
                old.update(f.verts)
        if not old or any(f.material_index not in (1, 2) for v in old for f in v.link_faces):
            raise ValueError('Roof is no longer separate')
        bmesh.ops.delete(bm, geom=list(old), context='VERTS')
        for f in bm.faces:
            if f.material_index == 2:
                for v in f.verts:
                    v[self.grime] = (.15, .04, 0, 0)
        if self.burnt:
            # The roof cut fills the broken ends in mesh order. Defer the
            # change in vertex count until the last cap is in place.
            self.house = obj
        else:
            lay_flags(self, obj)
        self.base = set(bm.verts)

    def shell(self, *args):
        super().shell(*args)
        if self.burnt:
            self.collapse()
            lay_flags(self, self.house)
        for v in self.bm.verts:
            if v in self.base or v.link_faces[0].material_index != 2:
                continue
            x, y, z = v.co
            noise = .11*sin(7*x+2*y) + .08*cos(11*y-3*x) + .066*sin(14*z)
            depth = .30*max(0, 1.35-hypot(x+4.45, y))
            if self.burning:
                depth = max(depth, 1.04-1.15*(opening(x,y)-1.)+noise,
                            *(1.28-hypot(x-p,y-q)/r+noise for p,q,r in FIRES))
            elif self.burnt:
                depth = max(depth, .27+noise*.66, 1.35+(x-BREAK)/2.6+noise)
            v[self.grime] = (.15, .04, 0, 1.-min(1.,depth))

    def cover(self, rings, lengths, first, world):
        if not (self.burning or self.burnt):
            return super().cover(rings, lengths, first, world)
        # Fold the roof back under itself so the fire can expose the thickness
        # of the bundles. Match top and bottom samples at each broken edge.
        bm = self.bm
        start = rings[first][1]
        inner = {}
        first_inner = first+1
        for row, slope in rings[first_inner:]:
            for v in row:
                x,y,z = v.co
                inner[v] = bm.verts.new((x,y,z-.51+.032*sin(8*x+5*y)))
        boundary = {}
        for k, ((lo,low),(hi,high)) in enumerate(zip(rings,rings[1:])):
            for i in range(len(lo)):
                j = (i+1)%len(lo)
                u,v = lengths[i]/2, lengths[i+1]/2
                s,t = (low-start)/2, (high-start)/2
                uv = ((u,s),(v,s),(v,t),(u,t))
                quad = (lo[i],lo[j],hi[j],hi[i])
                if k >= first_inner and self.burning:
                    x,y,_ = sum((p.co for p in quad), Vector())/4
                    if y < -1.62 and opening(x,y) < 1.:
                        for a,b in zip(quad,quad[1:]+quad[:1]):
                            if (b,a) in boundary:
                                del boundary[b,a]
                            else:
                                boundary[a,b] = None
                        continue
                self.face(quad, uv)
                if k >= first_inner:
                    self.face([inner[p] for p in reversed(quad)], uv[::-1])
        bottom = rings[0][0]
        high = rings[first_inner][0]
        for i, a in enumerate(bottom):
            j = (i+1)%len(bottom)
            u,v = lengths[i]/2, lengths[i+1]/2
            self.face((bottom[j],a,inner[high[i]],inner[high[j]]), ((v,0),(u,0),(u,.39),(v,.39)))
        cap = rings[-1][0]
        for row, sign in ((cap,1), ([inner[p] for p in cap],-1)):
            centre = bm.verts.new((0,0,sum(v.co.z for v in row)/len(row)+.025))
            for i, p in enumerate(row):
                tri = (row[i-1],p,centre)[::sign]
                self.face(tri, [(v.co.x/2,v.co.y/2) for v in tri])
        # Uneven split bundles lean into the opening. Each tip ring joins
        # the upper and lower faces with a strip of dark exposed end grain.
        tips = {}
        for a,b in boundary:
            x,y,z = a.co
            inward = Vector((1.9-x,-2.8-y,0)).normalized()
            offset = .065*sin(18*x-11*y)
            a.co += inward*offset
            inner[a].co -= inward*offset
            tips[a] = bm.verts.new(a.co+inward*(.15+.13*cos(21*y+13*x))-Vector((0,0,.24)))
        for a,b in boundary:
            w = (a.co-b.co).length/2
            uv = ((0,0),(w,0),(w,.16),(0,.16))
            self.face((a,b,tips[b],tips[a]),uv)
            self.face((tips[a],tips[b],inner[b],inner[a]),uv)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_edges], context='VERTS')
        # Retain every sample at the fire, the rolled edge and the crest.
        # The dark inside of the slope needs only a few broad courses.
        mapping = {}
        for k,(row,_) in enumerate(rings[first_inner:-1]):
            if k % 4 == 0:
                keep = row
            else:
                for a,b in zip(row,keep):
                    if a.is_valid and b.is_valid and a not in tips and b not in tips:
                        if not self.burning or a.co.y > -.6 or abs(a.co.x-1.9) > 3.25:
                            mapping[inner[a]] = inner[b]
        bmesh.ops.weld_verts(bm, targetmap=mapping)

    def collapse(self):
        # Cut the roof and every hazel rod together. Vary the front along
        # the slope, carrying nearby knots with it so no ties float in air.
        bm = self.bm
        # BMesh bisects in input order. An unordered set can change which
        # corner receives the minimum relief on a thin cap after triangulation.
        verts = [v for v in bm.verts if v not in self.base]
        edges = [e for e in bm.edges if e.verts[0] not in self.base]
        faces = [f for f in bm.faces if f.verts[0] not in self.base]
        cut = bmesh.ops.bisect_plane(bm, geom=verts+edges+faces, dist=1e-5,
                                     plane_co=(BREAK,0,0), plane_no=(1,0,0), clear_outer=True)
        ends = [e for e in cut['geom_cut'] if isinstance(e,bmesh.types.BMEdge) and e.is_boundary]
        caps = bmesh.ops.holes_fill(bm, edges=ends)['faces']
        if not caps:
            raise ValueError('Missing roof break')
        for f in caps:
            for loop in f.loops:
                _,y,z = loop.vert.co
                loop[self.uv].uv = (y/2,z/2)
        bmesh.ops.triangulate(bm, faces=caps)
        for v in set(bm.verts)-self.base:
            x,y,z = v.co
            strength = max(0,1+(x-BREAK)/1.3)
            v.co.x += strength*(.25*sin(3*y+1.4*z)+.14*cos(8*y-z)+.09*sin(14*z+4*y))
            v.co.z -= strength*(.14+.06*cos(7*y))


class Burning(Home):
    burning = True


class Burnt(Home):
    burnt = True


if __name__ == '__main__':
    folder = ROOT/'Stonebrook'
    height = HeightMap(FARM/'Textures/T_S440_Thatch_H.png', -.04, .08, blur_px=6)
    stats = {}
    for suffix, roof, hulls in (('',Home,5), ('_Burning',Burning,5), ('_Burnt',Burnt,4)):
        bpy.ops.wm.open_mainfile(filepath=str(folder/('Stonebrook'+suffix+'.blend')),load_ui=False)
        name = 'SM_Cottage_Stonebrook_PR'+suffix
        stats[name] = refit(folder, name, [(18.,9.)], height, reed_class=roof, collisions=hulls)
        stats[name]['materials'] = [m.name for m in bpy.data.objects[name+'_LOD0'].data.materials]
        if stats[name]['bounds_min_m'][2] == 0.:
            stats[name]['bounds_min_m'][2] = 0.  # Normalize rounded negative zero.
    # Base manifests still describe the original stepped pitches.
    stats['SM_Cottage_Stonebrook_PR']['dresses'] = (
        'Long fieldstone cottage with 18 × 9 m walls, stone quoins and exposed rafter tails. '
        'Four shuttered windows face the road, three face the yard and one sits at each end. '
        'Rolled straw eaves and crossed hazel bindings wrap the hipped roof. '
        'The stone chimney comes through the west hip.')
    stats['SM_Cottage_Stonebrook_PR_Burning']['dresses'] = (
        'An opening in the front pitch exposes ember-covered timbers. Blackened bundles curl in '
        'from the rim below the intact crown. Three smaller fires darken the other slopes. '
        'The game places all four fire effects.')
    def update(data):
        entries = stats
        if not isinstance(data, list):
            art = data['integration']
            art['materials'].setdefault(PAVING, {'existing':True, 'folder':'/Game/Dink/Photoreal/Structures'})
            entries = {k:v for k,v in stats.items() if k in art['assets']}
            for key, entry in entries.items():
                art['assets'][key]['material_slots'] = entry['materials']
        describe(data, entries)

    for leaf in ('modules.json','modules_burning.json','modules_burnt.json','manifest.json'):
        path = folder/leaf
        data = json.loads(path.read_text())
        update(data)
        save(path,data)
    index = ROOT/'manifest.json'
    master = json.loads(index.read_text())
    # The combined index predates the separate vision 1 kit.
    for catalog in (master['kits']['Stonebrook'],master):
        update(catalog)
    save(index,master)
