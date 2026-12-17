from pathlib import Path
import pytest
from app.exif_service import scan_folder, write_gps_info, read_gps_info

FIXTURES_DIR = Path(__file__).parent / "fixtures"
NO_GPS_DIR = FIXTURES_DIR / "no_gps"
WITH_GPS_DIR = FIXTURES_DIR / "with_gps"


@pytest.mark.skipif(not NO_GPS_DIR.exists(), reason="no_gps fixture folder not present")
def test_real_no_gps_folder_scan_and_geotag(tmp_path: Path):
    photos = scan_folder(NO_GPS_DIR)
    assert len(photos) > 0
    assert any(not p["has_gps"] for p in photos)

    sample = Path(photos[0]["path"])
    out = tmp_path / sample.name
    write_gps_info(sample, lat=37.2939, lon=127.2025, output_path=out)
    gps = read_gps_info(out)
    assert gps is not None
    assert abs(gps["lat"] - 37.2939) < 1e-4
    assert abs(gps["lon"] - 127.2025) < 1e-4


@pytest.mark.skipif(not WITH_GPS_DIR.exists(), reason="with_gps fixture folder not present")
def test_real_with_gps_folder_scan():
    photos = scan_folder(WITH_GPS_DIR)
    assert len(photos) > 0
    assert any(p["has_gps"] for p in photos)
