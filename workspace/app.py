"""Run a local, human-reviewed sewer image or video inspection."""

import os
from pathlib import Path
from threading import Lock
from uuid import uuid4

import streamlit as st

from detector import draw_finding, export_csv, predict, read_image, sample_batch
from video_review import (
    MAX_VIDEO_SECONDS, clip_video, export_clip_csv, frame_image, inspect_video,
)


ROOT = Path(__file__).resolve().parent
PREPARED = ROOT / "prepared"
MAX_UPLOADS = 12
CONFIG_DIR = ROOT / ".cache" / "yolo-settings"
CONFIG_DIR.mkdir(parents=True, exist_ok=True)
VIDEO_CACHE = ROOT / ".cache" / "video-review"
os.environ.setdefault("YOLO_CONFIG_DIR", str(CONFIG_DIR))
os.environ.setdefault("YOLO_OFFLINE", "true")
os.environ.setdefault("YOLO_AUTOINSTALL", "false")
CHECKPOINT = Path(os.environ.get("SEWER_MODEL_PATH", ROOT / "runs/sewer-demo/weights/best.pt"))
DEVICE = os.environ.get("SEWER_DEVICE", "cpu")

st.set_page_config(page_title="Sewer inspection", layout="wide")


@st.cache_resource
def load_model(checkpoint, modified_at):
    from ultralytics import YOLO

    return YOLO(checkpoint, task="detect"), Lock()


def begin_review(sources, findings):
    st.session_state["review"] = {"sources": sources, "findings": findings, "decisions": {}}
    st.session_state.pop("video_review", None)
    st.session_state.pop("finding_picker", None)
    st.session_state.pop("source_picker", None)


def analyze(sources):
    if not CHECKPOINT.is_file():
        st.error("Model checkpoint missing. Set SEWER_MODEL_PATH to the trained best.pt and restart.")
        return
    st.session_state["inspection_error"] = None
    try:
        with st.spinner("Analyzing sewer images…"):
            model, model_lock = load_model(str(CHECKPOINT.resolve()), CHECKPOINT.stat().st_mtime_ns)
            run_id = uuid4().hex
            with model_lock:
                findings = predict(model, sources, run_id, device=DEVICE)
    except (OSError, RuntimeError, ValueError) as exc:
        st.session_state["inspection_error"] = f"Inspection failed. Check the model and device. {exc}"
        return
    begin_review(sources, findings)


def finding_label(finding, sources, decisions):
    decision = decisions.get(finding.finding_id, "pending").capitalize()
    return (f"{finding.class_name.capitalize()} · {finding.confidence:.0%} · "
            f"{sources[finding.source_index].name} · {decision}")


def analyze_video(upload):
    st.session_state["inspection_error"] = None
    if not CHECKPOINT.is_file():
        st.session_state["inspection_error"] = "Set SEWER_MODEL_PATH to the trained best.pt and restart."
        return
    progress = st.progress(0, "Preparing source video…")
    try:
        VIDEO_CACHE.mkdir(parents=True, exist_ok=True)
        model, model_lock = load_model(str(CHECKPOINT.resolve()), CHECKPOINT.stat().st_mtime_ns)
        with model_lock:
            inspection = inspect_video(
                model, upload.name, upload.getvalue(), uuid4().hex, VIDEO_CACHE, device=DEVICE,
                progress=lambda seconds, duration, count: progress.progress(
                    min(seconds / duration, 1.0),
                    f"Scanned {seconds:.1f} of {duration:.1f} seconds · {count} sampled frames",
                ),
            )
    except (OSError, RuntimeError, ValueError) as exc:
        st.session_state["inspection_error"] = f"Video inspection failed. {exc}"
        return
    finally:
        progress.empty()
    st.session_state["video_review"] = {"inspection": inspection, "decisions": {}, "playback": None}
    st.session_state.pop("review", None)
    st.session_state.pop("clip_picker", None)


