import json
import socket
import threading
import time
import urllib.request
import webbrowser
import uvicorn

from app.main import app


def _find_running_instance(start_port: int = 8000, count: int = 50) -> int | None:
    """Return the port of an already-running MapMyPic server, if any."""
    for port in range(start_port, start_port + count):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                continue
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/openapi.json", timeout=0.5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                if data.get("info", {}).get("title") == "MapMyPic":
                    return port
        except Exception:
            continue
    return None


def _find_free_port(start_port: int = 8000) -> int:
    for port in range(start_port, start_port + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return start_port


def _open_browser(port: int):
    time.sleep(1.0)
    webbrowser.open(f"http://127.0.0.1:{port}")


if __name__ == "__main__":
    existing_port = _find_running_instance(8000)
    if existing_port is not None:
        webbrowser.open(f"http://127.0.0.1:{existing_port}")
    else:
        port = _find_free_port(8000)
        threading.Thread(target=_open_browser, args=(port,), daemon=True).start()
        uvicorn.run(app, host="127.0.0.1", port=port)
