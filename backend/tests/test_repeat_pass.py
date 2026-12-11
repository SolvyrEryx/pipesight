import pytest
from app.repeat_pass import compare_pass


def test_repeat_only_counts_usable_ranges():
    log = {"readings": [[0, 0], [2, 2], [4, 4], [6, 6], [8, 8], [10, 10]]}
    original = {"distance_log": log, "gaps": [{
        "id": "g", "flagged_at": "now", "start_m": 1, "end_m": 9, "start_sec": 1, "end_sec": 9,
    }]}
    repeat = {"distance_log": log, "coverage": [{"start_sec": 0, "end_sec": 10}],
              "gaps": [{"start_sec": 3, "end_sec": 6}]}
    result = compare_pass(original, repeat, "g")
    assert result["covered_m"] == 5
    assert result["remaining_m"] == 3
    assert not result["complete"]
    assert [span["start_sec"] for span in result["spans"]] == [1, 6]
    assert compare_pass(original, {**repeat, "gaps": []}, "g")["complete"]
    with pytest.raises(ValueError, match="reverses"):
        compare_pass(original, {**repeat, "distance_log": {"readings": [[0, 0], [2, 2], [4, 1]]}}, "g")
