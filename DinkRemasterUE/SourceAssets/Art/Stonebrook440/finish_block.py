"""Build the chopping block and seated felling axe in the assembled 440 kit."""
from math import cos, sin, tau, radians
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import geometry

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from finish_tools import common, publish, read, update_geometry
from hand_tools import MATERIAL, Tool
from mat440 import image_material

NAME = 'SM_ChoppingBlock_Axe_01'
WOOD = ('MI_Veg_Deadwood', 'MI_Veg_DeadwoodEnd')
# Centre in mm of the original UCX round. The object pivot includes the projecting handle.
CX, CY = 161.31, 11.4


def seat_axe(tool):
    tool.axe(False)
    # Keep a unique UV0 layout across all three slots. The grip and haft
    # stay on their original trims. Move the blade to a shorter strip of
    # forged steel, retaining the bright bevel at the right of the sheet.
    for f in tool.bm.faces:
        for loop in f.loops:
            uv = loop[tool.uv].uv
            if .30 < uv.y < .69:
                uv.x = .688 + (uv.x - .02)*.288
                uv.y = .355 + (uv.y - .32)*.58
            elif uv.y < .30:
                # The poll and bit caps sit beside the end-grain disc.
                uv.y += .208
                uv.x *= .65
    # Reuse the loose axe's forging and wrapped grip. The blade slopes into the
    # round, with the neck above the fresh split and the heel at the old extent.
    angle = radians(19)
    for v in tool.bm.verts:
        x, y, z = v.co
        x = (x - 805) * 0.933
        v.co = (CX + 90 + cos(angle)*x + sin(angle)*y, CY - z,
                610 - sin(angle)*x + cos(angle)*y)


