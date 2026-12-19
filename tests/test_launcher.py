import socket
import threading
import uvicorn

from launcher import _find_free_port, _find_running_instance
from app.main import app


def test_find_free_port_returns_unbound_port():
    port = _find_free_port(18000)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        assert s.connect_ex(("127.0.0.1", port)) != 0


def test_find_running_instance_detects_mapmypic_server():
    port = _find_free_port(18100)
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    try:
        # Wait briefly for server startup
        for _ in range(30):
            if server.started:
                break
            import time
            time.sleep(0.1)

        found = _find_running_instance(start_port=port, count=2)
        assert found == port
    finally:
        server.should_exit = True
        thread.join(timeout=3)
