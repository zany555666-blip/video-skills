#!/usr/bin/env python3
"""Build deterministic source-audio, voiceover, and BGM mix plans for FFmpeg."""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path


SCHEMA_VERSION = "1.1"
MIX_POLICIES = {"voiceover_priority", "music_only", "source_audio_only", "custom"}
SOURCE_POLICIES = {"keep", "reduce", "mute"}


def validate_versioned_ref(value: str, label: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*@[1-9][0-9]*", value):
        raise ValueError(f"{label} must use object_id@version")
    return value


def _number(value, label: str, *, minimum: float = 0.0) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{label} must be numeric") from error
    if not math.isfinite(result) or result < minimum:
        raise ValueError(f"{label} must be >= {minimum}")
    return result


def _local_audio_path(value: str, label: str) -> str:
    if not isinstance(value, str) or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*://", value):
        raise ValueError(f"{label} must be a materialized local audio file")
    path = Path(value).expanduser().resolve()
    if not path.is_file():
        raise ValueError(f"{label} local audio file does not exist: {path}")
    return str(path)


def _plan_ref(payload: dict) -> str:
    stable = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return f"audio_mix_{hashlib.sha256(stable.encode('utf-8')).hexdigest()[:16]}@1"


def _shot_timeline(production_plan: dict) -> dict[str, dict]:
    cursor = 0.0
    timeline = {}
    for task in production_plan.get("shotTasks") or []:
        duration = _number(task.get("plannedDurationSeconds"), "plannedDurationSeconds", minimum=0.001)
        timeline[task["shotId"]] = {
            "shotRef": task.get("shotRef"),
            "startSeconds": cursor,
            "endSeconds": cursor + duration,
            "durationSeconds": duration,
            "task": task,
        }
        cursor += duration
    return timeline


def build_audio_mix_plan(production_plan: dict, audio_config: dict) -> dict:
    production_ref = validate_versioned_ref(production_plan.get("planRef"), "production planRef")
    duration = _number(production_plan.get("durationSeconds"), "durationSeconds", minimum=0.001)
    mix_policy = audio_config.get("mixPolicy") or "custom"
    if mix_policy not in MIX_POLICIES:
        raise ValueError(f"unsupported mixPolicy: {mix_policy}")
    timeline = _shot_timeline(production_plan)

    source_tracks = []
    if mix_policy != "music_only":
        for shot_id, item in timeline.items():
            task = item["task"]
            policy = task.get("sourceAudioPolicy") or audio_config.get("defaultSourceAudioPolicy") or "keep"
            if policy not in SOURCE_POLICIES:
                raise ValueError(f"unsupported sourceAudioPolicy for {shot_id}: {policy}")
            if policy == "mute":
                continue
            volume = _number(
                task.get("sourceAudioVolume", 0.35 if policy == "reduce" else 1.0),
                f"{shot_id}.sourceAudioVolume",
            )
            source_tracks.append(
                {
                    "id": f"source_{shot_id}",
                    "shotId": shot_id,
                    "shotRef": item.get("shotRef"),
                    "source": "raw_video_audio",
                    "startSeconds": item["startSeconds"],
                    "endSeconds": item["endSeconds"],
                    "volume": volume,
                    "policy": policy,
                }
            )

    voice_tracks = []
    if mix_policy != "music_only" and mix_policy != "source_audio_only":
        for index, source in enumerate(audio_config.get("voiceovers") or [], start=1):
            source_type = source.get("sourceType") or "user_upload"
            if source_type not in {"user_upload", "tts_result"}:
                raise ValueError(f"unsupported voiceover sourceType: {source_type}")
            asset_ref = validate_versioned_ref(source.get("assetRef"), "voiceover assetRef")
            local_path = _local_audio_path(source.get("localPath"), "voiceover")
            voice_duration = _number(source.get("durationSeconds"), "voiceover.durationSeconds", minimum=0.001)
            shot_id = source.get("shotId")
            if shot_id:
                if shot_id not in timeline:
                    raise ValueError(f"voiceover references unknown shotId: {shot_id}")
                shot = timeline[shot_id]
                start = _number(source.get("startSeconds", shot["startSeconds"]), "voiceover.startSeconds")
                if start < shot["startSeconds"] or start + voice_duration > shot["endSeconds"] + 0.001:
                    raise ValueError(
                        f"voiceover_too_long: {source.get('id') or index} exceeds {shot_id}; return to planning to shorten copy or extend the shot"
                    )
                shot_ref = shot.get("shotRef")
            else:
                start = _number(source.get("startSeconds", 0.0), "voiceover.startSeconds")
                if start + voice_duration > duration + 0.001:
                    raise ValueError("voiceover_too_long: voiceover exceeds the production timeline")
                shot_ref = None
            item = {
                "id": source.get("id") or f"voice_{index:03d}",
                "sourceType": source_type,
                "assetRef": asset_ref,
                "localPath": local_path,
                "shotId": shot_id,
                "shotRef": shot_ref,
                "startSeconds": round(start, 3),
                "endSeconds": round(start + voice_duration, 3),
                "durationSeconds": round(voice_duration, 3),
                "targetLufs": float(source.get("targetLufs", -16.0)),
                "truePeakDb": float(source.get("truePeakDb", -1.5)),
                "volume": _number(source.get("volume", 1.0), "voiceover.volume"),
            }
            if source_type == "tts_result":
                item["ttsResultContract"] = {
                    "materialized": True,
                    "providerManagedBy": "stylework_backend_adapter",
                }
            voice_tracks.append(item)

    music_tracks = []
    if mix_policy != "source_audio_only":
        for index, source in enumerate(audio_config.get("music") or [], start=1):
            if source.get("rightsConfirmed") is not True:
                raise PermissionError(f"music rights must be confirmed before mixing: {source.get('id') or index}")
            asset_ref = validate_versioned_ref(source.get("assetRef"), "music assetRef")
            local_path = _local_audio_path(source.get("localPath"), "music")
            start = _number(source.get("startSeconds", 0.0), "music.startSeconds")
            track_duration = _number(source.get("durationSeconds", duration - start), "music.durationSeconds", minimum=0.001)
            if start + track_duration > duration + 0.001:
                raise ValueError("music timeline exceeds production duration")
            fade_in = _number(source.get("fadeInSeconds", 0.8), "music.fadeInSeconds")
            fade_out = _number(source.get("fadeOutSeconds", 1.2), "music.fadeOutSeconds")
            if fade_in > track_duration or fade_out > track_duration:
                raise ValueError("music fade duration cannot exceed track duration")
            music_tracks.append(
                {
                    "id": source.get("id") or f"music_{index:03d}",
                    "assetRef": asset_ref,
                    "localPath": local_path,
                    "rightsConfirmed": True,
                    "startSeconds": round(start, 3),
                    "endSeconds": round(start + track_duration, 3),
                    "durationSeconds": round(track_duration, 3),
                    "volume": _number(source.get("volume", 0.2), "music.volume"),
                    "loop": bool(source.get("loop", False)),
                    "fadeInSeconds": round(fade_in, 3),
                    "fadeOutSeconds": round(fade_out, 3),
                }
            )

    duck_config = audio_config.get("ducking") or {}
    ducking_enabled = bool(voice_tracks and music_tracks)
    ducking = {
        "enabled": ducking_enabled,
        "attenuationDb": float(duck_config.get("attenuationDb", -12.0)),
        "attackMs": int(duck_config.get("attackMs", 120)),
        "releaseMs": int(duck_config.get("releaseMs", 420)),
        "sidechain": "voiceover_bus" if ducking_enabled else None,
    }
    payload = {
        "productionPlanRef": production_ref,
        "mixPolicy": mix_policy,
        "sourceAudioTracks": source_tracks,
        "voiceoverTracks": voice_tracks,
        "musicTracks": music_tracks,
        "ducking": ducking,
    }
    plan_ref = _plan_ref(payload)
    return {
        "schemaVersion": SCHEMA_VERSION,
        "type": "AudioMixPlan",
        "planId": plan_ref.rsplit("@", 1)[0],
        "planVersion": 1,
        "planRef": plan_ref,
        "status": "audio_mix_planned",
        "productionPlanRef": production_ref,
        "durationSeconds": duration,
        "mixPolicy": mix_policy,
        "sourceAudioTracks": source_tracks,
        "voiceoverTracks": voice_tracks,
        "musicTracks": music_tracks,
        "ducking": ducking,
        "output": {
            "codec": "aac",
            "sampleRate": 48000,
            "channels": 2,
            "targetLufs": float(audio_config.get("targetLufs", -14.0)),
            "truePeakDb": float(audio_config.get("truePeakDb", -1.0)),
            "audioSyncToleranceSeconds": float(audio_config.get("audioSyncToleranceSeconds", 0.25)),
        },
        "requiresAudio": bool(source_tracks or voice_tracks or music_tracks),
        "invalidationScope": ["AudioMixPlan", "FinalVideo"],
    }


def validate_audio_assets(audio_mix_plan: dict) -> None:
    for item in audio_mix_plan.get("voiceoverTracks") or []:
        validate_versioned_ref(item.get("assetRef"), "voiceover assetRef")
        _local_audio_path(item.get("localPath"), "voiceover")
    for item in audio_mix_plan.get("musicTracks") or []:
        validate_versioned_ref(item.get("assetRef"), "music assetRef")
        if item.get("rightsConfirmed") is not True:
            raise PermissionError("music rights must be confirmed before mixing")
        _local_audio_path(item.get("localPath"), "music")


def _seconds(value: float) -> str:
    return f"{float(value):.3f}".rstrip("0").rstrip(".") or "0"


def _mix_bus(filters: list[str], labels: list[str], output_label: str) -> str | None:
    if not labels:
        return None
    if len(labels) == 1:
        filters.append(f"[{labels[0]}]anull[{output_label}]")
    else:
        filters.append(f"{''.join(f'[{label}]' for label in labels)}amix=inputs={len(labels)}:normalize=0:dropout_transition=0[{output_label}]")
    return output_label


def build_ffmpeg_mix_command(
    audio_mix_plan: dict,
    *,
    video_path: str,
    source_audio_path: str,
    output_path: str,
    ffmpeg_bin: str,
) -> list[str]:
    validate_audio_assets(audio_mix_plan)
    duration = _number(audio_mix_plan.get("durationSeconds"), "durationSeconds", minimum=0.001)
    command = [ffmpeg_bin, "-hide_banner", "-loglevel", "error", "-y", "-i", str(video_path), "-i", str(source_audio_path)]
    input_index = 2
    voice_inputs = []
    for item in audio_mix_plan.get("voiceoverTracks") or []:
        command.extend(["-i", item["localPath"]])
        voice_inputs.append((input_index, item))
        input_index += 1
    music_inputs = []
    for item in audio_mix_plan.get("musicTracks") or []:
        if item.get("loop"):
            command.extend(["-stream_loop", "-1"])
        command.extend(["-i", item["localPath"]])
        music_inputs.append((input_index, item))
        input_index += 1

    filters = []
    source_labels = []
    for index, item in enumerate(audio_mix_plan.get("sourceAudioTracks") or []):
        label = f"source_{index}"
        delay = int(round(float(item["startSeconds"]) * 1000))
        filters.append(
            f"[1:a:0]atrim=start={_seconds(item['startSeconds'])}:end={_seconds(item['endSeconds'])},"
            f"asetpts=PTS-STARTPTS,volume={_seconds(item['volume'])},adelay={delay}:all=1,"
            f"aformat=sample_rates=48000:channel_layouts=stereo[{label}]"
        )
        source_labels.append(label)
    source_bus = _mix_bus(filters, source_labels, "source_bus")

    voice_labels = []
    for index, (input_number, item) in enumerate(voice_inputs):
        label = f"voice_{index}"
        delay = int(round(float(item["startSeconds"]) * 1000))
        filters.append(
            f"[{input_number}:a:0]atrim=duration={_seconds(item['durationSeconds'])},asetpts=PTS-STARTPTS,"
            f"loudnorm=I={_seconds(item['targetLufs'])}:TP={_seconds(item['truePeakDb'])}:LRA=11,"
            f"volume={_seconds(item['volume'])},adelay={delay}:all=1,"
            f"aformat=sample_rates=48000:channel_layouts=stereo[{label}]"
        )
        voice_labels.append(label)
    voice_bus = _mix_bus(filters, voice_labels, "voice_bus")

    music_labels = []
    for index, (input_number, item) in enumerate(music_inputs):
        label = f"music_{index}"
        delay = int(round(float(item["startSeconds"]) * 1000))
        fade_out_start = max(0.0, float(item["durationSeconds"]) - float(item["fadeOutSeconds"]))
        filters.append(
            f"[{input_number}:a:0]atrim=duration={_seconds(item['durationSeconds'])},asetpts=PTS-STARTPTS,"
            f"volume={_seconds(item['volume'])},"
            f"afade=t=in:st=0:d={_seconds(item['fadeInSeconds'])},"
            f"afade=t=out:st={_seconds(fade_out_start)}:d={_seconds(item['fadeOutSeconds'])},"
            f"adelay={delay}:all=1,aformat=sample_rates=48000:channel_layouts=stereo[{label}]"
        )
        music_labels.append(label)
    music_bus = _mix_bus(filters, music_labels, "music_bus")

    final_labels = []
    if source_bus:
        final_labels.append(source_bus)
    if audio_mix_plan.get("ducking", {}).get("enabled") and voice_bus and music_bus:
        attack = int(audio_mix_plan["ducking"]["attackMs"])
        release = int(audio_mix_plan["ducking"]["releaseMs"])
        attenuation = abs(float(audio_mix_plan["ducking"]["attenuationDb"]))
        ratio = max(2.0, min(20.0, attenuation / 1.5))
        filters.append("[voice_bus]asplit=2[voice_out][voice_sidechain]")
        filters.append(
            f"[music_bus][voice_sidechain]sidechaincompress=threshold=0.04:ratio={_seconds(ratio)}:"
            f"attack={attack}:release={release}:makeup=1[ducked_music]"
        )
        final_labels.extend(["voice_out", "ducked_music"])
    else:
        if voice_bus:
            final_labels.append(voice_bus)
        if music_bus:
            final_labels.append(music_bus)

    output = audio_mix_plan.get("output") or {}
    if not final_labels:
        return command + ["-map", "0:v:0", "-c:v", "copy", "-an", "-t", _seconds(duration), "-movflags", "+faststart", str(output_path)]
    if len(final_labels) == 1:
        filters.append(
            f"[{final_labels[0]}]loudnorm=I={_seconds(output.get('targetLufs', -14.0))}:"
            f"TP={_seconds(output.get('truePeakDb', -1.0))}:LRA=11,alimiter=limit=0.95[final_audio]"
        )
    else:
        filters.append(
            f"{''.join(f'[{label}]' for label in final_labels)}amix=inputs={len(final_labels)}:normalize=0:"
            f"dropout_transition=0,loudnorm=I={_seconds(output.get('targetLufs', -14.0))}:"
            f"TP={_seconds(output.get('truePeakDb', -1.0))}:LRA=11,alimiter=limit=0.95[final_audio]"
        )
    command.extend(
        [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "0:v:0",
            "-map",
            "[final_audio]",
            "-c:v",
            "copy",
            "-c:a",
            output.get("codec") or "aac",
            "-ar",
            str(int(output.get("sampleRate") or 48000)),
            "-ac",
            str(int(output.get("channels") or 2)),
            "-t",
            _seconds(duration),
            "-movflags",
            "+faststart",
            str(output_path),
        ]
    )
    return command


def legacy_music_only_config(audio_path: str) -> dict:
    return {
        "mixPolicy": "music_only",
        "music": [
            {
                "id": "legacy_music",
                "assetRef": "legacy_audio@1",
                "localPath": audio_path,
                "rightsConfirmed": True,
                "loop": True,
                "volume": 1.0,
                "fadeInSeconds": 0.0,
                "fadeOutSeconds": 0.0,
            }
        ],
        "deprecatedInput": "--audio",
    }
