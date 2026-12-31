"""Finish the 449 save point in Blender, using the original bake and collision hull."""
from math import cos, pi, sin, tau
from pathlib import Path
import json

import bpy
import bmesh
from mathutils import Vector

KIT = Path(__file__).resolve().parents[1]
ROOT = KIT/'save_machine/Save_Machine'
NAME = 'SM_Save_Machine_PR'
# Vertex R = emissive inlay, G = metal, B = brass, A = tone.
STONE = (0.,0.,0.,.88)
IRON = (0.,.87,.04,.51)
GOLD = (0.,.78,.97,.87)
INLAY = (1.,.82,.17,.60)
OAK = (0.,0.,0.,1.)


def turn(a,x,y,z):
    return (cos(a)*x-sin(a)*y,sin(a)*x+cos(a)*y,z)


class Machine:
    def __init__(self,level):
        self.lod = level
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new('UVMap')
        self.mask = self.bm.verts.layers.float_color.new('Inlay')

    def vertex(self,co,paint):
        v = self.bm.verts.new(co)
        v[self.mask] = paint
        return v

    def face(self,verts,uv,smooth=False):
        f = self.bm.faces.new(verts)
        f.smooth = smooth
        for loop,xy in zip(f.loops,uv):
            loop[self.uv].uv = xy

    def lathe(self,profile,count):
        # Closed profile. Wrap a continuous strip through the middle of
        # the stone island on the original sheet, leaving a mip gutter.
        rings = []
        for r,z,paint in profile:
            rings.append([self.vertex(turn(tau*i/count,r,0,z),paint) for i in range(count)])
        for k,row in enumerate(rings):
            for i in range(count):
                vs = (rings[k-1][i-1],rings[k-1][i],row[i],row[i-1])
                u = .057+.217*i/count
                v = .105+.016*(k%4)
                self.face(vs,((u,v),(u+.217/count,v),(u+.217/count,v+.016),(u,v+.016)),
                          abs(profile[k][1]-profile[k-1][1])>.001)

    def join(self,rows,wood=False):
        # Ends have separate charts. The four long faces of every spoke
        # run with the grain of the same board irrespective of rotation.
        n = len(rows[0])
        for k in range(1,len(rows)):
            for j in range(n):
                corners = (rows[k-1][j-1],rows[k-1][j],rows[k][j],rows[k][j-1])
                if wood:
                    u,v,du,dv = .109,.780,.083,.015
                else:
                    u,v,du,dv = .048+.2*(k-1)/len(rows),.12+.014*(j%4),.2/len(rows),.014
                self.face(corners,((u,v),(u,v+dv),(u+du,v+dv),(u+du,v)))
        for row in (rows[0][::-1],rows[-1]):
            self.face(row,[(.15+.028*cos(tau*i/n),.156+.028*sin(tau*i/n)) for i in range(n)])

    def spoke(self,a):
        def beam(start,end,w,h,paint):
            b = .013
            section = [(-w+b,-h),(w-b,-h),(w,-h+b),(w,h-b),
                       (w-b,h),(-w+b,h),(-w,h-b),(-w,-h+b)]
            if self.lod:
                section = [(-w,-h),(w,-h),(w,h),(-w,h)]
            self.join([[self.vertex(turn(a,x,y,.132+z),paint) for y,z in section]
                       for x in (start,end)],paint==OAK)
        beam(.835,1.474,.072,.067,OAK)
        if self.lod<2:
            beam(1.345,1.411,.079,.075,IRON)
        if not self.lod:
            self.join([[self.vertex(turn(a,1.378+r*cos(tau*i/6),r*sin(tau*i/6),z),GOLD)
                        for i in range(6)] for r,z in ((.027,.205),(.019,.223))])

    def bow(self,a):
        # Bent iron strap with a turned-under end. A recessed hot edge
        # follows the inside curve, bounded by two cooler bronze arrises.
        path = [(.158,.872),(.19,.890),(.27,.901),(.385,.885),(.48,.809),
                (.556,.687),(.62,.541),(.68,.433),(.757,.361),(.862,.332),
                (.967,.354),(1.054,.419),(1.09,.525),(1.068,.631),(.998,.702),
                (.902,.721),(.83,.681),(.804,.605),(.847,.548),(.911,.553)]
        if self.lod==1:
            path = [path[j] for j in (0,2,4,6,8,9,10,11,12,13,14,15,16,17,18,19)]
        elif self.lod==2:
            path = [path[j] for j in (0,2,4,7,9,10,12,13,15,17,19)]
        else:
            # Round the silhouette of the return and its lip at arm's length.
            path.insert(12,(1.082,.468))
            path.insert(14,(1.086,.58))
            path.insert(18,(.861,.709))
        path = list(map(Vector,path))
        rows = []
        for i,p in enumerate(path):
            t = (path[min(i+1,len(path)-1)]-path[max(i-1,0)]).normalized()
            across = Vector((-t.y,t.x))
            h = .052 if i<len(path)*.73 else .038
            w = .117-.052*i/(len(path)-1)
            shape = [(-w+.018,-h,INLAY),(w-.018,-h,INLAY),(w,-h+.013,GOLD),(w,h-.012,IRON),
                     (w-.012,h,IRON),(-w+.012,h,IRON),(-w,h-.012,IRON),(-w,-h+.013,GOLD)]
            if self.lod:
                # Retain a narrow return beside the red face. Interpolating
                # across the whole side of the strap makes it light up at distance.
                shape = [(-w+.018,-h,INLAY),(w-.018,-h,INLAY),(w,-h+.013,GOLD),
                         (w,h,IRON),(-w,h,IRON),(-w,-h+.013,GOLD)]
            row = []
            for y,offset,paint in shape:
                r,z = p+offset*across
                row.append(self.vertex(turn(a,r,y,z),paint))
            rows.append(row)
        self.join(rows)

    def build(self):
        n = (32,24,16)[self.lod]
        for r in ((.995,1.13,1.266,1.406) if self.lod<2 else (1.04,1.23,1.407)):
            self.lathe([(r-.03,.0,IRON),(r+.03,.0,IRON),(r+.03,.072,IRON),(r-.03,.072,IRON)],n)
        # Stone bed with a red annular window below the rim.
        body = [(.12,.008,STONE),(.978,.008,STONE),(.978,.078,STONE),(.93,.12,STONE),
                (.874,.224,IRON),(.9,.24,INLAY),(.9,.28,INLAY),(.907,.294,IRON),
                (.874,.328,GOLD),(.795,.343,STONE),(.685,.327,STONE),(.61,.269,STONE),
                (.56,.16,STONE),(.12,.14,STONE)]
        if self.lod:
            body = [body[i] for i in (0,1,3,4,5,6,7,8,10,12,13)]
        self.lathe(body,n)
        core = [(.01,.04,IRON),(.45,.04,IRON),(.45,.21,IRON),(.423,.25,GOLD),
                (.365,.265,IRON),(.352,.304,IRON),(.326,.347,IRON),(.23,.443,IRON),
                (.158,.475,GOLD),(.125,.494,INLAY),(.018,.505,INLAY)]
        if self.lod:
            core = [core[j] for j in (0,1,3,5,7,9,10)]
        self.lathe(core,n)
        for i in range(12):
            self.spoke(tau*i/12)
        for i in range(6):
            self.bow(tau*i/6+pi/6)
        self.lathe([(.01,.79,IRON),(.19,.79,IRON),(.214,.856,GOLD),(.214,.961,IRON),
                    (.156,.988,IRON),(.102,.994,GOLD),(.01,.994,IRON)],(16,12,8)[self.lod])
        bm = self.bm
        bmesh.ops.triangulate(bm,faces=bm.faces[:])
        bmesh.ops.recalc_face_normals(bm,faces=bm.faces[:])
        bm.normal_update()
        if any(not e.is_contiguous for e in bm.edges) or any(f.calc_area()<1.e-9 for f in bm.faces):
            raise ValueError('Invalid save machine surface')
        name = NAME+'_LOD'+str(self.lod)
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        mesh.materials.append(bpy.data.materials.get('MI_Save_Machine_PR') or bpy.data.materials.new('MI_Save_Machine_PR'))
        obj = bpy.data.objects.new(name,mesh)
        bpy.context.collection.objects.link(obj)
        return obj


