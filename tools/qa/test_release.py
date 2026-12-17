import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'build_release.py'


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.write('language/zh_CN/Meta.ini', '[Language]')
        self.write('launcher/启动中文版.bat', '')
        self.write('launcher/安装说明.txt', '')
        self.write('NOTICE.md', '')
        (self.root / 'tools').mkdir()
        shutil.copy2(SCRIPT, self.root / 'tools')
        self.set_version('Core0165', '0')

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')

    def set_version(self, game, revision, reference=None):
        version = f'{game}.{revision}'
        self.write('compat.json', json.dumps({
            'game_version': game,
            'translation_version': version,
            'reference_releases': {'classic_japanese': {'release': reference or game}},
        }))
        for doc in ('README.md', 'AGENT.md'):
            self.write(doc, f'- 适用原版 `{game}`。\n- 当前汉化版本 `v{version}`。\n')
        self.write('CHANGELOG.md', f'# Changelog\n## v{version} - 2026-12-17\n## 0.3.0\n')

    def invoke(self, *args, ref_type='', ref_name='', valid=True):
        env = dict(os.environ, GITHUB_REF_TYPE=ref_type, GITHUB_REF_NAME=ref_name,
                   PYTHONUTF8='1')
        result = subprocess.run([sys.executable, 'tools/build_release.py', *args],
                                cwd=self.root, env=env, capture_output=True, encoding='utf-8')
        if valid:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('版本检查失败', result.stderr)
        if not valid or '--check-only' in args:
            self.assertFalse((self.root / 'dist').exists())

    def test_branch_name_is_not_a_version(self):
        self.invoke(ref_type='branch', ref_name='feature/new-version')
        name = 'RyonaRPG-zh_CN-Core0165.0'
        with zipfile.ZipFile(self.root / 'dist' / (name + '.zip')) as archive:
            self.assertTrue(all(p.startswith(name + '/') for p in archive.namelist()))
            meta = json.loads(archive.read(name + '/compat.json'))
            self.assertEqual(meta['translation_version'], 'Core0165.0')

    def test_dev_and_multi_digit_revision(self):
        self.set_version('Dev0166', '12')
        self.invoke('--check-only', '--tag', 'vDev0166.12',
                    ref_type='tag', ref_name='vDev0166.12')

    def test_incorrect_tag_blocks_build(self):
        for tag in ('v0.4.0', 'Core0165.0', 'vDev0165.0', 'vCore0165.1', 'vCore0165.0-rc'):
            with self.subTest(tag=tag):
                self.invoke('--tag', tag, valid=False)
        self.invoke('--tag', 'vCore0165.0', ref_type='tag', ref_name='vCore0164.0', valid=False)

    def test_invalid_versions(self):
        for game, revision in [('core0165', '0'), ('Core165', '0'), ('Core0165', '01'),
                               ('Dev0166', '-1'), ('Dev0166', '0.1')]:
            with self.subTest(game=game, revision=revision):
                self.set_version(game, revision)
                self.invoke(valid=False)

    def test_metadata_and_document_drift(self):
        self.set_version('Core0165', '0', reference='Dev0164')
        self.invoke(valid=False)
        for doc in ('compat.json', 'CHANGELOG.md', 'README.md', 'AGENT.md'):
            with self.subTest(doc=doc):
                self.set_version('Core0165', '0')
                text = (self.root / doc).read_text(encoding='utf-8')
                self.write(doc, text.replace('Core0165.0', 'Dev0164.0'))
                self.invoke(valid=False)

    def test_document_game_mismatch(self):
        text = (self.root / 'README.md').read_text(encoding='utf-8')
        self.write('README.md', text.replace('Core0165', 'Dev0164', 1))
        self.invoke(valid=False)

    def test_old_changelog_entry_cannot_mask_stale_heading(self):
        self.write('CHANGELOG.md', '## vCore0165.1\n## vCore0165.0\n')
        self.invoke(valid=False)
