# app/scoring.py
import csv, math, statistics
from typing import List, Dict, Tuple

# ---------- 기본 도구 ----------
def haversine_km(lat1, lon1, lat2, lon2):
    R = 6371.0
    from math import radians, sin, cos, asin
    a, b, c, d = map(radians, (lat1, lon1, lat2, lon2))
    return 2 * R * asin(math.sqrt(
        sin((c - a) / 2) ** 2 +
        cos(a) * cos(c) * sin((d - b) / 2) ** 2
    ))

def bearing_deg(lat1, lon1, lat2, lon2):
    from math import radians, degrees, sin, cos, atan2
    a, b, c, d = map(radians, (lat1, lon1, lat2, lon2))
    y = sin(d - b) * cos(c)
    x = cos(a) * sin(c) - sin(a) * cos(c) * cos(d - b)
    return (degrees(atan2(y, x)) + 360.0) % 360.0

def angdiff(a, b):
    return abs((a - b + 180) % 360 - 180)

# ---------- 후보 필터 ----------
def filter_candidates(scored, min_score=0.5, top_k=None):
    ranked = sorted(scored, key=lambda x: -x["score"])
    filtered = [s for s in ranked if s["score"] >= min_score]
    return filtered[:top_k] if top_k else filtered

# ---------- CSV 소스 로딩 ----------
def load_sources(sources_csv: str):
    srcs = []
    with open(sources_csv, newline='', encoding='utf-8-sig') as f:
        r = csv.DictReader(f)
        for i, row in enumerate(r):
            name = (row.get("name") or row.get("시설명") or f"src_{i}").strip()
            lat = float(row.get("lat") or row.get("위도"))
            lon = float(row.get("lon") or row.get("경도"))
            stack_h = float(row.get("stack_h") or row.get("굴뚝고") or 10.0)
            src_id = (row.get("id") or row.get("ID") or row.get("시설ID") or f"S{i + 1:04d}").strip()
            srcs.append({
                "idx": i, "id": src_id, "name": name,
                "lat": lat, "lon": lon, "h": stack_h
            })
    return srcs

# ---------- 스코어링 ----------
def score_receptor_based(srcs, receptor, traj_points, alpha=1.0, beta=0.2):
    rlat, rlon = receptor
    results = []
    for s in srcs:
        d_recp = haversine_km(rlat, rlon, s["lat"], s["lon"])
        d_poly = min(haversine_km(s["lat"], s["lon"], a, b) for (a, b) in traj_points)
        score = alpha / (1 + d_poly) + beta / (1 + d_recp)
        results.append({
            **s,
            "d_receptor_km": round(d_recp, 3),
            "d_traj_km": round(d_poly, 3),
            "score": round(score, 6),
        })
    return results

def score_traj_based(srcs, traj_points, alpha=1.0):
    results_by_time = {}
    for t_idx, (t_lat, t_lon, t_time) in enumerate(traj_points):
        local_results = []
        for s in srcs:
            d = haversine_km(t_lat, t_lon, s["lat"], s["lon"])
            score = alpha / (1 + d)
            local_results.append({
                **s,
                "d_traj_km": round(d, 3),
                "score": round(score, 6),
            })
        results_by_time[t_time] = local_results
    return results_by_time

# ---------- 통합 ----------
def prefilter_and_score(
    sources_csv: str,
    tdump_data: List[Dict],
    receptor: Tuple[float, float],
    min_score: float = 0.5,
    top_k: int = None,
):
    srcs = load_sources(sources_csv)

    # tdump_data에서 (lat, lon, 시간) 꺼내기
    traj_points = [
        (p["lat"], p["lon"], f"{p['year']}-{p['month']:02d}-{p['day']:02d} {p['hour']:02d}:00")
        for p in tdump_data
    ]

    # 1) 민원지 기반 후보
    scored_receptor = score_receptor_based(srcs, receptor, [(lat, lon) for (lat, lon, _) in traj_points])
    candidates_receptor = filter_candidates(scored_receptor, min_score, top_k)

    # receptor 후보 좌표 set (lat, lon으로 중복 제거)
    receptor_coords = {(round(c["lat"], 5), round(c["lon"], 5)) for c in candidates_receptor}

    # 2) 궤적 포인트별 후보
    scored_traj = score_traj_based(srcs, traj_points)
    candidates_traj = {}
    for t, lst in scored_traj.items():
        # receptor 후보 제외
        filtered = [
            c for c in lst
            if (round(c["lat"], 5), round(c["lon"], 5)) not in receptor_coords
        ]
        candidates_traj[t] = filter_candidates(filtered, min_score, top_k)

    return candidates_receptor, candidates_traj

