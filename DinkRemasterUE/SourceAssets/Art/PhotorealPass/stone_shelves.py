"""Blender export shared by the terrain-fitted sandstone, granite and basalt."""
import hashlib
import json
import math
import random

import bmesh
import bpy

from terrain_fit import ground, position


ROUNDED = False   # build(..., rounded=True): the closest level of every stone gets cut corners and a domed top


def chaikin(ring):
    """One round of corner cutting on a closed ring of (u,v,z,dirt). Every new point lies on an old edge,
    so the footprint and the heights stay inside the fitted shell."""
    out = []
    for k,p in enumerate(ring):
        q = ring[(k+1)%len(ring)]
        out.append(tuple(.75*a+.25*b for a,b in zip(p,q)))
        out.append(tuple(.25*a+.75*b for a,b in zip(p,q)))
    return out


def shape(stone,lod,extra_cut=False):
    """Return an irregular ring mesh in local map pixels with heights relative to the ground."""
    x,y,a,b,theta,h,edges,seed = stone
    vertices,faces = [],[]
    rng = random.Random(seed)
    c,s = math.cos(theta),math.sin(theta)
    skew = rng.uniform(-.18,.18)
    dip = rng.uniform(-.41,.41)
    iron = rng.uniform(.06,.47)
    moss = rng.random()**3
    shade = rng.uniform(.23,.73)
    phase = rng.uniform(0.,math.tau)
    tall = h>.29
    n = (edges,max(3,round(edges*.76)),max(3,round(edges*.54)))[lod]
    # Keep the wide shoulder where the rock meets the ground. A tilted
    # cap with one buried edge follows the grain across the whole group.
    rings = [[] for _ in range(3 if tall and lod==0 else 1 if lod==2 else 2)]
    def vertex(u,v,z,dirt):
        assert math.hypot(u,v)<1.17
        px,py=x+c*a*u-s*b*v,y+s*a*u+c*b*v
        assert 0.<=px<=600 and 0.<=py<=400
        tint=(min(1.,iron+dirt),moss*(.14+.32*dirt),shade*(1.-dirt)*.38)
        vertices.append((px-x,py-y,z,tint))
        return len(vertices)-1
    for k in range(n):
        angle = phase+math.tau*k/n+rng.uniform(-.115,.115)
        u,v = math.cos(angle),math.sin(angle)
        radius = (.80+rng.uniform(-.1,.09)+.044*math.cos(3*angle+phase))/max(abs(u),abs(v),abs(.86*u+.71*v))
        u = (u+skew*v)*radius
        v *= radius
        limit = max(1.,math.hypot(u,v)/1.16)
        u,v = u/limit,v/limit
        rise = h*(.62+dip*u-.45*v+rng.uniform(-.071,.071))
        cap = max(.11*h,min(.99*h,rise)) if tall else min(.97*h,rise)-max(0.,v-.3)*.047
        if lod==2:
            rings[0].append((.93*u,.93*v,.62*cap,.32))
            continue
        rings[0].append((u,v,min(.22*cap-.007,cap-.015),.49))
        if tall and lod==0:
            rings[1].append((.92*u,.92*v,.55*cap,.61))
        factor = rng.uniform(.70,.91)
        rings[-1].append((factor*u,factor*v,cap,.075))
    top = (.24*dip,-.12,h,.0)
    if ROUNDED and lod==0:
        # A ring of four to nine straight edges under one apex is a pyramid: from above a row of them read as
        # triangular shards (audit of 23 Dec 2026). Cut the corners of every ring, twice on selected small stones, and put
        # a shoulder ring between the rim and the apex so the top is a worn dome.
        for _ in range(2 if extra_cut else 1):
            rings = [chaikin(ring) for ring in rings]
        n = len(rings[0])
        rings.append([(u+(top[0]-u)*.5,v+(top[1]-v)*.5,z+(top[2]-z)*.8,.04) for u,v,z,_ in rings[-1]])
    rings = [[vertex(*point) for point in ring] for ring in rings]
    crown = vertex(*top)
    heel = vertex(0.,0.,-.21-.014*a,.75)
    for k in range(n):
        faces.append([heel,rings[0][k-1],rings[0][k]])
        for left,right in zip(rings,rings[1:]):
            faces.append([left[k-1],right[k-1],right[k]])
            faces.append([left[k-1],right[k],left[k]])
        faces.append([crown,rings[-1][k],rings[-1][k-1]])
    return vertices,faces


