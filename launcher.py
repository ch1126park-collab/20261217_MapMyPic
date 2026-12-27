import json
import socket
import threading
import time
import urllib.request
import webbrowser

from app.main import create_server


def _find_running_instance(start_port: int = 8000, count: int = 10) -> int | None:
    """Return the port of an already-running MapMyPic server, if any."""
    for port in range(start_port, start_port + count):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.05)
            if s.connect_ex(("127.0.0.1", port)) != 0:
                continue
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=0.3) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                if data.get("app") == "MapMyPic":
                    return port
        except Exception:
            continue
    return None


def _find_free_port(start_port: int = 8000, count: int = 50) -> int:
    for port in range(start_port, start_port + count):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.05)
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return start_port


def _open_browser(port: int):
    time.sleep(0.3)
    webbrowser.open(f"http://127.0.0.1:{port}")


if __name__ == "__main__":
    print("MapMyPic 시작 중...")
    existing_port = _find_running_instance(8000)
    if existing_port is not None:
        url = f"http://127.0.0.1:{existing_port}"
        print(f"이미 실행 중인 MapMyPic을 엽니다: {url}")
        webbrowser.open(url)
    else:
        port = _find_free_port(8000)
        server = create_server("127.0.0.1", port)
        print(f"MapMyPic 실행 중: http://127.0.0.1:{port} (이 창을 닫으면 종료됩니다)")
        threading.Thread(target=_open_browser, args=(port,), daemon=True).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
