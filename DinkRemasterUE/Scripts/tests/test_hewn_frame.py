"""Room 1 wall openings, UVs, collision donors, material slots and placement."""
from collections import Counter, defaultdict
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'Scripts'))
import barrel_fbxparse as fbx
import fit_home_frame as frame

KIT = ROOT/'SourceAssets/Art/Stonebrook'
DIR = KIT/'Refinements/HewnFrame'
SPEC = json.loads((DIR/'art_manifest.json').read_text())['assets']
ART = ROOT/'Content/Dink/Data/Art'
ROOM = json.loads((ART/'stonebrook.json').read_text())


class HewnFrame(unittest.TestCase):
    def test_hulls_dimensions_and_materials(self):
        families = json.loads((KIT/'family_manifest.json').read_text())['assets']
        aliases = (ART/'camera_materials.json').read_text()
        self.assertEqual(set(SPEC),set(frame.SIZES))
        for name,spec in SPEC.items():
            src = KIT/'Export/Game/Dink/Kits/Stonebrook'/spec['fbx']
            donor = fbx.inspect(src)['models']
            change = fbx.inspect(DIR/spec['fbx'])['models']
            self.assertEqual(set(donor),set(change))
            for item in donor:
                for key in ('min_cm','max_cm'):
                    for a,b in zip(donor[item][key],change[item][key]):
                        self.assertAlmostEqual(a,b,places=4,msg=item)
            self.assertEqual(spec['families'],families[name]['families'])
            self.assertEqual(spec['content_path'],frame.DEST+name)
            package = (ROOT/'Content'/(frame.DEST[6:]+name+'.uasset')).read_bytes()
            self.assertEqual(len(spec['textures']),9)
            for path in spec['textures'].values():
                self.assertTrue((DIR/path).is_file())
            for material in spec['materials']:
                self.assertIn(material.encode(),package)
                self.assertIn(material+'.'+material+'"',aliases)

    def test_continuous_plaster_and_solid_joinery(self):
        for name,spec in SPEC.items():
            _,nodes = fbx.parse(DIR/spec['fbx'])
            objects = next(n for n in nodes if n.name=='Objects')
            mesh, = [g for g in objects.find('Geometry') if g.props[1].startswith(name)]
            xyz = mesh.first('Vertices').props[0]
            points = list(zip(*[iter(xyz)]*3))
            slots = mesh.first('LayerElementMaterial').first('Materials').props[0]
            tri = mesh.first('PolygonVertexIndex').props[0]
            uv = mesh.first('LayerElementUV')
            tex = uv.first('UV').props[0]
            indices = uv.first('UVIndex').props[0]
            self.assertEqual(len(slots),spec['triangles'])
            self.assertLessEqual(len(slots),2500)
            self.assertEqual(set(slots),{0,1,2})
            edges = Counter()
            plaster = defaultdict(set)
            faces = Counter()
            long_edges = 0
            for i,slot in enumerate(slots):
                a,b,t = tri[3*i:3*i+3]
                c = ~t
                edges.update(((a,b),(b,c),(c,a)))
                coords = [tex[2*j:2*j+2] for j in indices[3*i:3*i+3]]
                (u,v),(s,t),(l,m) = coords
                self.assertGreater(abs((s-u)*(m-v)-(l-u)*(t-v)),1.e-10)
                if slot==0:
                    verts = [points[j] for j in (a,b,c)]
                    if len({round(p[1],5) for p in verts})==1:
                        for (x,y,z),(u,v) in zip(verts,coords):
                            self.assertAlmostEqual(x/2,u,places=5)
                            self.assertAlmostEqual(z/2,v,places=5)
                        faces[round(verts[0][1],5)]+=1
                    for j,k in ((a,b),(b,c),(c,a)):
                        plaster[j].add(k)
                elif slot==1:
                    # The shared long-grain map runs up V. A 90 degree
                    # rotation puts growth rings across straight beams.
                    for j,k in ((0,1),(1,2),(2,0)):
                        p,q = [points[(a,b,c)[index]] for index in (j,k)]
                        length = max(abs(p[0]-q[0]),abs(p[2]-q[2]))
                        if length>.62 and min(abs(p[0]-q[0]),abs(p[2]-q[2]))<.001:
                            self.assertAlmostEqual(abs(coords[j][1]-coords[k][1]),length/2,places=5)
                            long_edges+=1
            self.assertGreater(long_edges,10)
            self.assertEqual(len(faces),2)
            self.assertTrue(all(n==edges[b,a]==1 for (a,b),n in edges.items()))
            # Disconnected rectangles leave seams beside the window and door.
            remaining = set(plaster)
            stack = [next(iter(remaining))]
            while stack:
                vertex = stack.pop()
                if vertex in remaining:
                    remaining.remove(vertex)
                    stack.extend(plaster[vertex])
            self.assertFalse(remaining)

    def test_only_approved_room_bindings(self):
        doc = deepcopy(ROOM)
        self.assertEqual(len(frame.layout()),29)
        for row in doc['elements']+doc['assets']:
            row['mesh'] = row['mesh'].replace(frame.DEST,frame.BASE)
        self.assertNotEqual(doc,ROOM)
        frame.install(doc)
        self.assertEqual(doc,ROOM)
        frame.install(doc)
        self.assertEqual(doc,ROOM)
        for change in (dict(camera_occluder=False),dict(collision=False),dict(name='EastWall_0')):
            doc = deepcopy(ROOM)
            next(r for r in doc['elements'] if r['name']=='SouthDoor').update(change)
            before = deepcopy(doc)
            with self.assertRaises(ValueError):
                frame.install(doc)
            self.assertEqual(doc,before)

    def test_daylight_opening(self):
        # Compare the clear jambs, sill, head and crossbars in projection.
        # Sample lines on both sides of the central mullion and transom.
        def cuts(source, axis, value):
            nodes = fbx.parse(source)[1]
            objects = next(n for n in nodes if n.name=='Objects')
            mesh, = [g for g in objects.find('Geometry') if g.props[1].startswith(frame.WINDOW)]
            points = list(zip(*[iter(mesh.first('Vertices').props[0])]*3))
            faces = mesh.first('PolygonVertexIndex').props[0]
            intervals = []
            for a,b,t in zip(*[iter(faces)]*3):
                vertices = [points[j] for j in (a,b,~t)]
                hits = []
                for p,q in zip(vertices,vertices[1:]+vertices[:1]):
                    if (p[axis]<value)!=(q[axis]<value):
                        alpha = (value-p[axis])/(q[axis]-p[axis])
                        hits.append(p[2-axis]+alpha*(q[2-axis]-p[2-axis]))
                if hits:
                    intervals.append((min(hits),max(hits)))
            filled = []
            for lo,hi in sorted(intervals):
                if not filled or lo>filled[-1][1]+1.e-5:
                    filled.append([lo,hi])
                else:
                    filled[-1][1] = max(hi,filled[-1][1])
            return [(round(a[1],4),round(b[0],4)) for a,b in zip(filled,filled[1:])]

        for folder in (KIT/'Export/Game/Dink/Kits/Stonebrook', DIR):
            window = folder/(frame.WINDOW+'.fbx')
            for x in (.72,1.27):
                self.assertEqual(cuts(window,0,x),[(1.17,1.8225),(1.8775,2.53)])
            for z in (1.47,2.14):
                self.assertEqual(cuts(window,2,z),[(.56,.9725),(1.0275,1.44)])

    def test_lighting_preserves_the_original_six_windows(self):
        import house_lighting as lights
        profile = json.loads((ROOT/lights.PROFILE).read_text())
        legacy = deepcopy(ROOM)
        changes = [r for r in legacy['elements'] if r['mesh']==lights.HEWN_WINDOW]
        self.assertEqual(len(changes),6)
        for row in changes:
            row['mesh'] = lights.WINDOW_MESH
        self.assertEqual(lights.light_rows(profile,legacy),ROOM['lights'])
        self.assertEqual(lights.apply_lighting(profile,ROOM),ROOM)
        changes[0]['mesh'] = lights.HEWN_WINDOW
        with self.assertRaises(ValueError):
            lights.light_rows(profile,legacy)
