"""Eroded sea cliffs. Match every outer height sample and pin shared cap ends in all LODs."""
import hashlib
import json
import math
from pathlib import Path
import random
import sys

import bmesh
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
from terrain_fit import ground, position

SOURCE = 'Headlands.blend'
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version = 0


def clamp(x):
    return max(0.,min(1.,x))


def pixel(side,t,depth=0.):
    return {'N':(t,depth),'E':(600.-depth,t),'S':(600.-t,400.-depth),'W':(depth,400.-t)}[side]


def profile(info,edge,t):
    side = edge['side']
    px = pixel(side,t)
    x,y = position(info,*px)
    h = ground(info,*px)
    origin = Vector((x,y))
    normal = Vector(edge['normal'])
    out = normal.copy()
    taper = 1.
    for end,d in [('start',t-edge['lo']),('end',edge['hi']-t)]:
        if end in edge:
            out = out.lerp(Vector(edge[end]),clamp(1.-d/114.)**1.5)
        else:
            taper = min(taper,clamp(d/47.))
    # Coherent ridges at three wavelengths, continuous across map changes.
    spur = .5+.24*math.sin(.242*x+.305*y)+.17*math.sin(.67*x-.73*y)+.09*math.cos(1.92*x+1.7*y)
    nick = math.sin(3.91*x+2.89*y)
    width = .31+taper*(1.01+4.21*spur+min(1.4,max(0.,h)*.48))
    lip = .13+taper*(.22+1.89*spur+.22*nick)
    peak = max(h+.06,.13)+taper*(.12+1.36*spur**2+.143*nick)-.44*(1.-taper)
    return origin,out,normal,h,spur,nick,width,lip,peak,taper


