"""Build the nine over-budget placed body meshes from their original baked Blender sculpts.

Run in Blender with -- followed by optional kit names. Leave each source .blend intact.
The FBX contains three independent reductions of the same posed source, with the pool
quad and the original material order at every distance.
"""
import json
from pathlib import Path
import sys

import bpy
import numpy as np

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from fbx_lods import L, box, tris  # noqa: E402

BODIES = ['Dink_Dead']+['Corpse_'+s for s in (
    'Maiden','Mother','Mother_Joppa','Soldier','Peasant','Merchant','Merchant_Green','Girl')]


def pose(source, name):
    xyz = L.co(source)
    pool = sorted({v for p in source.data.polygons if p.material_index==1 for v in p.vertices})
    assert len(pool)==4
    if name=='Dink_Dead':
        # The baked back accessories lift the entire body. Rest the pelvis, shoulders,
        # skull, both hands and heels on the floor, preserving the raised knees.
        x,y,z = xyz.T
        along = .906308*x-.422618*y
        side = .422618*x+.906308*y
        drop = np.interp(along,[-.88,-.64,-.42,-.20,.05,.26,.45,.64,.84],
                         [.045,.028,.038,.117,.17,.143,.113,.138,.139])
        drop += np.clip((np.abs(side)-.245)/.255,0,1)*.082
        drop += np.clip((-along-.47)*4.,0,1)*np.clip(-side*.13,-.019,.023)
        z -= drop
    # Flatten only the material tucked underneath the body. A negative spike in the
    # source would lift the whole mesh, including the ground sheet, by its depth.
    z = xyz[:,2]
    z[:] = np.where(z<.012,.012*np.exp(np.minimum(0,z/.012-1)),z)
    if name=='Corpse_Mother':
        # The authored replacement on screen 1 uses the sculpt pivot directly,
        # with the bottom of the dress tucked into the floorboards.
        z[:] = L.co(source)[:,2]
    else:
        z[:] -= z.min()
    z[pool] = .004
    L.set_co(source,xyz)
    source.data.update()


def part(source, mesh_name, target):
    o = L.dup(source,mesh_name)
    count = tris(source)
    L.mod(o,'DECIMATE',ratio=target/count,use_collapse_triangulate=True)
    L.apply_mods(o)
    o.data.name = o.name
    # A collapse through a curved fold may push an extremum out of the pose.
    pts,ref = L.co(o),L.co(source)
    # Keep the silhouette extents of the body and the quad independently.
    # Shrinking the body with the whole bounding box distorts the pool UVs.
    def vertices(mesh):
        return sorted({v for p in mesh.data.polygons if p.material_index==0 for v in p.vertices})
    body = vertices(o)
    rest = ref[vertices(source)]
    keep = pts[body]
    unit = (keep-keep.min(0))/np.ptp(keep,axis=0)
    pts[body] = rest.min(0)+unit*np.ptp(rest,axis=0)
    L.set_co(o,pts)
    o.data.update()
    if [m.name for m in o.data.materials]!=[m.name for m in source.data.materials]:
        raise ValueError(f'{mesh_name} material slots changed')
    if len(o.data.uv_layers)!=len(source.data.uv_layers):
        raise ValueError(f'{mesh_name} lost the baked UVs')
    if max(abs(a-b) for a,b in zip(box(source,1),box(o,1)))>.001:
        raise ValueError(f'{mesh_name} ground sheet changed')
    return o


def bake_pose(name, source, high):
    import build_gore as gore
    path = TOOLS.parent/name
    original_count = tris(source)+2
    # The old hair strips include zero-area UVs. Averaging their island
    # scales before repacking collapsed the entire atlas into its border.
    source.data.materials.clear()
    L.mod(source,'DECIMATE',ratio=19490/tris(source),use_collapse_triangulate=True)
    L.apply_mods(source)
    L.smart_uv(source,angle=66,margin=.00043)
    m = source.data
    m.calc_loop_triangles()
    uv = np.array([v.uv[:] for v in m.uv_layers.active.data])
    a,b,c = uv[np.array([t.loops[:] for t in m.loop_triangles])].transpose(1,0,2)
    u,v = b-a,c-a
    area = np.abs(u[:,0]*v[:,1]-u[:,1]*v[:,0])*.5
    if area.sum()<.2 or np.any(area<1.e-11):
        raise ValueError(f'{name} invalid UVs, coverage {area.sum():.4f}')
    print('UV area',name,area.sum(),flush=True)
    files,stats = L.bake_set(source,list(high),2048,str(path),name+'_PR',
                             extrude=.005,maxdist=.022,alpha=True,ss=2,spp_ao=32,margin=4,ao_floor=.25)
    L.assign(source,L.game_material('MI_'+name+'_PR',files,alpha='CLIP'))
    row = json.loads((path/'manifest.json').read_text())
    images = {k:str(path/('T_'+name+'_Pool_'+k+'.png')) for k in ('BC','N','ORM')}
    sheet = gore.sheet_card(name+'_Pool',row['pool_card_m'],images)
    source.data.uv_layers.active.name='UVMap'
    source = L.join([source,sheet],'SM_'+name+'_PR')
    return source,original_count,dict(bake_stats=stats,body_uv_area=round(float(area.sum()),5))


