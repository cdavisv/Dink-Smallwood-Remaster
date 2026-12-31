"""Finish the village well after building the Stonebrook kit. Run in Blender."""
import json
from math import cos, sin, pi, tau, radians
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from cottage_finish import finish_lods

ROOT = TOOLS.parent
KIT = ROOT / 'Stonebrook'
NAME = 'SM_Well_Stone_PR'
STONE = 'MI_Struct_FieldBoulder'
OAK, ROPE, COPING = 1, 2, 3
IRON = (.06, 0., .08, .5)
HEMP = (.31, 0., .12, 1.)
WATER = (0., 0., 0., 0.)
SEAT = .915
PAIL = Vector((.245, -.674, SEAT))


def islands(bm):
    seen = set()
    for v in bm.verts:
        if v in seen:
            continue
        stack, part = [v], []
        while stack:
            p = stack.pop()
            if p not in seen:
                seen.add(p)
                part.append(p)
                stack.extend(e.other_vert(p) for e in p.link_edges)
        yield part


def prepare(obj, lod):
    """Keep the shingle frame, shaft, collision and all 46 masonry blocks."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    blocks, cuts, gears = [], [], []
    for shell in islands(bm):
        low = min(v.co.z for v in shell)
        high = max(v.co.z for v in shell)
        slot = shell[0].link_faces[0].material_index
        if slot == 0 and low > -.1 and high > .1:
            (cuts if low > .79 else blocks).append(shell)
        elif slot == ROPE or (slot == OAK and low > .88 and high < 1.61):
            gears.append(shell)
    if (len(blocks), len(cuts), len(gears)) != (46, 9, 11):
        raise ValueError('Unexpected base well geometry on '+obj.name)
    obj.data.materials.append(bpy.data.materials.get(STONE) or bpy.data.materials.new(STONE))
    # The back of each rock is almost entirely buried in the mortared core.
    # Thin those faces first. Keep the original UVs, grime and chipped outline.
    if lod == 0:
        stones = {v.index for part in blocks for v in part}
        body = bm.copy()
        bmesh.ops.delete(body, geom=[v for v in body.verts if v.index not in stones], context='VERTS')
        mesh = bpy.data.meshes.new('Wall')
        body.to_mesh(mesh)
        body.free()
        temp = bpy.data.objects.new('Wall', mesh)
        bpy.context.collection.objects.link(temp)
        for mat in obj.data.materials:
            mesh.materials.append(mat)
        group = temp.vertex_groups.new(name='Buried')
        group.add([v.index for v in mesh.vertices if v.co.xy.length < .78], 1., 'REPLACE')
        mod = temp.modifiers.new('Reduce inner faces', 'DECIMATE')
        mod.ratio = .70
        mod.vertex_group = group.name
        mod.vertex_group_factor = 5
        cuts.extend(blocks)
    bmesh.ops.delete(bm, geom=[v for part in cuts+gears for v in part], context='VERTS')
    if lod == 0:
        bm.from_mesh(temp.evaluated_get(bpy.context.evaluated_depsgraph_get()).data)
        bpy.data.objects.remove(temp, do_unlink=True)
        bpy.data.meshes.remove(mesh)
    return bm


class Well:
    def __init__(self, bm, level):
        self.bm = bm
        self.lod = level
        self.uv = bm.loops.layers.uv['UVMap']
        self.grime = bm.verts.layers.float_color['Grime']

    def pick(self, near, middle, far):
        return (near, middle, far)[self.lod]

    def vertex(self, co, paint):
        v = self.bm.verts.new(co)
        v[self.grime] = paint
        return v

    def face(self, verts, slot, uv=None, smooth=False):
        f = self.bm.faces.new(verts)
        f.material_index = slot
        f.smooth = smooth
        if uv is None:
            uv = [(v.co.x/2, v.co.y/2) for v in verts]
        for loop, value in zip(f.loops, uv):
            loop[self.uv].uv = value

    def sweep(self, path, radius, sides, paint=IRON, slot=OAK, row=.07):
        """Closed pipe with a transported section. Wrap the fibres along the line."""
        path = list(map(Vector, path))
        radii = radius if isinstance(radius, list) else [radius]*len(path)
        rings, axis = [], None
        u = 0.
        for i, p in enumerate(path):
            t = (path[min(i+1, len(path)-1)]-path[max(i-1, 0)]).normalized()
            if axis is None:
                axis = Vector((0,0,1)) if abs(t.z)<.95 else Vector((1,0,0))
            bitan = t.cross(axis).normalized()
            axis = bitan.cross(t)
            ring = [self.vertex(p + radii[i]*(axis*cos(tau*j/sides) + bitan*sin(tau*j/sides)), paint)
                    for j in range(sides)]
            if i:
                end = u + (p-path[i-1]).length
                last = rings[-1]
                for j in range(sides):
                    v0, v1 = j/sides, (j+1)/sides
                    corners = ((u,v0), (u,v1), (end,v1), (end,v0))
                    uv = [(v*.12, s/.44) if slot == ROPE else (s/2, row+.098*v) for s,v in corners]
                    self.face((last[j-1],last[j],ring[j],ring[j-1]), slot, uv, True)
            rings.append(ring)
            if i:
                u = end
        for ring in (rings[0][::-1], rings[-1]):
            self.face(ring, slot, [(.3+.031*cos(tau*k/sides), row+.031*sin(tau*k/sides))
                                   for k in range(sides)])

    def coping(self):
        # Nine tapered stones follow the shaft. Leave a continuous, flat bed
        # under the pail, away from the joints either side of -70 degrees.
        for i in range(9):
            angle = radians(-70 + i*40)
            h = SEAT if not i else SEAT+.009*sin(i*3.51)
            outline = [(.506,-17), (.551,-19), (.861,-19), (.932,-16), (.925,0),
                       (.93,15), (.878,19), (.56,19), (.504,16), (.50,0)]
            if self.lod:
                outline = [outline[j] for j in self.pick((), (0,1,3,4,5,7,8,9), (0,3,5,8))]
            layers = []
            for k in self.pick(range(3), range(3), (0,2)):
                ring = []
                for j,(radius,deg) in enumerate(outline):
                    chip = sin(i*5.14+j*2.3)
                    r = radius + chip*.008
                    a = radians(deg)
                    p = Vector((r*cos(a), r*sin(a)))
                    p = p.lerp(Vector((.705,0.)), (.036,0.,.087+.029*chip)[k])
                    x,y = p
                    z = (.791, h-.016+.004*chip, h+(.002*chip if i else 0.))[k]
                    paint = ((.84,.43,.22)[k], (.65,.38,.13)[k]+.12*chip, .17+.09*cos(i*3+j), 1.)
                    ring.append(self.vertex((x*cos(angle)-y*sin(angle),x*sin(angle)+y*cos(angle),z),paint))
                layers.append(ring)
            self.face(layers[0][::-1], COPING)
            self.face(layers[-1], COPING)
            for low, high in zip(layers, layers[1:]):
                u = i*.23
                for j in range(len(low)):
                    end = u+(low[j-1].co-low[j].co).length/2
                    vs = (low[j-1],low[j],high[j],high[j-1])
                    self.face(vs, COPING, [(s,v.co.z/2+i*.17) for s,v in zip((u,end,end,u),vs)])
                    u = end

    def windlass(self):
        wood = (.34,.06,.19,1.)
        lathe = self.pick(16,8,6)

        def axle(xs, radii, paint=IRON, height=1.50):
            self.sweep([(x,0,height) for x in xs], radii, lathe, paint, row=.16)

        axle([-.925,-.76,-.67,.67,.76,.925], [.063,.079,.083,.083,.079,.063], wood)
        for sign in (-1,1):
            for x,r in ((.72,.086),(.89,.075),(1.067,.078)):
                axle([sign*(x-.023),sign*(x+.023)],r)
        axle([-1.105,1.183],.037)
        self.sweep([(1.145,0,1.51),(1.145,0,1.235)], [.046,.031], self.pick(8,6,4))
        axle([1.11,1.38],.018,height=1.235)
        axle([1.173,1.196,1.331,1.366], [.025,.036,.034,.025], wood, 1.235)

        # A single line pays off the drum tangentially, dips under its
        # own weight and loops around the crown of the carrying handle.
        turns, samples = 12, self.pick(16,8,6)
        path = []
        if self.lod == 2:
            self.sweep([(-.135,0,1.50),(.195,0,1.50)],.102,10,HEMP,ROPE)
        for i in range(0 if self.lod < 2 else turns*samples, turns*samples+1):
            angle = .87+tau*i/samples
            path.append(Vector((-.12+.305*i/(turns*samples),-.093*sin(angle),1.5+.093*cos(angle))))
        start = path[-1]
        knot = PAIL+Vector((0,.023,.404))
        n = self.pick(12,7,4)
        for j in range(1,n+1):
            t = j/n
            path.append(start.lerp(knot,t)-Vector((0,0,.48*t*(1-t))))
        self.sweep(path,.0119,self.pick(6,4,4),HEMP,ROPE)
        n = self.pick(20,12,7)
        loop = [PAIL+Vector((.037*j/n-.009,.023*cos(3*pi*j/n),.404+.023*sin(3*pi*j/n)))
                for j in range(n+1)]
        loop.extend([PAIL+Vector((.034,-.025,.376)),PAIL+Vector((.048,-.013,.329))])
        self.sweep(loop,.011,self.pick(6,4,4),HEMP,ROPE)

    def bucket(self):
        count = self.pick(14,12,10)
        for i in range(count):
            jitter = sin(4.78*i)
            top = .275+.003*jitter
            tint = (.34+.18*jitter,.044,.19+.12*cos(i*4),1.)
            angle = tau*i/count
            half = pi/count-.003
            # Closed tapered staves, with end grain and a worn lip.
            profile = [(.113,0),(.13,0),(.16,top),(.143,top)]
            if not self.lod:
                profile[2:3] = [(.16,top-.006),(.156,top)]
            rows = []
            for a in (angle-half,angle+half):
                rows.append([self.vertex(PAIL+Vector((r*cos(a),r*sin(a),z)),tint) for r,z in profile])
            def uv(v):
                return (i*.194+v.co.z/2,.14*(i%6)+.065+(v.co.xy-PAIL.xy).length/2)
            for row in (rows[0],rows[1][::-1]):
                self.face(row,OAK,[uv(v) for v in row])
            for j in range(len(profile)):
                vs = (rows[0][j-1],rows[1][j-1],rows[1][j],rows[0][j])
                if profile[j][1] == profile[j-1][1]:
                    self.face(vs,OAK)
                else:
                    self.face(vs,OAK,[(uv(v)[0],.14*(i%6)+t) for v,t in zip(vs,(.025,.064,.064,.025))])
        self.sweep([PAIL+Vector((0,0,z)) for z in (.008,.218)], [.127,.141],count,WATER)
        for z in (.048,.225):
            r = .13+z*.03/.275
            rings = []
            for radius,h in ((r-.01,z-.014),(r+.005,z-.014),(r+.008,z+.014),(r-.01,z+.014)):
                rings.append([self.vertex(PAIL+Vector((radius*cos(tau*j/count),radius*sin(tau*j/count),h)),IRON)
                              for j in range(count)])
            for k in range(4):
                for j in range(count):
                    vs = (rings[k-1][j-1],rings[k-1][j],rings[k][j],rings[k][j-1])
                    self.face(vs,OAK,[(0,0),(.04,0),(.04,.016),(0,.016)],k%2==0)
            if not self.lod:
                for j in range(0,count,2):
                    axis = Vector((cos(tau*j/count),sin(tau*j/count),0))
                    self.sweep([PAIL+axis*(r+t)+Vector((0,0,z)) for t in (.004,.012)], [.009,.006],6)
        for sign in (-1,1):
            self.sweep([PAIL+Vector((sign*t,0,.225)) for t in (.145,.179)],.021,self.pick(10,7,5))
        n = self.pick(18,12,7)
        arch = [PAIL+Vector((.169*cos(pi*j/n),0,.225+.179*sin(pi*j/n))) for j in range(n+1)]
        self.sweep(arch,.009,self.pick(7,5,4))


def rebuild():
    bpy.ops.wm.open_mainfile(filepath=str(KIT/'Stonebrook.blend'), load_ui=False)
    levels = [bpy.data.objects[f'{NAME}_LOD{i}'] for i in range(3)]
    hulls = [o for o in bpy.data.objects if o.name.startswith('UCX_'+NAME+'_LOD0_')]
    if len(hulls) != 4:
        raise ValueError('Missing well collision')
    for i, obj in enumerate(levels):
        bm = prepare(obj,i)
        well = Well(bm,i)
        well.coping()
        well.windlass()
        well.bucket()
        bm.normal_update()
        if any(not e.is_contiguous for e in bm.edges):
            raise ValueError('Open or inverted face on '+obj.name)
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()
    stats = {}
    finish_lods(levels,stats,ROPE,.44,2.)
    bpy.context.view_layer.update()
    stats['bounds_min_m'] = [round(min(axis),3) for axis in zip(*levels[0].bound_box)]
    stats['bounds_max_m'] = [round(max(axis),3) for axis in zip(*levels[0].bound_box)]
    stats['dimensions_m'] = [round(v,3) for v in levels[0].dimensions]
    stats['materials'] = [mat.name for mat in levels[0].data.materials]
    stats['postprocess'] = 'tools/well_finish.py'
    stats['dresses'] = ('Fieldstone well with fitted coping, iron crank, wound hemp line, '
                        'hooped oak pail, shingle roof and lined shaft')
    stats['status'] = 'Finished from the Stonebrook master. See VillageWell.md for export and review.'
    stats['known_weaknesses'] = ('The lined shaft needs a terrain opening or SM_Well_ShaftCap_PR. '
                                'Water is opaque, the rope and crank are static, and tiled UVs overlap by design.')
    print('WELL', stats)
    bpy.ops.object.select_all(action='DESELECT')
    for o in levels + hulls:
        o.hide_viewport = False
        o.hide_set(False)
        o.select_set(True)
    bpy.context.view_layer.objects.active = levels[0]
    path = KIT/(NAME+'.fbx')
    bpy.ops.export_scene.fbx(filepath=str(path), use_selection=True, apply_unit_scale=True,
                             apply_scale_options='FBX_SCALE_ALL', axis_forward='Y', axis_up='Z',
                             use_triangles=True, use_tspace=True, mesh_smooth_type='EDGE', add_leaf_bones=False,
                             bake_anim=False, path_mode='STRIP', object_types={'MESH'}, colors_type='LINEAR')
    return stats


def describe(data, stats):
    for row in data if isinstance(data,list) else data.get('modules', []):
        if row['name'] == NAME:
            row.update(stats)
    if isinstance(data,list):
        return
    item = data['integration']['assets'][NAME]
    item['lod_triangles'] = [stats[f'lod{i}_triangles'] for i in range(3)]
    item['material_slots'] = stats['materials']
    for field in ('bounds_min_m','bounds_max_m'):
        item[field] = stats[field]


def save(path, data):
    end = '\n' if path.read_text().endswith('\n') else ''
    path.write_text(json.dumps(data,indent=1)+end)


if __name__ == '__main__':
    stats = rebuild()
    for path in (ROOT/'manifest.json', KIT/'modules.json', KIT/'manifest.json'):
        data = json.loads(path.read_text())
        describe(data,stats)
        if 'kits' in data:
            describe(data['kits']['Stonebrook'],stats)
        save(path,data)
