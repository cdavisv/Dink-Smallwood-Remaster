"""Build the spilled and stacked pickups for sequence 178 with the struck sun sheet."""
from math import cos, sin, tau, pi
from pathlib import Path
import json

import bpy
import bmesh

KIT = Path(__file__).resolve().parents[1]
STAMP = KIT/'gold_coin/Gold_Coin/manifest.json'
PILES = KIT/'gold_pile/Gold_Pile'
SPILL = KIT/'gold_coins_small/Gold_Coins_Few'


class Mint:
    def __init__(self, sides):
        self.n = sides
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new('UVMap')
        self.edge = self.bm.loops.layers.uv.new('Reeding')
        self.count = 0

    def face(self, vs, stamp, edge, smooth=False):
        f = self.bm.faces.new(vs)
        f.smooth = smooth
        for loop,uv,band in zip(f.loops,stamp,edge):
            loop[self.uv].uv = uv
            loop[self.edge].uv = band

    def strike(self, x,y,z,r,thickness,count=1,bevel=False):
        """Millimetres. UV0 holds the two faces. UV1 encodes height in coins on the edge."""
        self.count += count
        turn = self.count*2.39996
        n = self.n
        angle = [i*tau/n for i in range(n)]
        rings = []
        section = [(r,0),(r,count)]
        if bevel:
            section = [(r,0),(r,.78),(.954*r,1)]
        for radius,h in section:
            row = [self.bm.verts.new(((x+radius*cos(a))*.001,(y+radius*sin(a))*.001,
                                      (z+h*thickness)*.001)) for a in angle]
            if rings:
                start = section[len(rings)-1][1]
                for i in range(n):
                    u,v = i/n,(i+1)/n
                    corners = [(u,start),(v,start),(v,h),(u,h)]
                    # The flat reverse island also provides the metal for the edge.
                    self.face((rings[-1][i-1],rings[-1][i],row[i],row[i-1]),
                              [(.11+.36*a,.19+.19*b/count) for a,b in corners],
                              [(2+a,b) for a,b in corners],True)
            rings.append(row)
        for top in (False,True):
            center = .7079 if top else .2927
            radius = .281 if top else .265
            chart = [(center+radius*cos(a+turn),center+radius*sin(a+turn)) for a in angle]
            self.face(rings[-1] if top else rings[0][::-1],chart if top else chart[::-1],
                      [(.5+.31*cos(a),.5+.31*sin(a)) for a in angle])

    def heap(self):
        # Closely packed middle, irregular stair-step shoulders and four outlying coins.
        # The two upper coins overlap the faces below, with their centres supported.
        t = 126.76/16
        rows = [(-143,(-79,0,78),(2,3,1)),
                (-71,(-117,-39,38,119),(3,10,7,4)),
                (0,(-155,-78,0,79,158),(2,9,15,11,1)),
                (71,(-117,-38,40,117),(5,7,12,3)),
                (143,(-78,0,78),(1,5,2))]
        for y,xs,counts in rows:
            for x,count in zip(xs,counts):
                radius = 36.05 if abs(y)==143 else 37.5
                self.strike(x,y,0,radius,t,count)
        for sign in (-1,1):
            for y in (-103,106):
                self.strike(sign*184.9,y,0,34,t,2 if y<0 and sign<0 else 1)
        self.strike(-10,7,15*t,36,t)
        self.strike(50,78,12*t,36,t)

    def scatter(self):
        # Two short stacks and six loose pieces. The shift in each course
        # exposes the punched borders without leaving coins suspended.
        t = 11.02/3
        for x,y in ((-73,-13),(-48,34),(-24,-13),(4,62.55),(25,16),
                    (17,-62.55),(68,-35),(-46,-60)):
            self.strike(x,y,0,19.2,t,bevel=True)
        self.strike(-20,-11,t,19.2,t,bevel=True)
        self.strike(-29,-6,2*t,19.2,t,bevel=True)
        self.strike(73,-31,t,19.2,t,bevel=True)

    def export(self,folder):
        data = json.loads((folder/'manifest.json').read_text())
        source = json.loads(STAMP.read_text())
        name = data['name']
        bm = self.bm
        bmesh.ops.triangulate(bm,faces=bm.faces[:])
        bm.normal_update()
        if any(not e.is_contiguous for e in bm.edges) or any(f.calc_area()<1.e-10 for f in bm.faces):
            raise ValueError('Nonmanifold or collapsed coin')
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        mesh.materials.append(bpy.data.materials.new(data['materials'][0]))
        obj = bpy.data.objects.new(name,mesh)
        bpy.context.collection.objects.link(obj)
        bpy.context.view_layer.update()
        bpy.ops.object.select_all(action='DESELECT')
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        if len(mesh.polygons)>1500 or any(abs(a-b)>.001 for a,b in zip(obj.dimensions,data['dimensions_m'])):
            raise ValueError((len(mesh.polygons),tuple(obj.dimensions)))
        print('GOLD',name,len(mesh.polygons),self.count,tuple(obj.dimensions))
        bpy.ops.export_scene.fbx(filepath=str(folder/(name+'.fbx')), use_selection=True, apply_unit_scale=True,
                                 apply_scale_options='FBX_SCALE_ALL', axis_forward='Y',axis_up='Z',
                                 use_triangles=True,use_tspace=True,mesh_smooth_type='EDGE',
                                 bake_anim=False,path_mode='STRIP',object_types={'MESH'})
        data.update(lod0_triangles=len(mesh.polygons),dimensions_m=[round(v,4) for v in obj.dimensions],
                    bounds_min_m=[round(min(axis),4) for axis in zip(*obj.bound_box)],
                    bounds_max_m=[round(max(axis),4) for axis in zip(*obj.bound_box)],
                    textures=source['textures'],bake_stats=source['bake_stats'],material_kind='coin_edges',
                    build='blender -b --factory-startup --python-exit-code 1 -P Unclaimed/tools/finish_coins.py',
                    source_blend=source['source_blend'],coin_count=self.count,
                    status='Bound to sequence 178. See CoinHeaps.md for geometry and the shared struck sun sheet.',
                    dresses='Stepped stacks with loose coins at the foot' if folder==PILES else 'Eleven sun coins including two short stacks',
                    known_weaknesses='The long edges of the stacks use shaded grooves. Only the top faces are individual stamps.')
        data.pop('material_exception',None)
        data.pop('triangle_note',None)
        data['triangle_budget']['within_soft'] = True
        data['validation']['uv_range'] = [round(f(v for l in mesh.uv_layers[0].data for v in l.uv),5)
                                           for f in (min,max)]
        save(folder/'manifest.json',data)
        return data


def save(path,data):
    path.write_text(json.dumps(data,indent=1)+('\n' if path.read_text().endswith('\n') else ''))


if __name__=='__main__':
    bpy.ops.wm.read_factory_settings(use_empty=True)
    catalog = json.loads((KIT/'manifest.json').read_text())
    materials = catalog['integration']['materials']
    for folder,n in ((PILES,16),(SPILL,22)):
        coins = Mint(n)
        coins.heap() if folder==PILES else coins.scatter()
        data = coins.export(folder)
        row, = [a for a in catalog['assets'] if a['name']==data['name']]
        row['dimensions_m'] = [round(x,3) for x in data['dimensions_m']]
        slot, = data['materials']
        materials[slot].update(kind=data['material_kind'],files=materials['MI_Gold_Coin_PR']['files'])
    save(KIT/'manifest.json',catalog)
