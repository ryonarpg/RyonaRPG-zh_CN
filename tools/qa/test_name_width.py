import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'localizer'))
import validators as v
import po_store


class NameWidthTest(unittest.TestCase):
    def test_leader_and_indirect_names(self):
        for token in (r'\N[0]', r'\n[00]', r'\n[\V[006]]', r'\N[\v[0006]]', r'\n[\v[1275]]'):
            with self.subTest(token=token):
                self.assertEqual(v.cells(token), 10)
                self.assertEqual(v.cells(token + '…' + token), 22)
        self.assertEqual(v.cells(r'\N[101]\n[102]\N[115]\v[6]\c[1]\!'), 0)
        self.assertEqual(v.cells(r'　\n[\v[6]]$k[\v[6]]'), 16)

    def test_fixed_actor_names(self):
        self.assertEqual(v.cells(r'\N[59]'), 6)
        self.assertEqual(v.cells(r'\n[007]\N[45]'), 8)
        self.assertEqual(v.cells(r'\N[65]'), 4)
        path = Path(po_store.LANG_DIR) / 'RPG_RT.ldb.po'
        names = v._actor_names(path, path.stat().st_mtime_ns)
        for actor_id in range(1, 66):
            self.assertTrue(names[actor_id])
            self.assertLessEqual(v.cells(names[actor_id]), v.cells(r'\N[0]'))

    def test_width_limits(self):
        for face, limit, code in [(True, 36, 'face_width_warn'), (False, 50, 'width_error')]:
            full = '字' * ((limit - 10) // 2) + r'\N[\V[6]]'
            for extra in ('', 'A'):
                result = v.validate(full, full + extra, has_face=face)
                self.assertEqual(result['metrics'][0]['cells'], limit + len(extra))
                self.assertEqual(code in {i['code'] for i in result['issues']}, bool(extra))


if __name__ == '__main__':
    unittest.main()