def timecode(seconds):
    minutes, milliseconds = divmod(round(seconds * 1_000), 60_000)
    return f"{minutes:02d}:{milliseconds / 1_000:06.3f}"


def render_video_review(review, threshold):
    inspection = review["inspection"]
    decisions = review["decisions"]
    visible = {clip.clip_id: clip for clip in inspection.clips if clip.best.confidence >= threshold}
    st.subheader("Video review")
    st.caption(f"{inspection.name} · {timecode(inspection.duration)} analyzed · timestamps from upload start")
    summary = st.columns(5)
    summary[0].metric("Sampled frames", inspection.sampled)
    summary[1].metric("Boxes in visible clips", sum(len(clip.hits) for clip in visible.values()))
    summary[2].metric("Visible clips", len(visible))
    summary[3].metric("Confirmed", sum(value == "confirmed" for value in decisions.values()))
    summary[4].metric("Dismissed", sum(value == "dismissed" for value in decisions.values()))

    evidence, controls = st.columns([3, 2], gap="large")
    with controls:
        st.subheader("Candidate clips")
        selected = None
        if visible:
            if st.session_state.get("clip_picker") not in visible:
                st.session_state["clip_picker"] = next(iter(visible))
            clip_id = st.selectbox(
                "Select a clip", options=list(visible), key="clip_picker",
                format_func=lambda key: (
                    f"{timecode(visible[key].start)} · {visible[key].best.class_name.capitalize()} · "
                    f"{visible[key].best.confidence:.0%} · {decisions.get(key, 'pending').capitalize()}"
                ),
            )
            selected = visible[clip_id]
            decision = decisions.get(clip_id, "pending")
            st.write(f"Review status **{decision.capitalize()}**")
            st.caption(f"{len(selected.hits)} detections · {timecode(selected.start)}–{timecode(selected.end)}")
            left, right = st.columns(2)
            if left.button("Confirm", type="primary", width="stretch"):
                decisions[clip_id] = "confirmed"
                st.rerun()
            if right.button("Dismiss", width="stretch"):
                decisions[clip_id] = "dismissed"
                st.rerun()
        else:
            st.info("No candidate clips at this threshold.")
        st.divider()
        st.download_button(
            "Download clips CSV", data=export_clip_csv(inspection, decisions), file_name="sewer-clips.csv",
            mime="text/csv", width="stretch", on_click="ignore",
        )

    with evidence:
        if selected is not None:
            try:
                playback = review["playback"]
                if playback is None or playback[0] != selected.clip_id:
                    with st.spinner("Preparing clip…"):
                        playback = (selected.clip_id, clip_video(inspection, selected, VIDEO_CACHE))
                        review["playback"] = playback
                st.video(playback[1], alt="Selected sewer inspection excerpt")
            except (OSError, ValueError) as exc:
                st.warning(f"Could not play this excerpt. {exc}")
            hit = st.selectbox(
                "Detection frame", selected.hits, index=selected.hits.index(selected.best),
                key=f"frame_{selected.clip_id}",
                format_func=lambda item: f"{timecode(item.timestamp)} · {item.confidence:.0%}",
            )
            source = frame_image(inspection, hit)
            show_original = st.checkbox("Show original frame", key="video_original")
            st.image(source.image if show_original else draw_finding(source, hit, decision), width="stretch")
        with st.expander("Full source playback"):
            st.video(inspection.media, alt="Full uploaded sewer inspection video")


st.title("Sewer inspection")
st.caption("Review candidate defects in sewer camera footage and export your decisions.")

