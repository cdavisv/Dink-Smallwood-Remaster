"""Rebuild the burst barrel from individual lengths of coopered oak and bent iron.
Dimensions are in mm until the final fit to the original debris envelope.
"""
import json
from math import cos, sin, pi, radians, tau, hypot
from pathlib import Path
from random import Random
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
ART = HERE.parents[2]
sys.path[:0] = [str(ART.parents[1]/'Scripts'), str(ART/'Stonebrook440')]
import barrel_fbxparse as fbx
from mat440 import image_material

NAME = 'SM_Barrel_Smashed_PR'
DONOR = ART/'PhotorealPass/Unclaimed/barrel_broken/Barrel_Smashed'/(NAME+'.fbx')
SLOTS = ['MI_S440_WorkedOak', 'MI_S440_CutEnds', 'MI_S440_WornIron']
OAK, END, IRON = range(3)


def cross(a,b):
    return a[...,0]*b[...,1] - a[...,1]*b[...,0]


def above(points, triangles):
    """Height differences at all projected point/triangle contacts."""
    a,b,c = triangles.transpose(1,0,2)
    u,v = b-a,c-a
    det = cross(u,v)
    inv = np.divide(1.,det,out=np.zeros_like(det),where=abs(det)>1e-8)
    d = points[:,None,:2]-a[:,:2]
    x,y = cross(d,v)*inv,cross(u,d)*inv
    i,j = np.where((inv!=0)&(x>=-1e-8)&(y>=-1e-8)&(x+y<=1+1e-8))
    return np.column_stack((points[i,:2],points[i,2]-a[j,2]-x[i,j]*u[j,2]-y[i,j]*v[j,2]))


def crossings(edges, other):
    """Edges crossing in plan also constrain the height, even at narrow hoops."""
    a,b = edges.transpose(1,0,2)
    c,d = other.transpose(1,0,2)
    u,v = b-a,d-c
    det = cross(u[:,None],v)
    inv = np.divide(1.,det,out=np.zeros_like(det),where=abs(det)>1e-8)
    q = c[:,:2]-a[:,None,:2]
    x,y = cross(q,v)*inv,cross(q,u[:,None])*inv
    i,j = np.where((inv!=0)&(x>=0)&(y>=0)&(x<=1)&(y<=1))
    hit = a[i]+u[i]*x[i,j,None]
    hit[:,2] -= c[j,2]+v[j,2]*y[i,j]
    return hit


def settle(piece, pile, max_slope):
    # Each row is the clearance at a vertex of the projected intersection.
    # On a pair of triangles the height difference is linear, so these
    # constraints cover the complete contact patch, including the edges.
    points,tri,edges = piece
    checks = [points.copy()]
    for p,t,e in pile:
        if (points.min(0)[:2]>p.max(0)[:2]).any() or (points.max(0)[:2]<p.min(0)[:2]).any():
            continue
        other = above(p,points[tri])
        other[:,2] *= -1
        checks.extend([above(points,p[t]),other,crossings(points[edges],p[e])])
    x,y,z = np.vstack(checks).T
    cx,cy = .5*(points[:,:2].min(0)+points[:,:2].max(0))
    # Lower the centre of mass while allowing the stave to tip onto its
    # neighbours. Search a shrinking grid of pitch and roll gradients.
    sx=sy=0.
    for step in range(8):
        grid = np.arange(-2,3)*max_slope/(2**(step+1))
        xx,yy = np.meshgrid((sx+grid).clip(-max_slope,max_slope),(sy+grid).clip(-max_slope,max_slope))
        dx,dy = xx.ravel(),yy.ravel()
        offsets = -np.min(z[:,None]+(x-cx)[:,None]*dx+(y-cy)[:,None]*dy,axis=0)
        i = np.argmin(offsets+1.5*(dx**2+dy**2))
        sx,sy = dx[i],dy[i]
    points[:,2] += offsets[i]+(points[:,0]-cx)*sx+(points[:,1]-cy)*sy+.12
    assert abs(np.min(z+offsets[i]+(x-cx)*sx+(y-cy)*sy))<1e-5
    pile.append(piece)


