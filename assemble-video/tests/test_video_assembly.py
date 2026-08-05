import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "video_assembly.py"


def module():
    spec = importlib.util.spec_from_file_location("video_assembly", SCRIPT)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


class VideoAssemblyTest(unittest.TestCase):
    def test_builds_ordered_plan(self):
        m = module()
        plan = m.build_plan({"aspectRatio": "9:16", "clips": [{"shotRef": "shot_1@1", "videoAssetRef": "video_1@1", "localPath": "/tmp/a.mp4", "expectedDurationSeconds": 5}, {"shotRef": "shot_2@1", "videoAssetRef": "video_2@1", "localPath": "/tmp/b.mp4", "expectedDurationSeconds": 5}]})
        self.assertEqual(plan["expectedDurationSeconds"], 10)
        self.assertEqual((plan["width"], plan["height"]), (1080, 1920))

    def test_rejects_duplicate_shot(self):
        m = module()
        clip = {"shotRef": "shot_1@1", "videoAssetRef": "video_1@1", "localPath": "/tmp/a.mp4", "expectedDurationSeconds": 5}
        with self.assertRaisesRegex(ValueError, "duplicate"):
            m.build_plan({"clips": [clip, clip]})

    def test_silent_clip_gets_stereo_silence(self):
        m = module()
        plan = m.build_plan({"clips": [{"shotRef": "shot_1@1", "videoAssetRef": "video_1@1", "localPath": "/tmp/a.mp4", "expectedDurationSeconds": 5}]})
        command = m.normalization_command("ffmpeg", Path("/tmp/a.mp4"), Path("/tmp/out.mp4"), plan, plan["clips"][0], False)
        self.assertIn("anullsrc=channel_layout=stereo:sample_rate=48000", command)
        self.assertIn("1:a:0", command)


if __name__ == "__main__":
    unittest.main()
