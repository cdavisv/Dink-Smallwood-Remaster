"""Refit the village roofs on the existing Stonebrook and Misc Blender masters.

Run blender -b --factory-startup --python-exit-code 1 -P village_thatch.py
after generating the base kits. Only the three named FBXs and their catalog
records change. All lengths are metres in the original, unscaled mesh space.
"""
from math import cos, sin, pi, hypot, tan, radians
from pathlib import Path
import json
import sys

import bmesh
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
FARM = ROOT.parents[1] / 'Stonebrook440'
sys.path.insert(0, str(FARM))
from house440 import HeightMap, House
sys.path.insert(0, str(ROOT/'tools'))
from cottage_finish import finish_lods

# Footprints and storey origins from stonebrook_build.cottage and misc_build.l_shape.
# The wing runs across the main pitch. The pentice stops inside the upper walls.
HOUSES = {
    'Stonebrook': {'Small': [(7., 5.5)], 'Large': [(10., 6.5)]},
    'Misc': {'LShape': [(6.6, 6., -1.2, 1.4, 0., False, True),
                        (4.9, 4.3, -1.2, 1.4, 3.1), (5.6, 4.4, 2.3, -2.6, 0., True)]},
}
STRAW = 'MI_S440_Thatch'


def strip_roof(bm, roofs):
    # The separate black oak flue sits above the hazel lattice on each chimney.
    bands = [3.18 + (r[1]/2 + .5)*tan(radians(38)) + (r[4] if len(r)>4 else 0)
             for r in roofs if len(r)<7]
    old = set()
    for face in bm.faces:
        if face.material_index == 2:
            old.update(face.verts)
        elif face.material_index == 1 and any(z-.57 < face.calc_center_median().z < z+.18 for z in bands):
            old.update(face.verts)
    if not old or any(f.material_index not in (1, 2) for v in old for f in v.link_faces):
        raise ValueError('Roof no longer isolated from masonry')
    bmesh.ops.delete(bm, geom=list(old), context='VERTS')


