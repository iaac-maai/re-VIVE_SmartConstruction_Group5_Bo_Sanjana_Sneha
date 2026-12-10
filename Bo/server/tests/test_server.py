import csv
import io

from fastapi.testclient import TestClient

from revive_server import pipeline
from revive_server.main import app

client = TestClient(app)
HOUSE = pipeline.DEFAULT_PIPELINE / "examples" / "house" / "house.png"  # the team's own example, 190 x 190 mm


def test_health_is_ok():
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"], body["problems"]
    assert body["tracer"] == "detail-2"


def test_process_house_photo_gives_valid_robot_csv():
    with open(HOUSE, "rb") as f:
        r = client.post(
            "/api/process", files={"image": ("house.png", f, "image/png")}, data={"width_mm": "190", "height_mm": "190"}
        )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["strokes"] > 0
    assert body["tracer"] == "detail-2"
    for key in ("csv_model", "csv_path_only"):
        rows = list(csv.reader(io.StringIO(body[key])))
        assert rows[0] == ["stroke", "i", "kind", "x", "y", "z", "nx", "ny", "nz", "speed_mm_s", "t_s"]
        kinds = {r[2] for r in rows[1:]}
        assert kinds == {"draw", "travel"}
        for r in rows[1:]:
            if r[2] == "draw":
                assert -3.0 <= float(r[5]) <= -0.5  # pressed into the board, within limits
                assert 0.0 <= float(r[3]) <= 190 and 0.0 <= float(r[4]) <= 190
                assert r[10] != ""


def post(img_bytes, name, ctype, w, h):
    return client.post(
        "/api/process", files={"image": (name, img_bytes, ctype)}, data={"width_mm": str(w), "height_mm": str(h)}
    )


def house(mode="L", size=None, transparent=False):
    from PIL import Image

    img = Image.open(HOUSE).convert("L")
    if size:
        img = img.resize(size)
    if transparent:  # ink only, the paper is transparent
        a = img.point(lambda v: 255 - v)
        img = Image.merge("LA", (img.point(lambda v: 0), a))
    elif mode != "L":
        img = img.convert(mode)
    return img


def png(img):
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def draw_xy(body):
    rows = list(csv.reader(io.StringIO(body["csv_model"])))[1:]
    return [(float(r[3]), float(r[4])) for r in rows if r[2] == "draw"]


def test_other_shape_is_fitted_on_the_sheet_not_stretched():
    # the square house on A4 portrait: fitted 210 x 210 mm, centred vertically on 297 mm
    r = post(HOUSE.read_bytes(), "house.png", "image/png", 210, 297)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["fit"] == "fitted" and body["sheet_mm"] == [210, 297]
    xy = draw_xy(body)
    assert all(0 <= x <= 210 and (297 - 210) / 2 - 1 <= y <= (297 + 210) / 2 + 1 for x, y in xy)


def test_landscape_photo_turns_the_sheet():
    from PIL import Image

    img = house()
    wide = Image.new("L", (img.width * 2, img.height), 255)
    wide.paste(img, (img.width // 2, 0))
    r = post(png(wide), "wide.png", "image/png", 210, 297)
    assert r.status_code == 200, r.text
    assert r.json()["sheet_mm"] == [297, 210]


def test_any_pixel_size_works():
    for size in [(64, 64), (3000, 3000)]:
        r = post(png(house(size=size)), "h.png", "image/png", 190, 190)
        assert r.status_code == 200, (size, r.text)
        assert r.json()["strokes"] > 0


def test_transparent_png_is_ink_on_white():
    r = post(png(house(transparent=True)), "t.png", "image/png", 190, 190)
    assert r.status_code == 200, r.text
    assert 0 < r.json()["strokes"] < 60  # a black page would give nothing or noise


def test_jpeg_rgb_and_missing_content_type():
    buf = io.BytesIO()
    house("RGB").save(buf, "JPEG", quality=92)
    r = post(buf.getvalue(), "photo", "application/octet-stream", 190, 190)
    assert r.status_code == 200, r.text


def test_heic_is_read():
    import pytest

    pillow_heif = pytest.importorskip("pillow_heif")
    buf = io.BytesIO()
    try:
        pillow_heif.from_pillow(house("RGB")).save(buf, quality=90)
    except Exception:  # noqa: BLE001 - no HEIF encoder on this machine: reading is still tested elsewhere
        pytest.skip("no HEIF encoder")
    r = post(buf.getvalue(), "IMG_0001.HEIC", "image/heic", 190, 190)
    assert r.status_code == 200, r.text


def test_tiny_image_is_refused_clearly():
    from PIL import Image

    r = post(png(Image.new("L", (8, 8), 255)), "x.png", "image/png", 100, 100)
    assert r.status_code == 422
    assert "too small" in r.json()["detail"]


def test_non_image_is_refused():
    r = client.post(
        "/api/process", files={"image": ("x.txt", b"hello", "text/plain")}, data={"width_mm": "100", "height_mm": "100"}
    )
    assert r.status_code == 415


def test_blank_sheet_reports_no_strokes():
    from PIL import Image

    buf = io.BytesIO()
    Image.new("L", (400, 400), 255).save(buf, "PNG")
    r = client.post(
        "/api/process",
        files={"image": ("blank.png", buf.getvalue(), "image/png")},
        data={"width_mm": "100", "height_mm": "100"},
    )
    assert r.status_code == 422
    assert "No strokes" in r.json()["detail"]


def test_learned_order_and_photo_widths_line_up_with_the_robot_rows():
    with open(HOUSE, "rb") as f:
        r = client.post(
            "/api/process", files={"image": ("house.png", f, "image/png")}, data={"width_mm": "190", "height_mm": "190"}
        )
    body = r.json()
    assert body["order"] == "learned"
    rows = list(csv.reader(io.StringIO(body["csv_model"])))[1:]
    assert len(body["widths"]) == len(rows)
    for row, w in zip(rows, body["widths"], strict=True):
        if row[2] == "draw":
            assert w is not None and 0.1 < w < 10  # mm, measured in the photo
        else:
            assert w is None
