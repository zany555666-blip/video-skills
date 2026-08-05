#!/usr/bin/env python3
"""Build and confirm storyboard-image generation plans."""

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
ROLES = {"first_frame", "tail_frame"}


def load(path: str) -> dict:
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("expected JSON object")
    return value


def dump(value: dict, path: str) -> None:
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def checksum(storyboard: dict) -> str:
    content = copy.deepcopy(storyboard)
    content["approval"] = {"status": "draft"}
    return hashlib.sha256(json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def validate_storyboard(storyboard: dict) -> None:
    approval = storyboard.get("approval") or {}
    if approval.get("status") != "confirmed" or checksum(storyboard) != approval.get("contentSha256"):
        raise ValueError("storyboard confirmation checksum is invalid")
    if not REF.fullmatch(str(storyboard.get("storyboardRef") or "")):
        raise ValueError("storyboardRef must use object_id@version")


def build_plan(storyboard: dict, cost: dict) -> dict:
    validate_storyboard(storyboard)
    unit_cost = float(cost.get("unitCost") or 0)
    retry_limit = int(cost.get("retryLimit", 2))
    tasks = []
    for shot in storyboard.get("shots") or []:
        assets = shot.get("assetIds") or []
        if not assets or any(not ASSET.fullmatch(str(item)) for item in assets):
            raise ValueError(f"shot {shot.get('ref')} requires real asset IDs")
        roles = shot.get("requiredImageRoles") or ["first_frame"]
        if any(role not in ROLES for role in roles):
            raise ValueError(f"unsupported image role in shot {shot.get('ref')}")
        for role in roles:
            seed = f"{storyboard['storyboardRef']}|{shot['ref']}|{role}|{'|'.join(assets)}"
            key = hashlib.sha256(seed.encode()).hexdigest()[:16]
            prompt = "；".join(str(shot.get(field) or "") for field in ("visualDescription", "action", "camera", "composition", "garmentFocus", "continuity") if shot.get(field))
            tasks.append({"taskRef": f"image_task_{key}@1", "shotRef": shot["ref"], "role": role, "assetIds": assets, "prompt": prompt, "aspectRatio": storyboard.get("aspectRatio", "9:16"), "estimatedCost": unit_cost, "retryLimit": retry_limit, "idempotencyKey": key})
    digest = hashlib.sha256((storyboard["storyboardRef"] + "|" + "|".join(x["taskRef"] for x in tasks)).encode()).hexdigest()[:16]
    return {"schemaVersion": "1.0", "planRef": f"storyboard_image_plan_{digest}@1", "storyboardRef": storyboard["storyboardRef"], "status": "awaiting_cost_confirmation", "tasks": tasks, "totalCalls": len(tasks), "totalEstimatedCost": round(unit_cost * len(tasks), 4), "retryLimit": retry_limit, "costConfirmation": {"status": "pending"}}


def confirm(plan: dict, confirmed_by: str, budget: float) -> dict:
    if budget < float(plan.get("totalEstimatedCost") or 0):
        raise ValueError("confirmed budget is below estimated cost")
    result = copy.deepcopy(plan)
    result["status"] = "ready_for_generation"
    result["costConfirmation"] = {"status": "confirmed", "confirmedBy": confirmed_by, "confirmedAt": dt.datetime.now(dt.timezone.utc).isoformat(), "budget": budget, "boundCalls": plan["totalCalls"], "boundRetryLimit": plan["retryLimit"]}
    return result


def record(plan: dict, results: dict, task_ref: str, status: str, job_id: str, asset_ref: str, local_path: str, error: str = "") -> dict:
    if plan.get("status") != "ready_for_generation" or (plan.get("costConfirmation") or {}).get("status") != "confirmed":
        raise ValueError("image generation gate is closed")
    task = next((item for item in plan.get("tasks") or [] if item["taskRef"] == task_ref), None)
    if task is None:
        raise ValueError("unknown taskRef")
    if status == "completed" and (not REF.fullmatch(asset_ref) or not local_path):
        raise ValueError("completed result requires versioned asset ref and local path")
    output = copy.deepcopy(results)
    output.setdefault("items", [])
    output["items"] = [item for item in output["items"] if item.get("taskRef") != task_ref]
    output["items"].append({"taskRef": task_ref, "shotRef": task["shotRef"], "role": task["role"], "status": status, "providerJobId": job_id, "imageAssetRef": asset_ref, "localPath": local_path, "error": error})
    return output


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    plan = commands.add_parser("plan")
    plan.add_argument("--storyboard", required=True)
    plan.add_argument("--cost", required=True)
    plan.add_argument("--output", required=True)
    approve = commands.add_parser("confirm")
    approve.add_argument("--plan", required=True)
    approve.add_argument("--confirmed-by", required=True)
    approve.add_argument("--budget", required=True, type=float)
    approve.add_argument("--output", required=True)
    result = commands.add_parser("record-result")
    for name in ("plan", "results", "task-ref", "status", "job-id", "asset-ref", "local-path", "output"):
        result.add_argument("--" + name, required=name not in {"results"})
    result.add_argument("--error", default="")
    args = parser.parse_args(argv)
    try:
        if args.command == "plan":
            value = build_plan(load(args.storyboard), load(args.cost))
        elif args.command == "confirm":
            value = confirm(load(args.plan), args.confirmed_by, args.budget)
        else:
            current = load(args.results) if args.results else {"items": []}
            value = record(load(args.plan), current, args.task_ref, args.status, args.job_id, args.asset_ref, args.local_path, args.error)
        dump(value, args.output)
        print(json.dumps({"ok": True}, ensure_ascii=False))
        return 0
    except Exception as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
