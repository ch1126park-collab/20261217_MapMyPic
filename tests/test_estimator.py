from pathlib import Path
from PIL import Image

from app.estimator import estimate_photos, extract_place_from_folder
from app.exif_service import read_gps_info, write_gps_info


def _create_dummy_jpeg(path: Path) -> Path:
    img = Image.new("RGB", (32, 32), color=(100, 150, 200))
    img.save(path, format="JPEG")
    return path


def test_extract_place_from_folder_strips_dates():
    assert extract_place_from_folder("20190929_에버랜드") == "에버랜드"
    assert extract_place_from_folder("2025.11_제주도_가족여행") == "제주도 가족여행"
    assert extract_place_from_folder("2018-12-09_재현돌잔치") == "재현돌잔치"
    assert extract_place_from_folder("2026.11") == ""
    assert extract_place_from_folder(".picasaoriginals") == ""
    assert extract_place_from_folder("output") == ""


def test_write_and_read_estimated_gps_with_confidence(tmp_path: Path):
    src = _create_dummy_jpeg(tmp_path / "est.jpg")
    out = tmp_path / "est_out.jpg"
    write_gps_info(src, lat=37.2939, lon=127.2025, output_path=out, source="estimated", confidence="high")

    gps = read_gps_info(out)
    assert gps is not None
    assert gps["source"] == "estimated"
    assert gps["confidence"] == "high"
    assert abs(gps["lat"] - 37.2939) < 1e-4


def test_estimate_photos_interpolates_nearby_time_high_confidence():
    photos = [
        {"name": "p1.jpg", "path": "C:/trip/p1.jpg", "has_gps": True, "gps": {"lat": 37.50, "lon": 127.00}, "taken_at": "2026:12:01 10:00:00"},
        {"name": "p2.jpg", "path": "C:/trip/p2.jpg", "has_gps": False, "gps": None, "taken_at": "2026:12:01 10:10:00"},
        {"name": "p3.jpg", "path": "C:/trip/p3.jpg", "has_gps": True, "gps": {"lat": 37.52, "lon": 127.02}, "taken_at": "2026:12:01 10:20:00"},
    ]
    results = estimate_photos(photos, target_paths=["C:/trip/p2.jpg"], geocode_fn=lambda q: None)
    assert len(results) == 1
    r = results[0]
    assert r["confidence"] == "high"
    assert abs(r["lat"] - 37.51) < 1e-4
    assert abs(r["lon"] - 127.01) < 1e-4


def test_estimate_photos_falls_back_to_single_neighbor_medium():
    photos = [
        {"name": "p1.jpg", "path": "C:/trip/p1.jpg", "has_gps": True, "gps": {"lat": 37.55, "lon": 126.97}, "taken_at": "2026:12:01 10:00:00"},
        {"name": "p2.jpg", "path": "C:/trip/p2.jpg", "has_gps": False, "gps": None, "taken_at": "2026:12:01 10:15:00"},
    ]
    results = estimate_photos(photos, target_paths=["C:/trip/p2.jpg"], geocode_fn=lambda q: None)
    assert len(results) == 1
    assert results[0]["confidence"] == "medium"
    assert abs(results[0]["lat"] - 37.55) < 1e-4


def test_estimate_photos_falls_back_to_folder_name():
    photos = [
        {"name": "a.jpg", "path": "E:/photos/20190929_에버랜드/a.jpg", "has_gps": False, "gps": None, "taken_at": "2019:09:29 14:00:00"},
    ]
    fake_geo = lambda q: (37.2939, 127.2025, "에버랜드") if "에버랜드" in q else None
    results = estimate_photos(photos, target_paths=[photos[0]["path"]], geocode_fn=fake_geo)
    assert len(results) == 1
    assert results[0]["confidence"] == "medium"
    assert abs(results[0]["lat"] - 37.2939) < 1e-4
    assert "에버랜드" in results[0]["reason"]
