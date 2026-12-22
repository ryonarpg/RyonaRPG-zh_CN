import json
import tempfile
import unittest
from pathlib import Path

from tools.images.build import check_manifest


class MenuManifestTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.menu = self.root / 'Picture/Menu'
        self.menu.mkdir(parents=True)
        (self.menu / 'label.png').touch()

    def check(self, *files):
        manifest = self.root / '_img_manifest.json'
        manifest.write_text(json.dumps({'files': files}), encoding='utf-8')
        return check_manifest(manifest, self.menu)

    def test_full_manifest_resolves_other_assets_from_language_root(self):
        for rel in ('Picture/Ending/01.xyz', 'Panorama/map.png'):
            path = self.root / rel
            path.parent.mkdir(parents=True)
            path.touch()
        self.assertEqual(self.check('Picture/Menu/label.png',
                                    'Picture/Ending/01.xyz', 'Panorama/map.png'), ([], 1))

    def test_missing_and_extra_files_are_still_reported(self):
        issues, count = self.check('Picture/Menu/other.png', 'Picture/Ending/01.xyz')
        self.assertEqual(count, 1)
        self.assertCountEqual(issues, [
            'manifest path missing: other.png',
            'manifest path missing: Picture/Ending/01.xyz',
            'image not in manifest: label.png',
        ])

    def test_relative_menu_paths(self):
        self.assertEqual(self.check('label.png'), ([], 1))
