import io
import os
import sys
import threading
import time
from pathlib import Path
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse, Response
from PIL import Image, ImageOps
from pydantic import BaseModel

from app.exif_service import scan_folder, write_gps_info, clear_gps_info

app = FastAPI(title="MapMyPic")


def _get_static_dir() -> Path:
    if hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "app" / "static"
    return Path(__file__).parent / "static"


STATIC_DIR = _get_static_dir()


class GeotagRequest(BaseModel):
    files: list[str]
    lat: float
    lon: float
    overwrite: bool = False


class ClearGpsRequest(BaseModel):
    files: list[str]
    overwrite: bool = False


@app.get("/", response_class=HTMLResponse)
def index():
    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        return HTMLResponse("<h1>MapMyPic</h1><p>UI not built yet.</p>")
    return HTMLResponse(index_file.read_text(encoding="utf-8"))


@app.get("/favicon.ico")
def favicon():
    icon_file = STATIC_DIR / "app.ico"
    if not icon_file.exists():
        raise HTTPException(status_code=404)
    return FileResponse(icon_file, media_type="image/x-icon")


@app.get("/api/pick-folder")
def pick_folder(current: str = Query("", description="Initial folder path")):
    """Open a native Windows FOS_PICKFOLDERS dialog via STA PowerShell."""
    import subprocess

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
    selected = res.stdout.strip()
    return {"folder": selected}


@app.get("/api/photos")
def list_photos(
    folder: str = Query(..., description="Local folder path"),
    recursive: bool = Query(False, description="Include subfolders"),
):
    folder_path = Path(folder)
    if not folder_path.exists() or not folder_path.is_dir():
        raise HTTPException(status_code=400, detail="유효한 폴더 경로가 아닙니다.")
    return {"folder": str(folder_path), "photos": scan_folder(folder_path, recursive=recursive)}


@app.get("/api/photo-file")
def get_photo_file(path: str = Query(...)):
    file_path = Path(path)
    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(status_code=404, detail="파일을 찾을 수 없습니다.")
    return FileResponse(file_path)


@app.get("/api/thumb")
def get_photo_thumb(path: str = Query(...), size: int = Query(180, ge=48, le=400)):
    file_path = Path(path)
    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(status_code=404, detail="파일을 찾을 수 없습니다.")
    try:
        with Image.open(file_path) as img:
            img = ImageOps.exif_transpose(img)
            img.thumbnail((size, size))
            buf = io.BytesIO()
            img.convert("RGB").save(buf, format="JPEG", quality=80)
    except Exception:
        raise HTTPException(status_code=404, detail="썸네일을 생성할 수 없습니다.")
    return Response(
        content=buf.getvalue(),
        media_type="image/jpeg",
        headers={"Cache-Control": "public, max-age=3600"},
    )


@app.post("/api/geotag")
def geotag_photos(req: GeotagRequest):
    if not req.files:
        raise HTTPException(status_code=400, detail="선택된 파일이 없습니다.")

    updated = []
    for file_str in req.files:
        src = Path(file_str)
        if not src.exists() or not src.is_file():
            continue
        out = src if req.overwrite else src.parent / "output" / src.name
        try:
            write_gps_info(src, lat=req.lat, lon=req.lon, output_path=out)
            updated.append(str(out))
        except Exception:
            continue

    return {"updated": updated, "count": len(updated)}


@app.post("/api/clear-gps")
def clear_gps_photos(req: ClearGpsRequest):
    if not req.files:
        raise HTTPException(status_code=400, detail="선택된 파일이 없습니다.")

    cleared = []
    for file_str in req.files:
        src = Path(file_str)
        if not src.exists() or not src.is_file():
            continue
        out = src if req.overwrite else src.parent / "output" / src.name
        clear_gps_info(src, output_path=out)
        cleared.append(str(out))

    return {"cleared": cleared, "count": len(cleared)}


@app.post("/api/shutdown")
def shutdown_server():
    """Terminate the local server when the browser tab is closed."""
    def _exit():
        time.sleep(0.3)
        os._exit(0)

    threading.Thread(target=_exit, daemon=True).start()
    return {"status": "shutting_down"}
