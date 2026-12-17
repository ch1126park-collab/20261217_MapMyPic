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


@app.get("/api/pick-folder")
def pick_folder():
    """Open a modern Windows Explorer folder selection dialog via STA PowerShell."""
    import subprocess

    ps_script = (
        "Add-Type -AssemblyName System.Windows.Forms; "
        "$d = New-Object System.Windows.Forms.OpenFileDialog; "
        "$d.Title = '사진 폴더 선택'; "
        "$d.ValidateNames = $false; "
        "$d.CheckFileExists = $false; "
        "$d.CheckPathExists = $true; "
        "$d.FileName = '폴더 선택'; "
        "if ($d.ShowDialog((New-Object System.Windows.Forms.Form -Property @{TopMost=$true})) -eq 'OK') { "
        "Write-Output ([System.IO.Path]::GetDirectoryName($d.FileName)) }"
    )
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
    with Image.open(file_path) as img:
        img = ImageOps.exif_transpose(img)
        img.thumbnail((size, size))
        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=80)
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
        write_gps_info(src, lat=req.lat, lon=req.lon, output_path=out)
        updated.append(str(out))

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
