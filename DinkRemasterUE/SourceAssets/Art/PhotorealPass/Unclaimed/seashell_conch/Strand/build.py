"""Build two beach conchs at two detail levels. Run with Blender in background mode."""
from pathlib import Path
from math import cos, sin, pi, exp, radians
import json

import bpy
from mathutils.bvhtree import BVHTree
import numpy as np

HERE = Path(__file__).resolve().parent
MATERIAL = 'MI_Seashell_Conch_PR'
TEX = {k: '../Conch/T_Seashell_Conch_PR_'+k+'.png' for k in ('BC', 'N', 'ORM')}
NAMES = ('SM_Conch_Striped_A', 'SM_Conch_Striped_B')


def shell(alt, lod):
    # The aperture is a hole in the last whorl. Each turn of its rolled
    # edge reuses the previous ring, right down to the recessed inner wall.
    n, spire, body, width = (14, 10, 10, 2) if lod else (20, 16, 10, 3)
    points, faces, uv = [], [], []

    def vertex(p):
        points.append(np.array(p))
        return len(points)-1

    def face(ids, coords):
        for k in range(1, len(ids)-1):
            faces.append((ids[0], ids[k], ids[k+1]))
            uv.extend((coords[0], coords[k], coords[k+1]))

    def section(i, j):
        a = 2*pi*j/n
        # Raised shoulders, with the suture advancing once around each turn.
        if i < 0:
            u = 1 + i/(spire+1)
            t = (3.04 if alt else 3.42)*u - a/(2*pi)
            s = sin(pi*t)**2
            r = (.393 if alt else .439)*u**1.08*(.834+.194*s)
            r *= 1 + .026*cos(8*a+u*4.8)*s
            x = -1 + (.62 if alt else .71)*u
            return x, r*sin(a), r*cos(a)
        u = i/body
        if i > body:
            # Curved tip of the siphonal canal.
            t = i-body
            return .84+.056*t, (.09-.023*t)*sin(a)-.06*t, (.088-.023*t)*cos(a)+.021*t
        x = (-.38 if alt else -.29)*(1-u)+.84*u
        r = (.394 if alt else .438)*(1-u) + .104*u
        flare = sin(pi*u)**1.12
        r += (.266 if alt else .204)*flare*(1.48-u)
        # A staggered row of worn spines and the ribs below them.
        ridge = (.5+.5*cos((6 if alt else 8)*a + 1.6*u+.24*sin(3*a)))**2
        shoulder = exp(-((u-.20)/.135)**2)
        r += (.093 if alt else .068)*ridge*shoulder
        # The whorl grows fastest under the wing. Let the shoulder
        # sweep back into the spire instead of forming a level collar.
        x += .054*cos(a+.52)*sin(pi*u) + .015*sin(3*a)*shoulder
        r += .018*cos(a+4*u)*sin(pi*u)
        r *= 1+.032*flare*cos(9*a-2.7*u)
        x -= .034*ridge*shoulder
        # Round the corners of the aperture as it narrows into the canal.
        a *= 1 - (.30*(1-u)**6+.40*u**5)*max(0, cos(.65*a))**2
        # Widen the outer lip, leaving a narrow, more upright inner lip.
        edge = min(1, max(0, sin(a)*1.4))**3
        wing = edge*flare
        y = r*sin(a)+(.148 if alt else .116)*wing - .04*u**4
        z = r*cos(a)+.085*wing
        if i in (0, body) and abs(j) < width:
            x += (-.031 if i == 0 else .042)*(1-(j/width)**2)
        return x, y, z

    grid = {}
    for i in range(-spire, body+3):
        for j in range(-n//2, n//2):
            if not (0 < i < body and abs(j) < width):
                grid[i, j] = vertex(section(i, j))
    start, end = vertex((-1., 0., 0.)), vertex((1., -.163, .057))

    def band(i, j, half):
        # The centre of the old bake contains fully occluded whorls. Tile
        # the two exposed outer strips, with seams on the side ridges.
        u = .778+.10*(j/(n//2)-half)
        phase = .012*sin(2*pi*j/n + .25) + .006*cos(6*pi*j/n)
        if i <= 2:
            return u, .854+.13*(i+spire)/(spire+2)+phase*sin(pi*(i+spire)/(spire+2))
        return u, .016+.181*(i-2)/body + phase*sin(pi*(i-2)/body)

    for j in range(-n//2, n//2):
        b = j+1 if j+1 < n//2 else -n//2
        half = -1 if j < 0 else 0
        for i in range(-spire, body+2):
            if 0 <= i < body and -width <= j < width:
                continue
            coords = [band(ii, jj, half) for ii,jj in ((i,j),(i+1,j),(i+1,j+1),(i,j+1))]
            if i == 2:
                coords[0], coords[3] = [(coords[k][0], .016) for k in (0,3)]
            face([grid[i,j],grid[i+1,j],grid[i+1,b],grid[i,b]], coords)
        face([start,grid[-spire,j],grid[-spire,b]],
             [(.83,.845),band(-spire,j,half),band(-spire,j+1,half)])
        face([end,grid[body+2,b],grid[body+2,j]],
             [(.83,.208),band(body+2,j+1,half),band(body+2,j,half)])

    edge = ([grid[i,-width] for i in range(body)] +
            [grid[body,j] for j in range(-width,width)] +
            [grid[i,width] for i in range(body,0,-1)] +
            [grid[0,j] for j in range(width,-width,-1)])
    # Fair the edges before folding the shell back into its throat.
    for _ in range(3):
        previous = np.array([points[k] for k in edge])
        for j,k in enumerate(edge):
            points[k] = .57*previous[j]+.215*(previous[j-1]+previous[(j+1)%len(edge)])
    rim = [points[k] for k in edge]
    # Cross-section of the lip, from outer glaze to salmon-coloured throat.
    # The outer edge is rolled over a thin rim. The inner column rises into
    # it more steeply than the flared wing on the opposite side.
    layers = [(1.012,.055), (.968,.091), (.909,.056), (.839,-.076), (.57,-.282)]
    if lod:
        layers = [layers[0], layers[1], layers[2], layers[4]]
    count = len(edge)
    for layer, (size, raise_by) in enumerate(layers):
        nxt = []
        for x,y,z in rim:
            center = .185 if alt else .225
            f = min(1., max(.25, 1.23-x))
            knob = .5+.5*cos(29*x)
            thickness = f*(1.+.11*knob)
            depth = max(0, -raise_by)
            nxt.append(vertex((center + (x-center)*size,
                               y*size+.08*depth,
                               z*(1-depth*2.1)+raise_by*thickness)))
        for j in range(count):
            b = (j+1)%count

            def tint(k, step):
                along = (j % (count//2)+k) / (count//2)
                if layer == 0:
                    return .783+.089*step, .012+.022*along
                return .91+.054*step/(len(layers)-1), .045+.185*along

            face([edge[j], edge[b], nxt[b], nxt[j]],
                 [tint(0, layer), tint(1, layer), tint(1, layer+1), tint(0, layer+1)])
        edge = nxt
    core = vertex((.147, .055, -.239))
    for j in range(count):
        face([edge[j],edge[(j+1)%count],core],
             [(.979,.05+.175*j/count),(.979,.05+.175*(j+1)/count),(.986,.147)])
    xyz = np.array(points)
    # Roll onto a flank. Avoid a flat cut through the shell at the sand.
    angle = radians(-41 if alt else 36)
    tilt = radians(-6 if alt else 4)
    a, b = cos(angle), sin(angle)
    c, d = cos(tilt), sin(tilt)
    xyz = xyz @ np.array([[1,0,0],[0,a,b],[0,-b,a]]) @ np.array([[c,0,d],[0,1,0],[-d,0,c]])
    xyz *= [.098,.086,.086] if alt else [.108,.092,.092]
    xyz -= (xyz.min(0)+xyz.max(0))*.5
    xyz[:,2] -= xyz[:,2].min()+.012
    return xyz, faces, uv


def mesh(name, alt, lod, mat):
    xyz, faces, coords = shell(alt, lod)
    tree = BVHTree.FromPolygons(xyz, faces, all_triangles=True)
    hits = [(i,j) for i,j in tree.overlap(tree) if i<j and not set(faces[i]).intersection(faces[j])]
    if hits:
        print('contacts', name, hits[:5], xyz[list(faces[hits[0][0]])],xyz[list(faces[hits[0][1]])])
        raise ValueError('Shell intersects itself')
    data = bpy.data.meshes.new(name)
    data.from_pydata(xyz.tolist(), [], faces)
    assert not data.validate()
    data.materials.append(mat)
    layer = data.uv_layers.new(name='UVMap')
    for loop, coord in zip(layer.data, coords):
        loop.uv = coord
    for p in data.polygons:
        p.use_smooth = True
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    print(name, len(faces), np.ptp(xyz, axis=0))
    return obj, len(faces), np.ptp(xyz, axis=0)


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mat = bpy.data.materials.new(MATERIAL)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bs = nodes.get('Principled BSDF')
    for i,(slot, filename) in enumerate(TEX.items()):
        tex = nodes.new('ShaderNodeTexImage')
        tex.image = bpy.data.images.load(str((HERE/filename).resolve()))
        tex.image.filepath = '//'+filename
        tex.location = (-800,400-i*360)
        if slot != 'BC':
            tex.image.colorspace_settings.name = 'Non-Color'
        if slot == 'N':
            normal = nodes.new('ShaderNodeNormalMap')
            normal.location = (-420,80)
            links.new(tex.outputs[0],normal.inputs['Color'])
            links.new(normal.outputs[0],bs.inputs['Normal'])
        elif slot == 'ORM':
            orm = nodes.new('ShaderNodeSeparateColor')
            orm.location = (-400,-250)
            links.new(tex.outputs[0],orm.inputs[0])
            links.new(orm.outputs[1],bs.inputs['Roughness'])
            links.new(orm.outputs[2],bs.inputs['Metallic'])
        else:
            links.new(tex.outputs[0],bs.inputs['Base Color'])
    assets = []
    for variant, name in enumerate(NAMES):
        bpy.ops.object.select_all(action='DESELECT')
        pair = [mesh(f'{name}_LOD{lod}',variant,lod,mat) for lod in range(2)]
        for ob, _, _ in pair:
            ob.select_set(True)
        bpy.context.view_layer.objects.active = pair[0][0]
        bpy.ops.export_scene.fbx(filepath=str(HERE/(name+'.fbx')),use_selection=True,
                                 apply_unit_scale=True, apply_scale_options='FBX_SCALE_ALL',
                                 axis_forward='Y', axis_up='Z', use_triangles=True, mesh_smooth_type='FACE',
                                 use_tspace=False, bake_anim=False, path_mode='STRIP', object_types={'MESH'})
        for lod,(ob, _, _) in enumerate(pair):
            ob.location = (.32*variant, .20*lod, 0)
        assets.append(dict(name=name, fbx=name+'.fbx', **{'class':'prop_small'}, families=['seashell_conch'],
                           dimensions_m=pair[0][2].round(5).tolist(), material=MATERIAL,
                           materials=[MATERIAL], textures=TEX, texture_px=1024,
                           lod0_triangles=pair[0][1], lod1_triangles=pair[1][1]))
    bpy.ops.wm.save_as_mainfile(filepath=str(HERE/'Strand.blend'),relative_remap=False,compress=True)
    (HERE/'manifest.json').write_text(json.dumps(dict(assets=assets),indent=2)+'\n')


if __name__ == '__main__':
    build()
