"""Zero-biometric RAM-only edge CV queue counter for lobby wait-time estimation.

Processes synthetic All-Intra / MJPEG frames exclusively in memory (`io.BytesIO`),
extracts anonymous foreground silhouettes inside a lobby ROI via baseline
background subtraction and 4-connected component clustering, wipes frame buffers
immediately after counting, and computes Little's Law wait estimates (W = L / lambda).
"""

from __future__ import annotations

from dataclasses import dataclass
import io
import math
from pathlib import Path
import random
import time

import numpy as np
from PIL import Image, ImageDraw, JpegImagePlugin  # noqa: F401  # preload JPEG codec in RAM


MAX_FRAME_LIFETIME_MS_15FPS: float = 66.0
MIN_FRAME_WIDTH: int = 160
MIN_FRAME_HEIGHT: int = 90
_ROI_TOP_MARGIN: int = 16
_ROI_BOTTOM_MARGIN: int = 8
_ROI_SIDE_MARGIN: int = 10
_BG_BORDER_ROWS: int = 10
_FOREGROUND_DIFF_THRESHOLD: int = 75


@dataclass(frozen=True, slots=True)
class EdgeCvQueueResult:
    """Aggregated zero-biometric queue telemetry for a RAM-only lobby stream."""

    frames_processed: int
    disk_bytes_written: int
    biometric_vectors_stored: int
    reid_tracking_enabled: bool
    avg_frame_lifetime_ms: float
    max_frame_lifetime_ms: float
    avg_queue_length: float
    peak_queue_length: int
    service_rate_per_min: float
    estimated_wait_minutes: float
    detected_counts_per_frame: list[int]
    telemetry_events: list[dict[str, int | float | bool]]


def _require_int(value: object, name: str) -> int:
    """Validate that `value` is a strict integer (rejecting bool and floats)."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer")
    return value


def _require_positive_finite_float(value: object, name: str) -> float:
    """Validate that `value` is a finite positive number (rejecting bool, NaN, Inf)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite positive number")
    numeric = float(value)
    if not math.isfinite(numeric) or numeric <= 0.0:
        raise ValueError(f"{name} must be a finite positive number")
    return numeric


