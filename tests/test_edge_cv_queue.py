"""Tests for Zero-Biometric Edge CV RAM-only queue counter (Task 4)."""

from __future__ import annotations

import builtins
import io
import math
import os
from pathlib import Path

from PIL import Image
import pytest

from mvp.edge_cv_queue import (
    EdgeCvQueueResult,
    count_silhouettes_stateless,
    render_lobby_frame_in_memory,
    simulate_lobby_stream_ram_only,
)


def test_simulate_lobby_stream_ram_only_plan_scenario(tmp_path: Path) -> None:
    """Verify RAM-only processing, Little's Law wait estimation, and zero-biometric invariants."""
    counts = [4, 5, 5, 6, 4] * 6
    result = simulate_lobby_stream_ram_only(
        frames_count=30,
        people_counts=counts,
        service_rate_per_min=2.0,
        scratch_dir=tmp_path,
    )

    assert isinstance(result, EdgeCvQueueResult)
    assert list(tmp_path.iterdir()) == []
    assert result.frames_processed == 30
    assert result.disk_bytes_written == 0
    assert result.biometric_vectors_stored == 0
    assert result.reid_tracking_enabled is False
    assert 0.0 < result.avg_frame_lifetime_ms <= result.max_frame_lifetime_ms
    assert result.max_frame_lifetime_ms < 66.0
    assert result.avg_queue_length == pytest.approx(4.8)
    assert result.peak_queue_length == 6
    assert result.service_rate_per_min == pytest.approx(2.0)
    assert result.estimated_wait_minutes == pytest.approx(2.4)
    assert result.detected_counts_per_frame == counts
    assert len(result.telemetry_events) == 30

    for idx, event in enumerate(result.telemetry_events):
        assert set(event.keys()) == {
            "frame_idx",
            "queue_length",
            "estimated_wait_min",
            "biometric_trace",
        }
        assert event["frame_idx"] == idx
        assert event["queue_length"] == counts[idx]
        assert event["estimated_wait_min"] == pytest.approx(counts[idx] / 2.0)
        assert event["biometric_trace"] is False


