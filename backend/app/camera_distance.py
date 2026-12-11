"""Validate a camera distance sidecar and map video time to pipe metres."""

import csv
import io
import math
from bisect import bisect_left, bisect_right
from dataclasses import dataclass


MAX_LOG_BYTES = 2 * 1024 * 1024
MAX_READING_INTERVAL_SEC = 5.0


def read_distance_log(content: bytes, duration: float | None) -> list[list[float]]:
    if len(content) > MAX_LOG_BYTES:
        raise ValueError("Choose a camera log up to 2 MB.")
    try:
        text = content.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
        fields = reader.fieldnames or []
        if not {"timestamp_sec", "distance_m"} <= set(fields) or len(set(fields)) != len(fields):
            raise ValueError("The CSV needs unique timestamp_sec and distance_m headers.")
        readings = []
        for row in reader:
            try:
                time = float(row["timestamp_sec"])
                distance = float(row["distance_m"])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Use numeric seconds and metres on row {reader.line_num}.") from exc
            if not math.isfinite(time) or not math.isfinite(distance) or time < 0 or distance < 0:
                raise ValueError(f"Use finite, nonnegative seconds and metres on row {reader.line_num}.")
            if readings and time <= readings[-1][0]:
                raise ValueError("Timestamps must increase. Remove duplicates and keep the rows in time order.")
            if duration is not None and time > duration + 0.5:
                raise ValueError(f"Row {reader.line_num} runs past the end of this video.")
            readings.append([time, distance])
    except (UnicodeDecodeError, csv.Error) as exc:
        raise ValueError("Choose a valid UTF-8 CSV camera log.") from exc
    if len(readings) < 2:
        raise ValueError("Include at least two camera readings.")
    return readings


@dataclass(frozen=True)
class CameraLog:
    times: list[float]
    distances: list[float]

    @classmethod
    def from_readings(cls, readings: list[list[float]]):
        return cls([row[0] for row in readings], [row[1] for row in readings])

    def distance_at(self, time: float) -> float | None:
        right = bisect_left(self.times, time)
        if right < len(self.times) and self.times[right] == time:
            return self.distances[right]
        if right == 0 or right == len(self.times):
            return None
        interval = self.times[right] - self.times[right - 1]
        if interval > MAX_READING_INTERVAL_SEC:
            return None
        ratio = (time - self.times[right - 1]) / interval
        return self.distances[right - 1] + ratio * (self.distances[right] - self.distances[right - 1])

    def gap_distances(self, start: float, end: float, evidence: float) -> dict[str, float | None]:
        first, last = self.distance_at(start), self.distance_at(end)
        result = {"start_m": None, "end_m": None, "evidence_m": self.distance_at(evidence)}
        if first is None or last is None:
            return result
        left = bisect_right(self.times, start) - 1
        right = bisect_left(self.times, end)
        steps = range(left, right)
        if any(self.times[i + 1] - self.times[i] > MAX_READING_INTERVAL_SEC for i in steps):
            return result
        changes = [self.distances[i + 1] - self.distances[i] for i in steps]
        if any(change > 0 for change in changes) and any(change < 0 for change in changes):
            return result
        return {**result, "start_m": first, "end_m": last}


def attach_gap_distances(scan: dict) -> dict:
    log = scan.get("distance_log")
    if log:
        camera = CameraLog.from_readings(log["readings"])
        for gap in scan["gaps"]:
            gap.update(camera.gap_distances(gap["start_sec"], gap["end_sec"], gap["evidence_sec"]))
    return scan
