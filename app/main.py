from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, validator
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
import os, json, shutil

# our modules
from .hysplit_runner import run_back_trajectory, merge_arldata
from .scoring import prefilter_and_score
from .db import get_connection, load_sources
from .cache import make_key, load_cache, save_cache

app = FastAPI(title="Odor Source Finder (HYSPLIT Back Trajectory)")

# ---------- Models ----------

class Receptor(BaseModel):
    lat: float
    lon: float
    z_agl_m: float

class AnalyzeReq(BaseModel):
    receptor: Receptor
    complaint_time_local: datetime
    lookback_h: int
    radius_km: float = 10.0
    sector_half_deg: float = 45.0
    corridor_km: float = 2.0
    top_n: int = 5
    out_name: Optional[str] = None

    @validator("complaint_time_local", pre=True)
    def parse_custom_datetime(cls, v):
        if isinstance(v, datetime):
            return v
        try:
            # ✅ 오직 "YYYY-MM-DD HH:MM:SS" 만 허용
            return datetime.strptime(v, "%Y-%m-%d %H:%M:%S")
        except Exception:
            raise ValueError("complaint_time_local must be in 'YYYY-MM-DD HH:MM:SS' format")

# ---------- Health ----------

@app.get("/healthz")
def healthz():
    return {"ok": True}

@app.get("/db-test")
def db_test():
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("SELECT current_database(), current_user, now();")
        result = cur.fetchone()
        cur.close()
        conn.close()
        return {"status": "ok", "result": result}
    except Exception as e:
        return {"status": "error", "detail": str(e)}

# ---------- ARLDATA fetch from DB ----------

