import json
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pytest
from PIL import Image

from app.exif_service import read_gps_info
from app.main import create_server


@pytest.fixture()
def server_url():
    server = create_server("127.0.0.1", 0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()


def _create_dummy_jpeg(path: Path) -> Path:
    img = Image.new("RGB", (32, 32), color=(200, 100, 50))
    img.save(path, format="JPEG")
    return path


def _get_json(url: str):
    try:
        with urllib.request.urlopen(url, timeout=3) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


def _post_json(url: str, payload: dict):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=3) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


def test_list_photos_returns_jpegs(server_url: str, tmp_path: Path):
    _create_dummy_jpeg(tmp_path / "photo1.jpg")
    (tmp_path / "ignore.txt").write_text("hi", encoding="utf-8")

    query = urllib.parse.urlencode({"folder": str(tmp_path)})
    status, data = _get_json(f"{server_url}/api/photos?{query}")
    assert status == 200
    assert len(data["photos"]) == 1
    assert data["photos"][0]["name"] == "photo1.jpg"
    assert data["photos"][0]["has_gps"] is False


def test_list_photos_invalid_folder_returns_400(server_url: str, tmp_path: Path):
    query = urllib.parse.urlencode({"folder": str(tmp_path / "missing")})
    status, _ = _get_json(f"{server_url}/api/photos?{query}")
    assert status == 400


def test_geotag_writes_to_output_folder_by_default(server_url: str, tmp_path: Path):
    img_path = _create_dummy_jpeg(tmp_path / "trip.jpg")

    status, body = _post_json(
        f"{server_url}/api/geotag",
        {
            "files": [str(img_path)],
            "lat": 37.5796,
            "lon": 126.9770,
            "overwrite": False,
        },
    )
    assert status == 200
    assert len(body["updated"]) == 1

    out_path = tmp_path / "output" / "trip.jpg"
    assert out_path.exists()
    assert read_gps_info(img_path) is None
    gps = read_gps_info(out_path)
    assert gps is not None
    assert abs(gps["lat"] - 37.5796) < 1e-4
