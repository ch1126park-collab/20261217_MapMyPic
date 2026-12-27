import io
import json
import mimetypes
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from PIL import Image, ImageOps

from app.estimator import estimate_photos
from app.exif_service import clear_gps_info, scan_folder, write_gps_info


def _get_static_dir() -> Path:
    if hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "app" / "static"
    return Path(__file__).parent / "static"


STATIC_DIR = _get_static_dir()


def _pick_folder_dialog(current: str = "") -> str:
    """Open a native Windows FOS_PICKFOLDERS dialog via STA PowerShell."""
    init_dir = str(Path(current)) if current and Path(current).is_dir() else str(Path.cwd())
    escaped_dir = init_dir.replace("'", "''")

    ps_script = f"""
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$initDir = '{escaped_dir}'
$code = @'
using System;
using System.IO;
using System.Runtime.InteropServices;
public class FolderPicker {{
    [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
    static extern int SHCreateItemFromParsingName(string pszPath, IntPtr pbc, ref Guid riid, out IShellItem ppv);
    [ComImport, Guid("DC1C5A9C-E88A-4dde-A5A1-60F82A20AEF7")] class FileOpenDialog {{}}
    [ComImport, Guid("42f85136-db7e-439c-85f1-e4075d135fc8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IFileDialog {{
        [PreserveSig] int Show(IntPtr parent);
        void SetFileTypes(); void SetFileTypeIndex(); void GetFileTypeIndex(); void Advise(); void Unadvise();
        void SetOptions(uint fos); void GetOptions(out uint fos);
        void SetDefaultFolder(IShellItem psi);
        void SetFolder(IShellItem psi);
        void GetFolder(); void GetCurrentSelection();
        void SetFileName([MarshalAs(UnmanagedType.LPWStr)] string pszName);
        void GetFileName();
        void SetTitle([MarshalAs(UnmanagedType.LPWStr)] string pszTitle);
        void SetOkButtonLabel(); void SetFileNameLabel();
        void GetResult(out IShellItem ppsi);
    }}
    [ComImport, Guid("43826d1e-e718-42ee-bc55-a1e261c37bfe"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IShellItem {{
        void BindToHandler(); void GetParent();
        void GetDisplayName(uint sigdnName, [MarshalAs(UnmanagedType.LPWStr)] out string ppszName);
    }}
    public static string Pick(string initialDir) {{
        var dlg = (IFileDialog)new FileOpenDialog();
        uint opts; dlg.GetOptions(out opts);
        dlg.SetOptions(opts | 0x20 | 0x40);
        dlg.SetTitle("사진 폴더 선택");
        if (!string.IsNullOrEmpty(initialDir) && Directory.Exists(initialDir)) {{
            Guid iid = new Guid("43826d1e-e718-42ee-bc55-a1e261c37bfe");
            IShellItem folderItem;
            if (SHCreateItemFromParsingName(initialDir, IntPtr.Zero, ref iid, out folderItem) == 0) {{
                dlg.SetFolder(folderItem);
                dlg.SetFileName(Path.GetFileName(initialDir.TrimEnd('\\\\', '/')));
            }}
        }}
        if (dlg.Show(IntPtr.Zero) == 0) {{
            IShellItem item; dlg.GetResult(out item);
            string path; item.GetDisplayName(0x80058000, out path);
            return path;
        }}
        return "";
    }}
}}
'@
Add-Type -TypeDefinition $code -Language CSharp
[FolderPicker]::Pick($initDir)
"""
    res = subprocess.run(
        ["powershell", "-NoProfile", "-STA", "-Command", ps_script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
    )
    return res.stdout.strip()


class MapMyPicHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args):
        # Keep console output quiet and fast.
        pass

    def _send_json(self, payload: dict, status: int = 200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(self, data: bytes, content_type: str, status: int = 200, cache: str | None = None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if cache:
            self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def do_GET(self):
        parsed = urlparse(self.path)
        route = parsed.path
        qs = parse_qs(parsed.query)

        if route == "/":
            index_file = STATIC_DIR / "index.html"
            if not index_file.exists():
                self._send_bytes(b"<h1>MapMyPic</h1><p>UI not built yet.</p>", "text/html; charset=utf-8")
                return
            self._send_bytes(index_file.read_bytes(), "text/html; charset=utf-8")
            return

        if route == "/favicon.ico":
            icon_file = STATIC_DIR / "app.ico"
            if not icon_file.exists():
                self._send_json({"detail": "Not found"}, status=404)
                return
            self._send_bytes(icon_file.read_bytes(), "image/x-icon")
            return

        if route == "/api/health":
            self._send_json({"app": "MapMyPic"})
            return

        if route == "/api/pick-folder":
            current = qs.get("current", [""])[0]
            self._send_json({"folder": _pick_folder_dialog(current)})
            return

        if route == "/api/photos":
            folder = qs.get("folder", [""])[0]
            recursive = qs.get("recursive", ["false"])[0].lower() == "true"
            folder_path = Path(folder)
            if not folder or not folder_path.exists() or not folder_path.is_dir():
                self._send_json({"detail": "유효한 폴더 경로가 아닙니다."}, status=400)
                return
            self._send_json({"folder": str(folder_path), "photos": scan_folder(folder_path, recursive=recursive)})
            return

        if route == "/api/photo-file":
            path_str = qs.get("path", [""])[0]
            file_path = Path(path_str)
            if not path_str or not file_path.exists() or not file_path.is_file():
                self._send_json({"detail": "파일을 찾을 수 없습니다."}, status=404)
                return
            mime, _ = mimetypes.guess_type(str(file_path))
            self._send_bytes(file_path.read_bytes(), mime or "application/octet-stream")
            return

        if route == "/api/thumb":
            path_str = qs.get("path", [""])[0]
            try:
                size = int(qs.get("size", ["180"])[0])
            except ValueError:
                size = 180
            size = max(48, min(400, size))
            file_path = Path(path_str)
            if not path_str or not file_path.exists() or not file_path.is_file():
                self._send_json({"detail": "파일을 찾을 수 없습니다."}, status=404)
                return
            try:
                with Image.open(file_path) as img:
                    img = ImageOps.exif_transpose(img)
                    img.thumbnail((size, size))
                    buf = io.BytesIO()
                    img.convert("RGB").save(buf, format="JPEG", quality=80)
            except Exception:
                self._send_json({"detail": "썸네일을 생성할 수 없습니다."}, status=404)
                return
            self._send_bytes(buf.getvalue(), "image/jpeg", cache="public, max-age=3600")
            return

        self._send_json({"detail": "Not found"}, status=404)

    def do_POST(self):
        parsed = urlparse(self.path)
        route = parsed.path

        try:
            req = self._read_json()
        except Exception:
            self._send_json({"detail": "잘못된 JSON 요청입니다."}, status=400)
            return

        if route == "/api/estimate":
            folder = str(req.get("folder") or "")
            recursive = bool(req.get("recursive", False))
            target_files = req.get("files") or None
            folder_path = Path(folder)
            if not folder or not folder_path.exists() or not folder_path.is_dir():
                self._send_json({"detail": "유효한 폴더 경로가 아닙니다."}, status=400)
                return
            photos = scan_folder(folder_path, recursive=recursive)
            estimates = estimate_photos(photos, target_paths=target_files)
            self._send_json({"estimates": estimates, "count": len(estimates)})
            return

        if route == "/api/geotag":
            files = req.get("files") or []
            if not files:
                self._send_json({"detail": "선택된 파일이 없습니다."}, status=400)
                return
            lat = float(req.get("lat", 0.0))
            lon = float(req.get("lon", 0.0))
            overwrite = bool(req.get("overwrite", False))
            source = str(req.get("source") or "mapmypic")
            confidence = req.get("confidence")
            updated = []
            for file_str in files:
                src = Path(file_str)
                if not src.exists() or not src.is_file():
                    continue
                out = src if overwrite else src.parent / "output" / src.name
                try:
                    write_gps_info(
                        src,
                        lat=lat,
                        lon=lon,
                        output_path=out,
                        source=source,
                        confidence=str(confidence) if confidence else None,
                    )
                    updated.append(str(out))
                except Exception:
                    continue
            self._send_json({"updated": updated, "count": len(updated)})
            return

        if route == "/api/clear-gps":
            files = req.get("files") or []
            if not files:
                self._send_json({"detail": "선택된 파일이 없습니다."}, status=400)
                return
            overwrite = bool(req.get("overwrite", False))
            cleared = []
            for file_str in files:
                src = Path(file_str)
                if not src.exists() or not src.is_file():
                    continue
                out = src if overwrite else src.parent / "output" / src.name
                clear_gps_info(src, output_path=out)
                cleared.append(str(out))
            self._send_json({"cleared": cleared, "count": len(cleared)})
            return

        if route == "/api/shutdown":
            def _exit():
                time.sleep(0.3)
                os._exit(0)

            threading.Thread(target=_exit, daemon=True).start()
            self._send_json({"status": "shutting_down"})
            return

        self._send_json({"detail": "Not found"}, status=404)


def create_server(host: str = "127.0.0.1", port: int = 8000) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), MapMyPicHandler)
