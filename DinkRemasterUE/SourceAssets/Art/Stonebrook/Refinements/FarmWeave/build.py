"""Stonebrook feed sacks and wickerwork. Geometry in millimetres, UVs in tile repeats."""
import json
from math import cos, sin, pi, tau, sqrt, exp
from pathlib import Path
import sys

import bpy
import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
ART = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))
from DiningOak.build import hulls, image_material, fbx
from FarmWeave.check_weave import verify

SACK = 'SM_FeedSack_Jute_01'
BASKET = 'SM_Basket_Wicker_01'
DONORS = {SACK: 'PhotorealFeedSackV1', BASKET: 'PhotorealBasketV1'}
HESSIAN, DYE = 'MI_Prop_Hessian', 'MI_Prop_Hessian_Red'
ROPE, REED = 'MI_Struct_Rope', 'MI_Prop_Wicker'
TILES = {HESSIAN: 'Hessian', DYE: 'Hessian', REED: 'Thatch', ROPE: 'Thatch'}
Z = Vector((0,0,1))
X = Vector((1,0,0))
Y = Vector((0,1,0))


def circle(n):
    return [(cos(tau*i/n), sin(tau*i/n)) for i in range(n)]


def radial(a):
    return Vector((cos(a), sin(a), 0))


def donor(name):
    kit = DONORS[name]
    base = HERE.parent / kit
    if name == SACK:
        base /= 'ExportIteration'
    return base / 'Export/Game/Dink/Props/Stonebrook' / kit / (name+'.fbx')


class Weave:
    def __init__(self, materials):
        self.materials = materials
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new('UVMap')
        self.mask = self.bm.loops.layers.color.new('Surface')
        self.tint = {}
        self.parts = []

    def vertex(self, p, dirt=.1, pale=0):
        v = self.bm.verts.new(Vector(p)/1000)
        self.tint[v] = (min(1,max(0,dirt)),0,min(1,max(0,pale)),1)
        return v

    def face(self, verts, coords, material, smooth=True):
        f = self.bm.faces.new(verts)
        f.smooth = smooth
        f.material_index = self.materials.index(material)
        for loop, coord in zip(f.loops, coords):
            loop[self.uv].uv = coord
            loop[self.mask] = self.tint[loop.vert]

    def sweep(self, path, section, guide, material, closed=False, tint=.12, tile=450, smooth=True):
        """Run the fibres along the cane, with a UV seam under the strip."""
        path = list(map(Vector, path))
        n, m = len(path), len(section)
        rings = []
        for i, centre in enumerate(path):
            a = path[i-1] if i or closed else centre
            b = path[(i+1)%n] if closed or i<n-1 else centre
            direction = (b-a).normalized()
            hint = guide(i) if callable(guide) else guide
            across = direction.cross(hint).normalized()
            assert across.length > .99
            up = across.cross(direction)
            rings.append([self.vertex(centre+x*up+y*across, tint, .38 if material==REED and tint<.2 else .06) for x,y in section])
        # Thatch fibres run in V. Map the lengths continuously around each
        # course and let only whole texture repeats meet across the join.
        if material == REED:
            tile = 1080
        total = sum((b-a).length for a,b in zip(path, path[1:]+path[:1]))
        if closed and total > tile:
            tile = total / round(total/tile)
        u = .19 + .073*len(self.parts)
        for i in range(n if closed else n-1):
            j = (i+1)%n
            du = (path[j]-path[i]).length/tile
            v = .37 + .21*len(self.parts)
            for k in range(m):
                l = (k+1)%m
                dv = (Vector(section[l])-Vector(section[k])).length/tile
                coords = [(u,v),(u+du,v),(u+du,v+dv),(u,v+dv)]
                if material in (ROPE, REED):
                    coords = [(2.4*t,-s) for s,t in coords]
                self.face([rings[i][k], rings[j][k], rings[j][l], rings[i][l]],coords,material,smooth)
                v += dv
            u += du
        if not closed:
            for ring in (rings[0], rings[-1]):
                self.face(ring, [(x/tile,y/tile) for x,y in section], material, False)
        self.parts.append(rings)

    def cane(self, path, radius, guide, material=ROPE, sides=6, **kwargs):
        self.sweep(path, [(radius*x,radius*y) for x,y in circle(sides)], guide, material, **kwargs)

    def finish(self, name):
        bm = self.bm
        bmesh.ops.triangulate(bm, faces=list(bm.faces))
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
        # Preserve the hand-authored gameplay envelope and base pivot precisely.
        source = fbx.inspect(donor(name))['models'][name]
        for axis in range(3):
            low, high = [source[key][axis]/100 for key in ('min_cm','max_cm')]
            a, b = [op(v.co[axis] for v in bm.verts) for op in (min,max)]
            assert .94 < (high-low)/(b-a) < 1.06, (name, axis, a, b)
            for v in bm.verts:
                v.co[axis] = low+(high-low)*(v.co[axis]-a)/(b-a)
        mesh = bpy.data.meshes.new(name)
        for mat in self.materials:
            mesh.materials.append(bpy.data.materials.get(mat) or bpy.data.materials.new(mat))
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        mesh.calc_tangents()
        assert all(loop.tangent.length > .99 for loop in mesh.loops)
        mesh.free_tangents()
        print(name, len(mesh.polygons), 'triangles, min mm²', min(f.area for f in mesh.polygons)*1e6, flush=True)
        assert len(mesh.polygons) < 20000 and min(f.area for f in mesh.polygons)>1e-8
        obj = bpy.data.objects.new(name,mesh)
        bpy.context.collection.objects.link(obj)
        return obj