class Reed:
    builder = 'tools/village_thatch.py'

    def strip(self, obj, roofs):
        strip_roof(self.bm, roofs)

    def __init__(self, bm, lod, height):
        self.bm = bm
        self.uv = bm.loops.layers.uv['UVMap']
        self.grime = bm.verts.layers.float_color['Grime']
        self.lod = lod
        self.height = height

    def face(self, points, coords, slot=2):
        f = self.bm.faces.new(points)
        f.material_index = slot
        f.smooth = True
        for loop, uv in zip(f.loops, coords):
            loop[self.uv].uv = uv
            loop.vert[self.grime] = (.15, .04, 0, 1)

    def bind(self, path, radius):
        """Bend hazel rods around the cut crown in closed loops."""
        rings = []
        sides = 5
        for i, p in enumerate(path):
            tangent = (path[(i+1) % len(path)] - path[i-1]).normalized()
            across = tangent.cross(Vector((0, 0, 1))).normalized()
            up = across.cross(tangent)
            rings.append([self.bm.verts.new(p + radius*(cos(j*2*pi/sides)*across + sin(j*2*pi/sides)*up))
                          for j in range(sides)])
        u = 0.
        for i, b in enumerate(rings):
            a = rings[i-1]
            end = u + (path[i] - path[i-1]).length / 2
            for j in range(sides):
                v = j*.01
                self.face((b[j-1], b[j], a[j], a[j-1]), ((u,v), (u,v+.01), (end,v+.01), (end,v)), 1)
            u = end

    def shell(self, width, depth, cx=0., cy=0., floor=0., turn=False, pentice=False):
        a, b = width/2+.47, depth/2+.47
        radius = min(1.18, b*.37)
        rise = (b+.03)*tan(radians(38))-.14
        pitch = 3.39 + floor
        spacing = (.25, .36, .55)[self.lod]
        # The three short pitches on the L house share a 60k face budget.
        # Keep samples on the rolled profile and remove excess loops from
        # the short slopes. The chimney and ridge silhouettes stay intact.
        compact = width < 7. and self.lod == 0
        if compact:
            spacing = .34
        elif width >= 18 and not self.lod:
            spacing = .32
        counts = (max(3, round((a-radius)/spacing)), max(4, round(2*(b-radius)/spacing)),
                  5 if compact else (7, 5, 3)[self.lod])
        def shape(t, offset=0.):
            run = (b-.18)*t
            r = radius*(1-t) + .14*t + .32*sin(t*pi)
            return House.ring(0., 0., a-run+offset, b-run+offset, r+offset, counts)

        # U measures the entire drip line. Put the single UV seam at the rear.
        pts, _ = shape(0.)
        lengths = [0.]
        for p, q in zip(pts, pts[1:]+pts[:1]):
            lengths.append(lengths[-1] + hypot(p[0]-q[0], p[1]-q[1]))
        total = lengths[-1]
        def world(x, y, z):
            # Half turn puts House.ring's first bundle on the back wall.
            return Vector((cx+y, cy-x, z) if turn else (cx-x, cy-y, z))

        # Underside, rolled edge, then the crowned slope. Leave headroom at
        # the doorway and let the bottom of the roll shelter the rafter tails.
        rows = [(0., -.68, -.46), (0., -.38, -.48), (0., -.08, -.47)]
        for j in range(1, (6, 5, 4)[self.lod]):
            angle = pi*(j/(6, 5, 4)[self.lod] - .5)
            rows.append((0., .222*cos(angle), .237*(sin(angle)-1)))
        if pentice:
            n = (6,5,4)[self.lod]
            phases = [.5*i/n for i in range(n+1)]
        else:
            n = 9 if compact else (13, 9, 6)[self.lod]
            phases = [.615*i/n for i in range(n)] + [.615,.655,.68,.707,.735,.79,.845,.91,.965,1.]
        # A steeper lip on the long home falls across the grazing sun's
        # shadow terminator, leaving hard islands of shade on the rear pitch.
        exponent = 1.08 if width >= 18 else 1.33
        rows.extend((t,0.,rise*(1-(1-t)**exponent)) for t in phases)
        slope = 0.
        prev = None
        rings = []
        bands = []
        for t, offset, dz in rows:
            pts, normals = shape(t, offset)
            if prev is not None:
                slope += hypot(pts[0][1]-prev[0], dz-prev[1])
            prev = (pts[0][1], dz)
            row = []
            for i, ((x,y),(nx,ny)) in enumerate(zip(pts, normals)):
                u = lengths[i]
                angle = 2*pi*u/total
                # Broad hollows break up long eaves. Narrower corrugations follow
                # the same bundles from the lip all the way to the comb.
                h = (.041*sin(5*angle+.8) + .026*sin(9*angle+.65*slope)
                     + .011*cos(18*angle+1.3*slope) + .013*sin(39*angle))
                h += self.height(u/2, slope/2)*.68
                h *= 1-.91*t*t
                edge = .065*abs(sin(round(total/1.46)*angle*.5))
                scallop = edge * max(0., 1-abs(t-.671)/.07)
                saddle = .105*min(1., max(0., (t-.655)/.025))
                shift = .62*h - scallop + .52*saddle
                z = pitch+dz+h+saddle+scallop
                row.append(self.bm.verts.new(world(x+nx*shift,y+ny*shift,z)))
            if t == .79:
                middle = row[::3]
            if t in (.735, .845) and self.lod < 2:
                bands.append([v.co.copy()+Vector((0,0,.019)) for v in row[::3]])
            rings.append((row,slope))
        for ribbon in bands:
            self.bind(ribbon, .021)
        if bands and self.lod == 0:
            # Crossed split hazel above the two continuous rods. Sample the
            # intermediate row so the spars follow the hips at either end.
            bottom, top = bands
            for direction in (0, 1):
                path = []
                for i, centre in enumerate(middle):
                    rail = top if (i//2+direction)%2 else bottom
                    if i%2:
                        path.append(centre.co+Vector((0,0,.046+.012*direction)))
                    else:
                        path.append(rail[i]+Vector((0,0,.009)))
                self.bind(path, .012)
        self.cover(rings, lengths, len(rows)-len(phases), world)

    def cover(self, rings, lengths, first, world):
        start = rings[first][1]
        for (lo, low), (hi, high) in zip(rings, rings[1:]):
            for i in range(len(lo)):
                j = (i+1)%len(lo)
                u, v = lengths[i]/2, lengths[i+1]/2
                s, t = (low-start)/2, (high-start)/2
                self.face((lo[i],lo[j],hi[j],hi[i]), ((u,s),(v,s),(v,t),(u,t)))
        for row, sign in ((rings[0][0],-1), (rings[-1][0],1)):
            centre = self.bm.verts.new(world(0, 0, sum(p.co.z for p in row)/len(row)+sign*.025))
            for i, p in enumerate(row):
                tri = (row[i-1],p,centre)[::sign]
                self.face(tri, [(v.co.x/2, v.co.y/2) for v in tri])


def refit(directory, name, roofs, height, *, reed_class=Reed, collisions=None):
    if collisions is None:
        collisions = 8 if 'LShape' in name else 3
    levels = [bpy.data.objects[f'{name}_LOD{i}'] for i in range(3)]
    hulls = [o for o in bpy.data.objects if o.name.startswith('UCX_'+name+'_LOD0_')]
    if len(hulls) != collisions:
        raise ValueError(name+' collision')
    stats = {}
    for lod, obj in enumerate(levels):
        mesh = obj.data
        if mesh.materials[2].name != 'MI_Struct_Thatch':
            raise ValueError(name+' slot order')
        bm = bmesh.new()
        bm.from_mesh(mesh)
        reed = reed_class(bm, lod, height)
        reed.strip(obj, roofs)
        for footprint in roofs:
            reed.shell(*footprint)
        bm.normal_update()
        if any(not e.is_manifold or not e.is_contiguous for f in bm.faces
               if f.material_index == 2 for e in f.edges):
            raise ValueError('Open or inverted thatch at '+obj.name)
        if not lod and any(e.is_boundary for e in bm.edges):
            raise ValueError('Open edge at '+name)
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
    finish_lods(levels, stats, 2, 2., 2.)
    bpy.context.view_layer.update()
    stats['bounds_min_m'] = [round(min(axis),3) for axis in zip(*levels[0].bound_box)]
    stats['bounds_max_m'] = [round(max(axis),3) for axis in zip(*levels[0].bound_box)]
    stats['dimensions_m'] = [round(v,3) for v in levels[0].dimensions]
    stats['roof_finish'] = reed_class.builder
    stats['slot_override'] = {'MI_Struct_Thatch': STRAW}
    bpy.ops.object.select_all(action='DESELECT')
    for o in levels + hulls:
        o.hide_viewport = False
        o.hide_set(False)
        o.select_set(True)
    bpy.context.view_layer.objects.active = levels[0]
    path = directory/(name+'.fbx')
    bpy.ops.export_scene.fbx(filepath=str(path), use_selection=True, apply_unit_scale=True,
                             apply_scale_options='FBX_SCALE_ALL', axis_forward='Y', axis_up='Z',
                             use_triangles=True, use_tspace=True, mesh_smooth_type='EDGE', add_leaf_bones=False,
                             bake_anim=False, path_mode='STRIP', object_types={'MESH'}, colors_type='LINEAR')
    print('THATCH',name,stats)
    return stats


def describe(data, stats):
    for row in (data if isinstance(data,list) else data.get('modules', [])):
        if row['name'] in stats:
            row.update(stats[row['name']])
    if isinstance(data,list):
        return
    integration = data['integration']
    integration['materials'][STRAW] = {'existing':True, 'folder':'/Game/Dink/Materials/Stonebrook440'}
    for name, meta in stats.items():
        item = integration['assets'][name]
        item['lod_triangles'] = [meta[f'lod{i}_triangles'] for i in range(3)]
        for field in ('bounds_min_m','bounds_max_m','slot_override'):
            item[field] = meta[field]


def save(path, data):
    end = '\n' if path.read_text().endswith('\n') else ''
    path.write_text(json.dumps(data,indent=1)+end)


if __name__ == '__main__':
    index = ROOT/'manifest.json'
    master = json.loads(index.read_text())
    height = HeightMap(FARM/'Textures/T_S440_Thatch_H.png', -.04, .08, blur_px=6)
    for kit, houses in HOUSES.items():
        folder = ROOT/kit
        bpy.ops.wm.open_mainfile(filepath=str(folder/(kit+'.blend')), load_ui=False)
        stats = {'SM_Cottage_Thatched_'+family+'_PR':
                 refit(folder,'SM_Cottage_Thatched_'+family+'_PR',roofs,height)
                 for family, roofs in houses.items()}
        for path in (folder/'modules.json', folder/'manifest.json'):
            data = json.loads(path.read_text())
            describe(data,stats)
            save(path,data)
        describe(master['kits'][kit],stats)
        describe(master,stats)
    save(index,master)
