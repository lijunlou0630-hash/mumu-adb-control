# -*- coding: utf-8 -*-
"""纯逻辑单元测试：不依赖模拟器 / ADB，验证核心解析与判据函数。"""
import os
import sys
import re
import unittest
import tempfile
from pathlib import Path

# 让测试可 import scripts/ 下的模块（先设好输出目录，避免污染项目根）
os.environ.setdefault("MUMU_ADB_OUT_DIR", tempfile.mkdtemp(prefix="mumu-test-"))
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))


class TestHierarchyParsing(unittest.TestCase):
    """UI 树解析：从 dump_hierarchy XML 提取 text / resource-id / bounds"""

    XML = (
        '<?xml version="1.0"?><hierarchy>'
        '<node text="认识" resource-id="com.app:id/btn_know" class="android.widget.Button" '
        'clickable="false" bounds="[100,500][300,580]"/>'
        '<node text="tv_word_label" resource-id="com.app:id/tv_word" class="android.widget.TextView" '
        'clickable="false" bounds="[40,100][400,160]"/>'
        '<node text="" resource-id="" class="android.widget.FrameLayout" '
        'clickable="false" bounds="[0,0][720,1280]"/>'
        '</hierarchy>'
    )

    def test_parse_extracts_text_rid_bounds(self):
        import bbdc_v3 as m
        # 用模块自身的 parse() 需要一个有 dump_hierarchy 的假设备
        class FakeD:
            def dump_hierarchy(self):
                return self.XML
        fake = FakeD()
        fake.XML = self.XML
        elems, xml = m.parse(fake)
        # parse() 只保留有 text/content-desc 的节点，空 text 节点被过滤
        self.assertEqual(len(elems), 2)
        self.assertEqual(elems[0]["text"], "认识")
        self.assertEqual(elems[0]["rid"], "btn_know")
        self.assertEqual(elems[0]["bounds"], "[100,500][300,580]")
        self.assertFalse(elems[0]["clickable"])

    def test_bounds_nums(self):
        import bbdc_v3 as m
        self.assertEqual(m.bounds_nums("[100,500][300,580]"), [100, 500, 300, 580])

    def test_tap_center_from_bounds(self):
        """坐标点击：中心点 = (x1+x2)//2,(y1+y3)//2"""
        import bbdc_v3 as m
        n = m.bounds_nums("[100,500][300,580]")
        self.assertEqual((n[0] + n[2]) // 2, 200)
        self.assertEqual((n[1] + n[3]) // 2, 540)


class TestTextNormalization(unittest.TestCase):
    """文案规范化：norm / clean 用于答案库键匹配"""

    def test_norm(self):
        import bbdc_v3 as m
        self.assertEqual(m.norm("cus·tom·a-ry"), "customary")
        self.assertEqual(m.norm("  Hello World "), "helloworld")
        self.assertEqual(m.norm("a.b-c"), "abc")

    def test_clean(self):
        import bbdc_v3 as m
        self.assertEqual(m.clean("v. 奔跑"), "奔跑")
        self.assertEqual(m.clean("n.  苹果"), "苹果")
        self.assertEqual(m.clean("苹果"), "苹果")


class TestColorJudgement(unittest.TestCase):
    """颜色判据：正确项绿占比>20% / 错误项红占比>20%"""

    # row_color 采样固定在真机右侧横带 x=700..1850，y=行中心±10
    ROW = "[600,400][1900,440]"  # 中心 y=420，采样带 y=410..430

    def _img(self, rgb, w=2560, h=1440):
        from PIL import Image
        return Image.new("RGB", (w, h), rgb)

    def test_green_row_detected(self):
        import bbdc_v3 as m
        img = self._img((152, 198, 188))  # 正确项青绿
        g, r = m.row_color(img, self.ROW)
        self.assertGreater(g, 20)
        self.assertLess(r, 5)

    def test_red_row_detected(self):
        import bbdc_v3 as m
        img = self._img((225, 157, 156))  # 错误项红
        g, r = m.row_color(img, self.ROW)
        self.assertGreater(r, 20)
        self.assertLess(g, 5)

    def test_gray_row_is_distractor(self):
        import bbdc_v3 as m
        img = self._img((225, 219, 221))  # 干扰项灰
        g, r = m.row_color(img, self.ROW)
        self.assertLess(g, 20)
        self.assertLess(r, 20)


class TestInterfaceClassification(unittest.TestCase):
    """界面分类：status() 根据文案/rid 判定 11+ 种界面类型"""

    def _status_with(self, texts, rids=()):
        import bbdc_v3 as m
        nodes = [{"text": t, "rid": "", "bounds": "", "clickable": False} for t in texts]
        nodes += [{"text": t, "rid": rid, "bounds": "", "clickable": False} for rid in rids for t in [rid]]
        class FakeD:
            def dump_hierarchy(self):
                parts = []
                for n in nodes:
                    parts.append(
                        f'<node text="{n["text"]}" resource-id="com.app:id/{n["rid"]}" '
                        f'clickable="false" bounds="[0,0][1,1]"/>'
                    )
                return "<hierarchy>" + "".join(parts) + "</hierarchy>"
        return m.status(FakeD())

    def test_main_screen(self):
        st = self._status_with(["Learn", "Review"])
        self.assertEqual(st["type"], "MAIN")

    def test_self_eval_screen(self):
        st = self._status_with(["认识", "不认识"])
        self.assertEqual(st["type"], "SELF")

    def test_choice_screen(self):
        st = self._status_with(["看答案"], rids=["tv_selectItem"])
        self.assertEqual(st["type"], "CHOICE")

    def test_group_done_screen(self):
        st = self._status_with(["单词辨识完成"])
        self.assertEqual(st["type"], "GROUP_DONE")

    def test_popup_screen(self):
        st = self._status_with(["查看详细释义"], rids=["word_display"])
        self.assertEqual(st["type"], "POPUP")


class TestLazyConnection(unittest.TestCase):
    """惰性连接：import 脚本不要求模拟器在线"""

    def test_review_modules_import_without_device(self):
        for name in ("review_explore", "review_interval"):
            with self.subTest(module=name):
                mod = __import__(name)
                self.assertIsNone(mod.d, f"{name} 顶层不应连接设备")

    def test_env_config(self):
        import bbdc_v3 as m
        self.assertEqual(m.DEVICE, os.environ.get("MUMU_ADB_ADDR", "127.0.0.1:7555"))
        self.assertTrue(m.BASE.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
