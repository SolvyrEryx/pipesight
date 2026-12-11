"""Decode sewer footage, associate its detections, and export clip evidence."""

import csv
import io
import json
import math
import subprocess
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import av
from PIL import Image

from detector import SourceImage, predict, safe_cell


MAX_VIDEO_SECONDS = 120
MAX_VIDEO_BYTES = 15 * 1024 * 1024
SAMPLE_INTERVAL = 0.5
MAX_GAP = 1.15
MIN_IOU = 0.25
BATCH_SIZE = 8
CLIP_PADDING = 0.75
MEDIA_FORMATS = "mov,matroska,mpeg,avi"
CSV_FIELDS = (
    "clip_id", "source_name", "start_sec", "end_sec", "first_detection_sec",
    "last_detection_sec", "timestamp_sec", "frame_index", "class_id", "class_name",
    "confidence", "detection_count", "x1", "y1", "x2", "y2", "decision",
)


@dataclass(frozen=True)
class Hit:
    frame_index: int
    timestamp: float
    class_id: int
    class_name: str
    confidence: float
    box: tuple[int, int, int, int]


@dataclass(frozen=True)
class Clip:
    clip_id: str
    start: float
    end: float
    hits: tuple[Hit, ...]
    best: Hit


@dataclass(frozen=True)
class VideoInspection:
    name: str
    duration: float
    media: bytes
    sampled: int
    clips: tuple[Clip, ...]
    frames: dict[int, bytes]


def run_media(tool, arguments):
    try:
        return subprocess.run(
            [tool, *arguments], capture_output=True, check=True, timeout=120,
        ).stdout
    except FileNotFoundError as exc:
        raise ValueError(f"{tool} is required. Install FFmpeg and reopen the app.") from exc
    except subprocess.TimeoutExpired as exc:
        raise ValueError("Video processing timed out. Try a shorter excerpt.") from exc
    except subprocess.CalledProcessError as exc:
        raise ValueError("This video could not be decoded or encoded. Try another MP4.") from exc


def probe_video(path):
    result = json.loads(run_media("ffprobe", [
        "-v", "error", "-protocol_whitelist", "file", "-format_whitelist", MEDIA_FORMATS,
        "-select_streams", "v:0", "-show_entries", "stream=width,height,duration:format=duration",
        "-of", "json", str(path),
    ]))
    if not result.get("streams"):
        raise ValueError("The upload contains no video track.")
    stream = result["streams"][0]
    if stream["width"] * stream["height"] > 12_000_000:
        raise ValueError("The video exceeds 12 megapixels per frame.")
    duration = stream.get("duration", "N/A")
    if duration == "N/A":
        duration = result.get("format", {}).get("duration", "N/A")
    if duration == "N/A" or not math.isfinite(float(duration)) or float(duration) <= 0:
        raise ValueError("The upload has no readable video duration.")
    return float(duration)


def encode_video(source, target, *, output_args=()):
    run_media("ffmpeg", [
        "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file",
        "-format_whitelist", MEDIA_FORMATS, "-i", str(source), "-map", "0:v:0",
        "-an", "-map_metadata", "-1", *output_args, "-fps_mode", "passthrough",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(target),
    ])


def sampled_batches(path):
    batch = []
    next_time = 0.0
    with av.open(str(path)) as video:
        stream = video.streams.video[0]
        for index, frame in enumerate(video.decode(stream)):
            if frame.time is None:
                raise ValueError("A decoded video frame has no presentation timestamp.")
            timestamp = frame.time
            if timestamp < next_time:
                continue
            batch.append((index, timestamp, frame.to_image()))
            next_time = (math.floor(timestamp / SAMPLE_INTERVAL) + 1) * SAMPLE_INTERVAL
            if len(batch) == BATCH_SIZE:
                yield batch
                batch = []
    if batch:
        yield batch


def box_iou(a, b):
    area_a = (a[2] - a[0]) * (a[3] - a[1])
    area_b = (b[2] - b[0]) * (b[3] - b[1])
    intersection = (
        max(0, min(a[2], b[2]) - max(a[0], b[0]))
        * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    )
    union = area_a + area_b - intersection
    return intersection / union if union else 0.0


