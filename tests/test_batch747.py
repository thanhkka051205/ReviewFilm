import unittest
import batch741
import editing742
import hierarchical747


class Upgrade747(unittest.TestCase):
    def test_hierarchical_single_episode(self):
        beats = [
            {
                "clip_index": i + 1,
                "source_in": i * 30.0,
                "source_out": (i + 1) * 30.0,
                "dialogue": f"Tiểu Phàm đối mặt bí mật tại Thanh Vân lần {i + 1}",
            }
            for i in range(28)  # 14 minutes
        ]
        res = hierarchical747.build_hierarchy(beats, episode_num=1)
        self.assertGreaterEqual(len(res["segments"]), 3)
        self.assertIn("Tập 1", res["global_arc"])
        self.assertEqual(len(res["by_clip"]), 28)
        self.assertIn("mở đầu", res["by_clip"][1]["label"].lower())
        self.assertIn("kết", res["by_clip"][28]["label"].lower())

    def test_hierarchical_long_video(self):
        beats = [
            {
                "clip_index": i + 1,
                "source_in": i * 120.0,
                "source_out": (i + 1) * 120.0,
                "dialogue": f"Diễn biến hồi phim dài đoạn {i + 1}",
            }
            for i in range(60)  # 2 hours
        ]
        res = hierarchical747.build_hierarchy(beats, episode_num=2)
        self.assertEqual(len(res["segments"]), 8)
        self.assertEqual(len(res["by_clip"]), 60)

    def test_fill_blur_framing_filter(self):
        self.assertIn("fill_blur", batch741.ENUM["framing"])
        vf = editing742.visual({"framing": "fill_blur", "look": "neutral"}, 1280, 720)
        self.assertIn("gblur=", vf)
        self.assertIn("overlay=", vf)
        self.assertIn("decrease", vf)

    def test_gentle_close_zoom(self):
        vf = editing742.visual({"framing": "close", "look": "neutral"}, 1280, 720)
        self.assertIn("scale=1358:764", vf)  # 1.06x gentle zoom instead of aggressive crop


if __name__ == "__main__":
    unittest.main()
