import argparse, re, sys, math
from pathlib import Path
import pandas as pd
from pyproj import Transformer

CAND_NAME = ["name","시설명","사업장명","업체명","시설명칭","발생원명"]
CAND_LAT  = ["lat","위도","latitude","Lat","LAT"]
CAND_LON  = ["lon","경도","longitude","Lon","LON"]
CAND_X    = ["x","X","utm_x","utm e","easting","E","UTM_E","동","East"]
CAND_Y    = ["y","Y","utm_y","utm n","northing","N","UTM_N","북","North"]
CAND_STACK= ["stack_h","굴뚝고","굴뚝높이","배출구높이","배출높이","stack","H"]

def _clean_number(v):
    if pd.isna(v): return None
    s = str(v).strip()
    s = re.sub(r"[,\s]", "", s)       # , 공백 제거
    s = s.replace("m","").replace("M","")
    try: return float(s)
    except: return None

def _find_header_row(df):
    # 상위 10행 중 후보 헤더가 가장 많이 포함된 행을 헤더로 간주
    best = (None, -1)
    for i in range(min(10, len(df))):
        row = [str(x).strip().lower() for x in list(df.iloc[i].values)]
        score = sum(h in row for h in [*(c.lower() for c in CAND_LAT), *(c.lower() for c in CAND_LON), *(c.lower() for c in CAND_X), *(c.lower() for c in CAND_Y), *(c.lower() for c in CAND_NAME)])
        if score > best[1]:
            best = (i, score)
    return best[0] if best[1] > 0 else 0

def _pick(cols, cands):
    cl = [c.lower() for c in cols]
    for cand in cands:
        if cand.lower() in cl:
            return cols[cl.index(cand.lower())]
    return None

def main():
    ap = argparse.ArgumentParser(description="Convert raw facility table to sources.csv for HYSPLIT")
    ap.add_argument("--input", "-i", required=True, help="원본 파일(.xlsx/.csv)")
    ap.add_argument("--sheet", default=None, help="엑셀 시트명(필요시)")
    ap.add_argument("--src-epsg", default="32652", help="XY 좌표계 EPSG (기본 UTM 52N=32652)")
    ap.add_argument("--out", "-o", default="data/config/sources.csv", help="출력 경로")
    args = ap.parse_args()

    inp = Path(args.input)
    if not inp.exists():
        sys.exit(f"[ERR] not found: {inp}")

    # 읽기 (엑셀은 헤더 행 자동 탐지)
    if inp.suffix.lower() in [".xlsx",".xls"]:
        df_raw = pd.read_excel(inp, sheet_name=args.sheet, header=None)
        hdr = _find_header_row(df_raw)
        df = pd.read_excel(inp, sheet_name=args.sheet, header=hdr)
    else:
        # CSV는 보통 헤더 1행
        try:
            df = pd.read_csv(inp)
        except:
            df = pd.read_csv(inp, encoding="cp949")

    # 공백 제거한 컬럼명 사전
    df.columns = [str(c).strip() for c in df.columns]

    # 매핑 찾기
    name_col = _pick(df.columns, CAND_NAME)
    lat_col  = _pick(df.columns, CAND_LAT)
    lon_col  = _pick(df.columns, CAND_LON)
    x_col    = _pick(df.columns, CAND_X)
    y_col    = _pick(df.columns, CAND_Y)
    h_col    = _pick(df.columns, CAND_STACK)

    if not ((lat_col and lon_col) or (x_col and y_col)):
        print("[ERR] 필요한 열을 못 찾았습니다.")
        print("     후보 컬럼 예시 - 이름:", CAND_NAME)
        print("                    위도:", CAND_LAT)
        print("                    경도:", CAND_LON)
        print("                    X:", CAND_X)
        print("                    Y:", CAND_Y)
        sys.exit(1)

    # 숫자화
    if lat_col and lon_col:
        df["_lat"] = df[lat_col].map(_clean_number)
        df["_lon"] = df[lon_col].map(_clean_number)
    else:
        df["_lat"] = None; df["_lon"] = None

    if x_col and y_col and (df["_lat"].isna().all() or df["_lon"].isna().all()):
        # 위경도가 없으면 XY -> 위경도 변환
        tr = Transformer.from_crs(args.src_epsg, "EPSG:4326", always_xy=True)
        xs = df[x_col].map(_clean_number)
        ys = df[y_col].map(_clean_number)
        lonlat = [tr.transform(x,y) if (x is not None and y is not None) else (None,None) for x,y in zip(xs,ys)]
        df["_lon"] = [ll[0] if a is None else a for a, ll in zip(df["_lon"], lonlat)]
        df["_lat"] = [ll[1] if a is None else a for a, ll in zip(df["_lat"], lonlat)]

    # 이름/높이
    if not name_col:
        df["_name"] = [f"src_{i}" for i in range(1, len(df)+1)]
    else:
        df["_name"] = df[name_col].astype(str).str.strip().replace({"nan": None})
        df["_name"] = df["_name"].fillna(pd.Series([f"src_{i}" for i in range(1, len(df)+1)]))

    if h_col:
        df["_h"] = df[h_col].map(_clean_number).fillna(10.0)
    else:
        df["_h"] = 10.0

    # 유효 범위 필터
    valid = df[ df["_lat"].between(-90,90) & df["_lon"].between(-180,180) ].copy()
    valid["lat"] = valid["_lat"].round(6)
    valid["lon"] = valid["_lon"].round(6)
    valid["name"]= valid["_name"]
    valid["stack_h"] = valid["_h"]

    # 중복 제거(이름,lat,lon 기준)
    before = len(valid)
    valid = valid.drop_duplicates(subset=["name","lat","lon"])

    # 결과 저장
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    valid[["name","lat","lon","stack_h"]].to_csv(out, index=False, encoding="utf-8")

    # 리포트
    dropped = len(df) - len(valid)
    print(f"[OK] wrote {out}  rows={len(valid)}  dropped={dropped}")
    print(f"[MAP] name:{name_col}  lat:{lat_col}  lon:{lon_col}  x:{x_col}  y:{y_col}  stack_h:{h_col}")
    if dropped>0:
        print("      (비정상 좌표/결측은 제외됨)")