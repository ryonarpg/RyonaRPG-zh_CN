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
        self.write('README.md', '# 安装指南')
        self.write('CHANGELOG.md', '# 更新记录')
        (self.root / 'tools').mkdir()
        shutil.copy2(SCRIPT, self.root / 'tools')
        self.set_version('Core0165.0')

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')

    def set_version(self, version):
        self.write('compat.json', json.dumps({'translation_version': version}))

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

    def test_tag_overrides_compat_version(self):
        self.invoke('--tag', 'vCore0165.2')
        name = 'RyonaRPG-zh_CN-Core0165.2'
        with zipfile.ZipFile(self.root / 'dist' / (name + '.zip')) as archive:
            self.assertTrue(all(p.startswith(name + '/') for p in archive.namelist()))
            meta = json.loads(archive.read(name + '/compat.json'))
            self.assertEqual(meta['translation_version'], 'Core0165.2')

    def test_github_tag_env_overrides_compat_version(self):
        self.invoke('--check-only', ref_type='tag', ref_name='vDev0164.0')

    def test_unsafe_archive_paths(self):
        for version in ('', '../other', r'..\other', 'C:other'):
            with self.subTest(version=version):
                self.set_version(version)
                self.invoke(valid=False)
        self.set_version('Core0165.0')
        self.invoke('--tag', 'v../evil', valid=False)
