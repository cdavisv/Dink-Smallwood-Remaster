"""Build interlocking walls, freestanding basalt columns and banks of angular lava rubble.
Run with blender -b --factory-startup --python-exit-code 1 --python build_basalt.py.
"""
import json
from math import cos, sin, tau
from pathlib import Path
from random import Random

import bmesh
import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
MATERIAL = 'MI_Hellfire_Basalt'


def formation(kind, seed):
    # Every joint is a plane shared by two consecutive pieces of column.
    # Keep centres, cut angles, wear and tilt independent of tessellation.
    r = Random(seed)
    stones = []

    def column(x, y, radius, height, count, lean, sides=6, aspect=1):
        start = r.uniform(0, tau)
        ring = []
        for i in range(sides):
            a = start + (i + r.uniform(-.14, .14))*tau/sides
            d = radius*r.uniform(.87, 1.11)
            ring.append(Vector((cos(a)*d, sin(a)*d*aspect)))
        z0 = -.28
        rise = height-z0
        planes = []
        for i in range(count+1):
            t = (i + (r.uniform(-.24, .24) if 0 < i < count else 0))/count
            slope = min(.23 if i < count else .55, .17*rise/(count*radius*max(1, aspect)))
            planes.append((z0 + rise*t, r.uniform(-slope, slope), r.uniform(-slope, slope)))
        for i in range(count):
            stones.append((x, y, ring, lean, planes[i], planes[i+1], r.uniform(.87,1.05),
                           r.uniform(.09,.55), r.uniform(.03,.28)))

    if kind.startswith('Wall'):
        # Closed, deeply recessed backs span the cracks between columns.
        for i in range(5):
            column(-2.4+i*1.2, .29, .98, r.uniform(9,10.4), 2, (0.,0.), 6, .79)
        tilt = r.uniform(-.066, .066)
        for i in range(9):
            tall = r.uniform(4.2,9.6)
            column(-2.8+i*.7, r.uniform(-.54,-.27), r.uniform(.41,.69), tall, r.randint(2,4),
                   (tilt+r.uniform(-.041,.041), r.uniform(-.118,.008)), r.choice((5,6,7)))
        for i in range(7):
            column(r.uniform(-2.75,2.75),r.uniform(-1.18,-.75),r.uniform(.29,.65),r.uniform(.54,3.9),
                   r.randint(1,2), (tilt,r.uniform(-.19,.1)),r.choice((5,6)))
    elif kind == 'Vault':
        # The roof is the underside of an older flow. Columns end at different
        # lengths and overlap at the shoulders above the player's sightline.
        for j in range(7):
            for i in range(7):
                x = (i-3)*2.05+.74*(j%2)+r.uniform(-.27,.27)
                y = (j-3)*1.87+r.uniform(-.31,.31)
                h = r.uniform(1.74,3.1)+.66*sin(.77*x-.25*y)
                column(x,y,r.uniform(1.33,1.87),h,1,
                       (r.uniform(-.23,.23),r.uniform(-.16,.16)),r.choice((5,6,7)))
    elif kind == 'Stack':
        for i in range(14):
            a = i*2.39996
            d = .41*i**.5
            column(cos(a)*d,sin(a)*d,r.uniform(.36,.64),r.uniform(4.8,6.4)/(1+d*d*2.7),
                   max(1,4-i//2),(.12,r.uniform(-.08,.01)),r.choice((5,6,7)))
    else:
        for i in range(26):
            x = r.uniform(-1.91,1.91)
            y = r.uniform(-.61,.61)
            radius = r.uniform(.106,.412)
            column(x,y,radius, radius*r.uniform(.42,2.24),1,
                   (r.uniform(-.64,.64),r.uniform(-.52,.52)),r.choice((5,6)),r.uniform(.74,1.32))
    return stones


def surface(stones, level, name, material):
    verts, faces, tint = [], [], []
    for x,y,ring,lean,base,top,scale,soot,pale in stones:
        edges = []
        for i, v in enumerate(ring):
            if level == 0:
                edges.extend([v.lerp(ring[i-1],.075),v.lerp(ring[(i+1)%len(ring)],.085)])
            else:
                edges.append(v)
        sides = len(edges)
        begin = len(verts)
        pitch = min(.075, .145*(top[0]-base[0]))
        rows = [(base,.003,.87), (base,pitch,1), (top,-pitch,.97), (top,-.003,.81)]
        if level == 2:
            rows = [(base,.006,.965), (top,-.006,.91)]
        for j,((z,ax,ay),rise,rad) in enumerate(rows):
            contact = j in (0,len(rows)-1)
            for i,v in enumerate(edges):
                u,w = v*scale*rad
                h = z+rise+u*ax+w*ay
                verts.append((x+h*lean[0]+u,y+h*lean[1]+w,h))
                tint.append((min(1.,soot+.36*contact+.18*(h<.21)),0.,pale*(1. if contact else .25),1.))
            if j:
                low = begin+(j-1)*sides
                for i in range(sides):
                    a,b = low+i,low+(i+1)%sides
                    faces.extend(((a,b,b+sides),(b+sides,a+sides,a)))
        for end in (False,True):
            first = begin + (len(rows)-1)*sides*int(end)
            for i in range(1,sides-1):
                tri = (first,first+i,first+i+1)
                faces.append(tri if end else tri[::-1])

    # The same extrema at every distance keep a joint from opening as the
    # neighbouring module changes LOD. The root sits at the lava plane.
    lo,hi = [list(map(fn,zip(*verts))) for fn in (min,max)]
    if 'Wall' in name:
        target = ((-3.08,-2.33,-.34),(3.08,.94,9.8))
    elif 'Stack' in name:
        target = ((-1.83,-1.76,-.29),(1.83,1.76,5.63))
    elif 'Vault' in name:
        target = ((-8.2,-8.2,0.),(8.2,8.2,4.64))
    else:
        target = ((-2.15,-.91,-.22),(2.15,.91,.68))
    verts = [tuple(target[0][i]+(v[i]-lo[i])/(hi[i]-lo[i])*(target[1][i]-target[0][i])
                   for i in range(3)) for v in verts]
    if 'Vault' in name:
        # Flip both Y and Z to retain the outward winding.
        verts = [(x,-y,-z) for x,y,z in verts]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    assert all(e.is_contiguous and e.is_manifold for e in bm.edges)
    assert bm.calc_volume(signed=True)>0 and min(f.calc_area() for f in bm.faces)>1e-9
    bm.free()
    obj = bpy.data.objects.new(name,mesh)
    bpy.context.collection.objects.link(obj)
    mesh.materials.append(material)
    uv = mesh.uv_layers.new(name='UVMap')
    color = mesh.color_attributes.new(name='Wear',type='BYTE_COLOR',domain='CORNER')
    for face in mesh.polygons:
        nx,ny,nz = map(abs,face.normal)
        for j in face.loop_indices:
            v = mesh.loops[j].vertex_index
            x,y,z = verts[v]
            u,t = (x,y) if nz>max(nx,ny) else ((y,z) if nx>ny else (x,z))
            uv.data[j].uv = (u*.51+.29,t*.51-.12)
            color.data[j].color = tint[v]
    mesh.calc_tangents()
    assert all(l.bitangent.length_squared>.95 for l in mesh.loops)
    return obj


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    mat = bpy.data.materials.new(MATERIAL)
    mat.diffuse_color = (.083,.078,.075,1)
    modules = []
    for j,kind in enumerate(('Wall_A','Wall_B','Wall_C','Stack','Talus','Vault')):
        name = 'SM_Basalt_'+kind
        stones = formation(kind,8931+j*101)
        bpy.ops.object.select_all(action='DESELECT')
        lods = [surface(stones,i,name+f'_LOD{i}',mat) for i in range(3)]
        tris = [len(o.data.polygons) for o in lods]
        print('BASALT',kind,tris,flush=True)
        assert 8000>=tris[0]>tris[1]>tris[2]
        for o in lods:
            o.select_set(True)
        bpy.context.view_layer.objects.active = lods[0]
        bpy.ops.export_scene.fbx(filepath=str(HERE/(name+'.fbx')),use_selection=True,object_types={'MESH'},
            apply_unit_scale=True,apply_scale_options='FBX_SCALE_ALL',axis_forward='Y',axis_up='Z',
            mesh_smooth_type='FACE',use_tspace=True,use_triangles=True,bake_anim=False,path_mode='STRIP')
        for i,o in enumerate(lods):
            o.location.x = (j-2)*6.08
            if i:
                o.hide_render = True
                o.hide_set(True)
        modules.append(dict(name=name,fbx=name+'.fbx',source_blend='Basalt.blend',materials=[MATERIAL],
             dimensions_m=[round(v,4) for v in lods[0].dimensions],families=['lava'],collision_hulls=0,open_edges=0,
             camera_hull=kind.startswith('Wall') or kind=='Stack',
             lod0_triangles=tris[0],lod1_triangles=tris[1],lod2_triangles=tris[2],
             pivot='Upper joint of the hanging vault.' if kind=='Vault' else 'Lava surface. Wall front faces -Y.',
             **{'class':'kit_wall' if kind.startswith('Wall') else 'kit_piece'}))
    bpy.ops.wm.save_as_mainfile(filepath=str(HERE/'Basalt.blend'),compress=True)
    files = {k:'/Game/Dink/Photoreal/Structures/Textures/T_Terrain_FieldBoulder_'+k
             for k in ('BC','N','ORM','Macro','H')}
    row = dict(files=files,tint=[.32,.31,.34],dirt=[.16,.104,.079],dirt_amount=.9,macro=.32,
               pale=[.44,.39,.35],pale_amount=.44,alpha_lead=False)
    out = dict(schema='dink-structures/1',modules=modules,source_blend='Basalt.blend',
               source='Original procedural geometry. Shared rock relief from Structures/Sets/FieldBoulder/set.json.',
               integration=dict(surface_parent='/Game/Dink/Photoreal/Structures/M_Town_Surface',materials={MATERIAL:row}))
    (HERE/'manifest.json').write_text(json.dumps(out,indent=1)+'\n')


if __name__=='__main__':
    build()
