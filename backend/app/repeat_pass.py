"""Match a flagged stretch against a second inspection's sampled coverage."""

import hashlib
import json
from bisect import bisect_left, bisect_right

from app.camera_distance import MAX_READING_INTERVAL_SEC, CameraLog


def compare_pass(original, repeat, gap_id):
    gap = next((g for g in original["gaps"] if g["id"] == gap_id and g["flagged_at"]), None)
    if not gap or gap.get("start_m") is None or gap.get("end_m") is None:
        raise ValueError("Choose a flagged gap with a measured metre range.")
    lo, hi = sorted((gap["start_m"], gap["end_m"]))
    if hi - lo < 0.01:
        raise ValueError("This flag covers a stationary camera position.")
    readings = repeat["distance_log"]["readings"]
    log = CameraLog.from_readings(readings)
    changes = [b - a for a, b in zip(log.distances, log.distances[1:])]
    if changes and min(changes) < 0 < max(changes):
        raise ValueError("The repeat pass reverses direction. Use a single-direction excerpt.")
    spans = []
    for sampled in repeat["coverage"]:
        windows = [(sampled["start_sec"], sampled["end_sec"])]
        for blind in repeat["gaps"]:
            windows = [
                part for start, end in windows
                for part in ((start, min(end, blind["start_sec"])), (max(start, blind["end_sec"]), end))
                if part[1] > part[0]
            ]
        for start, end in windows:
            first = max(0, bisect_right(log.times, start) - 1)
            stop = bisect_left(log.times, end)
            for index in range(first, min(stop, len(readings) - 1)):
                (ta, da), (tb, db) = readings[index:index + 2]
                left, right = max(ta, start), min(tb, end)
                if right <= left or tb - ta > MAX_READING_INTERVAL_SEC or da == db:
                    continue
                x, y = sorted((log.distance_at(left), log.distance_at(right)))
                a, b = max(lo, x), min(hi, y)
                if b <= a:
                    continue
                t0, t1 = sorted((ta + (a - da) / (db - da) * (tb - ta),
                                ta + (b - da) / (db - da) * (tb - ta)))
                spans.append({"start_m": a, "end_m": b, "start_sec": t0, "end_sec": t1})

    merged = []
    for span in sorted(spans, key=lambda item: item["start_m"]):
        if (merged and span["start_m"] <= merged[-1]["end_m"] + 1e-6
                and span["start_sec"] <= merged[-1]["end_sec"] + 1e-6
                and span["end_sec"] >= merged[-1]["start_sec"] - 1e-6):
            last = merged[-1]
            last["end_m"] = max(last["end_m"], span["end_m"])
            last["start_sec"] = min(last["start_sec"], span["start_sec"])
            last["end_sec"] = max(last["end_sec"], span["end_sec"])
        else:
            merged.append(span)
    covered = sum(span["end_m"] - span["start_m"] for span in merged)
    fingerprint = hashlib.sha256(json.dumps(
        [original["distance_log"], repeat["distance_log"], gap, repeat["coverage"],
         [(item["start_sec"], item["end_sec"]) for item in repeat["gaps"]]],
        sort_keys=True,
    ).encode()).hexdigest()
    return {
        "start_m": lo, "end_m": hi, "covered_m": covered, "remaining_m": max(0, hi - lo - covered),
        "complete": hi - lo - covered < 1e-6, "spans": merged, "fingerprint": fingerprint,
        "original_start_sec": gap["start_sec"], "original_end_sec": gap["end_sec"],
    }
