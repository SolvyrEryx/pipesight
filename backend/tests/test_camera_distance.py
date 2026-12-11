import pytest
from app.camera_distance import CameraLog, read_distance_log


def test_camera_log_interpolates_in_either_direction():
    forward = CameraLog.from_readings([[0, 10], [2, 14], [4, 14], [6, 18]])
    assert forward.gap_distances(1, 5, 3) == {"start_m": 12, "end_m": 16, "evidence_m": 14}
    reverse = CameraLog.from_readings([[0, 20], [2, 16], [4, 12]])
    assert reverse.gap_distances(1, 3, 2) == {"start_m": 18, "end_m": 14, "evidence_m": 16}
    assert reverse.distance_at(4.1) is None


def test_camera_log_does_not_bridge_a_reversal_or_sparse_readings():
    reversal = CameraLog.from_readings([[0, 10], [2, 14], [4, 12]])
    assert reversal.gap_distances(1, 3, 2) == {"start_m": None, "end_m": None, "evidence_m": 14}
    sparse = CameraLog.from_readings([[0, 10], [2, 14], [12, 30]])
    assert sparse.gap_distances(1, 12, 8) == {"start_m": None, "end_m": None, "evidence_m": None}


@pytest.mark.parametrize("invalid", ["0,5\n0,6", "1,5\n0,6", "0,5\n1,nan", "0,2\n9,5"])
def test_camera_log_rejects_invalid_logs(invalid):
    with pytest.raises(ValueError):
        read_distance_log(("timestamp_sec,distance_m\n" + invalid).encode(), 6)
