"""Blender source for shallow granite plates, fitted to the installed terrain by Scripts/rock_beds.py."""
from pathlib import Path
import math
import sys
import json
import random
import hashlib

import bpy
import bmesh
from mathutils import Vector

ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
from terrain_fit import ground, position

PROJECT = ROOT.parents[3]
survey = json.loads((PROJECT/'Saved/RockBeds/fit.json').read_text())
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version = 0
mats = ('MI_Outcrop_Granite', 'MI_Outcrop_Lichen')
for name in mats:
    bpy.data.materials.new(name)


def edge_counts(stones):
    """Allocate the 3000 triangles first to the broadest and tallest lips."""
    # The near shell uses four triangles per edge, including its hidden back.
    # Start with four edges per chip. Spend each additional edge where the
    # error of the inscribed polygon would otherwise be greatest.
    counts = [4]*len(stones)
    weights = [math.sqrt(a*b) + 19.*h for x,y,a,b,theta,h,seed in stones]
    for _ in range(750-sum(counts)):
        cost = [w*(1.-math.cos(math.pi/k)) if k<11 else 0. for w,k in zip(weights,counts)]
        if max(cost)<.137:
            break
        counts[cost.index(max(cost))] += 1
    return counts


def mesh(info, level, name, pivot):
    pm, pn = position(info,*pivot)
    ph = max(0.,ground(info,*pivot))
    bm = bmesh.new()
    shade = bm.verts.layers.float_vector.new('patina')
    for edges,(x,y,a,b,theta,rise,seed) in zip(edge_counts(info['stones']),info['stones']):
        count = (edges, max(3,round(edges*.72)), max(3,round(edges*.54)))[level]
        rng = random.Random(seed)
        c,s = math.cos(theta),math.sin(theta)
        phase = rng.random()*math.tau
        strike = rng.uniform(-.41,.41)
        oxide = rng.uniform(.54,.88) if info['material']==mats[0] else rng.uniform(.33,.73)
        moss = rng.random()**3
        vein = rng.uniform(.0,.56)
        slant = .21*math.cos(phase*6)
        dip = rng.uniform(.38, .89)
        blade = rng.uniform(.25, .85)
        # Faceted roots penetrate the bed. Each shoulder and its chipped lip
        # share the same fracture direction at all three levels of detail.
        def vertex(u,v,dz,stain):
            px,py = x+c*u-s*v,y+s*u+c*v
            east,north = position(info,px,py)
            h = ground(info,px,py)
            p = bm.verts.new((east-pm,north-pn,h-ph+dz))
            p[shade] = (min(1., oxide+stain), moss*(.55+.45*stain), vein*.074)
            return p

        rings = [[],[]] if level<2 else [[]]
        for j in range(count):
            angle = math.tau*j/count + phase + rng.uniform(-.11,.11)
            ca,sa = math.cos(angle),math.sin(angle)
            # Two shears and a clipped nose give each plate a cleavage
            # plane. One edge dives back into the bed under the gravel.
            denom = max(abs(ca), abs(sa), .83*abs(ca+sa), .57*abs(ca-sa))
            length = (.77+.105*math.sin(3.*angle+phase)+rng.uniform(-.112,.112))/denom
            u = a*(ca+slant*sa)*length
            v = b*sa*length*(1.+.24*ca)
            exposure = .45 + strike*ca - dip*sa
            cap = rise*min(.98,exposure) - max(0., sa-.34)*.032
            # The convex underside tapers to a single buried point. Keep
            # the shoulder at terrain height so the lip still casts a shadow.
            if level<2:
                rings[0].append(vertex(u,v,min(cap-.013,cap*.45)-.006,.43))
            k = rng.uniform(.54,.87) if level<2 else .99
            rings[-1].append(vertex(u*k,v*k,cap if level<2 else cap*.54,.12 if sa>.3 else -.04))
        peak = vertex(a*.135*strike,-b*.28*blade,rise,-.085)
        root = vertex(0.,0.,-.16-a*.017,.67)
        for j in range(count):
            for lo,hi in zip(rings,rings[1:]):
                bm.faces.new([lo[j-1],hi[j-1],hi[j]])
                bm.faces.new([lo[j-1],hi[j],lo[j]])
            bm.faces.new([peak,rings[-1][j],rings[-1][j-1]])
            bm.faces.new([root,rings[0][j-1],rings[0][j]])
    assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
    assert bm.calc_volume(signed=True)>0 and min(f.calc_area() for f in bm.faces)>1.e-7
    bm.normal_update()
    colours = bm.loops.layers.color.new('Weathering')
    uv = bm.loops.layers.uv.new('UVMap')
    for e in bm.edges:
        e.smooth = e.calc_face_angle() < .56
    for f in bm.faces:
        f.smooth = True
        axis = max(range(3),key=lambda i:abs(f.normal[i]))
        for loop in f.loops:
            p = loop.vert.co
            loop[colours] = (*loop.vert[shade],1.)
            loop[uv].uv = (p[(axis+1)%3]*.52,p[(axis+2)%3]*.52)
    me = bpy.data.meshes.new(name+f'_LOD{level}')
    me.materials.append(bpy.data.materials[info['material']])
    bm.to_mesh(me)
    bm.free()
    me.update()
    me.calc_loop_triangles()
    assert len(me.loop_triangles)<=3000
    ob = bpy.data.objects.new(me.name,me)
    bpy.context.collection.objects.link(ob)
    ob.select_set(True)
    return ob


rows = []
for key,info in survey.items():
    n = int(key)
    name = f'SM_RockBed_{n:03}'
    info['material'] = mats[int(n>160 and n not in (505,735))]
    pivot = [int(round(sum(t[i] for t in info['stones'])/len(info['stones'])/10))*10 for i in (0,1)]
    bpy.ops.object.select_all(action='DESELECT')
    levels = [mesh(info,i,name,pivot) for i in range(3)]
    bpy.context.view_layer.objects.active=levels[0]
    bpy.context.view_layer.update()
    bpy.ops.export_scene.fbx(filepath=str(ROOT/(name+'.fbx')),use_selection=True,object_types={'MESH'},
                             apply_unit_scale=True,apply_scale_options='FBX_SCALE_ALL',axis_forward='Y',axis_up='Z',
                             mesh_smooth_type='EDGE',use_triangles=True,use_tspace=True,bake_anim=False,path_mode='STRIP')
    row = dict(name=name, fbx=name+'.fbx', screen=n, px=pivot, source_blend='RockBeds.blend',
               families=['rock_mass'], materials=[info['material']], open_edges=0, collision_hulls=0,
               dimensions_m=[round(d,4) for d in levels[0].dimensions], stones=len(info['stones']),
               fit_sha256=hashlib.sha256(json.dumps(info,sort_keys=True).encode()).hexdigest())
    row['class']='kit_piece'
    for i,ob in enumerate(levels):
        row[f'lod{i}_triangles'] = len(ob.data.loop_triangles)
        if i:
            ob.hide_render=True
            ob.hide_set(True)
    rows.append(row)
    # A catalogue in the source file. Each FBX was exported at its own origin.
    for ob in levels:
        ob.location = ((len(rows)-1)%4*65., -((len(rows)-1)//4)*45., 0.)
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'RockBeds.blend'),compress=True)
manifest = dict(schema='dink-structures/1', source_blend='RockBeds.blend', modules=rows,
                integration=dict(materials={name:dict(existing=True) for name in mats}),
                source='Granite and lichen materials of Outcrops. See Structures/Sets/FieldBoulder/set.json for attribution.')
(ROOT/'manifest.json').write_text(json.dumps(manifest,indent=1)+'\n')
