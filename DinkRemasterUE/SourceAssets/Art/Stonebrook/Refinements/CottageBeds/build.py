"""Two identical cottage bedsteads. Build in mm with the head at negative X."""
import json
from math import pi, sin, cos, exp, tau
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
ART = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))
from CottageBeds.check_bedding import check_contacts
from DiningOak.build import Piece, hulls, OLD, atlas, image_material, fbx

NAME = 'SM_Bed_Oak_01'
OAK, SHEET, COVER = 'MI_Joinery_Oak', 'MI_Prop_Linen', 'MI_Stonebrook_Linen'
TILES = {
    OAK: {k: ART/'ShopShelves'/v for k, v in atlas.MAPS.items()},
    SHEET: {k: ART/'PhotorealPass/Props/Sets/Linen'/f'T_Terrain_Linen_{k}.png' for k in atlas.MAPS},
    COVER: {k: ART/'Stonebrook/Textures'/f'T_Stonebrook_Linen_{k}.png' for k in atlas.MAPS},
}


def frame():
    wood = Piece(23124)
    # Inner ledges carry the mattress and tie the two side rails together.
    for side in (-1, 1):
        # Splay the face under the cap to shield the long grain from window glare.
        rail = [(545,235), (613,235), (665,467), (545,467)]
        wood.prism([(side*y,z) for y,z in rail], 0, -1105, 1105, 0, 6)
        wood.block((0, 608*side, 467), (2190, 134, 36), 5)
        wood.block((0, 514*side, 355), (2190, 86, 56))
        wood.block((0, 619*side, 255), (2170, 19, 25), 3)
    for x in (-855, -428, 0, 428, 855):
        wood.block((x, 0, 361), (210, 993, 44), 4)
    for s in (-1, 1):
        for y in (-580, 580):
            x = s*1150
            wood.block((x, y, 602), (145, 145, 774), 7)
            wood.spindle((x, y, 0), [(0, 60), (9, 70), (30, 70), (42, 57),
                         (63, 50), (94, 48), (140, 59), (155, 65), (165, 57),
                         (190, 57), (198, 68), (225, 68)], n=12)
            # A turned acorn and two narrow fillets. Keep the donor's exact envelope.
            wood.spindle((x, y, 0), [(965, 64), (977, 75), (985, 75), (992, 59),
                         (1001, 59), (1008, 87), (1019, 105), (1031, 105),
                         (1038, 99), (1044, 89), (1069, 80), (1092, 63),
                         (1109, 39), (1120, 12)], n=16)
            for z in (310, 420):
                wood.spindle((x, y+72.5*y/580, z), [(-10*y/580,14), (y/580,14), (3*y/580,11)], 1, 10)
            for z in (514, 710, 874):
                wood.spindle((x+s*72.5, y, z), [(-10*s,14), (s,14), (3*s,11)], 0, 10)
        for z in (520, 700):
            wood.block((1150*s, 0, z), (110, 1044, 130), 7)
        # Low arch, with shoulders that return into both posts.
        half = [(0, 990), (115, 984), (218, 964), (319, 935),
                (367, 928), (395, 931), (417, 944), (522, 944)]
        outline = [(-522, 815), (522, 815)] + half[::-1] + [(-y,z) for y,z in half[1:]]
        wood.prism(outline, 0, 1150*s-58, 1150*s+58, 1, 5)
        # Carved lozenge, raised central boss and narrow lower bead.
        for radius, depth in [(69, 64), (49, 69)]:
            a, b = sorted((s*1202, s*(1150+depth)))
            wood.prism([(0, 898-radius), (radius*1.6, 898), (0, 898+radius),
                        (-radius*1.6, 898)], 0, a, b, 1, 3)
        wood.peg((1219*s, 0, 898), 0, s, 17)
        wood.block((1204*s, 0, 838), (21, 1032, 17), 3)
    return wood.finish(NAME, bpy.data.materials.new(OAK))


