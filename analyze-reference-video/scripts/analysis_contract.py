#!/usr/bin/env python3
"""Initialize and validate reference-video analysis artifacts."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*@[1-9][0-9]*$")
FIELDS = ("visualDescription", "camera", "action", "garmentFocus", "composition")


def load(path: str) -> dict:
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("expected JSON object")
    return value


def dump(value: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def versioned(value: object) -> str:
    if not isinstance(value, str) or not REF.fullmatch(value):
        raise ValueError(f"reference must use object_id@version: {value!r}")
    return value


def init_analysis(package: dict) -> dict:
    versioned(package.get("packageRef"))
    return {
        "summary": "",
        "audience": "",
        "narrative": "",
        "shots": [{
            "sourceShotRef": versioned(shot.get("ref")),
            "startSeconds": shot.get("startSeconds"),
            "endSeconds": shot.get("endSeconds"),
            **{field: "" for field in FIELDS},
            "inference": "",
            "uncertainty": "",
            "confidence": 0,
        } for shot in package.get("shots") or []],
    }


def finalize(package: dict, draft: dict) -> dict:
    package_ref = versioned(package.get("packageRef"))
    duration = float((package.get("media") or {}).get("durationSeconds") or 0)
    source = {versioned(item.get("ref")) for item in package.get("shots") or []}
    shots = draft.get("shots") or []
    if not source or len(shots) != len(source):
        raise ValueError("analysis shots must map one-to-one to source shots")
    previous_end = 0.0
    for index, shot in enumerate(shots, 1):
        if versioned(shot.get("sourceShotRef")) not in source:
            raise ValueError(f"unknown source shot at index {index}")
        start = float(shot.get("startSeconds") or 0)
        end = float(shot.get("endSeconds") or 0)
        if start < previous_end - 0.01 or end <= start or end > duration + 0.05:
            raise ValueError(f"invalid timing at shot {index}")
        previous_end = end
        for field in FIELDS:
            if not str(shot.get(field) or "").strip():
                raise ValueError(f"shot {index} missing {field}")
        if not 0 <= float(shot.get("confidence") or 0) <= 1:
            raise ValueError(f"shot {index} confidence must be 0..1")
    for field in ("summary", "audience", "narrative"):
        if not str(draft.get(field) or "").strip():
            raise ValueError(f"analysis missing {field}")
    object_id = "reference_analysis_" + hashlib.sha256(package_ref.encode()).hexdigest()[:12]
    optional = [package.get("asr", {}).get("status"), package.get("ocr", {}).get("status")]
    return {
        "schemaVersion": "1.0",
        "analysisRef": f"{object_id}@1",
        "sourcePackageRef": package_ref,
        "status": "complete" if all(x in {"ready", "not_applicable"} for x in optional) else "partial",
        "referencePolicy": "reference_only",
        "summary": draft["summary"],
        "audience": draft["audience"],
        "narrative": draft["narrative"],
        "shots": shots,
    }


def render_markdown(analysis: dict) -> str:
    lines = ["# 参考视频拆解", "", "## 镜头时间线", "", "| 镜头 | 时间 | 画面 | 运镜与动作 | 推断与不确定性 |", "|---|---:|---|---|---|"]
    for shot in analysis["shots"]:
        lines.append(f"| {shot['sourceShotRef']} | {shot['startSeconds']}-{shot['endSeconds']}s | {shot['visualDescription']}；{shot['garmentFocus']} | {shot['camera']}；{shot['action']} | {shot.get('inference','')}；{shot.get('uncertainty','')} |")
    lines.extend(["", "## 叙事与节奏", "", analysis["narrative"], ""])
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init")
    init.add_argument("--package", required=True)
    init.add_argument("--output", required=True)
    final = commands.add_parser("finalize")
    final.add_argument("--package", required=True)
    final.add_argument("--analysis", required=True)
    final.add_argument("--output-dir", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "init":
            result = init_analysis(load(args.package))
            dump(result, Path(args.output))
        else:
            result = finalize(load(args.package), load(args.analysis))
            output = Path(args.output_dir)
            dump(result, output / "reference-video-analysis.json")
            (output / "video.md").write_text(render_markdown(result), encoding="utf-8")
        print(json.dumps({"ok": True}, ensure_ascii=False))
        return 0
    except Exception as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