def test_simulation_performs_zero_disk_open_calls(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Ensure neither builtins.open nor os.open is called during RAM-only simulation."""
    open_calls: list[tuple[object, ...]] = []

    def forbid_open(*args: object, **kwargs: object) -> object:
        open_calls.append(args)
        raise AssertionError(f"Unexpected builtins.open call: {args!r}, {kwargs!r}")

    def forbid_os_open(*args: object, **kwargs: object) -> int:
        open_calls.append(args)
        raise AssertionError(f"Unexpected os.open call: {args!r}, {kwargs!r}")

    monkeypatch.setattr(builtins, "open", forbid_open)
    monkeypatch.setattr(os, "open", forbid_os_open)

    result = simulate_lobby_stream_ram_only(
        frames_count=6,
        people_counts=[1, 2, 3, 2, 1, 0],
        service_rate_per_min=3.0,
        scratch_dir=tmp_path,
    )

    assert open_calls == []
    assert result.disk_bytes_written == 0
    assert result.detected_counts_per_frame == [1, 2, 3, 2, 1, 0]
    assert list(tmp_path.iterdir()) == []


def test_render_and_count_silhouettes_stateless_wipes_ram_buffer() -> None:
    """Verify BytesIO buffer is populated in RAM and explicitly truncated/closed after counting."""
    frame_buf = render_lobby_frame_in_memory(people_count=7, seed=42)
    assert isinstance(frame_buf, io.BytesIO)
    assert frame_buf.tell() == 0
    assert len(frame_buf.getvalue()) > 0

    detected = count_silhouettes_stateless(frame_buf)
    assert detected == 7
    assert frame_buf.closed is True


def test_empty_lobby_zero_people_and_zero_wait() -> None:
    """Verify empty lobby yields L=0.0, peak=0, and W=0.0."""
    result = simulate_lobby_stream_ram_only(
        frames_count=5,
        people_counts=[0, 0, 0, 0, 0],
        service_rate_per_min=2.5,
    )

    assert result.avg_queue_length == pytest.approx(0.0)
    assert result.peak_queue_length == 0
    assert result.estimated_wait_minutes == pytest.approx(0.0)
    assert result.detected_counts_per_frame == [0, 0, 0, 0, 0]


@pytest.mark.parametrize("seed", [0, 7, 42])
def test_accuracy_across_zero_to_fifteen_silhouettes(seed: int) -> None:
    """Verify zero merging/splitting for 0..15 non-overlapping silhouettes in ROI."""
    expected_counts = list(range(16))
    detected_counts = [
        count_silhouettes_stateless(
            render_lobby_frame_in_memory(people_count=count, seed=seed)
        )
        for count in expected_counts
    ]
    assert detected_counts == expected_counts


def test_simulate_lobby_stream_accuracy_up_to_fifteen_people() -> None:
    """Verify full stream simulation accurately tracks counts from 0 up to 15."""
    expected = list(range(16))
    result = simulate_lobby_stream_ram_only(
        frames_count=16,
        people_counts=expected,
        service_rate_per_min=5.0,
    )
    assert result.detected_counts_per_frame == expected
    assert result.peak_queue_length == 15
    assert result.avg_queue_length == pytest.approx(7.5)
    assert result.estimated_wait_minutes == pytest.approx(1.5)


@pytest.mark.parametrize(
    ("frames_count", "people_counts", "service_rate_per_min"),
    [
        (0, [], 2.0),
        (-3, [1, 2, 3], 2.0),
        (3, [1, 2], 2.0),
        (2, [1, -1], 2.0),
        (2, [1, 2], 0.0),
        (2, [1, 2], -1.5),
    ],
)
def test_simulate_lobby_stream_validation_errors(
    frames_count: int,
    people_counts: list[int],
    service_rate_per_min: float,
) -> None:
    """Verify ValueError is raised on invalid simulation parameters."""
    with pytest.raises(ValueError):
        simulate_lobby_stream_ram_only(
            frames_count=frames_count,
            people_counts=people_counts,
            service_rate_per_min=service_rate_per_min,
        )


def test_render_lobby_frame_in_memory_validation_errors() -> None:
    """Verify ValueError is raised on invalid frame rendering parameters."""
    with pytest.raises(ValueError):
        render_lobby_frame_in_memory(people_count=-1)
    with pytest.raises(ValueError):
        render_lobby_frame_in_memory(people_count=1, width=0, height=180)
    with pytest.raises(ValueError):
        render_lobby_frame_in_memory(people_count=1, width=320, height=0)
    with pytest.raises(ValueError):
        render_lobby_frame_in_memory(people_count=1, width=159, height=90)
    with pytest.raises(ValueError):
        render_lobby_frame_in_memory(people_count=1, width=160, height=89)


def test_buffer_is_explicitly_truncated_before_close() -> None:
    """Verify BytesIO buffer contents are truncated to 0 bytes before close()."""

    class TrackingBytesIO(io.BytesIO):
        def __init__(self, initial_bytes: bytes) -> None:
            super().__init__(initial_bytes)
            self.truncate_calls: list[int | None] = []
            self.bytes_at_close: int | None = None

        def truncate(self, size: int | None = None) -> int:
            self.truncate_calls.append(size)
            return super().truncate(size)

        def close(self) -> None:
            if not self.closed:
                self.bytes_at_close = len(self.getvalue())
            super().close()

    raw_buf = render_lobby_frame_in_memory(people_count=4, seed=3)
    tracked_buf = TrackingBytesIO(raw_buf.getvalue())
    raw_buf.close()

    detected = count_silhouettes_stateless(tracked_buf)
    assert detected == 4
    assert tracked_buf.truncate_calls == [0]
    assert tracked_buf.bytes_at_close == 0
    assert tracked_buf.closed is True


def test_count_silhouettes_stateless_rejects_invalid_and_closed_buffers() -> None:
    """Verify count_silhouettes_stateless rejects non-BytesIO and closed buffers."""
    with pytest.raises(ValueError):
        count_silhouettes_stateless(b"not-a-bytesio")  # type: ignore[arg-type]

    closed_buf = render_lobby_frame_in_memory(people_count=1)
    closed_buf.close()
    with pytest.raises(ValueError):
        count_silhouettes_stateless(closed_buf)


@pytest.mark.parametrize(
    ("kwargs"),
    [
        {"people_count": True},
        {"people_count": False},
        {"people_count": 2.5},
        {"people_count": 2, "seed": True},
        {"people_count": 2, "seed": 1.5},
        {"people_count": 2, "width": True, "height": 180},
        {"people_count": 2, "width": 320.0, "height": 180},
        {"people_count": 2, "width": 320, "height": False},
    ],
)
def test_render_rejects_bool_and_non_int_arguments(kwargs: dict[str, object]) -> None:
    """Verify render_lobby_frame_in_memory strictly rejects bool and float ints."""
    with pytest.raises(ValueError):
        render_lobby_frame_in_memory(**kwargs)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("frames_count", "people_counts", "service_rate_per_min"),
    [
        (True, [1], 2.0),
        (1.0, [1], 2.0),
        (2, [True, 1], 2.0),
        (2, [1, 1.0], 2.0),
        (2, [1, 2], True),
        (2, [1, 2], False),
        (2, [1, 2], math.nan),
        (2, [1, 2], math.inf),
        (2, [1, 2], -math.inf),
        (2, [1, 2], "2.0"),
    ],
)
def test_simulate_rejects_bool_nan_inf_and_non_int_inputs(
    frames_count: object,
    people_counts: object,
    service_rate_per_min: object,
) -> None:
    """Verify simulate_lobby_stream_ram_only rejects bool, NaN, Inf, and wrong types."""
    with pytest.raises(ValueError):
        simulate_lobby_stream_ram_only(
            frames_count=frames_count,  # type: ignore[arg-type]
            people_counts=people_counts,  # type: ignore[arg-type]
            service_rate_per_min=service_rate_per_min,  # type: ignore[arg-type]
        )


def test_minimum_resolution_zero_to_fifteen_silhouettes_no_merging() -> None:
    """Verify 0..15 silhouettes do not merge at minimum supported 160x90 resolution."""
    expected = list(range(16))
    detected = [
        count_silhouettes_stateless(
            render_lobby_frame_in_memory(people_count=count, seed=5, width=160, height=90)
        )
        for count in expected
    ]
    assert detected == expected


def test_excessive_people_count_for_roi_capacity_raises_value_error() -> None:
    """Verify ValueError is raised when people_count cannot fit without merging."""
    with pytest.raises(ValueError):
        render_lobby_frame_in_memory(people_count=80, width=160, height=90)
    with pytest.raises(ValueError):
        render_lobby_frame_in_memory(people_count=150, width=320, height=180)


def test_accuracy_above_fifteen_silhouettes() -> None:
    """Verify accurate non-merged counting for 20..25 silhouettes at default 320x180."""
    expected = [20, 21, 22, 23, 24, 25]
    result = simulate_lobby_stream_ram_only(
        frames_count=len(expected),
        people_counts=expected,
        service_rate_per_min=4.0,
    )
    assert result.detected_counts_per_frame == expected


def test_accuracy_under_jpeg_quality_50_compression() -> None:
    """Verify silhouette counting remains exact under stronger JPEG (quality=50) artifacts."""
    expected = [0, 1, 5, 10, 15, 22]
    detected: list[int] = []
    for count in expected:
        hq_buf = render_lobby_frame_in_memory(people_count=count, seed=11)
        lq_buf = io.BytesIO()
        with Image.open(hq_buf) as img:
            img.save(lq_buf, format="JPEG", quality=50)
        hq_buf.close()
        lq_buf.seek(0)
        detected.append(count_silhouettes_stateless(lq_buf))
    assert detected == expected
