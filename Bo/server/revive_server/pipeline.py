"""
Thin wrapper around the team's pipeline in repo_tmp/stroke_capture/pipeline.

Their code is imported and called as-is; nothing in their repository is changed. Set
REVIVE_PIPELINE to point at another checkout, REVIVE_MODEL at another trained model.pt.
"""

from __future__ import annotations

import csv
import importlib
import io
import os
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from . import trace

BO = Path(__file__).resolve().parents[2]  # .../Bo
DEFAULT_PIPELINE = BO.parent / "repo_tmp" / "stroke_capture" / "pipeline"
DEFAULT_MODEL = DEFAULT_PIPELINE / "examples" / "house" / "model.pt"

PX_PER_MM = trace.PX_PER_MM  # tracing resolution (the team's rectify() uses 4; 6 keeps hatching apart)
MAX_SIDE_MM = 2000.0


def pipeline_dir() -> Path:
    return Path(os.environ.get("REVIVE_PIPELINE", DEFAULT_PIPELINE)).resolve()


def model_path() -> Path:
    return Path(os.environ.get("REVIVE_MODEL", DEFAULT_MODEL)).resolve()


def order_model_path() -> Path:
    """The team's order and direction model trained on photo-split pieces (README step 2b)."""
    default = pipeline_dir().parent / "ai" / "models" / "order_model_photo.json"
    return Path(os.environ.get("REVIVE_ORDER_MODEL", default)).resolve()


@lru_cache(maxsize=1)
def order_model():
    """(order_model module, loaded model), or None when the file is not there: then the top-left rule is used."""
    path = order_model_path()
    if not path.is_file():
        return None
    d = str(path.parents[1])  # .../stroke_capture/ai
    if d not in sys.path:
        sys.path.insert(0, d)
    om = importlib.import_module("order_model")
    return om, om.OrderModel.load(str(path))


@lru_cache(maxsize=1)
def modules():
    """Import photo_to_strokes, predict and export_robot from the team's pipeline folder."""
    d = str(pipeline_dir())
    if d not in sys.path:
        sys.path.insert(0, d)
    return (
        importlib.import_module("photo_to_strokes"),
        importlib.import_module("predict"),
        importlib.import_module("export_robot"),
    )


@lru_cache(maxsize=1)
def model():
    _, PR, _ = modules()
    return PR.load_model(str(model_path()))


def problems() -> list[str]:
    out = []
    if not pipeline_dir().is_dir():
        out.append(f"pipeline folder not found: {pipeline_dir()}")
        return out
    if not model_path().is_file():
        out.append(f"model not found: {model_path()}")
    try:
        modules()
    except Exception as e:  # noqa: BLE001 - any import failure is reported; /api/health must always answer
        out.append(f"pipeline import failed: {e}")
        return out
    if not out:
        try:
            model()
        except Exception as e:  # noqa: BLE001 - same: report, never crash the health check
            out.append(f"model could not be loaded: {e}")
        try:
            order_model()
        except Exception as e:  # noqa: BLE001 - same
            out.append(f"order model could not be loaded: {e}")
    return out


class InputError(ValueError):
    """A problem with what the user sent (shown to them as is)."""


@dataclass
class Result:
    strokes: int
    csv_model: str
    csv_path_only: str
    note: str
    sheet_mm: tuple[float, float]
    fit: str
    widths: list[float | None]  # line width measured in the photo, mm, one per CSV row (None for travel)
    order: str  # "learned" or "rule"
    tracer: str = trace.TRACER


# Phone photos can be very large; anything up to 300 megapixels is fine (it is scaled down anyway).
Image.MAX_IMAGE_PIXELS = 300_000_000
MIN_SIDE_PX = 16
SAME_SHAPE = 0.08  # photo and sheet within 8 % of each other: the photo is the sheet, edge to edge

try:  # iPhone photos (HEIC/HEIF)
    from pillow_heif import register_heif_opener

    register_heif_opener()
except ImportError:  # pragma: no cover - optional; JPEG/PNG still work
    pass


@dataclass
class Photo:
    rgb: np.ndarray  # (H, W, 3) in [0, 1]: colour is kept, so blue or red ink is found as ink
    width_mm: float
    height_mm: float
    fit: str  # "sheet" (photo = sheet) or "fitted" (photo placed on the sheet, not stretched)


