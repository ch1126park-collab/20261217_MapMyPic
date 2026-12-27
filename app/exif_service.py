from pathlib import Path
import shutil
import piexif
from PIL import Image

SUPPORTED_EXTENSIONS = {".jpg", ".jpeg"}


def decimal_to_dms(value: float) -> tuple[tuple[int, int], tuple[int, int], tuple[int, int]]:
    """Convert decimal degrees to EXIF DMS rational tuples."""
    abs_val = abs(value)
    degrees = int(abs_val)
    minutes_float = (abs_val - degrees) * 60
    minutes = int(minutes_float)
    seconds = round((minutes_float - minutes) * 60 * 100)
    return ((degrees, 1), (minutes, 1), (seconds, 100))


def _dms_to_decimal(dms: tuple, ref: bytes | str) -> float:
    deg = dms[0][0] / dms[0][1]
    minute = dms[1][0] / dms[1][1]
    sec = dms[2][0] / dms[2][1]
    decimal = deg + minute / 60.0 + sec / 3600.0
    ref_str = ref.decode("ascii", errors="ignore") if isinstance(ref, bytes) else str(ref)
    if ref_str in ("S", "W"):
        decimal = -decimal
    return decimal


def read_gps_info(image_path: Path) -> dict | None:
    """Read GPS latitude/longitude from a JPEG file, or return None if absent."""
    try:
        exif_dict = piexif.load(str(image_path))
    except Exception:
        return None

    gps = exif_dict.get("GPS", {})
    if (
        piexif.GPSIFD.GPSLatitude not in gps
        or piexif.GPSIFD.GPSLongitude not in gps
        or piexif.GPSIFD.GPSLatitudeRef not in gps
        or piexif.GPSIFD.GPSLongitudeRef not in gps
    ):
        return None

    lat = _dms_to_decimal(gps[piexif.GPSIFD.GPSLatitude], gps[piexif.GPSIFD.GPSLatitudeRef])
    lon = _dms_to_decimal(gps[piexif.GPSIFD.GPSLongitude], gps[piexif.GPSIFD.GPSLongitudeRef])
    method = gps.get(piexif.GPSIFD.GPSProcessingMethod, b"")
    method_str = method.decode("ascii", errors="ignore") if isinstance(method, bytes) else str(method)
    if "MapMyPic-Est:" in method_str:
        conf = method_str.split("MapMyPic-Est:", 1)[1].strip().lower()
        confidence = conf if conf in ("high", "medium", "low") else "medium"
        return {"lat": lat, "lon": lon, "source": "estimated", "confidence": confidence}
    source = "mapmypic" if "MapMyPic" in method_str else "original"
    return {"lat": lat, "lon": lon, "source": source}


def write_gps_info(
    image_path: Path,
    lat: float,
    lon: float,
    output_path: Path,
    source: str = "mapmypic",
    confidence: str | None = None,
) -> Path:
    """Write GPS coordinates into a JPEG file's EXIF metadata."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if image_path.resolve() != output_path.resolve():
        shutil.copy2(image_path, output_path)

    try:
        exif_dict = piexif.load(str(output_path))
    except Exception:
        exif_dict = {"0th": {}, "Exif": {}, "GPS": {}, "1st": {}, "thumbnail": None}

    exif_dict.setdefault("GPS", {})
    exif_dict["GPS"][piexif.GPSIFD.GPSLatitudeRef] = b"N" if lat >= 0 else b"S"
    exif_dict["GPS"][piexif.GPSIFD.GPSLatitude] = decimal_to_dms(lat)
    exif_dict["GPS"][piexif.GPSIFD.GPSLongitudeRef] = b"E" if lon >= 0 else b"W"
    exif_dict["GPS"][piexif.GPSIFD.GPSLongitude] = decimal_to_dms(lon)
    if source == "estimated":
        conf = confidence if confidence in ("high", "medium", "low") else "medium"
        tag_val = f"ASCII\x00\x00\x00MapMyPic-Est:{conf}".encode("ascii")
    else:
        tag_val = b"ASCII\x00\x00\x00MapMyPic"
    exif_dict["GPS"][piexif.GPSIFD.GPSProcessingMethod] = tag_val

    exif_bytes = piexif.dump(exif_dict)
    with Image.open(output_path) as img:
        img.save(output_path, format="JPEG", exif=exif_bytes, quality=95)

    return output_path


def clear_gps_info(image_path: Path, output_path: Path) -> Path:
    """Remove GPS EXIF metadata from a JPEG file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if image_path.resolve() != output_path.resolve():
        shutil.copy2(image_path, output_path)

    try:
        exif_dict = piexif.load(str(output_path))
    except Exception:
        return output_path

    if exif_dict.get("GPS"):
        exif_dict["GPS"] = {}
        exif_bytes = piexif.dump(exif_dict)
        with Image.open(output_path) as img:
            img.save(output_path, format="JPEG", exif=exif_bytes, quality=95)

    return output_path


def read_taken_at(image_path: Path) -> str | None:
    """Read EXIF DateTimeOriginal string if present."""
    try:
        exif_dict = piexif.load(str(image_path))
        raw = exif_dict.get("Exif", {}).get(piexif.ExifIFD.DateTimeOriginal)
        if isinstance(raw, bytes):
            return raw.decode("ascii", errors="ignore").strip() or None
        return str(raw).strip() if raw else None
    except Exception:
        return None


def scan_folder(folder_path: Path, recursive: bool = False) -> list[dict]:
    """Scan a folder for JPEG files and report their GPS EXIF status."""
    entries = folder_path.rglob("*") if recursive else folder_path.iterdir()
    results = []
    for entry in sorted(entries):
        if entry.is_file() and entry.suffix.lower() in SUPPORTED_EXTENSIONS:
            gps = read_gps_info(entry)
            results.append({
                "name": entry.name,
                "path": str(entry),
                "has_gps": gps is not None,
                "gps": gps,
                "taken_at": read_taken_at(entry),
            })
    return results
