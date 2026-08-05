#!/usr/bin/env python3
"""Plan and execute deterministic local video assembly."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*@[1-9][0-9]*$")
CANVAS = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}


def load(path: str) -> dict:
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("expected JSON object")
    return value


def dump(value: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build_plan(config: dict) -> dict:
    ratio = config.get("aspectRatio", "9:16")
    if ratio not in CANVAS:
        raise ValueError("unsupported aspect ratio")
    clips = config.get("clips") or []
    if not clips:
        raise ValueError("at least one clip is required")
    seen = set()
    expected = 0.0
    normalized = []
    for index, clip in enumerate(clips, 1):
        shot_ref = str(clip.get("shotRef") or "")
        asset_ref = str(clip.get("videoAssetRef") or "")
        if not REF.fullmatch(shot_ref) or not REF.fullmatch(asset_ref):
            raise ValueError(f"clip {index} requires versioned shot and asset refs")
        if shot_ref in seen:
            raise ValueError(f"duplicate shotRef: {shot_ref}")
        seen.add(shot_ref)
        path = str(clip.get("localPath") or "")
        duration = float(clip.get("expectedDurationSeconds") or 0)
        if not path or duration <= 0:
            raise ValueError(f"clip {index} requires localPath and positive duration")
        expected += duration
        normalized.append({**clip, "order": index, "trimStartSeconds": float(clip.get("trimStartSeconds") or 0), "expectedDurationSeconds": duration})
    digest = hashlib.sha256("|".join(item["videoAssetRef"] for item in normalized).encode()).hexdigest()[:16]
    width, height = CANVAS[ratio]
    return {"schemaVersion": "1.0", "planRef": f"assembly_plan_{digest}@1", "status": "ready", "aspectRatio": ratio, "width": width, "height": height, "fps": 30, "audioSampleRate": 48000, "expectedDurationSeconds": round(expected, 3), "clips": normalized}


def command(command: list[str]) -> None:
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    if completed.returncode:
        raise RuntimeError((completed.stderr or completed.stdout or "command failed")[-2000:])


def probe(path: Path, ffprobe: str) -> dict:
    completed = subprocess.run([ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)], check=True, capture_output=True, text=True)
    return json.loads(completed.stdout)


def normalization_command(ffmpeg: str, source: Path, target: Path, plan: dict, clip: dict, source_has_audio: bool) -> list[str]:
    duration = str(clip["expectedDurationSeconds"])
    vf = f"scale={plan['width']}:{plan['height']}:force_original_aspect_ratio=decrease,pad={plan['width']}:{plan['height']}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={plan['fps']}"
    args = [ffmpeg, "-y", "-ss", str(clip["trimStartSeconds"]), "-i", str(source)]
    if source_has_audio:
        args.extend(["-t", duration, "-map", "0:v:0", "-map", "0:a:0"])
    else:
        args.extend(["-f", "lavfi", "-t", duration, "-i", "anullsrc=channel_layout=stereo:sample_rate=48000", "-t", duration, "-map", "0:v:0", "-map", "1:a:0"])
    args.extend(["-vf", vf, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(plan["fps"]), "-c:a", "aac", "-ar", str(plan["audioSampleRate"]), "-ac", "2", "-shortest", str(target)])
    return args


def assemble(plan: dict, output_dir: Path) -> dict:
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise RuntimeError("ffmpeg and ffprobe are required")
    output_dir.mkdir(parents=True, exist_ok=True)
    normalized = []
    for index, clip in enumerate(plan["clips"], 1):
        source = Path(clip["localPath"]).expanduser().resolve()
        if not source.is_file():
            raise ValueError(f"missing source clip: {source}")
        target = output_dir / f"normalized-{index:03d}.mp4"
        source_probe = probe(source, ffprobe)
        source_has_audio = any(item.get("codec_type") == "audio" for item in source_probe.get("streams", []))
        command(normalization_command(ffmpeg, source, target, plan, clip, source_has_audio))
        normalized.append(target)
    concat = output_dir / "concat.txt"
    concat.write_text("".join(f"file '{str(path).replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'\n" for path in normalized), encoding="utf-8")
    raw = output_dir / "raw-video.mp4"
    command([ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat), "-c", "copy", str(raw)])
    info = probe(raw, ffprobe)
    video = next((item for item in info.get("streams", []) if item.get("codec_type") == "video"), {})
    audio = next((item for item in info.get("streams", []) if item.get("codec_type") == "audio"), None)
    duration = float((info.get("format") or {}).get("duration") or 0)
    passed = video.get("width") == plan["width"] and video.get("height") == plan["height"] and abs(duration - plan["expectedDurationSeconds"]) <= 0.25
    return {"schemaVersion": "1.0", "rawVideoRef": plan["planRef"].replace("assembly_plan_", "raw_video_"), "assemblyPlanRef": plan["planRef"], "localPath": str(raw), "durationSeconds": duration, "width": video.get("width"), "height": video.get("height"), "videoCodec": video.get("codec_name"), "audioPresent": audio is not None, "audioSampleRate": int(audio.get("sample_rate")) if audio and audio.get("sample_rate") else None, "validation": {"status": "passed" if passed else "failed"}, "preservedArtifacts": [str(path) for path in normalized]}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    doctor = commands.add_parser("doctor")
    plan = commands.add_parser("plan")
    plan.add_argument("--config", required=True)
    plan.add_argument("--output", required=True)
    run = commands.add_parser("assemble")
    run.add_argument("--plan", required=True)
    run.add_argument("--output-dir", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "doctor":
            value = {"ffmpeg": shutil.which("ffmpeg"), "ffprobe": shutil.which("ffprobe")}
        elif args.command == "plan":
            value = build_plan(load(args.config))
            dump(value, Path(args.output))
        else:
            value = assemble(load(args.plan), Path(args.output_dir))
            dump(value, Path(args.output_dir) / "raw-video.json")
        print(json.dumps({"ok": True, **value}, ensure_ascii=False))
        return 0
    except Exception as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
