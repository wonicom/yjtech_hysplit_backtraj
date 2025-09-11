# app/hysplit_runner.py
from pathlib import Path
import subprocess
from datetime import datetime
from typing import List
import os

WORK_DIR = Path(os.getenv("WORK_DIR", "/data/working"))
MET_DIR = Path(os.getenv("MET_DIR", "/data/met"))
EXEC_DIR = Path(os.getenv("HYSPLIT_EXEC_DIR", "/opt/hysplit/exec"))
OUT_DIR = Path(os.getenv("OUT_DIR", "/data/output"))
HYTS = EXEC_DIR / "hyts_std"

_met_cache = {}

def load_met_file(path: str):
    if path in _met_cache:
        return _met_cache[path]
    with open(path, "rb") as f:
        data = f.read()
    _met_cache[path] = data
    return data

def merge_arldata(met_dir: Path, merged_file: Path):
    """
    ARLDATA_PART_*.BIN → ARLDATA.BIN 으로 병합 후 part 파일 삭제
    """
    part_files = sorted(met_dir.glob("ARLDATA_PART_*.BIN"))
    if not part_files:
        raise RuntimeError(f"No part files found in {met_dir}")

    with open(merged_file, "wb") as fout:
        for pf in part_files:
            with open(pf, "rb") as fin:
                fout.write(fin.read())

    return merged_file


def run_back_trajectory(
    receptor_lat: float,
    receptor_lon: float,
    receptor_z: float,   # 고도 하나만
    year: int,
    month: int,
    day: int,
    hour: int,
    lookback_h: int,
    out_name: str = "tdump"
):
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # met 파일 확인
    merged_file = MET_DIR / "ARLDATA.BIN"
    if not merged_file.exists():
        raise RuntimeError("ARLDATA.BIN not found. Did you run fetch_arldata_files first?")
    
    _ = load_met_file(merged_file)

    # CONTROL 생성 (receptor 1개만)
    control_path = WORK_DIR / "CONTROL"
    with open(control_path, "w") as f:
        f.write(f"{year % 100:02d} {month:02d} {day:02d} {hour:02d}\n")  # yy mm dd hh
        f.write("1\n")  # receptor 개수 = 1
        f.write(f"{receptor_lat:.4f} {receptor_lon:.4f} {receptor_z:.1f}\n")
        f.write(f"-{lookback_h}\n")
        f.write("0\n")
        f.write("10000.0\n")
        f.write("1\n")  # meteo file 개수
        f.write(f"{MET_DIR}/\n")
        f.write("ARLDATA.BIN\n")
        f.write(f"{OUT_DIR}/\n")
        f.write(f"{out_name}\n")

    # 실행
    subprocess.run([str(HYTS)], cwd=str(WORK_DIR), check=True)

    return OUT_DIR / out_name