class Cloth:
    """Closed, edge-stitched panels, with physical UV distances in millimetres."""
    def __init__(self):
        self.bm = bmesh.new()
        self.tex = self.bm.loops.layers.uv.new('UVMap')

    def vertex(self, x, y, z):
        return self.bm.verts.new((x/1000, y/1000, z/1000))

    def face(self, verts, coords, slot=1, smooth=True):
        f = self.bm.faces.new(verts)
        f.material_index = slot
        f.smooth = smooth
        tile = 400 if slot == 1 else 260
        for loop, (u, v) in zip(f.loops, coords):
            loop[self.tex].uv = (u/tile, v/tile)

    def cushion(self, pillow):
        # Rectangular concentric rings keep fabric square to the bed. Two close
        # rings project at the widest part to form the welt on the pillowcase.
        width, depth = (277, 437) if pillow else (1086, 550)
        cx = -799 if pillow else 0
        if pillow:
            profile = [(.20, 666), (.62, 665), (.83, 677), (.95, 704),
                       (.972, 737), (1.01, 744), (1.01, 751), (.967, 756),
                       (.952, 775), (.87, 800), (.72, 822), (.49, 829), (.22, 820)]
        else:
            profile = [(.65, 380), (.94, 380), (.98, 388), (1, 420),
                       (1, 623), (.985, 654), (.955, 667), (.9, 670), (.46, 670)]
        rings = []
        count = 48 if pillow else 32
        def signed(v):
            return (-1 if v < 0 else 1) * abs(v)**(.48 if pillow else .25)
        for r, z in profile:
            ring = []
            for i in range(count):
                a = tau*i/count
                x, y = width*r*signed(cos(a)), depth*r*signed(sin(a))
                h = z
                if pillow:
                    # Corners curl up at the seam. Small pinch folds soften into the filling.
                    h += (13*sin(2*a+.4) + 6*sin(7*a) + 4*sin(17*a))*r**5
                    h += 3*sin(9*a+4*r)*r**3
                    x += 7*sin(5*a+.7)*r*r
                    y += 8*sin(4*a+1)*r*r
                ring.append(self.vertex(cx+x, y, h))
            rings.append(ring)
        for level, (low, high) in enumerate(zip(rings, rings[1:])):
            u = 0
            for i in range(count):
                quad = (low[i-1], low[i], high[i], high[i-1])
                if abs(quad[0].co.z - quad[3].co.z) < .024 and abs(quad[0].co.x-quad[3].co.x)+abs(quad[0].co.y-quad[3].co.y) > .018:
                    uv = [(v.co.x*1000, v.co.y*1000) for v in quad]
                else:
                    span = (quad[1].co-quad[0].co).length*1000
                    uv = [(u,0), (u+span,0), (u+span,1000*(quad[2].co-quad[1].co).length),
                          (u,1000*(quad[3].co-quad[0].co).length)]
                    u += span
                self.face(quad, uv, 2 if pillow and level == 5 else 1)
        for ring in [rings[0][::-1], rings[-1]]:
            center = self.vertex(cx, 0, 816 if pillow and ring is rings[-1] else ring[0].co.z*1000)
            for i, v in enumerate(ring):
                tri = (ring[i-1], v, center)
                self.face(tri, [(t.co.x*1000, t.co.y*1000) for t in tri])

    def cover(self):
        # Distance across the cloth includes the rolled edge and both hanging sides.
        xs = [-503,-494,-481,-462,-447,-433,-394,-382,-363,-354,-341,-328,
              -321,-313,-307,-300,-290] + list(range(-260, 1000, 32)) + [1016,1032,1047,1054]
        ts = [0,76,156,237,316,382,426,456,478,495,512,531,551,574,602,634,668,702,715]
        ts = [-t for t in ts[:0:-1]] + ts
        def point(x,t):
            s = -1 if t < 0 else 1
            a = abs(t)
            # Depart from the mattress along a quarter circle, then hang vertically.
            theta = min(pi/2, max(0, (a-495)/87))
            drop = max(0, a-495-87*pi/2)
            y = min(a,495) + 87*sin(theta)
            hem = exp(-((x+320)/16)**2)
            cuff = min(1, max(0, (-x-306)/21))
            edge = min(1, max(0, (a-480)/142))
            roll = exp(-((x+465)/31)**2)
            depth = 11 + 12*cuff + 11*hem + 6*roll
            # Long shallow hollows and shorter compression folds at each side.
            phase = x*.030 + 1.8*sin(x*.009+s) + .004*t
            wave = 3*sin(.013*x+.004*t) + 3*cos(.022*t-.006*x)
            wave += edge**2*(13*sin(phase) + 5*sin(.047*x+.012*t))
            wave += 6*exp(-((x+104-.15*t)/55)**2) + 4*exp(-((x-530+.22*t)/47)**2)
            wave += 1.7*sin(x*.034+t*.019)
            wave += 11*exp(-((x-265-.32*t)/46)**2) + 9*exp(-((x+36+.25*t)/68)**2)
            wave += 5*exp(-((x-216-.31*t)/18)**2) + 6*exp(-((x-790+.13*t)/37)**2)
            ripple = 6*sin(.009*t) + 3*sin(.022*t + x*.001)
            # Keep the fabric on the rounded shoulder of the ticking. Stronger
            # folds form only beyond the loaded edge of the mattress.
            shoulder = min(1, max(0, (a-395)/100)) * min(1, max(0, (590-a)/44))
            z = 682 + shoulder*7 - 87*(1-cos(theta)) - drop
            z += (depth-11) + edge**2*(11*sin(.018*x+s)+8*sin(.026*x+s*3))
            z += 3*exp(-((a-702)/9)**2)
            return (Vector((x+ripple, s*y, z)), Vector((0, s*sin(theta), cos(theta))), wave)
        layers = []
        for underside in (False, True):
            grid = []
            for x in xs:
                row = []
                for t in ts:
                    p, n, wave = point(x,t)
                    row.append(self.vertex(*(p+n*(wave-(11 if underside else 0)))))
                grid.append(row)
            for i in range(len(xs)-1):
                for j in range(len(ts)-1):
                    slot = 1 if xs[i] in (-462,-394,-363,-321,1016) else 2
                    ij = [(i,j),(i+1,j),(i+1,j+1),(i,j+1)]
                    if underside:
                        ij.reverse()
                    self.face([grid[a][b] for a,b in ij], [(xs[a],ts[b]) for a,b in ij],slot)
            layers.append(grid)
        end, side = len(xs)-1, len(ts)-1
        boundary = ([(i,0) for i in range(end)] + [(end,j) for j in range(side)] +
                    [(i,side) for i in range(end,0,-1)] + [(0,j) for j in range(side,0,-1)])
        length = 0
        for (a,b),(c,d) in zip(boundary, boundary[1:]+boundary[:1]):
            dist = abs(xs[c]-xs[a])+abs(ts[d]-ts[b])
            top, bottom = layers
            self.face([top[c][d],top[a][b],bottom[a][b],bottom[c][d]],
                      [(length+dist,11),(length,11),(length,0),(length+dist,0)], 2, False)
            length += dist

    def finish(self, obj):
        self.cushion(False)
        self.cushion(True)
        self.cover()
        bm = self.bm
        bmesh.ops.triangulate(bm, faces=list(bm.faces))
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
        mesh = obj.data
        mesh.materials.append(bpy.data.materials.new(SHEET))
        mesh.materials.append(bpy.data.materials.new(COVER))
        bm.from_mesh(mesh)
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        # Black masks give the town cloth its undyed base, without moss or grit.
        colors = mesh.color_attributes.new(name='Masks',type='BYTE_COLOR',domain='CORNER')
        colors.data.foreach_set('color', [0.,0.,0.,1.]*len(colors.data))
        mesh.calc_tangents()
        assert all(loop.tangent.length > .99 for loop in mesh.loops)
        mesh.free_tangents()
        print('bed triangles',len(mesh.polygons),[sum(f.material_index==i for f in mesh.polygons) for i in range(3)])
        assert len(mesh.polygons) < 20000


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    obj = frame()
    Cloth().finish(obj)
    check_contacts(obj.data)
    donor = OLD/(NAME+'.fbx')
    collision = list(hulls(NAME,donor))
    assert len(collision)==13
    bpy.ops.object.select_all(action='SELECT')
    bpy.context.view_layer.objects.active = obj
    path = HERE/(NAME+'.fbx')
    bpy.ops.export_scene.fbx(filepath=str(path), use_selection=True, apply_unit_scale=True,
        apply_scale_options='FBX_SCALE_ALL', axis_forward='Y', axis_up='Z', use_triangles=True,
        mesh_smooth_type='EDGE', use_tspace=True, bake_anim=False, path_mode='STRIP',
        object_types={'MESH'}, colors_type='LINEAR')
    export = fbx.inspect(path)['models']
    for name, previous in fbx.inspect(donor)['models'].items():
        for key in ('min_cm','max_cm'):
            assert all(abs(a-b)<.001 for a,b in zip(previous[key],export[name][key])),(name,key,export[name][key])
    textures = {}
    for name, tiles in TILES.items():
        old = bpy.data.materials[name]
        old.name = 'Export'
        preview = image_material(name,tiles)
        old.user_remap(preview)
        bpy.data.materials.remove(old)
        for node in preview.node_tree.nodes:
            if node.type == 'TEX_IMAGE':
                tile = tiles[node.label]
                rel = '../../../' + str(tile.relative_to(ART))
                textures[tile.stem] = rel
                node.image.filepath = '//' + rel
    # Three levels from the kit reach Art. Stonebrook is its own subdirectory.
    spec = dict(content_path='/Game/Dink/Props/Stonebrook/CottageBeds/'+NAME, fbx=path.name,
                families=['bed'], example_origins=['S001_P23','S001_P24'], nanite=False, vertex_masks=True,
                materials=list(TILES), textures=textures, dimensions_m=list(obj.dimensions),
                triangles=len(obj.data.polygons), collision_hulls=len(collision))
    spec['class']='prop'
    manifest = dict(source='CottageBeds.blend', screen=1, assets={NAME: spec})
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(HERE/manifest['source']),compress=True)
    (HERE/'art_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')


if __name__=='__main__':
    build()
