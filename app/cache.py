# app/cache.py
import hashlib, json
from pathlib import Path

CACHE_DIR = Path("/data/cache")
CACHE_DIR.mkdir(parents=True, exist_ok=True)

def make_key(receptor, complaint_time_local, lookback_h):
    """
    receptor: Receptor 객체
    complaint_time_local: datetime
    lookback_h: int
    """
    raw = json.dumps({
        "lat": receptor.lat,
        "lon": receptor.lon,
        "z": receptor.z_agl_m,
        "time": complaint_time_local.strftime("%Y-%m-%d %H:%M:%S"),  # isoformat 대신 지정 형식
        "lookback": lookback_h,
    }, sort_keys=True)
    return hashlib.md5(raw.encode()).hexdigest()

def load_cache(key: str):
    f = CACHE_DIR / f"{key}.json"
    if f.exists():
        return json.loads(f.read_text())
    return None

def save_cache(key: str, data):
    f = CACHE_DIR / f"{key}.json"
    f.write_text(json.dumps(data, ensure_ascii=False, indent=2))
