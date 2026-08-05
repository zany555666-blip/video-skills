import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "storyboard_image_plan.py"


def module():
    spec = importlib.util.spec_from_file_location("storyboard_image_plan", SCRIPT)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def confirmed_storyboard(m):
    storyboard = {"storyboardRef": "storyboard_demo@1", "aspectRatio": "9:16", "shots": [{"ref": "shot_1@1", "assetIds": ["asset_dress"], "requiredImageRoles": ["first_frame", "tail_frame"], "visualDescription": "模特全身", "action": "转身", "camera": "推进", "composition": "居中", "garmentFocus": "廓形", "continuity": "动作连续"}], "approval": {"status": "draft"}}
    storyboard["approval"] = {"status": "confirmed", "contentSha256": m.checksum(storyboard)}
    return storyboard


class StoryboardImagePlanTest(unittest.TestCase):
    def test_plan_and_confirm(self):
        m = module()
        plan = m.build_plan(confirmed_storyboard(m), {"unitCost": 0.5, "retryLimit": 2})
        self.assertEqual(plan["totalCalls"], 2)
        confirmed = m.confirm(plan, "user", 1.0)
        self.assertEqual(confirmed["status"], "ready_for_generation")

    def test_record_is_blocked_before_confirmation(self):
        m = module()
        plan = m.build_plan(confirmed_storyboard(m), {"unitCost": 0.5})
        with self.assertRaisesRegex(ValueError, "gate is closed"):
            m.record(plan, {"items": []}, plan["tasks"][0]["taskRef"], "completed", "job", "image_1@1", "/tmp/image.png")


if __name__ == "__main__":
    unittest.main()