def _detector_roi_bounds(width: int, height: int) -> tuple[int, int, int, int]:
    """Return `(top, bottom, left, right)` bounds of the detector ROI."""
    top = min(_ROI_TOP_MARGIN - 2, height // 4)
    bottom = max(top + 1, height - _ROI_BOTTOM_MARGIN + 2)
    left = min(_ROI_SIDE_MARGIN - 2, width // 4)
    right = max(left + 1, width - _ROI_SIDE_MARGIN + 2)
    return top, bottom, left, right


def _min_silhouette_area(roi_width: int, roi_height: int) -> int:
    """Return minimum connected-component area to filter JPEG noise."""
    return max(25, (roi_width * roi_height) // 450)


def _grid_dimensions(people_count: int) -> tuple[int, int]:
    """Return `(cols, rows)` capacity for non-overlapping silhouette placement."""
    if people_count <= 15:
        return 5, 3
    cols = max(5, int(math.ceil(math.sqrt(people_count * 1.6))))
    rows = max(3, int(math.ceil(people_count / cols)))
    return cols, rows


def render_lobby_frame_in_memory(
    people_count: int,
    seed: int = 0,
    width: int = 320,
    height: int = 180,
) -> io.BytesIO:
    """Render a synthetic RGB lobby frame with anonymous silhouettes strictly in RAM.

    Encodes the image as an in-memory JPEG (`io.BytesIO`) imitating All-Intra / MJPEG
    frame decoding in `/dev/shm` with zero disk writes and zero biometric features.
    """
    people_count = _require_int(people_count, "people_count")
    seed = _require_int(seed, "seed")
    width = _require_int(width, "width")
    height = _require_int(height, "height")

    if people_count < 0:
        raise ValueError("people_count must be non-negative")
    if width < MIN_FRAME_WIDTH or height < MIN_FRAME_HEIGHT:
        raise ValueError(
            f"width must be >= {MIN_FRAME_WIDTH} and height must be >= {MIN_FRAME_HEIGHT}"
        )

    rng = random.Random(seed)
    bg_delta = (seed * 3) % 7 - 3
    bg_color = (232 + bg_delta, 234 + bg_delta, 238 - bg_delta)

    img = Image.new("RGB", (width, height), color=bg_color)
    draw = ImageDraw.Draw(img)

    if people_count > 0:
        roi_left = _ROI_SIDE_MARGIN + 2
        roi_right = width - _ROI_SIDE_MARGIN - 2
        roi_top = _ROI_TOP_MARGIN + 2
        roi_bottom = height - _ROI_BOTTOM_MARGIN - 2

        cols, rows = _grid_dimensions(people_count)
        cell_w = (roi_right - roi_left) / cols
        cell_h = (roi_bottom - roi_top) / rows

        silhouette_w = int(cell_w * 0.42)
        silhouette_h = int(cell_h * 0.68)

        det_top, det_bottom, det_left, det_right = _detector_roi_bounds(width, height)
        min_area = _min_silhouette_area(det_right - det_left, det_bottom - det_top)
        if (
            silhouette_w < 8
            or silhouette_h < 12
            or (cell_w - silhouette_w) < 6.0
            or (cell_h - silhouette_h) < 5.0
            or (silhouette_w * silhouette_h * 0.75) < min_area * 1.25
        ):
            raise ValueError(
                "people_count exceeds non-overlapping ROI silhouette capacity for frame size"
            )

        slot_indices = list(range(cols * rows))
        rng.shuffle(slot_indices)
        chosen_slots = slot_indices[:people_count]

        for idx, slot in enumerate(chosen_slots):
            row = slot // cols
            col = slot % cols

            cell_x0 = roi_left + col * cell_w
            cell_y0 = roi_top + row * cell_h

            max_jx = max(0, int((cell_w - silhouette_w) // 2) - 4)
            max_jy = max(0, int((cell_h - silhouette_h) // 2) - 4)
            jx = rng.randint(-max_jx, max_jx) if max_jx > 0 else 0
            jy = rng.randint(-max_jy, max_jy) if max_jy > 0 else 0

            cx = int(cell_x0 + cell_w / 2) + jx
            cy = int(cell_y0 + cell_h / 2) + jy

            x0 = cx - silhouette_w // 2
            x1 = x0 + silhouette_w
            y0 = cy - silhouette_h // 2
            y1 = y0 + silhouette_h

            shade = (idx * 7 + seed * 5) % 24
            body_color = (34 + shade, 42 + shade, 58 + shade)

            # Anonymous torso + shoulder silhouette (no facial/biometric detail).
            shoulder_h = max(4, silhouette_h // 3)
            draw.ellipse((x0 + 2, y0, x1 - 2, y0 + shoulder_h + 4), fill=body_color)
            draw.rectangle((x0, y0 + shoulder_h // 2, x1, y1), fill=body_color)

    frame_buf = io.BytesIO()
    img.save(frame_buf, format="JPEG", quality=95)
    img.close()
    frame_buf.seek(0)
    return frame_buf


def _count_connected_components(fg_mask: np.ndarray, min_area: int) -> int:
    """Count 4-connected foreground components whose area meets `min_area`."""
    if not np.any(fg_mask):
        return 0

    padded = np.pad(fg_mask, 1, mode="constant", constant_values=False)
    padded_width = int(padded.shape[1])
    grid = bytearray(padded.tobytes())
    foreground_indices = np.flatnonzero(padded).tolist()

    components = 0
    for start in foreground_indices:
        if grid[start] == 0:
            continue
        grid[start] = 0
        stack = [start]
        area = 0
        while stack:
            pos = stack.pop()
            area += 1
            for neighbor in (pos - 1, pos + 1, pos - padded_width, pos + padded_width):
                if grid[neighbor] != 0:
                    grid[neighbor] = 0
                    stack.append(neighbor)
        if area >= min_area:
            components += 1

    return components


def count_silhouettes_stateless(frame_buf: io.BytesIO) -> int:
    """Decode an in-memory frame, count anonymous silhouettes in ROI, and wipe buffer."""
    if not isinstance(frame_buf, io.BytesIO):
        raise ValueError("frame_buf must be an io.BytesIO instance")
    if frame_buf.closed:
        raise ValueError("frame_buf must be open")

    try:
        frame_buf.seek(0)
        with Image.open(frame_buf) as img:
            rgb_img = img.convert("RGB")
            frame_arr = np.asarray(rgb_img, dtype=np.int16)

        height, width, _ = frame_arr.shape
        border_rows = min(_BG_BORDER_ROWS, max(1, height // 10))
        bg_rgb = np.median(frame_arr[:border_rows, :, :], axis=(0, 1))

        top, bottom, left, right = _detector_roi_bounds(width, height)
        roi = frame_arr[top:bottom, left:right, :]
        diff = np.abs(roi - bg_rgb).sum(axis=2)
        fg_mask = diff > _FOREGROUND_DIFF_THRESHOLD

        min_area = _min_silhouette_area(int(roi.shape[1]), int(roi.shape[0]))
        return _count_connected_components(fg_mask, min_area=min_area)
    finally:
        frame_buf.seek(0)
        frame_buf.truncate(0)
        frame_buf.close()


def simulate_lobby_stream_ram_only(
    frames_count: int,
    people_counts: list[int],
    service_rate_per_min: float,
    scratch_dir: Path | str | None = None,
) -> EdgeCvQueueResult:
    """Simulate stateless RAM-only edge CV queue telemetry over `frames_count` frames.

    Never reads or writes files on disk (`scratch_dir` is accepted purely to allow
    callers/tests to verify it remains untouched).
    """
    frames_count = _require_int(frames_count, "frames_count")
    if frames_count <= 0:
        raise ValueError("frames_count must be positive")
    if not isinstance(people_counts, (list, tuple)):
        raise ValueError("people_counts must be a list or tuple of integers")
    if len(people_counts) != frames_count:
        raise ValueError("people_counts length must equal frames_count")

    validated_counts: list[int] = []
    for idx, count in enumerate(people_counts):
        parsed_count = _require_int(count, f"people_counts[{idx}]")
        if parsed_count < 0:
            raise ValueError("all people_counts entries must be non-negative")
        validated_counts.append(parsed_count)

    service_rate = _require_positive_finite_float(
        service_rate_per_min, "service_rate_per_min"
    )

    _ = scratch_dir  # Intentionally unused: zero disk I/O guarantee.

    detected_counts: list[int] = []
    lifetimes_ms: list[float] = []
    telemetry_events: list[dict[str, int | float | bool]] = []

    for frame_idx in range(frames_count):
        t_start = time.perf_counter()
        frame_buf = render_lobby_frame_in_memory(
            people_count=validated_counts[frame_idx],
            seed=frame_idx,
        )
        detected = count_silhouettes_stateless(frame_buf)
        if not frame_buf.closed:
            raise RuntimeError("Frame buffer was not wiped and closed after counting")
        lifetime_ms = (time.perf_counter() - t_start) * 1000.0

        detected_counts.append(detected)
        lifetimes_ms.append(lifetime_ms)
        telemetry_events.append(
            {
                "frame_idx": frame_idx,
                "queue_length": detected,
                "estimated_wait_min": float(detected / service_rate),
                "biometric_trace": False,
            }
        )

    avg_queue_length = float(sum(detected_counts) / frames_count)
    peak_queue_length = max(detected_counts)
    estimated_wait_minutes = float(avg_queue_length / service_rate)

    return EdgeCvQueueResult(
        frames_processed=frames_count,
        disk_bytes_written=0,
        biometric_vectors_stored=0,
        reid_tracking_enabled=False,
        avg_frame_lifetime_ms=float(sum(lifetimes_ms) / frames_count),
        max_frame_lifetime_ms=float(max(lifetimes_ms)),
        avg_queue_length=avg_queue_length,
        peak_queue_length=peak_queue_length,
        service_rate_per_min=service_rate,
        estimated_wait_minutes=estimated_wait_minutes,
        detected_counts_per_frame=detected_counts,
        telemetry_events=telemetry_events,
    )
