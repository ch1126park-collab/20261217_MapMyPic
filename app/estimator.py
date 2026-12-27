import json
import re
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Callable


def _parse_exif_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.strptime(value.strip(), "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return None


def extract_place_from_folder(folder_name: str) -> str:
    """Strip leading date tokens and underscores from a folder name."""
    cleaned = re.sub(r"^\d{4}[.\-_]?\d{2}(?:[.\-_]?\d{2})?[.\-_\s]*", "", folder_name).strip()
    cleaned = re.sub(r"[_\-]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def geocode_arcgis(query: str) -> tuple[float, float, str] | None:
    """Resolve a place name to (lat, lon, label) using ArcGIS World Geocoder."""
    if not query:
        return None
    params = urllib.parse.urlencode({"SingleLine": query, "f": "json", "maxLocations": 1})
    url = f"https://geocode.arcgis.com/arcgis/rest/services/World/GeocodeServer/findAddressCandidates?{params}"
    try:
        with urllib.request.urlopen(url, timeout=4.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        candidates = data.get("candidates") or []
        if candidates and candidates[0].get("score", 0) >= 80:
            c = candidates[0]
            return float(c["location"]["y"]), float(c["location"]["x"]), str(c.get("address", query))
    except Exception:
        return None
    return None


def estimate_photos(
    photos: list[dict],
    target_paths: list[str] | None = None,
    geocode_fn: Callable[[str], tuple[float, float, str] | None] = geocode_arcgis,
) -> list[dict]:
    """Estimate GPS coordinates for photos without GPS using time neighbors and folder names."""
    target_set = set(target_paths) if target_paths is not None else {p["path"] for p in photos if not p.get("has_gps")}

    # Index GPS-bearing photos by parent folder with parsed timestamps.
    known_by_folder: dict[str, list[tuple[datetime, float, float, str]]] = {}
    for p in photos:
        if p.get("has_gps") and p.get("gps"):
            dt = _parse_exif_dt(p.get("taken_at"))
            if dt is not None:
                folder = str(Path(p["path"]).parent)
                known_by_folder.setdefault(folder, []).append(
                    (dt, float(p["gps"]["lat"]), float(p["gps"]["lon"]), p["name"])
                )
    for items in known_by_folder.values():
        items.sort(key=lambda x: x[0])

    folder_geo_cache: dict[str, tuple[float, float, str] | None] = {}
    results: list[dict] = []

    for p in photos:
        if p["path"] not in target_set:
            continue

        folder_path = Path(p["path"]).parent
        folder_key = str(folder_path)
        dt = _parse_exif_dt(p.get("taken_at"))
        known = known_by_folder.get(folder_key, [])

        # 1. Time interpolation / neighbor within same folder
        if dt is not None and known:
            before = [k for k in known if k[0] <= dt]
            after = [k for k in known if k[0] >= dt]
            b = before[-1] if before else None
            a = after[0] if after else None

            if b and a and b[0] != a[0]:
                total_sec = (a[0] - b[0]).total_seconds()
                if total_sec <= 3600:
                    ratio = (dt - b[0]).total_seconds() / total_sec
                    lat = b[1] + (a[1] - b[1]) * ratio
                    lon = b[2] + (a[2] - b[2]) * ratio
                    results.append({
                        "path": p["path"],
                        "name": p["name"],
                        "lat": round(lat, 6),
                        "lon": round(lon, 6),
                        "confidence": "high",
                        "reason": f"시간 보간 ({b[3]} ~ {a[3]})",
                    })
                    continue

            nearest = None
            min_diff = None
            for k in (b, a):
                if k is None:
                    continue
                diff = abs((dt - k[0]).total_seconds())
                if min_diff is None or diff < min_diff:
                    min_diff = diff
                    nearest = k

            if nearest is not None and min_diff is not None:
                if min_diff <= 1800:
                    results.append({
                        "path": p["path"],
                        "name": p["name"],
                        "lat": round(nearest[1], 6),
                        "lon": round(nearest[2], 6),
                        "confidence": "medium",
                        "reason": f"인접 시간({int(min_diff // 60)}분 차이): {nearest[3]}",
                    })
                    continue
                if min_diff <= 7200:
                    results.append({
                        "path": p["path"],
                        "name": p["name"],
                        "lat": round(nearest[1], 6),
                        "lon": round(nearest[2], 6),
                        "confidence": "low",
                        "reason": f"유사 시간({int(min_diff // 60)}분 차이): {nearest[3]}",
                    })
                    continue

        # 2. Folder name geocoding
        place = extract_place_from_folder(folder_path.name)
        if place:
            if place not in folder_geo_cache:
                folder_geo_cache[place] = geocode_fn(place)
            geo = folder_geo_cache[place]
            if geo is not None:
                results.append({
                    "path": p["path"],
                    "name": p["name"],
                    "lat": round(geo[0], 6),
                    "lon": round(geo[1], 6),
                    "confidence": "medium",
                    "reason": f"폴더명 추정: {place} → {geo[2]}",
                })
                continue

    return results