def lifted(info,x,y,level,scale):
    vertices,faces = level
    pts = []
    for u,v,z,tint in vertices:
        a,b = x+u*scale,y+v*scale
        pts.append((a,b,ground(info,a,b)+z,tint))
    return pts,faces


def clearance(info,level):
    """Check edges and face centres as well as the designed heights at vertices."""
    pts,faces = level
    peak = -1.
    for i,j,k in faces:
        a,b,c = pts[i],pts[j],pts[k]
        for u,v in ((a,b),(b,c),(c,a)):
            peak = max(peak,(u[2]+v[2])*.5-ground(info,(u[0]+v[0])*.5,(u[1]+v[1])*.5))
        peak = max(peak,(a[2]+b[2]+c[2])/3.-ground(info,(a[0]+b[0]+c[0])/3.,(a[1]+b[1]+c[1])/3.))
    return peak


def slabs(stone):
    """Split the broader, walkable outcrops along their bedding planes."""
    x,y,a,b,theta,h,edges,seed = stone
    if h>.052 or edges<8:
        yield stone
        return
    rng = random.Random(seed+1139)
    # Each row gives a centre and two radii in the fitted ellipse.
    # Split the available ring edges between the pieces.
    sign = rng.choice((-1.,1.))
    along = rng.uniform(-.24,.24)
    if rng.random()<.64:
        parts = [
            (along,-sign*.285,rng.uniform(.58,.84),rng.uniform(.27,.42),edges-4),
            (-along,sign*rng.uniform(.41,.59),rng.uniform(.24,.61),rng.uniform(.13,.27),4)]
    else:
        parts = [(0.,0.,rng.uniform(.61,.96),rng.uniform(.33,.85),edges)]
    c,s = math.cos(theta),math.sin(theta)
    for u,v,du,dv,count in parts:
        # Contain the whole shell, including the 16% shoulder allowance.
        factor = max(1.,math.hypot(abs(u)+1.16*du,abs(v)+1.16*dv)/1.16)
        ax,by = a*u/factor,b*v/factor
        px,py = x+c*ax-s*by,y+s*ax+c*by
        yield (px,py,a*du/factor,b*dv/factor,theta,h*rng.uniform(.65,1.),count,rng.randrange(1000000))


def extra_cuts(stones):
    """Keep the first rounding and dome on every stone. Spend remaining triangles on broad silhouettes."""
    if not ROUNDED:
        return set()
    # Two triangles per ring edge, including the fans at crown and heel.
    costs = [4 * edges * (4 if height > .29 else 3) for *_, height, edges, seed in stones]
    remaining = 10000 - sum(costs)
    assert remaining >= 0, 'rounded base exceeds the kit piece limit'
    selected = set()
    candidates = (i for i, stone in enumerate(stones) if stone[6] < 6)
    for i in sorted(candidates, key=lambda i: stones[i][2] * stones[i][3], reverse=True):
        if costs[i] <= remaining:
            selected.add(i)
            remaining -= costs[i]
    return selected


def fitted(info):
    levels = [[],[],[]]
    highest = 0.
    changed = 0
    stones = [s for site in info['stones'] for s in slabs(site)]
    cuts = extra_cuts(stones)
    for index, stone in enumerate(stones):
        x,y = stone[:2]
        shapes = [shape(stone,lod,index in cuts) for lod in range(3)]
        scale = 1.
        while True:
            projected = [lifted(info,x,y,level,scale) for level in shapes]
            if stone[5]>.052:
                break  # The entire hull is in a closed pocket.
            peak = max(clearance(info,level) for level in projected)
            if peak<=.071:
                highest = max(highest,peak)
                break
            scale *= .78
            assert scale>.04,(x,y,stone,peak)
        changed += scale<1.
        for level,mesh in zip(levels,projected):
            level.append(mesh)
    return levels,changed,highest


