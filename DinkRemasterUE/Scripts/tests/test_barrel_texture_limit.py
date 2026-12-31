"""Check the barrel importer and source audit against the same frozen texture names."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Scripts'))
import art_standard_check as standard
import barrel_contract as barrel


class BarrelTextureLimit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.export = ROOT / 'SourceAssets/Art/Stonebrook/Refinements/PhotorealBarrelV1/Export'
        cls.row, = json.loads((cls.export / 'manifest.json').read_text())['assets']
        cls.asset = {'texture_files': {row['role']: 'Export/' + row['file'] for row in cls.row['textures']}}

    def test_importer_and_audit_use_the_scatter_limit(self):
        self.assertEqual(set(self.asset['texture_files']), set(barrel.ROLES))
        for item in self.row['textures']:
            self.assertEqual(item['size'], [2048, 2048])
        limit = barrel.texture_limit(ROOT, self.asset)
        _, _, caps = standard.read_standard(standard.STANDARD)
        self.assertEqual(limit, caps[self.row['class']][1])
        mesh = standard.Asset('PhotorealBarrelV1', self.row['name'])
        standard.harvest(self.row, mesh.name, 0, mesh, str(self.export))
        self.assertEqual(mesh.tex, limit)

    def test_report_displays_the_limit_it_enforces(self):
        mesh = standard.Asset('PhotorealBarrelV1', self.row['name'])
        mesh.cls, mesh.tex = self.row['class'], 2048
        path = barrel.MESH_FOLDER + '/' + mesh.name
        mesh.content_paths.add(path)
        sources = {(mesh.package, mesh.name): mesh}
        for scatter, limit in [(True, 1024), (False, 2048)]:
            deliveries = ({path: {'families.json'}}, {path} if scatter else set(), [], set())
            out = StringIO()
            with self.subTest(scatter=scatter), patch.object(standard, 'load_sources', return_value=(sources, 1)), \
                    patch.object(standard, 'load_deliveries', return_value=deliveries), \
                    patch.object(sys, 'argv', ['art_standard_check.py', '--all']), redirect_stdout(out):
                standard.main()
                row = next(line for line in out.getvalue().splitlines() if line.startswith(mesh.key))
                self.assertIn(f'2048/{limit}', row)
                self.assertEqual('texture: ' in row, scatter)

    def test_only_colour_uses_the_grain_filter(self):
        class Engine:
            class TextureMipGenSettings:
                TMGS_SHARPEN4 = object()

        for role in ("N", "ORM"):
            self.assertEqual(barrel.texture_settings(Engine, role, 1024), {"max_texture_size": 1024})
        self.assertEqual(barrel.texture_settings(Engine, "BC", 1024), {
            "max_texture_size": 1024, "use_new_mip_filter": False,
            "mip_gen_settings": Engine.TextureMipGenSettings.TMGS_SHARPEN4,
        })

    def test_incomplete_or_overlapping_policy_fails_before_saving(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / 'Content/Dink/Data/Art/texture_import_caps.json'
            path.parent.mkdir(parents=True)
            for limits in ({}, {'_BC.png': 1024}, {'Barrel': 2048},
                           {'Barrel': 1024, '_N.png': 512}):
                with self.subTest(limits=limits):
                    path.write_text(json.dumps({'schema': 'dink-art-texture-import-caps/1', 'caps': limits}))
                    with self.assertRaisesRegex(ValueError, 'barrel texture limit'):
                        barrel.texture_limit(root, self.asset)
