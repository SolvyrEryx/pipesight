"""Create a portable reinspection packet from one saved scan."""

import csv
import hashlib
import io
import json
import subprocess
from html import escape
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile

from app.reporting import build_reinspection_csv


def build_handoff(work: Path, video: dict, scan: dict, frames_dir: Path) -> Path:
    source = Path(video["path"])
    log = scan.get("distance_log")
    gaps = [gap for gap in scan["gaps"] if gap["flagged_at"]]
    with source.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    manifest = {
        "format_version": 1,
        "source_name": video["original_filename"],
        "source_sha256": digest,
        "timestamp_origin": "elapsed seconds from the start of the uploaded video",
        "distance_log": {key: value for key, value in log.items() if key != "readings"} if log else None,
        "items": [],
    }
    output = work / "reinspection.zip"
    with ZipFile(output, mode="w", compression=ZIP_STORED) as packet:
        packet.writestr("reinspection.csv", build_reinspection_csv(video, gaps, log))
        if log:
            csv_data = io.StringIO(newline="")
            writer = csv.writer(csv_data)
            writer.writerow(("timestamp_sec", "distance_m"))
            writer.writerows(log["readings"])
            packet.writestr("camera-distance.csv", csv_data.getvalue())
        for index, gap in enumerate(gaps, start=1):
            clip = work / f"{index:03d}.mp4"
            evidence = frames_dir / video["id"] / f"{gap['evidence_frame']:08d}.jpg"
            if not evidence.is_file():
                raise ValueError("An evidence frame is missing. Scan the inspection again before exporting.")
            start = max(0.0, gap["start_sec"] - 0.35)
            end = min(scan["duration_sec"], gap["end_sec"] + 0.35)
            _make_clip(source, clip, start, end)
            item = {
                **gap, "clip": f"clips/{clip.name}", "evidence": f"frames/{index:03d}.jpg",
                "clip_start_sec": start, "clip_end_sec": end,
            }
            packet.write(clip, item["clip"])
            packet.write(evidence, item["evidence"])
            clip.unlink()
            manifest["items"].append(item)
        packet.writestr("manifest.json", json.dumps(manifest, indent=2))
        packet.writestr("index.html", _make_index(manifest))
    return output


def _make_clip(source: Path, clip: Path, start: float, end: float) -> None:
    try:
        subprocess.run(
            [
                "ffmpeg", "-nostdin", "-v", "error", "-ss", f"{start:.6f}", "-i", str(source),
                "-t", f"{end - start:.6f}", "-map", "0:v:0", "-an", "-map_metadata", "-1",
                "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:v", "libx264",
                "-preset", "veryfast", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(clip),
            ],
            check=True, capture_output=True, timeout=120,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, FileNotFoundError) as exc:
        raise ValueError("FFmpeg could not render a reinspection clip from this inspection.") from exc


def _make_index(manifest: dict) -> str:
    cards = []
    log = manifest["distance_log"]
    demo_note = " · Simulated demo log" if log and log["is_demo"] else ""
    pipe = f' · Pipe {escape(log["pipe_id"])}' if log and log["pipe_id"] else ""
    for item in manifest["items"]:
        label = {"dark": "Too dark", "blurry": "Blurry"}[item["reason"]]
        metres = ""
        if item.get("start_m") is not None:
            metres = f" · {item['start_m']:.2f} to {item['end_m']:.2f} m"
        evidence = f"{item['evidence_sec']:.3f} s"
        if item.get("evidence_m") is not None:
            evidence += f" · {item['evidence_m']:.2f} m"
        cards.append(
            f'<article><h2>{label}</h2><p>{item["start_sec"]:.3f} to {item["end_sec"]:.3f} s{metres}</p>'
            f'<video controls preload="none" src="{item["clip"]}" poster="{item["evidence"]}"></video>'
            f'<p><a href="{item["evidence"]}">Evidence frame at {evidence}</a></p></article>'
        )
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>PipeSight reinspection</title>
<style>
body{{font:16px system-ui;background:#f1f5f4;color:#15312d;margin:2rem auto;padding:0 1rem;max-width:68rem}}
header{{margin-bottom:1.5rem}}a{{color:#10594c}}main{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(300px,100%),1fr));gap:1rem}}
article{{background:white;border:1px solid #dce5e2;border-radius:12px;padding:1rem}}video{{width:100%;background:#101d1b;border-radius:7px}}
</style>
<header><h1>PipeSight reinspection</h1><p>{escape(manifest["source_name"])}{pipe}{demo_note}</p>
<p>Times are relative to the original upload. Excerpts include a short context window.</p>
<a href="reinspection.csv">Reinspection CSV</a> · <a href="manifest.json">Evidence manifest</a></header>
<main>{"".join(cards)}</main></html>"""