class Debris:
    def __init__(self):
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new('UVMap')
        self.mask = self.bm.loops.layers.uv.new('UVMask')
        self.pile = []
        self.rng = Random(17306)
        self.parts = []

    def strip(self, name, rows, metal=False, slope=.14):
        n = len(rows[0])
        count = len(rows)
        xyz = np.array(rows,dtype=float).reshape(-1,3)
        # Ring distance down a board or around a hoop. Across the grain,
        # unwrap the entire beveled perimeter so the texture turns the corner.
        runs = np.linalg.norm(np.diff(rows,axis=0),axis=2).mean(1)
        perim = np.linalg.norm(np.roll(rows,-1,axis=1)-rows,axis=2).mean(0)
        u = np.r_[0.,perim.cumsum()]
        v = np.r_[0.,runs.cumsum()]
        density = min(.00078,.93/max(v[-1],u[-1]))
        offset = self.rng.uniform(.025,.97-u[-1]*density), self.rng.uniform(.025,.97-v[-1]*density)
        side = IRON if metal else OAK
        faces = []
        value = self.rng.uniform(.72,1.28) if not metal else 1.
        for i in range(count-1):
            for j in range(n):
                a,b = i*n+j,i*n+(j+1)%n
                coords = [(offset[0]+u[k]*density,offset[1]+v[l]*density)
                          for k,l in [(j,i),(j+1,i),(j+1,i+1),(j,i+1)]]
                for k in ((0,1,2),(0,2,3)):
                    faces.append(([int((a,b,b+n,a+n)[q]) for q in k],side,[coords[q] for q in k]))
        # End caps follow the broken fibres across both faces. Opposite
        # vertices share the same length so none of the end triangles cross.
        for i in [0,count-1]:
            a = i*n
            seed = self.rng.uniform(.32,.68)
            for j in range(n//2-1):
                ids = [a+j,a+j+1,a+n-2-j,a+n-1-j]
                coords = [(.5+(u[k]-u[n//2-1]/2)*.002,seed+dz) for k,dz in
                          [(j,-.023),(j+1,-.023),(j+1,.023),(j,.023)]]
                if not metal:
                    # CutEnds repeats its map 18 times across a UV tile.
                    cell = len(self.parts)*2+int(i>0)
                    coords = [((cell%18+u)/18,(cell//18+v)/18) for u,v in coords]
                for k in ((0,1,2),(0,2,3)):
                    faces.append(([ids[q] for q in k],IRON if metal else END,[coords[q] for q in k]))
        tri = np.array([f[0] for f in faces])
        edges = np.unique(np.sort(np.vstack([tri[:,[0,1]],tri[:,[1,2]],tri[:,[2,0]]]),axis=1),axis=0)
        if name=='Rivet':
            self.pile.append((xyz,tri,edges))
        else:
            settle((xyz,tri,edges),self.pile,slope)
        base = len(self.bm.verts)
        verts = [self.bm.verts.new(p) for p in xyz]
        for keys,slot,coords in faces:
            face = self.bm.faces.new([verts[i] for i in keys])
            face.material_index = slot
            for loop,key,uv in zip(face.loops,keys,coords):
                loop[self.uv].uv = uv
                wear = value
                if slot==OAK:
                    wear *= .45+.55*min(1,xyz[key,2]/46)
                    wear *= .8 if key//n==1 else 1.
                    if name=='Stave':
                        # A dark witness line beside the croze, then a pale worn rim.
                        wear *= {3:.77,4:.52,5:.58,6:.88,7:1.18}.get(key//n,1.)
                    if key%n in (0,7,8,15):
                        wear *= 1.11
                if slot==END:
                    wear = 1.13
                loop[self.mask].uv = wear,0
        self.parts.append((name,base,len(verts)))

    def stave(self,x,y,angle,length,width,bow,kind='Stave'):
        # The clean end faces out. The croze is cut into the inside face
        # 30 mm from the lip. The ragged break follows the longitudinal grain.
        a = radians(angle)
        dx,dy = cos(a),sin(a)
        h,t = width/2, self.rng.uniform(8.8,11.5)
        b = min(3,h/6)
        section = [-h,-h+b,-h*.55,-h*.24,h*.05,h*.53,h-b,h]
        splits = [self.rng.uniform(0,min(84,length*.24)) for _ in section]
        splits[0] = splits[1]
        splits[-1] = splits[-2]
        stations = [(0,0),(.33*length,0),(.62*length,0)]
        if kind=='Stave':
            stations.extend([(length-38,0),(length-35,5),(length-25,5),(length-22,0)])
        if kind=="Chip":
            stations.pop(1)
        stations.append((length,0))
        rows = []
        for i,(dist,groove) in enumerate(stations):
            row = []
            for side,indices in [(-1,range(8)),(1,reversed(range(8)))]:
                for j in indices:
                    s = splits[j] if i==0 else dist
                    f = s/length
                    crosswise = section[j]
                    if kind=='Head':
                        if i==len(stations)-1:
                            s -= 22*(crosswise/h)**2
                        if i==0:
                            s = splits[j]*.44
                    if kind=='Chip':
                        crosswise *= .17+.83*f
                    if kind=='Stave':
                        crosswise *= .91+.09*sin(f*pi)
                    l = s-length/2
                    z = bow*4*f*(1-f)
                    z += side*(t-(b if j in (0,7) else 0))
                    if side==(1 if bow<0 else -1):
                        z -= side*groove
                    row.append((x+l*dx-crosswise*dy,y+l*dy+crosswise*dx,z))
            rows.append(row)
        self.strip(kind,rows)

    def hoop(self, x,y,rx,ry,start,stop,n,width,lift):
        rows = []
        for i,angle in enumerate(np.linspace(radians(start),radians(stop),n+1)):
            f = i/n
            r = width*.5
            row = []
            for side,indices in [(-1, range(4)),(1,reversed(range(4)))]:
                for j in indices:
                    u = [-r,-r+1.5,r-1.5,r][j]
                    a = angle + (u*.0016 if i==n else 0)
                    buckle = 13*sin(3*a)+17*cos(2*a)+10*sin(5*a)
                    p = x+(rx+buckle+u)*cos(a)
                    q = y+(ry+buckle+u)*sin(a)
                    rise = lift*(f**6+(.7*(1-f)**8)) + 5*cos(a*3)
                    z = rise+u*(.14*sin(3*a)+.52*f**9)+side*(3 if j in (1,2) else 1.5)
                    row.append((p,q,z))
            rows.append(row)
        self.strip('Hoop',rows,metal=True,slope=.08)

    def arrange(self):
        # Two fractured hoops and the bottom course of the fallen shell.
        self.hoop(-66,20,459,399,23,248,30,39,11)
        self.hoop(-115,10,473,414,254,357,16,42,17)
        for dims in [(489,120,13,627,136,26),(-178,445,112,621,128,-20),
                     (-469,-85,189,609,136,26),(104,-462,287,646,111,19),
                     (425,-249,332,595,114,-16),(-164,-450,251,665,124,20),
                     (124,452,78,652,123,23),(-404,194,151,601,124,15)]:
            self.stave(*dims)
        self.stave(18,12,33,403,155,0,'Head')
        self.stave(-57,138,34,343,112,0,'Head')
        self.hoop(91,-86,343,329,163,420,36,41,15)
        for dims in [(-392,-316,218,561,127,-13),(328,306,46,697,136,17),
                     (-382,36,174,463,103,16),(247,-355,306,553,106,17),
                     (-42,359,101,489,83,13)]:
            self.stave(*dims)
        # Fractured lid, a short sprung strap and small torn fibres.
        self.stave(-390,-371,60,260,85,0,'Head')
        self.hoop(269,-173,416,335,-103,39,18,33,18)
        for x,y,a,l,width in [(580,-314,315,220,35),(-531,409,151,316,28),
                              (89,-631,284,279,28),(-471,-433,227,164,38),
                              (519,358,23,291,30),(501,210,127,201,26)]:
            self.stave(x,y,a,l,width,6,'Chip')

        # The fixing heads belong to the last two torn bands.
        self.rivet(12, 32)
        self.rivet(19, 1)
        self.rivet(19, 16)

    def rivet(self, part, segment):
        # Seat a small peened head flat on one of the top facets.
        p = self.pile[part][0].reshape(-1,8,3)
        a,b,c = (Vector(x) for x in (p[segment,5],p[segment,6],p[segment+1,6]))
        across = (b-a).normalized()
        n = across.cross(c-b).normalized()
        if n.z<0:
            n = -n
        along = n.cross(across)
        centre = a*.38+b*.36+c*.26+n*.11
        rows = []
        for r,z in [(8.7,0),(9.1,3.2),(5.6,7)]:
            rows.append([tuple(centre+n*z+r*(across*cos(tau*i/8)+along*sin(tau*i/8))) for i in range(8)])
        self.strip('Rivet',rows,metal=True)

    def contact_shade(self):
        # Sample the near hemisphere at every vertex. Accumulate only local
        # occlusion in UV1 so sunlight and room lights can still move freely.
        tree = BVHTree.FromBMesh(self.bm)
        for v in self.bm.verts:
            n = v.normal
            u = n.orthogonal().normalized()
            w = n.cross(u)
            blocked = 0.
            for j in range(32):
                a = 2.39996323*j
                t = (j+.5)/32
                ray = n*(1-t)**.5+(u*cos(a)+w*sin(a))*t**.5
                dist = tree.ray_cast(v.co+n*.0003,ray,.11)[3]
                if dist is not None:
                    blocked += 1-dist/.11
            for loop in v.link_loops:
                if loop.face.material_index!=IRON:
                    loop[self.mask].uv.x *= 1-.78*blocked/32

    def finish(self, materials):
        bm = self.bm
        bm.verts.index_update()
        bmesh.ops.recalc_face_normals(bm,faces=bm.faces[:])
        ref = fbx.inspect(DONOR)['models'][NAME]
        lo,hi = np.array([ref['min_cm'],ref['max_cm']])*.01
        xyz = np.array([v.co[:] for v in bm.verts])
        print('Settled dimensions mm',np.ptp(xyz,axis=0))
        scaled = lo+(xyz-xyz.min(0))*(hi-lo)/np.ptp(xyz,axis=0)
        for vertex,p in zip(bm.verts,scaled):
            vertex.co = Vector(p)
        bm.normal_update()
        self.contact_shade()
        assert all(edge.is_manifold for edge in bm.edges)
        assert all(face.calc_area()>1e-9 for face in bm.faces)
        assert 0<bm.calc_volume(signed=True)
        assert len(bm.faces)<=6000, len(bm.faces)
        for face in bm.faces:
            face.smooth = True
        for edge in bm.edges:
            edge.smooth = edge.calc_face_angle() < radians(31)
        mesh = bpy.data.meshes.new(NAME)
        bm.to_mesh(mesh)
        bm.free()
        for m in materials:
            mesh.materials.append(m)
        obj = bpy.data.objects.new(NAME,mesh)
        bpy.context.collection.objects.link(obj)
        for i,(label,start,count) in enumerate(self.parts):
            group = obj.vertex_groups.new(name=f'{label}.{i:02}')
            group.add(list(range(start,start+count)),1.,'REPLACE')
        bpy.context.view_layer.update()
        return obj

def hulls(name, donor):
    _, nodes = fbx.parse(donor)
    objects = next(n for n in nodes if n.name=='Objects')
    connections = next(n for n in nodes if n.name=='Connections')
    models = {m.props[0]:m.props[1].split(chr(0))[0] for m in objects.find('Model')}
    linked = {c.props[1]:models[c.props[2]] for c in connections.find('C')
              if c.props[0]=='OO' and c.props[2] in models}
    for geo in objects.find('Geometry'):
        key = linked[geo.props[0]]
        if not key.startswith('UCX_'+name):
            continue
        coords = iter(geo.first('Vertices').props[0])
        faces,face = [],[]
        for i in geo.first('PolygonVertexIndex').props[0]:
            face.append(i if i>=0 else ~i)
            if i<0:
                faces.append(face)
                face=[]
        mesh = bpy.data.meshes.new(key)
        mesh.from_pydata(list(zip(coords,coords,coords)),[],faces)
        obj = bpy.data.objects.new(key,mesh)
        bpy.context.collection.objects.link(obj)
        obj.display_type = 'WIRE'
        obj.hide_render = True
        yield obj


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    pile = Debris()
    pile.arrange()
    materials = [bpy.data.materials.new(key) for key in SLOTS]
    obj = pile.finish(materials)
    collider, = hulls(NAME,DONOR)
    obj.select_set(True)
    collider.select_set(True)
    bpy.context.view_layer.objects.active = obj
    file = HERE/(NAME+'.fbx')
    bpy.ops.export_scene.fbx(filepath=str(file),use_selection=True,apply_unit_scale=True,
        apply_scale_options='FBX_SCALE_ALL',axis_forward='Y',axis_up='Z',use_triangles=True,
        mesh_smooth_type='EDGE',use_tspace=True,bake_anim=False,path_mode='STRIP',object_types={'MESH'})
    data = fbx.inspect(file)['models']
    for key,model in fbx.inspect(DONOR)['models'].items():
        for limit in ('min_cm','max_cm'):
            assert np.allclose(model[limit],data[key][limit],atol=.0001,rtol=0)
    textures = {}
    for i,(m,stem) in enumerate(zip(materials,['OakLonggrain2m','DeadwoodEnd','WroughtIron'])):
        paths = {}
        for channel in ('BC','N','ORM'):
            role = 'N_GL' if i==OAK and channel=='N' else channel
            directory = 'Stonebrook/Textures/T_Stonebrook_' if i==IRON else 'SharedMaterials/OakLime2mV1/Textures/T_Shared_'
            if i==END:
                directory = 'PhotorealPass/Vegetation/Export/Textures/T_Veg_'
            path = ART/(directory+stem+'_'+role+'.png')
            textures[path.stem] = '../../../'+str(path.relative_to(ART))
            paths[channel] = path
        m.name = 'ExportSlot'
        preview = image_material(SLOTS[i],paths)
        m.user_remap(preview)
        bpy.data.materials.remove(m)
        tree = preview.node_tree
        coord = tree.nodes.new('ShaderNodeTexCoord')
        mapping = tree.nodes.new('ShaderNodeMapping')
        scale = (2.45,18.,3.8)[i]
        mapping.inputs['Scale'].default_value = (scale,scale,1)
        tree.links.new(coord.outputs['UV'],mapping.inputs['Vector'])
        for node in preview.node_tree.nodes:
            if node.type=='TEX_IMAGE':
                tree.links.new(mapping.outputs['Vector'],node.inputs['Vector'])
                node.image.filepath = '//'+textures[paths[node.label].stem]
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(HERE/'Cooper.blend'),relative_remap=False)
    record = dict(content_path='/Game/Dink/Props/Stonebrook/Cooper/'+NAME,
        families=['173 bonuses/barrels/barel-'],reference_frames=[6],fbx=file.name,
        materials=SLOTS,triangles=len(obj.data.polygons),nanite=False,collision_hulls=0,render_only=True,source_hulls=1,
        dimensions_m=list(obj.dimensions),textures=textures,**{'class':'prop'})
    (HERE/'art_manifest.json').write_text(json.dumps(
        dict(source='Cooper.blend',assets={NAME:record}),indent=2)+'\n')
    print('COOPER OK',len(pile.parts),record['triangles'],record['dimensions_m'])


if __name__=='__main__':
    build()