def model(name,info,pivot,lod,rocks,shingle):
    ox,oy = position(info,*pivot)
    base = max(0.,ground(info,*pivot))
    bm = bmesh.new()
    stain = bm.verts.layers.float_vector.new('stain')
    snow = len(info['materials'])==2

    def vert(p,h,weather):
        v = bm.verts.new((p.x-ox,p.y-oy,h-base))
        v[stain] = weather
        return v

    def face(points,ice=False):
        f = bm.faces.new(points)
        f.material_index = int(snow and ice)
        return f

    for edge in info['edges']:
        previous = None
        # The landward seam and the corner joints stay put even at distance.
        for t in range(edge['lo'],edge['hi']+1,10):
            p,out,normal,h,spur,nick,w,lip,peak,taper = profile(info,edge,t)
            # Sink the inner rim below land. On the inaccessible side, lay
            # a broken shoulder over the seam, including snow below sea level.
            guard = 0. if edge['walk_edge'] else taper
            if edge.get('start_low'):
                guard *= clamp((t-edge['lo'])/44.)
            if edge.get('end_low'):
                guard *= clamp((edge['hi']-t)/44.)
            bury = .22+guard*(.32+1.06*spur+.16*nick)
            root = min(ground(info,*pixel(edge['side'],t,10*bury))-.14,h-.17)
            edge_z = h+.035+guard*(max(.0,.19-h)+.12+.41*spur+.088*nick)
            peak = max(peak,edge_z+.07*taper)
            apron = max(peak*.49,.08)+taper*(.06*nick-.08)-.43*(1.-taper)
            moss = clamp(.62*spur+.18*nick)
            strata = [
                (-bury,root,(.45,moss,.08)),
                (0.,edge_z,(.29,moss,.14)),
                (lip,peak,(.14,moss,.17)),
                (lip+.28*(w-lip),apron,(.31,moss*.49,.10)),
                (.89*w,.04+.23*spur+.18*nick-.40*(1.-taper),(.51,.08,.04)),
                (w,-.54,(.92,.02,0.)),
                (-bury,min(root-.36,-1.85),(.89,.04,0.))]
            keep = ((0,1,2,3,4,5,6),(0,1,2,3,5,6),(0,1,2,5,6))[lod]
            ring = [vert(p+out*strata[i][0],*strata[i][1:]) for i in keep]
            if previous:
                for k,a in enumerate(previous):
                    j = (k+1)%len(ring)
                    face([a,ring[k],ring[j]],keep[k]<2)
                    face([a,ring[j],previous[j]],keep[k]<2)
            if t==edge['lo'] or t==edge['hi']:
                cap = ring if t==edge['lo'] else ring[::-1]
                face(cap)
            previous = ring

    # Jointed outliers and partly submerged blocks, sorted by size. The
    # simplified models share the same footprint for the large silhouettes.
    for index,(edge,t,radius,seed) in enumerate(rocks):
        if index>=len(rocks)*(1.,.76,.42)[lod]:
            break
        rng = random.Random(seed)
        if edge is None:
            # These sit in the coves inside the map, away from the ledge.
            x,y,bearing,high = t
            centre = Vector(position(info,x,y))
            angle = math.radians(bearing)
            r = radius
            u = Vector((math.cos(angle),math.sin(angle)))*r
            v = Vector((-math.sin(angle),math.cos(angle)))*r*rng.uniform(.51,.83)
            offset = 1.
        else:
            p,out,normal,h,spur,nick,w,lip,peak,taper = profile(info,edge,t)
            tangent = Vector((normal.y,-normal.x))
            offset = rng.choice([.37,.53,.71,.97,1.26])
            r = min(radius,1.02*w*offset)
            centre = p+out*(offset*w)
            depth = rng.uniform(.49,.89)*r
            angle = rng.uniform(-.52,.52)
            u = (math.cos(angle)*tangent+math.sin(angle)*normal)*r
            v = (-math.sin(angle)*tangent+math.cos(angle)*normal)*depth
            high = max(0.,peak*(1.-offset)) + r*rng.uniform(.39,.83)
        theta = rng.uniform(0.,math.tau)
        tilt = rng.uniform(-.45,.45)
        iron,moss = rng.uniform(.13,.65),rng.uniform(.05,.63)
        low = edge is None and r<3.7
        sides = 8 if r>1.2 and not low else 6
        rings = [[],[],[]]
        for i in range(sides):
            t0 = theta+math.tau*i/sides+rng.uniform(-.17,.17)
            a,b = math.cos(t0),math.sin(t0)
            radial = (a*u+b*v)*rng.uniform(.81,1.12)
            rings[0].append(vert(centre+radial,-1.7 if edge is None else -.68,(.87,.08,.04)))
            z = high*max(.08,.77+a*tilt-.33*b+rng.uniform(-.16,.16))
            shoulder = radial*rng.uniform(.84,1.)
            if not low:
                rings[1].append(vert(centre+shoulder,.45*z,(.42+iron*.49,moss*.36,.06)))
            rings[2].append(vert(centre+radial*rng.uniform(.41,.78),z,(iron,moss,.13)))
        top = vert(centre-.16*v,high,(iron*.84,moss,.16))
        if low:
            rings.pop(1)
        face(rings[0][::-1])
        for i in range(sides):
            for a,b in zip(rings,rings[1:]):
                face([a[i-1],a[i],b[i]])
                face([a[i-1],b[i],b[i-1]])
            face([b[i-1],b[i],top],offset<.78 and r>.68)
    # The bare waterline between the outcrops still follows the map's
    # straight edge. Short fans of splintered rock run out into the water.
    # Their lower tips sit below the sea bed at all three detail levels.
    for x,y,r,bearing,seed in shingle:
        if r < (0.,.66,1.18)[lod]:
            continue
        rng = random.Random(seed)
        centre = Vector(position(info,x,y))
        u = Vector((math.cos(bearing),math.sin(bearing)))*r
        v = Vector((-u.y,u.x))*rng.uniform(.38,.82)
        z = max(-.12,ground(info,x,y))
        rise = rng.uniform(.21,.61)*r
        moss = rng.uniform(.09,.61)
        stain_r = rng.uniform(.15,.58)
        top = vert(centre+u*.15,z+rise,(stain_r,moss,.14))
        toe = vert(centre,-1.72,(.76,.08,0.))
        ring = []
        for a,b in ((-.85,-1.),(.79,-.72),(.87,.81),(-.81,.83)):
            p = centre + u*(a+rng.uniform(-.20,.15)) + v*(b+rng.uniform(-.2,.18))
            ring.append(vert(p,z+rise*rng.uniform(.08,.81)-.12,(.52,moss*.44,.04)))
        for j in range(4):
            face([top,ring[j-1],ring[j]])
            face([toe,ring[j],ring[j-1]])
    bmesh.ops.triangulate(bm,faces=list(bm.faces))
    assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
    assert bm.calc_volume(signed=True)>0.
    bm.normal_update()
    colors = bm.loops.layers.color.new('Weathering')
    uv = bm.loops.layers.uv.new('UVMap')
    for edge in bm.edges:
        edge.smooth = edge.calc_face_angle()<.71
    for f in bm.faces:
        assert f.calc_area()>1e-7
        f.smooth = True
        k = max(range(3),key=lambda i:abs(f.normal[i]))
        for loop in f.loops:
            pt = loop.vert.co
            loop[colors] = (*loop.vert[stain],1.)
            loop[uv].uv = (pt[(k+1)%3]*.41,pt[(k+2)%3]*.41)
    mesh = bpy.data.meshes.new(name+f'_LOD{lod}')
    for key in info['materials']:
        mesh.materials.append(bpy.data.materials[key])
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    mesh.calc_loop_triangles()
    ob = bpy.data.objects.new(mesh.name,mesh)
    bpy.context.collection.objects.link(ob)
    ob.select_set(True)
    return ob


