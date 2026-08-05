#!/usr/bin/env python3
"""Build and render local HyperFrames projects for StyleWork video packaging."""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import shutil
from pathlib import Path


SCHEMA_VERSION = "1.1"
ASPECT_DIMENSIONS = {"9:16": (720, 1280), "16:9": (1280, 720), "1:1": (1080, 1080)}
DYNAMIC_TRACK_TYPES = {"shot_title", "selling_point", "brand", "logo", "cta"}
POSITIONS = {"top", "upper_third", "center", "lower_third", "bottom"}


def json_dump(value: dict, path: Path | None = None) -> str:
    text = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return text


def validate_versioned_ref(value: str, label: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*@[1-9][0-9]*", value):
        raise ValueError(f"{label} must use object_id@version")
    return value


def _number(value, label: str, *, minimum: float = 0.0) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{label} must be numeric") from error
    if result < minimum:
        raise ValueError(f"{label} must be >= {minimum}")
    return result


def _track(
    track_type: str,
    text_value: str,
    start: float,
    end: float,
    total_duration: float,
    *,
    shot_ref: str | None = None,
    position: str | None = None,
    style: dict | None = None,
    animation: str | None = None,
    asset_ref: str | None = None,
    local_path: str | None = None,
    track_id: str | None = None,
) -> dict:
    start = _number(start, f"{track_type}.startSeconds")
    end = _number(end, f"{track_type}.endSeconds")
    if end <= start or end > total_duration + 0.001:
        raise ValueError(f"{track_type} timeline must be within 0-{total_duration} seconds")
    resolved_position = position or ("bottom" if track_type == "subtitle" else "lower_third")
    if resolved_position not in POSITIONS:
        raise ValueError(f"unsupported text position: {resolved_position}")
    result = {
        "id": track_id or f"{track_type}_{hashlib.sha256(f'{track_type}|{text_value}|{start}|{end}'.encode()).hexdigest()[:10]}",
        "type": track_type,
        "text": str(text_value or ""),
        "startSeconds": round(start, 3),
        "endSeconds": round(end, 3),
        "position": resolved_position,
        "style": dict(style or {}),
        "animation": animation or ("fade_up" if track_type in DYNAMIC_TRACK_TYPES else "none"),
    }
    if shot_ref:
        result["shotRef"] = validate_versioned_ref(shot_ref, "textTrack.shotRef")
    if asset_ref:
        result["assetRef"] = validate_versioned_ref(asset_ref, "textTrack.assetRef")
    if local_path:
        result["localPath"] = str(local_path)
    return result


def _plan_ref(payload: dict) -> str:
    stable = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return f"packaging_{hashlib.sha256(stable.encode('utf-8')).hexdigest()[:16]}@1"


def build_packaging_plan(production_plan: dict, packaging_config: dict, audio_mix_plan_ref: str | None = None) -> dict:
    production_ref = validate_versioned_ref(production_plan.get("planRef"), "production planRef")
    duration = _number(production_plan.get("durationSeconds"), "durationSeconds", minimum=0.001)
    aspect_ratio = production_plan.get("aspectRatio")
    if aspect_ratio not in ASPECT_DIMENSIONS:
        raise ValueError(f"unsupported aspect ratio: {aspect_ratio}")
    width, height = ASPECT_DIMENSIONS[aspect_ratio]
    raw_video_ref = (
        packaging_config.get("rawVideoRef")
        or (production_plan.get("assembly") or {}).get("rawVideoRef")
        or f"raw_{production_plan.get('planId', 'video')}@{int(production_plan.get('planVersion') or 1)}"
    )
    validate_versioned_ref(raw_video_ref, "rawVideoRef")
    if audio_mix_plan_ref:
        validate_versioned_ref(audio_mix_plan_ref, "audioMixPlanRef")

    defaults = packaging_config.get("styles") or {}
    text_tracks = []
    cursor = 0.0
    for task in production_plan.get("shotTasks") or []:
        shot_duration = _number(task.get("plannedDurationSeconds"), "plannedDurationSeconds", minimum=0.001)
        shot_end = cursor + shot_duration
        if shot_end > duration + 0.001:
            raise ValueError("shot timeline exceeds production duration")
        title = str(task.get("title") or "").strip()
        if title:
            text_tracks.append(
                _track(
                    "shot_title",
                    title,
                    cursor,
                    shot_end,
                    duration,
                    shot_ref=task.get("shotRef"),
                    position="upper_third",
                    style=defaults.get("shot_title"),
                )
            )
        selling_point = str(task.get("overlayText") or "").strip()
        if selling_point:
            text_tracks.append(
                _track(
                    "selling_point",
                    selling_point,
                    cursor,
                    shot_end,
                    duration,
                    shot_ref=task.get("shotRef"),
                    position="lower_third",
                    style=defaults.get("selling_point"),
                )
            )
        cursor = shot_end

    for subtitle in packaging_config.get("subtitles") or []:
        text = str(subtitle.get("text") or "").strip()
        if not text:
            raise ValueError("subtitle text is required")
        text_tracks.append(
            _track(
                "subtitle",
                text,
                subtitle.get("startSeconds"),
                subtitle.get("endSeconds"),
                duration,
                shot_ref=subtitle.get("shotRef"),
                position=subtitle.get("position") or "bottom",
                style={**(defaults.get("subtitle") or {}), **(subtitle.get("style") or {})},
                animation=subtitle.get("animation") or "none",
                track_id=subtitle.get("id"),
            )
        )

    brand = packaging_config.get("brand") or {}
    brand_name = str(brand.get("name") or "").strip()
    if brand_name:
        text_tracks.append(
            _track(
                "brand",
                brand_name,
                brand.get("startSeconds", 0.0),
                brand.get("endSeconds", duration),
                duration,
                position=brand.get("position") or "top",
                style={**(defaults.get("brand") or {}), **(brand.get("style") or {})},
            )
        )
    logo_ref = brand.get("logoAssetRef")
    logo_path = brand.get("logoPath")
    if bool(logo_ref) != bool(logo_path):
        raise ValueError("brand logo requires both logoAssetRef and logoPath")
    if logo_ref:
        text_tracks.append(
            _track(
                "logo",
                "",
                brand.get("startSeconds", 0.0),
                brand.get("endSeconds", duration),
                duration,
                position=brand.get("logoPosition") or "top",
                style=brand.get("logoStyle") or {},
                asset_ref=logo_ref,
                local_path=logo_path,
            )
        )

    cta = packaging_config.get("cta") or {}
    cta_text = str(cta.get("text") or "").strip()
    if cta_text:
        text_tracks.append(
            _track(
                "cta",
                cta_text,
                cta.get("startSeconds"),
                cta.get("endSeconds"),
                duration,
                position=cta.get("position") or "bottom",
                style={**(defaults.get("cta") or {}), **(cta.get("style") or {})},
            )
        )

    requires_dynamic = any(
        item["type"] in DYNAMIC_TRACK_TYPES or item.get("animation") not in {None, "none", "static"}
        for item in text_tracks
    )
    payload = {
        "productionPlanRef": production_ref,
        "rawVideoRef": raw_video_ref,
        "durationSeconds": duration,
        "textTracks": text_tracks,
        "audioMixPlanRef": audio_mix_plan_ref,
    }
    plan_ref = _plan_ref(payload)
    return {
        "schemaVersion": SCHEMA_VERSION,
        "type": "PackagingPlan",
        "planId": plan_ref.rsplit("@", 1)[0],
        "planVersion": 1,
        "planRef": plan_ref,
        "status": "packaging_planned",
        "productionPlanRef": production_ref,
        "rawVideoRef": raw_video_ref,
        "canvas": {
            "width": width,
            "height": height,
            "fps": int(packaging_config.get("fps") or 30),
            "durationSeconds": duration,
            "safeArea": packaging_config.get("safeArea") or {"top": 48, "right": 44, "bottom": 72, "left": 44},
        },
        "textTracks": text_tracks,
        "brandTrack": {
            "name": brand_name or None,
            "logoAssetRef": logo_ref,
            "logoPath": str(logo_path) if logo_path else None,
        },
        "subtitleTrack": {
            "source": packaging_config.get("subtitleSource") or "confirmed_script",
            "count": sum(1 for item in text_tracks if item["type"] == "subtitle"),
        },
        "audioMixPlanRef": audio_mix_plan_ref,
        "renderer": "hyperframes",
        "requiresDynamicPackaging": requires_dynamic,
        "invalidationScope": ["PackagingPlan", "HyperFramesProject", "FinalVideo"],
        "error": None,
        "renderLogRef": None,
    }


def resolve_text_render_strategy(
    packaging_plan: dict,
    *,
    hyperframes_available: bool,
    allow_basic_subtitle_fallback: bool,
) -> str:
    tracks = packaging_plan.get("textTracks") or []
    if not tracks:
        return "none"
    if hyperframes_available:
        return "hyperframes"
    subtitle_only = all(
        item.get("type") == "subtitle" and item.get("animation") in {None, "none", "static"}
        for item in tracks
    )
    if subtitle_only and allow_basic_subtitle_fallback:
        return "ffmpeg_srt"
    raise RuntimeError("packaging_blocked: HyperFrames is required for dynamic text, brand, logo, or CTA packaging")


def _require_local_file(value: str, label: str) -> Path:
    if not isinstance(value, str) or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*://", value):
        raise ValueError(f"{label} must be a materialized local file")
    path = Path(value).expanduser().resolve()
    if not path.is_file():
        raise ValueError(f"{label} does not exist: {path}")
    return path


def _safe_color(value) -> str | None:
    text = str(value or "").strip()
    if not text or any(token in text.lower() for token in (";", "url", "expression", "{", "}")):
        return None
    if not re.fullmatch(r"[A-Za-z0-9#(),.%\s-]+", text):
        return None
    return text


def _style_attr(style: dict) -> str:
    declarations = []
    numeric_pixels = {"fontSize": "font-size", "maxWidth": "max-width", "borderRadius": "border-radius"}
    for source_key, css_key in numeric_pixels.items():
        value = style.get(source_key)
        if isinstance(value, (int, float)) and 0 <= float(value) <= 2000:
            declarations.append(f"{css_key}:{float(value):g}px")
    weight = style.get("fontWeight")
    if isinstance(weight, (int, float)) and 100 <= int(weight) <= 900:
        declarations.append(f"font-weight:{int(weight)}")
    for source_key, css_key in (("color", "color"), ("backgroundColor", "background-color")):
        value = _safe_color(style.get(source_key))
        if value:
            declarations.append(f"{css_key}:{value}")
    align = style.get("textAlign")
    if align in {"left", "center", "right"}:
        declarations.append(f"text-align:{align}")
    opacity = style.get("opacity")
    if isinstance(opacity, (int, float)) and 0 <= float(opacity) <= 1:
        declarations.append(f"opacity:{float(opacity):g}")
    if not declarations:
        return ""
    return f' style="{html.escape(";".join(declarations), quote=True)}"'


def _track_markup(track: dict, logo_name: str | None, track_index: int) -> str:
    track_type = html.escape(track["type"])
    track_id = html.escape(track["id"])
    position = html.escape(track["position"])
    start = float(track["startSeconds"])
    duration = float(track["endSeconds"]) - start
    common = (
        f'id="{track_id}" class="track {track_type} position-{position}" '
        f'data-start="{start:.3f}" data-duration="{duration:.3f}" '
        f'data-track-index="{track_index}" data-animation="{html.escape(track.get("animation") or "none")}"'
    )
    style_attr = _style_attr(track.get("style") or {})
    if track_type == "logo" and logo_name:
        return f'<section {common}><img src="assets/{html.escape(logo_name)}" alt=""{style_attr} /></section>'
    return f'<section {common}><div{style_attr}>{html.escape(str(track.get("text") or ""))}</div></section>'


def write_hyperframes_project(packaging_plan: dict, raw_video_path: str | Path, output_dir: str | Path) -> dict:
    validate_versioned_ref(packaging_plan.get("planRef"), "PackagingPlan.planRef")
    raw_video = _require_local_file(str(raw_video_path), "raw video")
    project_dir = Path(output_dir).expanduser().resolve()
    assets_dir = project_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    source_target = assets_dir / "source.mp4"
    shutil.copy2(raw_video, source_target)

    logo_name = None
    logo_tracks = [item for item in packaging_plan.get("textTracks") or [] if item.get("type") == "logo"]
    if logo_tracks:
        logo_source = _require_local_file(logo_tracks[0].get("localPath"), "logo")
        logo_name = "logo" + (logo_source.suffix.lower() or ".png")
        shutil.copy2(logo_source, assets_dir / logo_name)

    canvas = packaging_plan["canvas"]
    width = int(canvas["width"])
    height = int(canvas["height"])
    duration = float(canvas["durationSeconds"])
    fps = int(canvas["fps"])
    markup = "".join(
        _track_markup(item, logo_name, index)
        for index, item in enumerate(packaging_plan.get("textTracks") or [], start=1)
    )
    index_html = f'''<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width={width},height={height}" />
  <title>StyleWork Video Packaging</title>
  <style>
    html, body {{ margin: 0; width: 100%; height: 100%; overflow: hidden; background: #000; }}
    #root {{ position: relative; width: {width}px; height: {height}px; overflow: hidden; color: #fff; font-family: Inter, "PingFang SC", sans-serif; }}
    #source-video {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }}
    .track {{ position: absolute; left: 44px; right: 44px; display: flex; pointer-events: none; opacity: 0; z-index: 2; }}
    .track > div {{ max-width: 100%; padding: 12px 16px; border-radius: 8px; background: rgba(0, 0, 0, .58); box-sizing: border-box; }}
    .position-top {{ top: 42px; justify-content: flex-start; }}
    .position-upper_third {{ top: 24%; justify-content: flex-start; }}
    .position-center {{ top: 46%; justify-content: center; text-align: center; }}
    .position-lower_third {{ bottom: 19%; justify-content: flex-start; }}
    .position-bottom {{ bottom: 6%; justify-content: center; text-align: center; }}
    .shot_title {{ font-size: 28px; font-weight: 700; }}
    .selling_point {{ font-size: 42px; line-height: 1.2; font-weight: 800; }}
    .subtitle {{ font-size: 30px; line-height: 1.35; font-weight: 600; }}
    .brand {{ font-size: 24px; font-weight: 700; }}
    .cta {{ font-size: 32px; font-weight: 800; }}
    .logo {{ left: auto; width: 160px; }}
    .logo img {{ display: block; max-width: 160px; max-height: 88px; object-fit: contain; }}
  </style>
</head>
<body>
  <main id="root" data-composition-id="main" data-width="{width}" data-height="{height}" data-duration="{duration:.3f}" data-fps="{fps}">
    <video id="source-video" src="assets/source.mp4" data-start="0" data-duration="{duration:.3f}" data-track-index="0" playsinline></video>
    {markup}
  </main>
  <script>
    (() => {{
      const video = document.getElementById('source-video');
      const tracks = [...document.querySelectorAll('.track')].map((element) => ({{
        element,
        start: Number(element.dataset.start),
        duration: Number(element.dataset.duration),
        animation: element.dataset.animation || 'none'
      }}));
      const seek = (seconds) => {{
        const time = Math.max(0, Math.min({duration:.3f}, Number(seconds) || 0));
        if (Number.isFinite(video.duration) && Math.abs(video.currentTime - time) > 0.02) video.currentTime = time;
        for (const track of tracks) {{
          const local = time - track.start;
          const active = local >= 0 && local <= track.duration;
          const progress = Math.max(0, Math.min(1, local / 0.45));
          track.element.style.opacity = active ? String(progress) : '0';
          track.element.style.transform = active && track.animation === 'fade_up'
            ? `translateY(${{(1 - progress) * 24}}px)`
            : 'translateY(0)';
        }}
      }};
      window.__timelines = window.__timelines || {{}};
      window.__timelines.main = {{ seek, pause: () => undefined, duration: () => {duration:.3f} }};
      seek(0);
    }})();
  </script>
</body>
</html>
'''
    index_path = project_dir / "index.html"
    index_path.write_text(index_html, encoding="utf-8")
    manifest = {
        "schemaVersion": SCHEMA_VERSION,
        "type": "HyperFramesProject",
        "status": "project_ready",
        "packagingPlanRef": packaging_plan["planRef"],
        "sourceVideo": "assets/source.mp4",
        "logo": f"assets/{logo_name}" if logo_name else None,
        "index": "index.html",
        "output": "text-packaged-video.mp4",
        "fps": fps,
        "durationSeconds": duration,
    }
    manifest_path = project_dir / "hyperframes-project.json"
    json_dump(manifest, manifest_path)
    return {
        "type": "HyperFramesProject",
        "status": "project_ready",
        "packagingPlanRef": packaging_plan["planRef"],
        "projectDir": str(project_dir),
        "indexPath": str(index_path),
        "manifestPath": str(manifest_path),
        "sourceVideoPath": str(source_target),
        "renderLogPath": str(project_dir / "render.log"),
    }


def resolve_hyperframes_binary(configured: str | None = None) -> str | None:
    candidate = configured or os.environ.get("STYLE_HYPERFRAMES_BIN")
    if candidate:
        path = Path(candidate).expanduser()
        if path.is_file():
            return str(path.resolve())
        found = shutil.which(candidate)
        if found:
            return found
        return None
    return shutil.which("hyperframes")


def render_hyperframes(project: dict, output_path: str | Path, hyperframes_bin: str | None = None) -> dict:
    executable = resolve_hyperframes_binary(hyperframes_bin)
    if not executable:
        raise RuntimeError("packaging_blocked: HyperFrames CLI is unavailable; set STYLE_HYPERFRAMES_BIN")
    import subprocess

    project_dir = Path(project["projectDir"]).resolve()
    output = Path(output_path).expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    log_path = Path(project.get("renderLogPath") or project_dir / "render.log")
    command = [
        executable,
        "render",
        str(project_dir),
        "-o",
        str(output),
        "--fps",
        str(json.loads(Path(project["manifestPath"]).read_text(encoding="utf-8"))["fps"]),
        "--quiet",
        "--best-effort",
    ]
    result = subprocess.run(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
    log_path.write_text((result.stdout or "") + "\n" + (result.stderr or ""), encoding="utf-8")
    if result.returncode != 0:
        raise RuntimeError(f"packaging_blocked: HyperFrames render failed; see {log_path}")
    if not output.is_file() or output.stat().st_size < 1024:
        raise RuntimeError(f"packaging_blocked: HyperFrames output is missing or invalid; see {log_path}")
    return {**project, "status": "rendered", "outputPath": str(output), "renderLogPath": str(log_path), "command": command}


def _srt_timestamp(seconds: float) -> str:
    millis = int(round(seconds * 1000))
    hours, millis = divmod(millis, 3_600_000)
    minutes, millis = divmod(millis, 60_000)
    secs, millis = divmod(millis, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def write_basic_subtitle_srt(packaging_plan: dict, path: str | Path) -> str:
    entries = []
    subtitles = [item for item in packaging_plan.get("textTracks") or [] if item.get("type") == "subtitle"]
    if len(subtitles) != len(packaging_plan.get("textTracks") or []):
        raise ValueError("SRT fallback only supports subtitle tracks")
    for index, item in enumerate(subtitles, start=1):
        text = str(item.get("text") or "").replace("\r", " ").replace("\n", " ")
        entries.extend(
            [
                str(index),
                f"{_srt_timestamp(float(item['startSeconds']))} --> {_srt_timestamp(float(item['endSeconds']))}",
                text,
                "",
            ]
        )
    target = Path(path).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(entries), encoding="utf-8")
    return str(target)
