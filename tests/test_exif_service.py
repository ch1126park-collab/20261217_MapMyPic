from pathlib import Path
from PIL import Image
import pytest

from app.exif_service import decimal_to_dms, read_gps_info, write_gps_info, scan_folder


def _create_dummy_jpeg(path: Path) -> Path:
    img = Image.new("RGB", (64, 64), color=(120, 180, 200))
    img.save(path, format="JPEG")
    return path


def test_decimal_to_dms_positive_and_negative():
    # 37.5665 -> 37 deg, 33 min, 59.4 sec
    dms_lat = decimal_to_dms(37.5665)
    assert dms_lat[0] == (37, 1)
    assert dms_lat[1] == (33, 1)
    assert abs(dms_lat[2][0] / dms_lat[2][1] - 59.4) < 0.01

    # Negative value uses absolute magnitude
    dms_neg = decimal_to_dms(-122.4194)
    assert dms_neg[0] == (122, 1)
    assert dms_neg[1] == (25, 1)


def test_read_and_write_gps_on_jpeg_without_exif(tmp_path: Path):
    src = _create_dummy_jpeg(tmp_path / "no_gps.jpg")
    assert read_gps_info(src) is None

    out = tmp_path / "output" / "no_gps.jpg"
    write_gps_info(src, lat=37.5796, lon=126.9770, output_path=out)

    gps = read_gps_info(out)
    assert gps is not None
    assert gps["source"] == "mapmypic"
    assert abs(gps["lat"] - 37.5796) < 1e-4
    assert abs(gps["lon"] - 126.9770) < 1e-4


def test_write_gps_southern_and_western_hemisphere(tmp_path: Path):
    src = _create_dummy_jpeg(tmp_path / "south_west.jpg")
    out = tmp_path / "south_west_out.jpg"
    write_gps_info(src, lat=-33.8688, lon=-70.6693, output_path=out)

    gps = read_gps_info(out)
    assert gps is not None
    assert abs(gps["lat"] - (-33.8688)) < 1e-4
    assert abs(gps["lon"] - (-70.6693)) < 1e-4


def test_scan_folder_filters_jpegs_and_reports_gps(tmp_path: Path):
    no_gps = _create_dummy_jpeg(tmp_path / "a.jpg")
    with_gps = _create_dummy_jpeg(tmp_path / "b.jpeg")
    write_gps_info(with_gps, lat=35.6762, lon=139.6503, output_path=with_gps)
    (tmp_path / "notes.txt").write_text("not an image", encoding="utf-8")

    results = scan_folder(tmp_path)
    names = [r["name"] for r in results]
    assert names == ["a.jpg", "b.jpeg"]
    assert results[0]["has_gps"] is False
    assert results[1]["has_gps"] is True
    assert abs(results[1]["gps"]["lat"] - 35.6762) < 1e-4


def test_scan_folder_recursive_option(tmp_path: Path):
    sub = tmp_path / "sub"
    sub.mkdir()
    _create_dummy_jpeg(tmp_path / "root.jpg")
    _create_dummy_jpeg(sub / "nested.jpg")

    flat = scan_folder(tmp_path, recursive=False)
    assert [r["name"] for r in flat] == ["root.jpg"]

    deep = scan_folder(tmp_path, recursive=True)
    assert sorted(r["name"] for r in deep) == ["nested.jpg", "root.jpg"]


def test_clear_gps_info(tmp_path: Path):
    from app.exif_service import clear_gps_info

    src = _create_dummy_jpeg(tmp_path / "tagged.jpg")
    write_gps_info(src, lat=37.5665, lon=126.9780, output_path=src)
    assert read_gps_info(src) is not None

    clear_gps_info(src, output_path=src)
    assert read_gps_info(src) is None
