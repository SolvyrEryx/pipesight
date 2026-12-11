from typing import Any, Dict, Iterable, List, Optional


def group_detections_into_events(
    detections: Iterable[Dict[str, Any]],
    max_gap_seconds: float = 2.0,
) -> List[Dict[str, Any]]:
    sorted_detections = sorted(
        detections,
        key=lambda item: (item["class_name"], item["timestamp_seconds"]),
    )
    events: List[Dict[str, Any]] = []
    current: Optional[Dict[str, Any]] = None

    for detection in sorted_detections:
        starts_new = (
            current is None
            or current["class_name"] != detection["class_name"]
            or detection["timestamp_seconds"] - current["_last_time"] > max_gap_seconds
        )
        if starts_new:
            if current is not None:
                events.append(_finalize_event(current))
            current = {
                "class_name": detection["class_name"],
                "detections": [detection],
                "_last_time": detection["timestamp_seconds"],
            }
        else:
            current["detections"].append(detection)
            current["_last_time"] = detection["timestamp_seconds"]

    if current is not None:
        events.append(_finalize_event(current))
    return events


def _finalize_event(group: Dict[str, Any]) -> Dict[str, Any]:
    detections = group["detections"]
    best_detection = max(detections, key=lambda item: item["confidence"])
    meter_values = [item.get("meter") for item in detections if item.get("meter") is not None]
    timestamps = [item["timestamp_seconds"] for item in detections]
    return {
        "class_name": group["class_name"],
        "confidence": best_detection["confidence"],
        "bbox": best_detection["bbox"],
        "start_time_seconds": min(timestamps),
        "end_time_seconds": max(timestamps),
        "meter_start": min(meter_values) if meter_values else None,
        "meter_end": max(meter_values) if meter_values else None,
        "detection_count": len(detections),
        "detections": detections,
    }


def group_spatial_detections(detections: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Associate adjacent same-class boxes once per sampled frame."""
    from itertools import groupby

    ordered = sorted(detections, key=lambda hit: (hit["timestamp_seconds"], hit["frame_index"]))
    active: List[List[Dict[str, Any]]] = []
    finished: List[List[Dict[str, Any]]] = []
    for (timestamp, _), frame_hits in groupby(
        ordered, key=lambda hit: (hit["timestamp_seconds"], hit["frame_index"]),
    ):
        hits = list(frame_hits)
        previous = active
        active = []
        for track in previous:
            if timestamp - track[-1]["timestamp_seconds"] <= 1.15:
                active.append(track)
            else:
                finished.append(track)
        candidates = []
        for track_index, track in enumerate(active):
            last = track[-1]
            for hit_index, hit in enumerate(hits):
                if last["class_name"] == hit["class_name"]:
                    overlap = box_iou(last["bbox"], hit["bbox"])
                    if overlap >= 0.25:
                        candidates.append((-overlap, -hit["confidence"], track_index, hit_index))
        used_tracks: set[int] = set()
        used_hits: set[int] = set()
        for _, _, track_index, hit_index in sorted(candidates):
            if track_index in used_tracks or hit_index in used_hits:
                continue
            active[track_index].append(hits[hit_index])
            used_tracks.add(track_index)
            used_hits.add(hit_index)
        active.extend([hit] for index, hit in enumerate(hits) if index not in used_hits)

    tracks = sorted(finished + active, key=lambda track: track[0]["timestamp_seconds"])
    return [_finalize_event({"class_name": track[0]["class_name"], "detections": track}) for track in tracks]


def box_iou(a: List[float], b: List[float]) -> float:
    overlap = (
        max(0, min(a[2], b[2]) - max(a[0], b[0]))
        * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    )
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - overlap
    return overlap / union if union > 0 else 0.0