def group_hits(hits_by_frame, run_id, duration):
    """Match same-class boxes one-to-one across nearby sampled frames."""
    finished = []
    active = []
    for timestamp, hits in hits_by_frame:
        still_active = []
        for track in active:
            if timestamp - track[-1].timestamp <= MAX_GAP:
                still_active.append(track)
            else:
                finished.append(track)
        active = still_active

        pairs = []
        for track_idx, track in enumerate(active):
            last = track[-1]
            for hit_idx, hit in enumerate(hits):
                if last.class_id == hit.class_id:
                    overlap = box_iou(last.box, hit.box)
                    if overlap >= MIN_IOU:
                        pairs.append((-overlap, -hit.confidence, track_idx, hit_idx))
        used_tracks = set()
        used_hits = set()
        for _, _, track_idx, hit_idx in sorted(pairs):
            if track_idx not in used_tracks and hit_idx not in used_hits:
                active[track_idx].append(hits[hit_idx])
                used_tracks.add(track_idx)
                used_hits.add(hit_idx)
        active.extend([hit] for hit_idx, hit in enumerate(hits) if hit_idx not in used_hits)

    tracks = sorted(finished + active, key=lambda track: (track[0].timestamp, -track[0].confidence))
    return tuple(
        Clip(
            f"{run_id}-{index:03d}", max(0.0, track[0].timestamp - CLIP_PADDING),
            min(duration, track[-1].timestamp + CLIP_PADDING), tuple(track),
            max(track, key=lambda hit: hit.confidence),
        )
        for index, track in enumerate(tracks, 1)
    )


def inspect_video(model, name, data, run_id, cache_dir, device="cpu", progress=None):
    if len(data) > MAX_VIDEO_BYTES:
        raise ValueError("Choose a video up to 15 MB.")
    with TemporaryDirectory(prefix="scan-", dir=cache_dir) as work:
        source = Path(work) / "upload"
        source.write_bytes(data)
        duration = probe_video(source)
        if duration > MAX_VIDEO_SECONDS:
            raise ValueError(f"Choose an excerpt no longer than {MAX_VIDEO_SECONDS} seconds.")
        playback = Path(work) / "source.mp4"
        encode_video(source, playback, output_args=(
            "-vf", "scale=w='min(1280,iw)':h='min(720,ih)':force_original_aspect_ratio=decrease:"
            "force_divisible_by=2,setsar=1,setpts=PTS-STARTPTS",
            "-t", str(MAX_VIDEO_SECONDS + 0.1),
        ))
        duration = probe_video(playback)
        hits_by_frame = []
        frames = {}
        for batch in sampled_batches(playback):
            images = [SourceImage(name, image) for _, _, image in batch]
            hits_for_batch = [[] for _ in batch]
            for finding in predict(model, images, run_id, device=device):
                index, timestamp, _ = batch[finding.source_index]
                hits_for_batch[finding.source_index].append(Hit(
                    index, timestamp, finding.class_id, finding.class_name,
                    finding.confidence, finding.box,
                ))
            for (index, timestamp, image), hits in zip(batch, hits_for_batch, strict=True):
                hits_by_frame.append((timestamp, hits))
                if hits:
                    jpeg = io.BytesIO()
                    image.save(jpeg, format="JPEG", quality=88)
                    frames[index] = jpeg.getvalue()
            if progress is not None:
                progress(batch[-1][1], duration, len(hits_by_frame))
        if not hits_by_frame:
            raise ValueError("The video has no decodable frames.")
        clips = group_hits(hits_by_frame, run_id, duration)
        return VideoInspection(name, duration, playback.read_bytes(), len(hits_by_frame), clips, frames)


def clip_video(inspection, clip, cache_dir):
    """Create a playable excerpt with sub-second bounds from the review timeline."""
    with TemporaryDirectory(prefix="clip-", dir=cache_dir) as work:
        source = Path(work) / "source.mp4"
        source.write_bytes(inspection.media)
        target = Path(work) / "excerpt.mp4"
        encode_video(source, target, output_args=(
            "-ss", f"{clip.start:.6f}", "-t", f"{clip.end - clip.start:.6f}",
        ))
        return target.read_bytes()


def frame_image(inspection, hit):
    with Image.open(io.BytesIO(inspection.frames[hit.frame_index])) as image:
        return SourceImage(inspection.name, image.convert("RGB"))


def export_clip_csv(inspection, decisions):
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(CSV_FIELDS)
    for clip in inspection.clips:
        best = clip.best
        writer.writerow((
            clip.clip_id, safe_cell(inspection.name), f"{clip.start:.3f}", f"{clip.end:.3f}",
            f"{clip.hits[0].timestamp:.3f}", f"{clip.hits[-1].timestamp:.3f}",
            f"{best.timestamp:.3f}", best.frame_index, best.class_id, safe_cell(best.class_name),
            f"{best.confidence:.6f}", len(clip.hits), *best.box, decisions.get(clip.clip_id, "pending"),
        ))
    return output.getvalue().encode("utf-8")