def fetch_arldata_files(start_kst: datetime, end_kst: datetime, out_dir="/data/met"):
    """
    지정한 KST 시간 구간의 ARLDATA 파일들을 DB에서 꺼내와 /data/met 에 저장 후 병합.
    결과적으로 out_dir에는 병합된 단일 BIN 파일만 남는다.
    """
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT kst_time, arl_data
        FROM wrf_arldata
        WHERE kst_time BETWEEN %s AND %s
        ORDER BY kst_time
    """, (
        start_kst.strftime("%Y%m%d_%H_%M"),
        end_kst.strftime("%Y%m%d_%H_%M"),
    ))
    rows = cur.fetchall()
    cur.close()
    conn.close()

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 기존 파일 clean
    for f in out_dir.glob("*"):
        try:
            if f.is_file():
                f.unlink()
            elif f.is_dir():
                shutil.rmtree(f)
        except Exception as e:
            print(f"[WARN] Could not remove {f}: {e}")

    if not rows:
        raise RuntimeError(f"No ARLDATA rows found between {start_kst} and {end_kst}")

    # DB에서 꺼낸 ARLDATA_PART 저장
    tmp_paths = []
    for i, (kst_time, bin_data) in enumerate(rows):
        filename = f"ARLDATA_PART_{i:03d}.BIN"
        path = out_dir / filename
        with open(path, "wb") as f:
            f.write(bin_data)
        tmp_paths.append(str(path))

    # 병합 파일 = 항상 ARLDATA.BIN
    merged_path = out_dir / "ARLDATA.BIN"
    merge_arldata(out_dir, merged_path)

    # 병합 후 조각 삭제
    for p in tmp_paths:
        try:
            Path(p).unlink()
        except Exception as e:
            print(f"[WARN] Could not remove {p}: {e}")

    return str(merged_path)


# ---------- tdump parser (고도별) ----------
def tdump_to_json(tdump_path: str):
    results = []
    with open(tdump_path, "r") as f:
        lines = f.readlines()

    for line in lines[7:]:  # 보통 첫 7줄은 헤더
        parts = line.split()
        if len(parts) < 12:
            continue
        try:
            forecast_hour = float(parts[8])  # int 대신 float
        except ValueError:
            forecast_hour = None  # 변환 안되면 None 처리

        results.append({
            "year": int(parts[2]),
            "month": int(parts[3]),
            "day": int(parts[4]),
            "hour": int(parts[5]),
            "forecast_hour": forecast_hour,   # ← float로 저장
            "lat": float(parts[9]),
            "lon": float(parts[10]),
            "z_agl_m": float(parts[11]),
        })
    return results

from datetime import datetime, timezone, timedelta

KST = timezone(timedelta(hours=9))

def parse_and_save_tdump(out_dir: Path, out_name="tdump"):
    path = out_dir / out_name
    if not path.exists():
        return []

    results = []
    with open(path, "r") as f:
        lines = f.readlines()

    # PRESSURE 헤더 이후부터 데이터 시작
    start_idx = 0
    for i, line in enumerate(lines):
        if "PRESSURE" in line:
            start_idx = i + 1
            break

    for line in lines[start_idx:]:
        parts = line.split()
        if len(parts) < 12:
            continue

        yy, mm, dd, hh = int(parts[2]), int(parts[3]), int(parts[4]), int(parts[5])
        year = 2000 + yy if yy < 100 else yy

        results.append({
            "year": year,
            "month": mm,
            "day": dd,
            "hour": hh,
            "forecast_hour": float(parts[8]) if parts[8].replace('.', '', 1).lstrip('-').isdigit() else None,
            "lat": float(parts[9]),
            "lon": float(parts[10]),
            "z_agl_m": float(parts[11]),
        })

    # JSON 저장
    json_path = out_dir / f"{out_name}.json"
    json_path.write_text(json.dumps(results, ensure_ascii=False, indent=2))

    return results

# ---------- Analyze (역궤적 실행 + JSON 출력) ----------

KST = timezone(timedelta(hours=9))

@app.post("/analyze")
def analyze(req: AnalyzeReq):

    out_dir = Path(os.getenv("OUT_DIR", "/data/output"))

    # 1. 캐시 키 생성
    key = make_key(
    req.receptor,
    req.complaint_time_local,
    req.lookback_h
    )
    cached = load_cache(key)
    if cached:
        return cached   # ✅ 캐시 히트 시 바로 반환
    
    # 2) 기존 결과 정리
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1) 민원 시간 (KST) → UTC 변환
    dt_kst = req.complaint_time_local.replace(tzinfo=KST)
    dt_utc = dt_kst.astimezone(timezone.utc)

    # 2) 필요한 met 파일 (KST 구간으로 조회)
    start_kst = dt_kst - timedelta(hours=req.lookback_h)
    end_kst   = dt_kst
    fetch_arldata_files(start_kst, end_kst)

    # 3) 역궤적 실행 (CONTROL에는 UTC 사용)
    out_name = req.out_name or "tdump"
    run_back_trajectory(
        receptor_lat=req.receptor.lat,
        receptor_lon=req.receptor.lon,
        receptor_z=req.receptor.z_agl_m,  # ✅ 단일 값
        year=dt_utc.year,
        month=dt_utc.month,
        day=dt_utc.day,
        hour=dt_utc.hour,
        lookback_h=req.lookback_h,
        out_name=out_name
    )


    # 4) tdump 파싱 + JSON 저장
    tdump_data = parse_and_save_tdump(out_dir, out_name)

    # 5) 후보지 스코어링
    candidates_receptor, candidates_traj = prefilter_and_score(
        "/data/sources.csv",
        tdump_data,
        receptor=(req.receptor.lat, req.receptor.lon),
        min_score=0.5,
        top_k=req.top_n
    )

    # 🔥 후보지 결과도 JSON 저장
    with open(out_dir / "candidates_receptor.json", "w", encoding="utf-8") as f:
        json.dump(candidates_receptor, f, ensure_ascii=False, indent=2)

    with open(out_dir / "candidates_traj.json", "w", encoding="utf-8") as f:
        json.dump(candidates_traj, f, ensure_ascii=False, indent=2)


    # 8. 응답
    result = {
        "status": "ok",
        "receptor": req.receptor.dict(),
        "complaint_time_local": req.complaint_time_local.isoformat(),
        "lookback_h": req.lookback_h,
        "tdump": tdump_data,
        "candidates_receptor": candidates_receptor,
        "candidates_traj": candidates_traj,
        "saved_dir": str(out_dir)
    }

    # 9. 캐시에 저장
    save_cache(key, result)

    return result
    