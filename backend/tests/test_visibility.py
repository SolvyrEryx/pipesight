import csv
import io

import numpy as np
from app.analysis.visibility import VisibilitySample, measure_visibility, summarize_visibility
from app.config import get_settings
from app.repository import Repository

from test_api import upload_sample


def test_visibility_windows_leave_unsampled_time_open():
    frame = np.zeros((240, 320, 3), dtype=np.uint8)
    measured = measure_visibility(frame, 0, 0)
    assert measured.reason == "dark"
    scan = summarize_visibility([
        measured,
        VisibilitySample(15, 0.5, "dark", 5, 4),
        VisibilitySample(60, 2.0, "blurry", 200, 3),
        VisibilitySample(75, 2.5, "blurry", 190, 2),
        VisibilitySample(150, 5.0, "blurry", 195, 1),
    ], duration=6, sample_fps=2)
    assert [(gap["reason"], gap["evidence_frame"]) for gap in scan["gaps"]] == [
        ("dark", 0), ("blurry", 75),
    ]
    assert scan["coverage"] == [
        {"start_sec": 0, "end_sec": 0.8},
        {"start_sec": 1.7, "end_sec": 2.8},
        {"start_sec": 4.7, "end_sec": 5.3},
    ]


def test_flags_survive_same_scan_and_only_flagged_ranges_export(client, sample_video):
    video = upload_sample(client, sample_video)
    video_id = video["id"]
    base = f"/api/videos/{video_id}"
    assert client.get(base + "/visibility").json() is None
    samples = [
        VisibilitySample(0, 0, "dark", 5, 4),
        VisibilitySample(15, 0.5, "dark", 5, 4),
        VisibilitySample(30, 1, "blurry", 200, 3),
        VisibilitySample(45, 1.5, "blurry", 190, 2),
    ]
    repo = Repository(get_settings().db_path)
    scan = summarize_visibility(samples, 2, 2)
    repo.replace_analysis_results(video_id, [], visibility=scan)
    first = client.get(base + "/visibility").json()["gaps"][0]
    flag_url = base + "/visibility/" + first["id"]
    assert client.patch(flag_url, json={"flagged": True}).json()["flagged_at"]
    repo.replace_analysis_results(video_id, [], visibility=scan)
    result = client.get(base + "/reinspection.csv")
    rows = list(csv.DictReader(io.StringIO(result.content.decode("utf-8-sig"))))
    assert [(row["reason"], row["start_sec"], row["end_sec"]) for row in rows] == [
        ("dark", "0.000", "0.750"),
    ]
    assert client.patch(flag_url, json={"flagged": False}).json()["flagged_at"] is None
    assert not list(csv.DictReader(io.StringIO(
        client.get(base + "/reinspection.csv").content.decode("utf-8-sig"),
    )))
