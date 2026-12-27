import socket
import threading

from app.main import create_server
from launcher import _find_free_port, _find_running_instance


def test_find_free_port_returns_unbound_port():
    port = _find_free_port(18000)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.05)
        assert s.connect_ex(("127.0.0.1", port)) != 0


def test_find_running_instance_detects_mapmypic_server():
    server = create_server("127.0.0.1", 0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        found = _find_running_instance(start_port=port, count=2)
        assert found == port
    finally:
        server.shutdown()
        server.server_close()