def model(name,info,pivot,lod,level,material):
    origin = position(info,*pivot)
    base = max(0.,ground(info,*pivot))
    bm = bmesh.new()
    tint = bm.verts.layers.float_vector.new('stain')
    for pts,faces in level:
        vertices = []
        for px,py,z,colour in pts:
            wx,wy = position(info,px,py)
            vert = bm.verts.new((wx-origin[0],wy-origin[1],z-base))
            vert[tint] = colour
            vertices.append(vert)
        for indices in faces:
            bm.faces.new([vertices[i] for i in indices])
    assert all(edge.is_contiguous and edge.is_manifold for edge in bm.edges)
    assert bm.calc_volume(signed=True)>0.
    bm.normal_update()
    colours = bm.loops.layers.color.new('Stone')
    uv = bm.loops.layers.uv.new('UVMap')
    for edge in bm.edges:
        edge.smooth=edge.calc_face_angle()<.59
    for face in bm.faces:
        assert face.calc_area()>1e-7
        face.smooth=True
        normal=max(range(3),key=lambda i:abs(face.normal[i]))
        for corner in face.loops:
            p=corner.vert.co
            corner[colours]=(*corner.vert[tint],1.)
            corner[uv].uv=(p[(normal+1)%3]*.59,p[(normal+2)%3]*.59)
    mesh=bpy.data.meshes.new(name+f'_LOD{lod}')
    mesh.materials.append(bpy.data.materials[material])
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    mesh.calc_loop_triangles()
    ob=bpy.data.objects.new(mesh.name,mesh)
    bpy.context.collection.objects.link(ob)
    ob.select_set(True)
    return ob


def export(n,info,root,source,prefix,material,slot):
    name=f'{prefix}_{n:03d}'
    stones=info['stones']
    pivot=[round(sum(t[i] for t in stones)/len(stones)/10.)*10 for i in (0,1)]
    bpy.ops.object.select_all(action='DESELECT')
    shells,changed,peak = fitted(info)
    levels = [model(name,info,pivot,i,level,material) for i,level in enumerate(shells)]
    bpy.context.view_layer.objects.active=levels[0]
    bpy.context.view_layer.update()
    tris=[len(ob.data.loop_triangles) for ob in levels]
    assert 0<tris[2]<tris[1]<tris[0]<=(10000 if ROUNDED else 3000),tris
    size=[]
    for i in range(3):
        values=[p[i] for ob in levels for p in ob.bound_box]
        size.append(round(max(values)-min(values),4))
    bpy.ops.export_scene.fbx(filepath=str(root/(name+'.fbx')),use_selection=True,object_types={'MESH'},
        apply_unit_scale=True,apply_scale_options='FBX_SCALE_ALL',axis_forward='Y',axis_up='Z',
        mesh_smooth_type='EDGE',use_triangles=True,use_tspace=True,bake_anim=False,path_mode='STRIP')
    for i,ob in enumerate(levels):
        ob.location=((slot%9)*80.,-(slot//9)*55.,0.)
        if i:
            ob.hide_render=True
            ob.hide_set(True)
    item=dict(name=name,screen=n,px=pivot,source_blend=source,fbx=name+'.fbx',families=['cliff_face'],
              dimensions_m=size,materials=[material],stones=len(shells[0]),collision_hulls=0,open_edges=0,
              refitted=changed,max_shallow_sample_m=round(peak,5),
              fit_sha256=hashlib.sha256(json.dumps(info,sort_keys=True).encode()).hexdigest())
    item['class']='kit_piece'
    for i,count in enumerate(tris):
        item[f'lod{i}_triangles']=count
    return item



def build(root,prefix,description,default_material=None,rounded=False):
    global ROUNDED
    ROUNDED = rounded
    source = root.name+'.blend'
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    data = json.loads((root.parents[3]/'Saved'/root.name/'fit.json').read_text())
    rows = []
    palette = {}
    for n in sorted(map(int,data)):
        info = data[str(n)]
        material = info.get('material',default_material)
        if material not in palette:
            palette[material] = dict(existing=True)
            colour = {'MI_Hellfire_Basalt':(.14,.11,.09,1.),'MI_Outcrop_Granite':(.31,.31,.33,1.)}
            bpy.data.materials.new(material).diffuse_color = colour.get(material,(.35,.19,.1,1.))
        rows.append(export(n,info,root,source,prefix,material,len(rows)))
    bpy.ops.wm.save_as_mainfile(filepath=str(root/source),compress=True)
    group = dict(schema='dink-structures/1',source_blend=source,modules=rows,
                 integration=dict(materials=palette),source=description)
    (root/'manifest.json').write_text(json.dumps(group,indent=1)+'\n')
