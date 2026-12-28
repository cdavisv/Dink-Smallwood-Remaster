"""Geometry, artwork and ground contact for the two spills and the item-pig throw."""

import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / 'SourceAssets/Art/PigPen'
DATA = ROOT / 'Content/Dink/Data/Art'
sys.path.insert(0, str(ROOT / 'Scripts'))
sys.path.insert(0, str(ART))
from lfs_inventory import pointer_metadata
from pigpen_feed import refit_feed
from wheat_surface import maps


def read(path):
    return json.loads(path.read_text())


class Grain(unittest.TestCase):
    def test_geometry_and_material(self):
        (export,) = read(ART / 'Export/manifest.json')['assets']
        self.assertEqual(export['tris'], {'LOD0': 1280, 'LOD1': 672, 'LOD2': 208})
        self.assertEqual(export['material_slots'], ['MI_PigPen_Wheat'])
        self.assertEqual(export['source']['sha256'], file_hash(ART / 'KIT_PigPen.blend'))
        self.assertEqual(export['validation'], {'errors': 0, 'warnings': 0, 'forced': False})
        (mesh,) = read(ART / 'art_manifest.json')['assets'].values()
        self.assertFalse(mesh['collision'])
        self.assertFalse(mesh['nanite'])
        self.assertTrue(mesh['import_normals'])
        np.testing.assert_allclose(mesh['dimensions_m'][:2], [0.25, 0.18], atol=1e-6)
        files = read(ART / 'feed_lod_export.json')['files']
        self.assertEqual(len(files), 3)
        for lod, row in enumerate(files):
            self.assertTrue((ART / row['file']).is_file())
            self.assertEqual(row['file'], mesh['lod_fbx'][lod])
            self.assertEqual(row['normal_count'], (800, 420, 130)[lod])
            self.assertEqual(row['zero_normals'], 0)

    def test_paired_islands(self):
        material = read(ART / 'art_manifest.json')['materials']['MI_PigPen_Wheat']
        textures = material['textures']
        self.assertEqual(set(textures), {'BC', 'N', 'ORM'})
        for role, image in maps().items():
            self.assertEqual(image.shape, (512, 512, 3))
            self.assertTrue(np.isfinite(image).all())
            path = ART / textures[role]
            packed = ART / 'Export/Game/Dink/Props/PigPen' / textures[role]
            self.assertEqual(file_hash(path), file_hash(packed))
            if pointer_metadata(path.read_bytes()) is None:
                with Image.open(path) as pixels:
                    np.testing.assert_allclose(np.asarray(pixels), np.clip(image, 0, 1) * 255, atol=1.01)
            if role == 'BC':
                tones = image[16::64, 25::51, 0]
                self.assertGreater(tones.std(), 0.045)
            if role == 'ORM':
                self.assertFalse(image[:, :, 2].any())

    def test_seating_and_throw(self):
        doc = read(DATA / 'pigpen.json')
        source = read(ART / 'pigpen_layout.json')
        fixed = [r for r in doc['elements'] if r['name'].endswith('_Feed')]
        self.assertEqual({r['name'] for r in fixed}, {'S407_P37_Feed', 'S407_P59_Feed'})
        for spill in fixed:
            self.assertEqual(spill['world_cm'][2], 0.21)
            (original,) = (s for s in source['elements'] if s['name'] == spill['name'])
            self.assertEqual(original['height_cm'], spill['world_cm'][2])
        pig = read(ART.parent / 'Creatures/Pig/pig_manifest.json')
        actors = [
            p for p in read(DATA / 'creatures.json')['placements'] if p.get('food_mesh') == fixed[0]['mesh']
        ]
        self.assertEqual(len(actors), 5)
        self.assertEqual(pig['food_mesh_offset_cm'], [0, 0, -59.46])
        for actor in actors:
            self.assertEqual(actor['food_mesh_offset_cm'], pig['food_mesh_offset_cm'])

    def test_refresh_preserves_gate_and_scale(self):
        doc = read(DATA / 'pigpen.json')
        regenerated = copy.deepcopy(doc)
        regenerated['elements'] = [e for e in regenerated['elements'] if e['name'].endswith('_Feed')]
        for row in regenerated['elements']:
            row['scale'] = [3, 3, 3]
            row['world_cm'][:2] = [10, 20]
        self.assertEqual(refit_feed(doc, regenerated), doc)
        regenerated['elements'].pop()
        with self.assertRaises(ValueError):
            refit_feed(doc, regenerated)


def file_hash(path):
    data = path.read_bytes()
    pointer = pointer_metadata(data)
    if pointer is not None:
        return pointer['sha256']
    return hashlib.sha256(data).hexdigest()