with st.sidebar:
    st.header("Inspection input")
    mode = st.radio("Input source", ("Held-out sample batch", "Upload images", "Upload video"))
    if mode == "Held-out sample batch":
        if st.button("Open sample batch", type="primary", width="stretch"):
            try:
                analyze(sample_batch(PREPARED))
            except (OSError, ValueError) as exc:
                st.error(f"Could not open the local samples. {exc}")
    elif mode == "Upload images":
        uploads = st.file_uploader(
            "Sewer images", type=["png", "jpg", "jpeg", "webp"],
            accept_multiple_files=True, help=f"Up to {MAX_UPLOADS} images per inspection.",
        )
        if st.button("Run inspection", type="primary", disabled=not uploads, width="stretch"):
            if len(uploads) > MAX_UPLOADS:
                st.error(f"Choose up to {MAX_UPLOADS} images for this inspection.")
            else:
                sources = []
                for upload in uploads:
                    try:
                        sources.append(read_image(upload.name, upload.getvalue()))
                    except (OSError, ValueError) as exc:
                        st.warning(f"Skipped {upload.name}. {exc}")
                if sources:
                    analyze(sources)
                else:
                    st.error("None of the uploaded files could be opened.")
    else:
        upload = st.file_uploader(
            "Sewer video", type=["mp4", "mov", "m4v", "avi", "mkv", "webm", "mpg", "mpeg"],
            help=f"Up to 15 MB and {MAX_VIDEO_SECONDS} seconds. Playback uses the video track.",
        )
        if st.button("Scan video", type="primary", disabled=upload is None, width="stretch"):
            analyze_video(upload)
    threshold = st.slider("Minimum confidence", 5, 100, 25, step=5) / 100
    st.caption("Changing the threshold keeps your decisions. CSV includes all detected candidates.")

if st.session_state.get("inspection_error"):
    st.error(st.session_state["inspection_error"])

if video_review := st.session_state.get("video_review"):
    render_video_review(video_review, threshold)
    st.stop()

review = st.session_state.get("review")
if review is None:
    if not CHECKPOINT.is_file():
        st.warning("A trained model is required to start an inspection.")
    else:
        st.info("Open the held-out sample batch or upload sewer images or a video to begin.")
    st.stop()

sources = review["sources"]
findings = review["findings"]
decisions = review["decisions"]
visible = {finding.finding_id: finding for finding in findings if finding.confidence >= threshold}

summary = st.columns(4)
summary[0].metric("Images analyzed", len(sources))
summary[1].metric("Visible candidates", len(visible))
summary[2].metric("Confirmed", sum(value == "confirmed" for value in decisions.values()))
summary[3].metric("Dismissed", sum(value == "dismissed" for value in decisions.values()))

evidence, controls = st.columns([3, 2], gap="large")
with controls:
    st.subheader("Candidate findings")
    if visible:
        if st.session_state.get("finding_picker") not in visible:
            st.session_state["finding_picker"] = next(iter(visible))
        finding_id = st.selectbox(
            "Select a finding", options=list(visible), key="finding_picker",
            format_func=lambda key: finding_label(visible[key], sources, decisions),
        )
        selected = visible[finding_id]
        source = sources[selected.source_index]
        decision = decisions.get(finding_id, "pending")
        st.write(f"Review status **{decision.capitalize()}**")
        left, right = st.columns(2)
        if left.button("Confirm", type="primary", width="stretch"):
            decisions[finding_id] = "confirmed"
            st.rerun()
        if right.button("Dismiss", width="stretch"):
            decisions[finding_id] = "dismissed"
            st.rerun()
    else:
        selected = None
        decision = None
        st.info("No candidates at this threshold.")
        source_index = st.selectbox(
            "Open an image", list(range(len(sources))), key="source_picker",
            format_func=lambda index: sources[index].name,
        )
        source = sources[source_index]
    st.divider()
    st.download_button(
        "Download findings CSV", data=export_csv(sources, findings, decisions),
        file_name="sewer-inspection.csv", mime="text/csv", width="stretch", on_click="ignore",
    )

with evidence:
    st.subheader("Source evidence")
    st.caption(source.name)
    show_original = st.checkbox("Show original image", disabled=selected is None)
    preview = source.image
    if selected is not None and not show_original:
        preview = draw_finding(source, selected, decision)
    st.image(preview, width="stretch")
