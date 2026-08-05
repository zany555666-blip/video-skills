import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "planning_contract.py"


def module():
    spec = importlib.util.spec_from_file_location("planning_contract", SCRIPT)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def fixtures():
    brief = {"durationSeconds": 15}
    script = {"scriptRef": "script_demo@1", "durationSeconds": 15}
    shots = []
    for index in range(3):
        shots.append({"ref": f"shot_{index+1}@1", "startSeconds": index * 5, "endSeconds": (index + 1) * 5, "durationSeconds": 5, "visualDescription": "模特展示", "action": "转身", "camera": "推进", "composition": "居中", "garmentFocus": "廓形", "continuity": "动作连续", "voiceover": "", "overlayText": "", "audioCue": "", "assetIds": ["asset_dress"], "requiredImageRoles": ["first_frame"]})
    storyboard = {"storyboardRef": "storyboard_demo@1", "durationSeconds": 15, "shots": shots, "approval": {"status": "draft"}}
    return brief, script, storyboard


class PlanningContractTest(unittest.TestCase):
    def test_validates_executable_storyboard(self):
        m = module()
        self.assertEqual(m.validate(*fixtures())["shotCount"], 3)

    def test_confirmation_binds_checksum(self):
        m = module()
        confirmed = m.confirm(fixtures()[2], "user")
        self.assertRegex(confirmed["approval"]["contentSha256"], r"^[a-f0-9]{64}$")
        changed = dict(confirmed)
        changed["shots"] = [dict(item) for item in confirmed["shots"]]
        changed["shots"][0]["action"] = "行走"
        self.assertNotEqual(m.checksum(changed), confirmed["approval"]["contentSha256"])


if __name__ == "__main__":
    unittest.main()