def export(n,info):
    name = f'SM_Headland_{n:03d}'
    samples = []
    rocks = []
    rng = random.Random(10330+n)
    for e in info['edges']:
        lo,hi = e['lo'],e['hi']
        samples.extend(pixel(e['side'],t,25) for t in range(lo,hi+1,10))
        t = lo+23
        while t<hi-19:
            size = rng.uniform(.46,1.84)
            rocks.append((e,t,size,rng.randrange(1<<30)))
            if rng.random()<.58:
                rocks.append((e,t+rng.uniform(6.,14.),size*.54,rng.randrange(1<<30)))
            t += rng.uniform(17.,41.)
    for x,y,r,bearing,high in info.get('shoals',[]):
        rocks.append((None,(x,y,bearing,high),r,rng.randrange(1<<30)))
    budget = (3000-14*len(samples))//46
    rocks = sorted(rocks,key=lambda r:-r[2])[:budget]
    shingle = []
    if info.get('shingle'):
        used = 14*len(samples) + sum(22 if e is None and r<3.7 else 46 if r>1.2 else 34 for e,_,r,_ in rocks)
        for x0,y0,x1,y1,count,spread,size in info['shingle']:
            angle = math.atan2(y0-y1,x1-x0)
            for j in range(count):
                t = (j+rng.random())/count
                x = x0+t*(x1-x0)+rng.uniform(-spread,spread)
                y = y0+t*(y1-y0)+rng.uniform(-spread,spread)
                r = rng.uniform(.25,1.)*size
                shingle.append((x,y,r,angle+rng.uniform(-.51,.51),rng.randrange(1<<30)))
        shingle.sort(key=lambda item:-item[2])
        shingle = shingle[:max(0,(3000-used)//8)]
    pivot = [10*round(sum(p[i] for p in samples)/len(samples)/10.) for i in (0,1)]
    bpy.ops.object.select_all(action='DESELECT')
    levels = [model(name,info,pivot,i,rocks,shingle) for i in range(3)]
    bpy.context.view_layer.objects.active = levels[0]
    bpy.context.view_layer.update()
    tris = [len(ob.data.loop_triangles) for ob in levels]
    assert 0<tris[2]<tris[1]<tris[0]<=3000,(n,tris)
    size = []
    for i in range(3):
        values = [p[i] for ob in levels for p in ob.bound_box]
        size.append(round(max(values)-min(values),4))
    bpy.ops.export_scene.fbx(filepath=str(ROOT/(name+'.fbx')),use_selection=True,object_types={'MESH'},
        apply_unit_scale=True,apply_scale_options='FBX_SCALE_ALL',axis_forward='Y',axis_up='Z',
        mesh_smooth_type='EDGE',use_triangles=True,use_tspace=True,bake_anim=False,path_mode='STRIP')
    for i,ob in enumerate(levels):
        ob.location = ((len(rows)%7)*98.,-(len(rows)//7)*89.,0.)
        if i:
            ob.hide_render = True
            ob.hide_set(True)
    item = dict(name=name,screen=n,px=pivot,source_blend=SOURCE,fbx=name+'.fbx',families=['cliff_face'],
                dimensions_m=size,materials=info['materials'],stones=len(rocks)+len(shingle),collision_hulls=0,open_edges=0,
                fit_sha256=hashlib.sha256(json.dumps(info,sort_keys=True).encode()).hexdigest())
    item['class'] = 'kit_piece'
    for i,count in enumerate(tris):
        item[f'lod{i}_triangles'] = count
    return item


data = json.loads((ROOT.parents[3]/'Saved/Headlands/fit.json').read_text())
palette = {}
for key in sorted({k for info in data.values() for k in info['materials']}):
    mat = bpy.data.materials.new(key)
    palette[key] = dict(existing=True)
    if key=='MI_Env_Terrain_Snow':
        palette[key]['folder'] = '/Game/Dink/Materials/Environment'
        mat.diffuse_color = (.85,.89,.93,1.)
    else:
        mat.diffuse_color = (.39,.27,.13,1.) if 'Sandstone' in key else (.23,.21,.19,1.)
rows = []
for n in sorted(map(int,data)):
    rows.append(export(n,data[str(n)]))
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/SOURCE),compress=True)
group = dict(schema='dink-structures/1',source_blend=SOURCE,modules=rows,
             integration=dict(materials=palette),
             source='Installed textures from PhotorealPass/Outcrops, Escarpment and Terrain.')
(ROOT/'manifest.json').write_text(json.dumps(group,indent=1)+'\n')