def round_log(tool):
    bm, layer, level = tool.bm, tool.uv, tool.level
    n = (96, 48, 24)[level]

    def face(points, mat, uv, smooth=False):
        f = bm.faces.new(points)
        f.material_index, f.smooth = mat, smooth
        for loop, coord in zip(f.loops, uv):
            loop[layer].uv = coord

    def end(points):
        # Keep the grain continuous across cut edges and the cheeks of every scar.
        face(points, 2, [(0.5 + (v.co.x-CX)/1450, .431 + (v.co.y-CY)/1450) for v in points])

    def ring(z, outset, rough):
        verts = []
        for j in range(n):
            t = tau*j/n
            ridges = 4*cos(13*t + z*.001) + 2*sin(29*t - z*.002)
            r = 285 + 8*sin(3*t + .7) + 5*sin(7*t) + ridges + outset
            h = z + rough*(3*cos(5*t) + 2*sin(17*t) - 9*max(0, sin(13*t))**6)
            verts.append(bm.verts.new((CX + r*cos(t), CY + r*sin(t), h)))
        return verts

    # Slightly flared foot, irregular flutes and a chipped, rolled top arris.
    profile = [(0, 4, 0), (18, 10, 0), (130, 3, 0), (310, 0, 0),
               (434, 0, .5), (462, -2, 1.1), (475, -11, 1), (480, -22, .36)]
    rings = [ring(*profile[i]) for i in (range(8), (0, 1, 3, 5, 6, 7), (0, 3, 5, 7))[level]]
    foot = list(reversed(rings[0]))
    face(foot, 2, [(.81 + (v.co.x-CX)/5480, .28 + (v.co.y-CY)/5480) for v in foot])
    for i, (a, b) in enumerate(zip(rings, rings[1:])):
        for j in range(n):
            k = (j+1) % n
            quad = [a[j], a[k], b[k], b[j]]
            if i == len(rings)-2:
                end(quad)
            else:
                # Wrap the lower trunk once, with the moss nearest the foot.
                start = (j + n//2) % n
                coords = [(.004 + .992*u/n, .064 + v.co.z*.00029)
                          for u, v in zip((start, start+1, start+1, start), quad)]
                face(quad, 1, coords, True)
    cut_surface(bm, rings[-1], end, level)


def cut_surface(bm, edge, end, level):
    """Constrain the end-grain triangulation to the lips and valley of each tapered axe nick."""
    verts = edge[:]
    lines = []
    # Midpoint, bearing, length, half-width and depth, in mm and degrees.
    scars = [(34, 0, 0, 186, 7, 16), (-61, -72, 12, 154, 4, 8),
             (64, 92, -26, 174, 5, 10), (-78, 48, -15, 125, 4, 7),
             (-138, 3, 40, 80, 4, 6), (58, -92, -10, 103, 3, 9),
             (-19, 146, -36, 91, 4, 8), (122, -51, 17, 94, 4, 7),
             (-98, -125, 20, 72, 3, 4), (100, 133, -24, 74, 3, 5),
             (-130, 89, -20, 93, 3, 5), (2, -38, -16, 75, 3, 5)]
    for x, y, angle, length, w, depth in scars[:(12, 7, 1)[level]]:
        first = len(verts)
        a = radians(angle)
        for t, d, h in [(-.5, 0, 0), (-.08, w, 1), (0, 0, -depth), (.04, -w, 1), (.5, 0, 0)]:
            verts.append(bm.verts.new((CX+x+length*t*cos(a)-d*sin(a),
                                       CY+y+length*t*sin(a)+d*cos(a), 480+h)))
        for j in (1, 2, 3):
            lines.extend([(first, first+j), (first+j, first+4)])
    coords = [v.co.xy for v in verts]
    points, _, faces, origins, _, _ = geometry.delaunay_2d_cdt(
        coords, lines, [list(range(len(edge)))], 1, .0001)
    if len(points) != len(verts) or any(len(row) != 1 for row in origins):
        raise ValueError('Overlapping cuts')
    for tri in faces:
        end([verts[origins[i][0]] for i in tri])


def install(obj, level, materials, dimensions):
    tool = Tool(level)
    seat_axe(tool)
    round_log(tool)
    bm = tool.bm
    for axis, size in enumerate(dimensions):
        values = [v.co[axis] for v in bm.verts]
        low, high = min(values), max(values)
        for v in bm.verts:
            v.co[axis] = size*((v.co[axis]-low)/(high-low) - (0 if axis == 2 else .5))
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    for e in bm.edges:
        if not e.is_manifold:
            raise ValueError('Open edge in ' + obj.name)
        if e.calc_face_angle() > tau/6:
            e.smooth = False
    mesh = bpy.data.meshes.new(obj.name)
    bm.to_mesh(mesh)
    bm.free()
    for mat in materials:
        mesh.materials.append(mat)
    mesh.update()
    old = obj.data
    obj.data = mesh
    if not old.users:
        bpy.data.meshes.remove(old)
    mesh.name = obj.name


def assemble():
    manifest = read('art_manifest.json')
    blend = ROOT / manifest['source']
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    asset, = [a for a in common.find_assets() if a.name == NAME]
    row = manifest['assets'][NAME]
    materials = [bpy.data.materials[MATERIAL]]
    for name in WOOD:
        maps = {k: f'../PhotorealPass/Vegetation/Export/Textures/T_{name[3:]}_{k}.png'
                for k in ('BC', 'N', 'ORM')}
        mat = bpy.data.materials.get(name)
        if mat is None:
            mat = image_material(name, {k: ROOT / f for k, f in maps.items()}, normal_strength=1.)
        for node in mat.node_tree.nodes:
            if node.type == 'TEX_IMAGE':
                node.image.name = Path(maps[node.label]).stem
                node.image.filepath = '//' + maps[node.label]
                node.image.reload()
        materials.append(mat)
        manifest['materials'][name] = dict(name=name, textures=maps, normal_flip_green=True,
            reuse_existing=True, package='/Game/Dink/Photoreal/Vegetation/' + name)

    if len(asset.renders) != 3:
        raise ValueError(NAME)
    for level, obj in enumerate(asset.renders):
        if obj.name != f'{NAME}_LOD{level}':
            raise ValueError(obj.name)
        install(obj, level, materials, row['dimensions_m'])
    asset.coll['dink_tex_px'] = row['tex_px'] = 2048
    # The shared vegetation bark parent uses the static mesh path.
    asset.coll['dink_nanite'] = 'no'
    row['nanite'] = False
    asset.coll['dink_source'] = ('Original chopping round and felling axe from finish_block.py and hand_tools.py. '
                                 'Shared hand tools trim and vegetation kit bark and cut wood '
                                 '(Poly Haven pine_bark and ambientCG TreeEnd003).')
    row['materials'] = [mat.name for mat in materials]
    row['description'] = 'Bark-on chopping round with a wrapped felling axe and cut marks'
    row.pop('bake', None)
    manifest['materials'].pop('MI_S440_ChoppingBlock_Axe_01', None)
    manifest['notes'] = [('The loose axes, tongs and embedded axe share MI_S440_HandTools. '
                          'The chopping round uses the vegetation kit bark and end grain.')
                         if line.startswith('Loose axes') else line for line in manifest['notes']]
    update_geometry(manifest, asset)
    publish(manifest, [asset], blend, shared_maps=True)


if __name__ == '__main__':
    assemble()
