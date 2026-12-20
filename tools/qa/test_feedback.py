import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'localizer'))
import layout
import po_store
import validators


def entries(name):
    path = Path(po_store.LANG_DIR) / (name + '.po')
    return po_store.parse_entries(path.read_text(encoding='utf-8-sig'))[0]


class LayoutTest(unittest.TestCase):
    def test_speaker_on_separate_line(self):
        for header, translation, body in [
            ('？？？', '？？？', '「对不起……」'),
            (r'\>クリア', r'\>克莉亚', ' 要开始制作吗？'),
            (r'\n[\v[6]]', r'\n[\v[6]]', r'\S[2]「你好」'),
            ('【闇子】', '【暗子】', r'\n[\v[6]]酱，你好。'),
        ]:
            with self.subTest(header=header):
                source = header + '\n「こんにちは」'
                self.assertEqual(layout._classify(source, translation + body), 'speaker_lines')
                self.assertIsNone(layout._classify(source, translation + '\n' + body.strip()))

    def test_inline_names_and_runtime_text(self):
        for source, translation in [
            ('店員「こんにちは」', '店员「你好」'),
            ('あなたは誰ですか？\n「サンプル」と似ています。', '你是谁？你很像「样本」。'),
            (r'\n[105]\n[106]' + '\n本文', r'\n[105]\n[106]正文'),
        ]:
            self.assertIsNone(layout._classify(source, translation))

    def test_danger_title_and_rating(self):
        for title in ['地下迷宮', '[地下迷宮]']:
            source = title + '\n危険度　★★☆'
            self.assertIsNone(layout._classify(source, '[地下迷宫]\n危险度　★★☆'))
            for bad in ['地下迷宫危险度　★★☆', '[地下迷宫]危险度　★★☆\n其他', '[地下迷宫]\n危险度　★★★']:
                self.assertEqual(layout._classify(source, bad), 'danger_label')
        self.assertIsNone(layout._classify('依頼の\n危険度は高い', '委托的危险度很高'))


class TranslationTest(unittest.TestCase):
    def test_world_map_names(self):
        names = {e['msgid']: e['msgstr'] for e in entries('RPG_RT.ldb.common')
                 if e['ctx'] == 'actors.name'}
        for file in ('Map0002', 'Map0003', 'Map0753', 'Map0755', 'Map1359'):
            messages = {e['msgid']: e['msgstr'] for e in entries(file)}
            for source, text in messages.items():
                title, _, rating = source.partition('\n')
                if not layout.DANGER_LABEL.fullmatch(rating):
                    continue
                with self.subTest(file=file, title=title):
                    translated = text.split('\n')[0]
                    name = title.strip('[]')
                    if name in names:
                        self.assertEqual(translated, '[' + names[name] + ']')
                    prompt = title + 'に入りますか？'
                    if prompt in messages:
                        self.assertIn(translated, messages[prompt])

    def test_shooting_gallery_rewards(self):
        items = {int(m[1]): e['msgstr'] for e in entries('RPG_RT.ldb')
                 if e['ctx'] == 'items.name' for comment in e['comments']
                 if (m := re.fullmatch(r'#\. (?:ID )?(\d+)', comment))}
        # Core0165 Map1080 event 63. The source uses ポッド and 魔人,
        # while the actual Change Items commands award IDs 252 and 144.
        rewards = {
            'ソウルポッド１６を２つ手に入れた。': (252, '两个'),
            'ソウルポッド１６を手に入れた。': (252, ''),
            '魔人の壺を手に入れた。': (144, ''),
        }
        messages = {e['msgid']: e['msgstr'] for e in entries('Map1080')}
        for source, (item_id, amount) in rewards.items():
            self.assertIn(amount + items[item_id], messages[source])

    def test_quest_location_breaks(self):
        for file in ('Map0118', 'Map0148'):
            messages = [e for e in entries(file) if 'この場所を心に深く刻んだ' in e['msgid']]
            self.assertEqual(len(messages), 1)
            e = messages[0]
            self.assertIn('\n' + r'\n[\v[6]]', e['msgstr'])
            self.assertEqual(validators.code_tokens(e['msgid']), validators.code_tokens(e['msgstr']))

    def test_item_prompt_terminology(self):
        cases = [
            ('Map0025', '遺品を手に入れた。', '获得了遗物。'),
            ('Map0164', '遺骨を手に入れた。', '获得了遗骨。'),
            ('Map0108', 'ダマスカスソードを手に入れた。', '获得了大马士革剑。'),
            ('Map1401', 'ソウルポット４を手に入れた。', '获得了灵魂壶4。'),
            ('Map0626', '\n　　ソウルポットを貰った！', '\n　　获得了灵魂壶！'),
        ]
        for file, source, expected in cases:
            with self.subTest(file=file, source=source):
                messages = {e['msgid']: e['msgstr'] for e in entries(file)}
                self.assertEqual(messages[source], expected)


if __name__ == '__main__':
    unittest.main()
