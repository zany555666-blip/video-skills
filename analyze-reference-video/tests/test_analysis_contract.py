import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "analysis_contract.py"


def module():
    spec = importlib.util.spec_from_file_location("analysis_contract", SCRIPT)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def package():
    return {"packageRef": "video_demo@1", "media": {"durationSeconds": 12}, "shots": [{"ref": "shot_1@1", "startSeconds": 0, "endSeconds": 12}], "asr": {"status": "not_applicable"}, "ocr": {"status": "ready"}}


class AnalysisContractTest(unittest.TestCase):
    def test_finalize_traceable_analysis(self):
        m = module()
        draft = m.init_analysis(package())
        draft.update({"summary": "服装展示", "audience": "买手", "narrative": "建立后收束"})
        draft["shots"][0].update({"visualDescription": "模特全身", "camera": "推进", "action": "转身", "garmentFocus": "廓形", "composition": "居中", "confidence": 0.9})
        result = m.finalize(package(), draft)
        self.assertEqual(result["status"], "complete")
        self.assertRegex(result["analysisRef"], r"@1$")

    def test_rejects_missing_observation(self):
        m = module()
        draft = m.init_analysis(package())
        draft.update({"summary": "x", "audience": "x", "narrative": "x"})
        with self.assertRaisesRegex(ValueError, "missing visualDescription"):
            m.finalize(package(), draft)


if __name__ == "__main__":
    unittest.main()
