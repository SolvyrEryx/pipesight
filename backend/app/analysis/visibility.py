"""Flag sustained low visibility and retain the measured frame evidence."""

from dataclasses import dataclass
from itertools import groupby
from typing import Any

import cv2
import numpy as np


DARK_LUMA = 46
BLUR_VARIANCE = 22
MIN_CONTRAST = 20


@dataclass(frozen=True)
class VisibilitySample:
    frame_index: int
    time: float
    reason: str | None
    luma_p85: float
    sharpness: float


def measure_visibility(frame: np.ndarray, frame_index: int, time: float) -> VisibilitySample:
    height, width = frame.shape[:2]
    # Counters, borders and other camera chrome often sit near the edges.
    crop = frame[height // 8: height - height // 8, width // 8: width - width // 8]
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    gray = cv2.resize(gray, (320, 240), interpolation=cv2.INTER_AREA)
    low, high = np.percentile(gray, [10, 85])
    sharpness = float(cv2.Laplacian(gray, cv2.CV_32F).var())
    reason = None
    if high < DARK_LUMA:
        reason = "dark"
    elif sharpness < BLUR_VARIANCE and high - low >= MIN_CONTRAST:
        reason = "blurry"
    return VisibilitySample(frame_index, time, reason, float(high), sharpness)


def summarize_visibility(
    samples: list[VisibilitySample], duration: float | None, sample_fps: float,
) -> dict[str, Any]:
    radius = 0.6 / max(0.1, sample_fps)
    end_of_video = max(duration or 0, samples[-1].time)
    if duration is None:
        end_of_video += radius
    windows = []
    for index, sample in enumerate(samples):
        left = (samples[index - 1].time + sample.time) / 2 if index else 0
        right = (samples[index + 1].time + sample.time) / 2 if index + 1 < len(samples) else end_of_video
        start = max(left, sample.time - radius)
        end = min(right, sample.time + radius)
        windows.append((start, end, sample))

    coverage: list[dict[str, float]] = []
    gaps = []
    for _, connected in groupby(windows, key=lambda window: window[2].reason):
        run = []
        for start, end, sample in connected:
            if coverage and start <= coverage[-1]["end_sec"] + 1e-6:
                coverage[-1]["end_sec"] = end
            else:
                coverage.append({"start_sec": start, "end_sec": end})
            if run and start > run[-1][1] + 1e-6:
                _save_gap(run, gaps)
                run = []
            run.append((start, end, sample))
        _save_gap(run, gaps)
    return {
        "duration_sec": end_of_video, "sample_count": len(samples), "coverage": coverage, "gaps": gaps,
    }


def _save_gap(run, gaps) -> None:
    if len(run) < 2 or run[0][2].reason is None:
        return
    reason = run[0][2].reason
    if reason == "dark":
        evidence = min(run, key=lambda window: window[2].luma_p85)[2]
    else:
        evidence = min(run, key=lambda window: window[2].sharpness)[2]
    gaps.append({
        "reason": reason, "start_sec": run[0][0], "end_sec": run[-1][1],
        "evidence_sec": evidence.time, "evidence_frame": evidence.frame_index, "sample_count": len(run),
        "luma_p85": evidence.luma_p85, "sharpness": evidence.sharpness,
    })