def sack():
    bag = Weave([HESSIAN, DYE, ROPE])
    # A load of grain settles into a flat-bottomed sack. The gathers tighten
    # towards the string, then flare and turn back into the mouth of the bag.
    profile = [(0,125), (0,253), (5,279), (13,300), (28,321), (45,332), (64,340),
               (83,345), (103,348), (116,350), (126,352), (141,354), (149,355),
               (165,357), (174,358), (185,359), (197,360), (217,361), (243,361),
               (269,360), (293,359), (318,357), (338,353), (355,352), (375,347),
               (400,339), (427,328), (451,313), (474,295), (493,279), (509,257),
               (528,233), (547,207), (565,174), (578,146), (590,111), (598,89),
               (607,77), (622,75), (640,77), (650,84), (664,100), (680,117),
               (698,133), (719,143), (728,146), (736,142), (738,135), (731,130),
               (712,123), (687,103), (657,75), (640,54), (629,30)]
    n = 72
    rows = []
    for j,(z,radius) in enumerate(profile):
        row = []
        h = min(1, max(0,(z-365)/215))
        gathers = h * (.4 if 604<=z<=646 else 1)
        for i in range(n):
            a = tau*i/n
            fold = 11*a+sin(a*4+.06*z)*.32+1.2*sin(3*a)-.012*z
            pleat = .8*cos(fold)+.35*cos(7*a+.011*z)+.22*cos(17*a+.01*z)
            toe = exp(-((z-56)/48)**2)
            seam = 3.6*exp(-(sin(a)*23)**2)
            # Offset strain lines at the sides and small creases over the fill.
            d = z - 220 - 90*cos(2*a+.25) - 39*sin(3*a)
            valley = 7*exp(-((d+27)/24)**2)-10*exp(-(d/19)**2)
            side = 1 - .85*abs(sin(a))**2
            uneven = (sin(3*a+z*.003)+.6*sin(5*a-.007*z))*5
            dr = pleat*gathers*min(radius*.18,22) + toe*10*sin(a*6+z*.011)
            dr += (1-h)*(seam+side*valley+uneven)
            r = radius+dr
            height = z + min(1,z/75)*(1-h)*(6*sin(2*a+z*.009)+3*sin(5*a))
            height += max(0,z-660)*(.10*sin(4*a)+.055*cos(7*a))
            centre = -20*h+8*sin(z*.007)
            p = (centre+r*cos(a), (r*.76)*sin(a)+10*h, height)
            dirt = .13+.67*exp(-z/86)+.23*max(0,-pleat)*gathers+.5*(j>=49)
            row.append(bag.vertex(p,dirt,.06+.04*sin(a*5)))
        rows.append(row)
    length = 0
    for j,(low,high) in enumerate(zip(rows,rows[1:])):
        z,r = profile[j]
        span = (Vector(profile[j+1])-Vector(profile[j])).length
        for i in range(n):
            k = (i+1)%n
            u,v = i*6/n,(i+1)*6/n
            mat = DYE if z in (116,141,149,174,719) and j<47 else HESSIAN
            bag.face([low[i],low[k],high[k],high[i]],
                     [(u,length/300),(v,length/300),(v,(length+span)/300),(u,(length+span)/300)],mat)
        length += span
    for row,centre in [(rows[0],(0,0,0)),(rows[-1],(-26,10,616))]:
        mid = bag.vertex(centre,.95)
        for i in range(n):
            tri = [row[i-1],row[i],mid]
            bag.face(tri, [(v.co.x/.3,v.co.y/.3) for v in tri],HESSIAN)
    # Follow the filled sack surface when laying the free ends of the cord.
    shell = BVHTree.FromBMesh(bag.bm)
    # Raised flat-felled side seams with short transverse stitches.
    for index,sign in [(0,1),(n//2,-1)]:
        seam = [row[index].co*1000 for row in rows[2:37]]
        bag.cane(seam,4,Y,HESSIAN, sides=6,tint=.53,tile=220)
        for i in range(3,len(seam)-1):
            at = seam[i]
            normal = (seam[i+1]-seam[i-1]).cross(Y).normalized()*(-sign)
            stitch = [at+delta*Y+normal*rise for delta,rise in [(-8,-2),(-3,4),(3,4),(8,-2)]]
            bag.cane(stitch,1.6,normal,ROPE,sides=4,tint=.37,tile=180)
    # Three turns of cord and a tied loop. The two ends follow the shoulder.
    for j in range(3):
        pts = [(-27+(82+abs(j-1)*2)*x,10+(64+abs(j-1)*2)*y,610+14*j+3*x+y) for x,y in circle(60)]
        bag.cane(pts,9,Z,sides=8,closed=True,tint=.28+.12*j,tile=255)
    loop = [(-27+22*x,-56-5*x,624+23*y) for x,y in circle(24)]
    bag.cane(loop,11,Y,sides=7,closed=True,tint=.16)
    for sign in (-1,1):
        tail = [(-26+sign*x,y,z) for x,y,z in [(4,-48,642),(9,-61,631),(11,-69,619),
                (19,-76,607),(35,-90,599),(53,-108,590),(73,-137,578),
                (88,-159,564),(96,-178,546),(103,-195,525),(103,-210,505),
                (99,-220,485),(91,-227,466),(84,-230,450)]]
        if sign<0:
            tail = tail[:-4]
        for i in range(4,len(tail)):
            x,y,z = tail[i]
            hit,_,_,_ = shell.ray_cast(Vector((x,-400,z))/1000,Y)
            assert hit is not None
            tail[i] = (x,hit.y*1000-10,z)
        bag.cane(tail,8,X,sides=8,tint=.24,tile=235)
        tip = Vector(tail[-1])
        for a,b in circle(6):
            bag.cane([tip+Vector((a*r,b*r,-z)) for z,r in [(-5,4),(8,6),(16+a*5,9)]],
                     2.1,Y,sides=4,tint=.15)
    return bag


def basket():
    tub = Weave([REED,ROPE])
    count = 24

    def strip(path, wide, thick, up, shade, closed=False):
        profile = [(a*wide/2,b*thick/2) for a,b in ((1,1),(-1,1),(-1,-1),(1,-1))]
        tub.sweep(path,profile,up,REED,closed=closed,tint=shade,tile=510,smooth=False)

    def radius(z):
        return 305 + .25*z + 15*sin(pi*z/585)

    # Tapered frame. The foot touches the ground and traps the ends of the splints.
    for z,r,thickness in [(17,307,17),(554,447,11),(580,450,19)]:
        tub.cane([(x*r,y*r,z) for x,y in circle(72)],thickness,Z,REED,
                 closed=True,tint=.3 if z<30 else .16,sides=8)
    for i in range(count):
        a = tau*i/count
        path = [radius(z)*radial(a)+z*Z for z in (15,139,280,416,578)]
        strip(path,19,10,radial(a+pi/2),.34+.11*sin(i*7))
    # Paired darker picks mark the foot and lip of the basket. Alternate
    # inside/outside at each upright and reverse the order one course up.
    for j in range(15):
        path = []
        for i in range(count*3):
            a = tau*i/(count*3)
            z = 43+35.1*j+1.9*sin(3*a+.39*j)+1.4*cos(5*a+.18*j)
            r = radius(z)+8.5*cos(pi*(i/3+j))
            path.append(r*radial(a)+z*Z)
        tint = .85 if j in (1,12,13) else .12+.08*cos(j*5)
        strip(path,29,7,Z,tint,True)

    # Flat cross weave, cut back to the inside of the foot ring.
    for axis in range(2):
        for j in range(12):
            offset = (j-5.5)*49
            length = sqrt(308**2-offset**2)
            path = []
            for i in range(-12,13):
                if abs(i*24.5)>length-12:
                    continue
                coord = i*24.5
                z = 20+(-1)**(axis+j)*5.3*sin(i*pi/2)
                path.append((offset,coord,z) if axis else (coord,offset,z))
            for sign in (-1,1):
                end = (offset,sign*length,20) if axis else (sign*length,offset,20)
                if sign<0:
                    path.insert(0,end)
                else:
                    path.append(end)
            strip(path,45,9,X if axis else Y,.17+.09*cos(7*j+axis))

    for side in (-1,1):
        # Handles spring directly from the stakes below the lip. A second
        # strand binds each root before turning up along the outside.
        path = []
        for i in range(25):
            a = pi*i/24
            path.append((side*(424+128*sin(a)**.7),-115*cos(a),443+211*sin(a)))
        tub.cane(path,18,X,REED,sides=8,tint=.18)
        for end in (-1,1):
            a = end*pi/12 if side==1 else pi-end*pi/12
            start = radial(a)*radius(437)+437*Z
            finish = Vector(path[3 if end<0 else -4])
            tub.cane([start,(start+finish)/2,finish],14,Y,REED,tint=.5)
            for j in range(3):
                centre = start.lerp(finish,.18+j*.24)
                tangent = (finish-start).normalized()
                coil = [centre+17*(Y*x+tangent.cross(Y).normalized()*y) for x,y in circle(10)]
                tub.cane(coil,4.6,tangent,sides=4,closed=True,tint=.08)
    # Bind the lip over every second stake.
    for i in range(12):
        a = i*tau/12
        centre = 450*radial(a)+580*Z
        cord = [centre+20*(radial(a)*x+Z*y) for x,y in circle(10)]
        tub.cane(cord,4.8,radial(a+pi/2),sides=4,closed=True,tint=.3)
    return tub


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    manifest = dict(source='FarmWeave.blend',assets={})
    for name,make in [(SACK,sack),(BASKET,basket)]:
        item = make()
        obj = item.finish(name)
        verify(obj.data)
        old = donor(name)
        collision, = hulls(name,old)
        bpy.ops.object.select_all(action='DESELECT')
        for part in (obj,collision):
            part.select_set(True)
        bpy.context.view_layer.objects.active = obj
        path = HERE/(name+'.fbx')
        bpy.ops.export_scene.fbx(filepath=str(path), use_selection=True, apply_unit_scale=True,
            apply_scale_options='FBX_SCALE_ALL', axis_forward='Y', axis_up='Z', use_triangles=True,
            mesh_smooth_type='EDGE', use_tspace=True, bake_anim=False, path_mode='STRIP',
            object_types={'MESH'}, colors_type='LINEAR')
        export = fbx.inspect(path)['models']
        for key, previous in fbx.inspect(old)['models'].items():
            for field in ('min_cm','max_cm'):
                assert all(abs(a-b)<.001 for a,b in zip(previous[field],export[key][field]))
        obj.location.x = collision.location.x = -.64 if name==SACK else .64
        spec = dict(content_path='/Game/Dink/Props/Stonebrook/FarmWeave/'+name,
                    fbx=path.name, donor=DONORS[name], nanite=False, vertex_masks=True,
                    materials=item.materials, textures={}, dimensions_m=list(obj.dimensions),
                    triangles=len(obj.data.polygons), collision_hulls=1)
        spec['class']='prop'
        if name==SACK:
            spec.update(families=['422 items/paper/paper-'],reference_frames=[12],
                        example_origins=['S001_P52','S439_P45'])
        else:
            spec.update(families=['basket_wicker'])
        manifest['assets'][name] = spec

    for name,kind in TILES.items():
        group = 'Structures' if kind=='Thatch' else 'Props'
        maps = {k: ART/'PhotorealPass'/group/'Sets'/kind/f'T_Terrain_{kind}_{k}.png'
                for k in ('BC','N','ORM')}
        old = bpy.data.materials[name]
        old.name = 'Export'
        preview = image_material(name,maps)
        tint = {DYE:(.85,.42,.36), REED:(.78,.6,.42), ROPE:(.9,.85,.8)}.get(name)
        if tint:
            nodes = preview.node_tree.nodes
            mix = nodes.new('ShaderNodeMixRGB')
            mix.blend_type = 'MULTIPLY'
            mix.inputs[0].default_value = 1
            mix.inputs[2].default_value = (*tint, 1)
            links = preview.node_tree.links
            links.new(nodes['TEX_BC'].outputs['Color'],mix.inputs[1])
            links.new(mix.outputs[0],nodes['Principled BSDF'].inputs['Base Color'])
        old.user_remap(preview)
        bpy.data.materials.remove(old)
        for node in preview.node_tree.nodes:
            if node.type=='TEX_IMAGE':
                tile = maps[node.label]
                rel = '../../../' + str(tile.relative_to(ART))
                node.image.filepath = '//' + rel
                for spec in manifest['assets'].values():
                    if name in spec['materials']:
                        spec['textures'][tile.stem]=rel
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(HERE/manifest['source']),compress=True)
    (HERE/'art_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')


if __name__=='__main__':
    build()
