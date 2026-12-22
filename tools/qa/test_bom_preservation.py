import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'localizer'))
sys.path.insert(0, str(ROOT / 'tools' / 'proofread'))

import po_store  # noqa: E402
import apply_batch  # noqa: E402

SAMPLE_PO = (
    'msgid ""\n'
    'msgstr ""\n'
    '"Content-Type: text/plain; charset=UTF-8\\n"\n\n'
    'msgid "テスト"\n'
    'msgstr "测试"\n'
)


class BomPreservationTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self.orig_lang = po_store.LANG_DIR
        self.orig_db = po_store.DB_PATH
        self.orig_backup = po_store.BACKUP_DIR
        po_store.LANG_DIR = str(self.tmp_dir)
        po_store.DB_PATH = str(self.tmp_dir / 'index.db')
        po_store.BACKUP_DIR = str(self.tmp_dir / 'backups')

    def tearDown(self):
        po_store.LANG_DIR = self.orig_lang
        po_store.DB_PATH = self.orig_db
        po_store.BACKUP_DIR = self.orig_backup
        self._tmp.cleanup()

    def test_save_entry_preserves_bom_and_no_bom(self):
        bom_file = self.tmp_dir / 'with_bom.po'
        nobom_file = self.tmp_dir / 'no_bom.po'
        bom_file.write_text(SAMPLE_PO, encoding='utf-8-sig', newline='\n')
        nobom_file.write_text(SAMPLE_PO, encoding='utf-8', newline='\n')
        po_store.rebuild_index()

        po_store.save_entry('with_bom.po', 0, '已修改')
        po_store.save_entry('no_bom.po', 0, '已修改')

        self.assertTrue(bom_file.read_bytes().startswith(b'\xef\xbb\xbf'))
        self.assertFalse(nobom_file.read_bytes().startswith(b'\xef\xbb\xbf'))

    def test_apply_po_updates_preserves_bom_and_no_bom(self):
        bom_file = self.tmp_dir / 'with_bom.po'
        nobom_file = self.tmp_dir / 'no_bom.po'
        bom_file.write_text(SAMPLE_PO, encoding='utf-8-sig', newline='\n')
        nobom_file.write_text(SAMPLE_PO, encoding='utf-8', newline='\n')

        apply_batch.apply_po_updates({
            'with_bom.po': {0: ('テスト', '批量修改')},
            'no_bom.po': {0: ('テスト', '批量修改')},
        })

        self.assertTrue(bom_file.read_bytes().startswith(b'\xef\xbb\xbf'))
        self.assertFalse(nobom_file.read_bytes().startswith(b'\xef\xbb\xbf'))


if __name__ == '__main__':
    unittest.main()
