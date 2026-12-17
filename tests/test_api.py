from pathlib import Path
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from app.exif_service import read_gps_info


client = TestClient(app)


def _create_dummy_jpeg(path: Path) -> Path:
    img = Image.new("RGB", (32, 32), color=(200, 100, 50))
    img.save(path, format="JPEG")
    return path


def test_list_photos_returns_jpegs(tmp_path: Path):
    _create_dummy_jpeg(tmp_path / "photo1.jpg")
    (tmp_path / "ignore.txt").write_text("hi", encoding="utf-8")

    resp = client.get("/api/photos", params={"folder": str(tmp_path)})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["photos"]) == 1
    assert data["photos"][0]["name"] == "photo1.jpg"
    assert data["photos"][0]["has_gps"] is False


def test_list_photos_invalid_folder_returns_400(tmp_path: Path):
    resp = client.get("/api/photos", params={"folder": str(tmp_path / "missing")})
    assert resp.status_code == 400


def test_geotag_writes_to_output_folder_by_default(tmp_path: Path):
    img_path = _create_dummy_jpeg(tmp_path / "trip.jpg")

    resp = client.post(
        "/api/geotag",
        json={
            "files": [str(img_path)],
            "lat": 37.5796,
            "lon": 126.9770,
            "overwrite": False,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["updated"]) == 1

    out_path = tmp_path / "output" / "trip.jpg"
    assert out_path.exists()
    assert read_gps_info(img_path) is None
    gps = read_gps_info(out_path)
    assert gps is not None
    assert abs(gps["lat"] - 37.5796) < 1e-4
