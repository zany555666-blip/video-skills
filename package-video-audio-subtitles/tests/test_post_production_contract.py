import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[1] / "scripts"


def module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / f"{name}.py")
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def production_plan():
    return {"planRef": "assembly_plan_demo@1", "planId": "assembly_plan_demo", "planVersion": 1, "durationSeconds": 10, "aspectRatio": "9:16", "assembly": {"rawVideoRef": "raw_video_demo@1"}, "shotTasks": [{"shotId": "shot_1", "shotRef": "shot_1@1", "plannedDurationSeconds": 10, "title": "新品", "overlayText": "轻盈垂坠"}]}


class PostProductionContractTest(unittest.TestCase):
    def test_packaging_tracks_have_valid_timing(self):
        m = module("hyperframes_packager")
        plan = m.build_packaging_plan(production_plan(), {"rawVideoRef": "raw_video_demo@1", "subtitles": [{"text": "轻盈垂坠", "startSeconds": 0, "endSeconds": 3}]})
        self.assertTrue(all(item["endSeconds"] > item["startSeconds"] for item in plan["textTracks"]))
        self.assertEqual(plan["invalidationScope"], ["PackagingPlan", "HyperFramesProject", "FinalVideo"])

    def test_bgm_requires_rights_and_local_file(self):
        m = module("audio_mix_plan")
        with tempfile.NamedTemporaryFile(suffix=".mp3") as audio:
            config = {"mixPolicy": "music_only", "music": [{"assetRef": "music_demo@1", "localPath": audio.name, "durationSeconds": 10, "rightsConfirmed": False}]}
            with self.assertRaises(PermissionError):
                m.build_audio_mix_plan(production_plan(), config)

    def test_dynamic_packaging_cannot_fake_srt(self):
        m = module("hyperframes_packager")
        plan = m.build_packaging_plan(production_plan(), {"rawVideoRef": "raw_video_demo@1", "brand": {"name": "Demo"}})
        with self.assertRaisesRegex(RuntimeError, "packaging_blocked"):
            m.resolve_text_render_strategy(plan, hyperframes_available=False, allow_basic_subtitle_fallback=True)


if __name__ == "__main__":
    unittest.main()
