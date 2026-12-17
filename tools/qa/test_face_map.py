import sys
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'localizer'))
from build_face_map import collect_messages


def command(code, text='', indent=0, param=''):
    node = ET.Element('EventCommand')
    for key, value in [('code', code), ('string', text), ('indent', indent), ('parameters', param)]:
        ET.SubElement(node, key).text = str(value)
    return node


class FaceMapTest(unittest.TestCase):
    def test_complete_messages_and_page_reset(self):
        result = {}
        collect_messages([
            command(10130, 'face1'), command(10110), command(20110, '　同一句'),
            command(10110, '甲'), command(20110, '共用行'),
            command(10130), command(10110, '乙'), command(20110, '共用行'),
            command(10130, 'face2'), command(10110, '丙'),
        ], result)
        collect_messages([command(10110, '丁'), command(10110, '丙')], result)
        self.assertEqual(result, {
            '\n　同一句': 'face1', '甲\n共用行': 'face1', '乙\n共用行': '',
            '丙': 'face2', '丁': '',
        })

    def test_shared_key_and_choice_slashes(self):
        result = {}
        collect_messages([
            command(10110, '共用'), command(10130, 'face'), command(10110, '共用'),
            command(10140, 'HP/MP/返回'), command(20140, 'HP/MP', param=0),
            command(10140, '是/否', 1), command(20140, '是', 1, 0),
            command(20140, '否', 1, 1), command(20141, '', 1),
            command(20140, '返回', param=1), command(20141),
        ], result)
        self.assertEqual(result, {'共用': 'face', 'HP/MP\n返回': 'face', '是\n否': 'face'})


if __name__ == '__main__':
    unittest.main()