def load_photo(data: bytes, width_mm: float, height_mm: float) -> Photo:
    """
    Any image -> RGB sheet in [0, 1] at the tracing resolution, upright (EXIF rotation applied).

    Never stretches the drawing. When the photo has the sheet's shape it is taken as the sheet, edge
    to edge (as before). Otherwise it is scaled to fit inside the sheet, centred on white paper.
    The sheet turns to match the photo (a landscape photo on a portrait sheet uses it landscape).
    """
    if not (10 <= width_mm <= MAX_SIDE_MM and 10 <= height_mm <= MAX_SIDE_MM):
        raise InputError(f"Sheet size must be between 10 and {MAX_SIDE_MM:.0f} mm per side.")
    try:
        img = Image.open(io.BytesIO(data))
        img.draft("RGB", (round(MAX_SIDE_MM * PX_PER_MM),) * 2)  # JPEG: decode at a smaller size, much faster
        img = ImageOps.exif_transpose(img)
        if img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info):
            # transparent background = paper, not black
            rgba = img.convert("RGBA")
            paper = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            img = Image.alpha_composite(paper, rgba)
        img = img.convert("RGB")
    except Image.DecompressionBombError as e:
        raise InputError("The image is too large (over 300 megapixels).") from e
    except Exception as e:
        raise InputError("The file is not an image the server can read (JPG, PNG, HEIC, WebP, TIFF, BMP, GIF).") from e
    w, h = img.size
    if min(w, h) < MIN_SIDE_PX:
        raise InputError(f"The image is too small ({w}×{h} px) to trace a drawing.")

    # turn the sheet to the photo's orientation
    if (w > h) != (width_mm > height_mm) and abs(w / h - 1) > SAME_SHAPE and width_mm != height_mm:
        width_mm, height_mm = height_mm, width_mm

    ppm = trace.trace_px_per_mm(width_mm, height_mm)
    W, H = max(1, round(width_mm * ppm)), max(1, round(height_mm * ppm))
    if abs((w / h) / (width_mm / height_mm) - 1) <= SAME_SHAPE:
        sheet, fit = img.resize((W, H), Image.Resampling.LANCZOS), "sheet"
    else:
        s = min(W / w, H / h)
        pw, ph = max(1, round(w * s)), max(1, round(h * s))
        sheet = Image.new("RGB", (W, H), (255, 255, 255))
        sheet.paste(img.resize((pw, ph), Image.Resampling.LANCZOS), ((W - pw) // 2, (H - ph) // 2))
        fit = "fitted"
    return Photo(np.asarray(sheet, dtype=np.float32) / 255.0, width_mm, height_mm, fit)


def rows_to_csv(E, rows) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["stroke", "i", "kind", "x", "y", "z", "nx", "ny", "nz", "speed_mm_s", "t_s"])
    for r in rows:  # same rounding as export_robot.write_csv
        w.writerow([r[0], r[1], r[2]] + [("" if v is None else round(float(v), 4)) for v in r[3:]])
    return buf.getvalue()


def process(data: bytes, width_mm: float, height_mm: float) -> Result:
    P, PR, E = modules()
    photo = load_photo(data, width_mm, height_mm)
    width_mm, height_mm = photo.width_mm, photo.height_mm
    strokes, _mask = trace.photo_to_strokes(photo.rgb, width_mm, height_mm, P)
    if not strokes:
        raise InputError("No strokes were found. Use dark ink on white paper and an evenly lit photo.")
    om = order_model()
    if om is not None:
        strokes = om[0].apply(strokes, om[1])  # next stroke and its direction; flips width_mm with the points
    m, ym, ys = model()
    a = PR.apply_path_only(strokes)
    b = PR.apply_model(strokes, m, ym, ys)
    rows_b = E.robot_rows(b)
    return Result(
        strokes=len(strokes),
        csv_model=rows_to_csv(E, rows_b),
        csv_path_only=rows_to_csv(E, E.robot_rows(a)),
        note=(
            "Order and direction from the team's learned order model (trained on photo pieces)"
            if om is not None
            else "Order and direction follow the pipeline's top-left rule"
        )
        + "; manner from the LSTM model; line width measured in the photo.",
        sheet_mm=(width_mm, height_mm),
        fit=photo.fit,
        widths=row_widths(b, rows_b),
        order="learned" if om is not None else "rule",
    )


def row_widths(strokes, rows) -> list[float | None]:
    """The photo's line width for every robot row: draw row (k, i) = point i of the k-th stroke in order."""
    ordered = sorted(strokes, key=lambda s: s.get("order", 0))  # same order robot_rows uses
    out: list[float | None] = []
    for r in rows:
        if r[2] != "draw":
            out.append(None)
            continue
        w = ordered[r[0]].get("width_mm")
        out.append(round(float(w[r[1]]), 2) if w is not None and r[1] < len(w) else None)
    return out