def save(path,data):
    path.write_text(json.dumps(data,indent=1)+('\n' if path.read_text().endswith('\n') else ''))


def finish():
    bpy.ops.wm.open_mainfile(filepath=str(ROOT/(NAME+'.blend')),load_ui=False)
    hull = bpy.data.objects['UCX_'+NAME+'_01']
    levels = [Machine(i).build() for i in range(3)]
    bpy.context.view_layer.update()
    tris = [len(o.data.polygons) for o in levels]
    print('MACHINE',tris,tuple(levels[0].dimensions))
    if not (6000>=tris[0]>tris[1]>tris[2]):
        raise ValueError('Check machine LODs')
    bpy.ops.object.select_all(action='DESELECT')
    for o in levels+[hull]:
        o.hide_viewport = False
        o.hide_set(False)
        o.select_set(True)
    bpy.context.view_layer.objects.active = levels[0]
    bpy.ops.export_scene.fbx(filepath=str(ROOT/(NAME+'.fbx')), use_selection=True, apply_unit_scale=True,
                             apply_scale_options='FBX_SCALE_ALL', axis_forward='Y', axis_up='Z',
                             use_triangles=True, use_tspace=True, mesh_smooth_type='EDGE', add_leaf_bones=False,
                             bake_anim=False, path_mode='STRIP', object_types={'MESH'}, colors_type='LINEAR')
    source = json.loads((ROOT/'manifest.json').read_text())
    source.update(build='blender -b --factory-startup --python-exit-code 1 -P Unclaimed/tools/finish_machine.py',
                  dimensions_m=[round(x,4) for x in levels[0].dimensions],
                  bounds_min_m=[round(min(axis),4) for axis in zip(*levels[0].bound_box)],
                  bounds_max_m=[round(max(axis),4) for axis in zip(*levels[0].bound_box)],
                  material_kind='save_pulse', families=['save_machine','449 inter/save/save- frames 1-8'],
                  dresses='Six scrolled iron bows on a stone bed, oak spokes over concentric rails and a pulsing red inlay.',
                  status='Bound through save_machine. See SaveMachine.md for the finished geometry and import.',
                  known_weaknesses='The pulse uses shared world time. Its start phase is independent of the sprite brain.',
                  triangle_note='Three authored detail levels. The rim and inlays stay visible at distance.')
    for level,count in enumerate(tris):
        source[f'lod{level}_triangles'] = count
    source['triangle_budget']['within_soft'] = True
    source['validation']['uv_range'] = [round(f(x for l in levels for loop in l.data.uv_layers.active.data
                                                 for x in loop.uv),5) for f in (min,max)]
    save(ROOT/'manifest.json',source)
    # Keep independent kit changes and bindings intact during a scoped rebuild.
    catalog = json.loads((KIT/'manifest.json').read_text())
    row, = [r for r in catalog['assets'] if r['name']==NAME]
    row.update(families=source['families'], dimensions_m=[round(v,3) for v in source['dimensions_m']])
    catalog['integration']['materials'][source['materials'][0]]['kind'] = source['material_kind']
    catalog['summary'] = catalog['summary'].replace('Every FBX holds one object named after the asset (LOD0 only)',
        'The save machine has three authored LODs. Other FBXs hold one object named after the asset (LOD0 only)')
    catalog['integration']['contract']['uv'] = 'UV0, unique bake except for reused stone and oak patches on the save machine'
    save(KIT/'manifest.json',catalog)


if __name__=='__main__':
    finish()
