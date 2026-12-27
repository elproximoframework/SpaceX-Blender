"""Zero-dependency PNG IHDR parser and 4-quadrant PIL variance inspector."""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Dict, List


PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
JPEG_SIGNATURE = b"\xff\xd8\xff"
WEBP_RIFF = b"RIFF"
WEBP_TAG = b"WEBP"


def read_png_info(path: Path) -> Dict[str, int]:
    """Parse PNG IHDR dimensions and file size using stdlib struct only."""
    if not path.is_file():
        raise FileNotFoundError(f"PNG file not found: {path}")
    data = path.read_bytes()
    if len(data) < 29 or data[:8] != PNG_SIGNATURE:
        raise ValueError(f"Invalid PNG signature: {path}")
    ihdr_len, ihdr_type = struct.unpack(">I4s", data[8:16])
    if ihdr_type != b"IHDR" or ihdr_len != 13:
        raise ValueError(f"Missing or invalid IHDR chunk in {path}")
    width, height, bit_depth, color_type, compression, filt, interlace = struct.unpack(
        ">IIBBBBB", data[16:29]
    )
    return {
        "width": width,
        "height": height,
        "bit_depth": bit_depth,
        "color_type": color_type,
        "compression": compression,
        "filter": filt,
        "interlace": interlace,
        "bytes": len(data),
    }


def check_quadrant_variance(path: Path, min_stddev: float = 2.0) -> List[float]:
    """Verify each of the 4 contact-sheet quadrants has non-uniform pixel content."""
    from PIL import Image, ImageStat

    with Image.open(path) as im:
        rgb = im.convert("RGB")
        w, h = rgb.size
        hw, hh = w // 2, h // 2
        boxes = [
            (0, 0, hw, hh),
            (hw, 0, w, hh),
            (0, hh, hw, h),
            (hw, hh, w, h),
        ]
        max_stds: List[float] = []
        for idx, box in enumerate(boxes):
            crop = rgb.crop(box)
            stat = ImageStat.Stat(crop)
            q_max_std = max(stat.stddev)
            max_stds.append(round(q_max_std, 4))
            if q_max_std <= min_stddev:
                raise ValueError(
                    f"Quadrant {idx} in {path.name} appears blank/uniform (max stddev={q_max_std:.3f} <= {min_stddev})"
                )
        return max_stds


def verify_qa_sheet_png(
    path: Path,
    expected_width: int = 1920,
    expected_height: int = 1080,
    min_bytes: int = 10000,
    min_stddev: float = 2.0,
) -> Dict[str, object]:
    """Validate QA 4-view contact sheet PNG dimensions, size, and 4-quadrant variance."""
    info = read_png_info(path)
    if info["width"] != expected_width or info["height"] != expected_height:
        raise ValueError(
            f"QA sheet {path.name} dimensions {info['width']}x{info['height']} != {expected_width}x{expected_height}"
        )
    if info["bytes"] <= min_bytes:
        raise ValueError(f"QA sheet {path.name} file too small: {info['bytes']} <= {min_bytes} bytes")
    quadrant_stds = check_quadrant_variance(path, min_stddev=min_stddev)
    return {**info, "quadrant_max_std": quadrant_stds}


def verify_reference_image(path: Path, min_bytes: int = 5000) -> Dict[str, object]:
    """Validate that a dossier reference image has valid image header and non-trivial size."""
    if not path.is_file():
        raise FileNotFoundError(f"Reference image not found: {path}")
    size = path.stat().st_size
    if size <= min_bytes:
        raise ValueError(f"Reference image {path.name} too small ({size} <= {min_bytes} bytes)")
    head = path.read_bytes()[:256]
    fmt = None
    if head.startswith(PNG_SIGNATURE):
        fmt = "png"
    elif head.startswith(JPEG_SIGNATURE):
        fmt = "jpeg"
    elif len(head) >= 12 and head[:4] == WEBP_RIFF and head[8:12] == WEBP_TAG:
        fmt = "webp"
    elif b"<svg" in head.lower():
        fmt = "svg"
    if fmt is None:
        raise ValueError(f"Unrecognized image format for reference {path.name}")
    return {"file": str(path), "format": fmt, "bytes": size}