def repair_normals(obj):
    # A fold on a thin strip can put opposite faces in a single smoothing fan.
    # Separate just the affected faces before writing FBX. Re-importing an FBX
    # in Blender silently replaces zero normals, so check the source directly.
    mesh = obj.data
    fixed = 0
    while True:
        mesh.update()
        bad = {i for i,n in enumerate(mesh.corner_normals) if n.vector.length_squared < .8}
        if not bad:
            return fixed
        faces = [f for f in mesh.polygons if f.use_smooth and any(i in bad for i in f.loop_indices)]
        if not faces:
            raise ValueError(f'{obj.name} still has {len(bad)} invalid corners')
        for face in faces:
            face.use_smooth = False
        fixed += len(faces)


def prepare_tangents(obj):
    """Give a collapsed UV triangle a local direction inside its bake padding."""
    mesh = obj.data
    fixed = 0
    for attempt in range(5):
        mesh.update()
        mesh.calc_tangents()
        bad = {l.index for l in mesh.loops if l.bitangent.length_squared < .98 or l.tangent.length_squared < .98}
        mesh.free_tangents()
        if not bad:
            return fixed
        uv = mesh.uv_layers.active.data
        replace = set()
        for f in mesh.polygons:
            if not any(i in bad for i in f.loop_indices):
                continue
            assert len(f.vertices)==3 and f.material_index==0
            # Hard split a cancelling fan. A small offset on this face only
            # breaks a repeated UV without moving the neighbouring islands.
            f.use_smooth = False
            replace.update(f.loop_indices)
            # Compressed cloth under the body can become so thin that the
            # MikkTSpace corner angle rounds to zero. Open the narrowest
            # altitude just enough to retain a direction in single precision.
            if attempt:
                points = [mesh.vertices[v] for v in f.vertices]
                a,b,c = max(((points[i],points[i-1],points[i-2]) for i in range(3)),
                            key=lambda p: (p[0].co-p[1].co).length_squared)
                edge = b.co-a.co
                span = c.co-a.co
                altitude = span-span.project(edge)
                minimum = min(.00025,edge.length*.002)
                if 0 < altitude.length < minimum:
                    c.co += altitude.normalized()*(minimum-altitude.length)
            for i,(x,y) in zip(f.loop_indices, ((-1,-1),(1,0),(0,1))):
                u,v = uv[i].uv
                offset = (.03*2**attempt)/2048
                uv[i].uv = u+x*offset,v+y*offset
            fixed += 1
        if mesh.has_custom_normals:
            mesh.normals_split_custom_set([
                (0.,0.,0.) if i in replace else n.vector[:] for i,n in enumerate(mesh.corner_normals)])
        repair_normals(obj)
    raise ValueError(f'{obj.name} unresolved tangents {len(bad)}')


def build(name):
    path = TOOLS.parent/name
    asset = 'SM_'+name+'_PR'
    if name in ('Dink_Dead','Corpse_Soldier'):
        import build_gore as gore
        source,count,bake = gore.person2(name,refit=bake_pose)
    else:
        bpy.ops.wm.open_mainfile(filepath=str(path/(asset+'.blend')))
        source = bpy.data.objects[asset]
        count,bake = tris(source),{}
    pose(source,name)
    rows,objects = [],[]
    for i,goal in enumerate((19500,9950,5400)):
        if not i and bake:
            obj = L.dup(source,asset+'_LOD0')
        else:
            obj = part(source,asset+f'_LOD{i}',goal)
        fixes = repair_normals(obj)
        tangent_fixes = prepare_tangents(obj)
        ref = objects[0] if i else source
        error = max(abs(a-b) for a,b in zip(box(ref,0),box(obj,0)))
        rows.append(dict(lod=i,triangles=tris(obj),flat_faces_for_cancelled_normals=fixes,
                         tangent_repairs=tangent_fixes,body_bounds_change_cm=round(error,3)))
        objects.append(obj)
    print('FITTED',name,rows,flush=True)
    assert 20000>=rows[0]['triangles']>rows[1]['triangles']>rows[2]['triangles']>0
    L.export_fbx(str(path/(asset+'.fbx')),objects,use_tspace=True)
    p = path/'manifest.json'
    m = json.loads(p.read_text())
    b = box(objects[0])
    m.update(bake)
    m.update(lod0_triangles=rows[0]['triangles'],lods=rows,source_triangles=count,
             bounds_min_m=[round(v*.01,5) for v in b[:3]],bounds_max_m=[round(v*.01,5) for v in b[3:]],
             dimensions_m=[round((b[i+3]-b[i])*.01,4) for i in range(3)],
             lod_build=f'blender -b --factory-startup --python-exit-code 1 --python tools/fit_bodies.py -- {name}')
    p.write_text(json.dumps(m,indent=1))


if __name__=='__main__':
    names = sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
    for name in names or BODIES:
        if name not in BODIES:
            raise ValueError(name)
        build(name)
