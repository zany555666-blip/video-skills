#!/usr/bin/env python3
"""Validate and confirm video script and storyboard artifacts."""

from __future__ import annotations

import argparse
import copy
import datetime as dt
import hashlib
import json
import re
from pathlib import Path

REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*@[1-9][0-9]*$")
ASSET = re.compile(r"^asset_[A-Za-z0-9][A-Za-z0-9_-]*$")
SHOT_FIELDS = ("visualDescription", "action", "camera", "composition", "garmentFocus", "continuity")


def load(path: str) -> dict:
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("expected JSON object")
    return value


def validate_ref(value: object, label: str) -> str:
    if not isinstance(value, str) or not REF.fullmatch(value):
        raise ValueError(f"{label} must use object_id@version")
    return value


def validate(brief: dict, script: dict, storyboard: dict) -> dict:
    validate_ref(script.get("scriptRef"), "scriptRef")
    validate_ref(storyboard.get("storyboardRef"), "storyboardRef")
    shots = storyboard.get("shots") or []
    if not 3 <= len(shots) <= 12:
        raise ValueError("storyboard must contain 3 to 12 shots")
    target = float(brief.get("durationSeconds") or 0)
    if not 15 <= target <= 90:
        raise ValueError("duration must be 15 to 90 seconds")
    if float(script.get("durationSeconds") or 0) != target or float(storyboard.get("durationSeconds") or 0) != target:
        raise ValueError("brief, script, and storyboard duration must match")
    previous_end = 0.0
    for index, shot in enumerate(shots, 1):
        validate_ref(shot.get("ref"), f"shot {index} ref")
        start = float(shot.get("startSeconds") or 0)
        end = float(shot.get("endSeconds") or 0)
        duration = float(shot.get("durationSeconds") or 0)
        if abs(start - previous_end) > 0.05 or end <= start or abs((end - start) - duration) > 0.05:
            raise ValueError(f"invalid timing for shot {index}")
        previous_end = end
        for field in SHOT_FIELDS:
            if not str(shot.get(field) or "").strip():
                raise ValueError(f"shot {index} missing {field}")
        assets = shot.get("assetIds") or []
        if not assets or any(not isinstance(item, str) or not ASSET.fullmatch(item) for item in assets):
            raise ValueError(f"shot {index} requires real asset_id values")
    if abs(previous_end - target) > 0.05:
        raise ValueError("shot timeline must fill target duration")
    return {"ok": True, "storyboardRef": storyboard["storyboardRef"], "shotCount": len(shots)}


def checksum(storyboard: dict) -> str:
    content = copy.deepcopy(storyboard)
    content["approval"] = {"status": "draft"}
    encoded = json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def confirm(storyboard: dict, confirmed_by: str) -> dict:
    if not confirmed_by.strip():
        raise ValueError("confirmed-by is required")
    if not 3 <= len(storyboard.get("shots") or []) <= 12:
        raise ValueError("storyboard must contain 3 to 12 shots")
    validate_ref(storyboard.get("storyboardRef"), "storyboardRef")
    result = copy.deepcopy(storyboard)
    result["approval"] = {
        "status": "confirmed",
        "confirmedBy": confirmed_by,
        "confirmedAt": dt.datetime.now(dt.timezone.utc).isoformat(),
        "contentSha256": checksum(storyboard),
    }
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("validate")
    check.add_argument("--brief", required=True)
    check.add_argument("--script", required=True)
    check.add_argument("--storyboard", required=True)
    approve = commands.add_parser("confirm")
    approve.add_argument("--storyboard", required=True)
    approve.add_argument("--confirmed-by", required=True)
    approve.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "validate":
            result = validate(load(args.brief), load(args.script), load(args.storyboard))
        else:
            result = confirm(load(args.storyboard), args.confirmed_by)
            Path(args.output).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except Exception as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
