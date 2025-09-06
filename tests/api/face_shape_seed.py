import os
import json
import requests
from typing import Any, Dict, List, Optional

# ========== KONFIG ==========
BASE_URL = "https://minecraft-server-tiebymin-be-production.dgrttk.easypanel.host/v1"
DATA_DIR = "/Users/rafaelrnzo/Proj/Proj/Lantech/tiebymin-be/tiebymin-be-v2/tests/api/seed/"  # sesuaikan
DATA_FILE = "face_shapes_rows.json"
JWT_TOKEN = "YOUR_JWT_TOKEN"

# Jangan kirim ID & timestamps (biar server yang generate)
SEND_TIMESTAMPS = False

session = requests.Session()
session.headers.update({
    "Authorization": f"Bearer {JWT_TOKEN}",
    "Content-Type": "application/json",
    "Accept": "application/json",
})

# ===== Helpers =====
def normalize_str(v: Any) -> Optional[str]:
    if v is None:
        return None
    s = str(v).strip()
    return s if s != "" else None

def to_bool(v: Any) -> Optional[bool]:
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    s = str(v).strip().lower()
    if s in {"true", "1", "yes", "y"}:
        return True
    if s in {"false", "0", "no", "n"}:
        return False
    return None

def load_json_array(file_path: str) -> List[Dict[str, Any]]:
    with open(file_path, "r", encoding="utf-8") as f:
        data = json.load(f)
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and "items" in data and isinstance(data["items"], list):
            return data["items"]
        raise ValueError("JSON harus berupa array of objects.")

# ===== Transform =====
def transform_face_shape(row: Dict[str, Any]) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "name": normalize_str(row.get("name")),
        "penjelasan_face_shape": normalize_str(row.get("penjelasan_face_shape")),
        "karakteristik": normalize_str(row.get("karakteristik")),
        "tips_bentuk_wajah": normalize_str(row.get("tips_bentuk_wajah")),
        "illustration_url": normalize_str(row.get("illustration_url")),
        "is_active": to_bool(row.get("is_active")) if to_bool(row.get("is_active")) is not None else True,
    }
    if SEND_TIMESTAMPS:
        created_at = normalize_str(row.get("created_at"))
        updated_at = normalize_str(row.get("updated_at"))
        if created_at: payload["created_at"] = created_at
        if updated_at: payload["updated_at"] = updated_at
    return {k: v for k, v in payload.items() if v is not None}

# ===== POST util (auto-handle trailing slash) =====
def post_with_trailing_slash_fallback(endpoint_no_slash: str, payload: Dict[str, Any]) -> requests.Response:
    """
    Coba POST ke endpoint tanpa trailing slash lebih dulu.
    Kalau 404, auto retry ke versi dengan trailing slash.
    """
    url1 = f"{BASE_URL}{endpoint_no_slash}"
    resp = session.post(url1, json=payload, timeout=60)
    if resp.status_code == 404:
        # coba kebalikannya
        alt = endpoint_no_slash + ("/" if not endpoint_no_slash.endswith("/") else "")
        if alt == endpoint_no_slash:
            # sudah ada slash & tetap 404 -> coba versi tanpa slash
            alt = endpoint_no_slash.rstrip("/")

        if alt != endpoint_no_slash:
            url2 = f"{BASE_URL}{alt}"
            resp2 = session.post(url2, json=payload, timeout=60)
            # lampirkan info URL yang dipakai di object Response (debug only)
            resp2.request.url_used = url2  # type: ignore
            return resp2
    # lampirkan info URL yang dipakai
    resp.request.url_used = url1  # type: ignore
    return resp

# ===== POST loop =====
def post_items(endpoint_base: str, items: List[Dict[str, Any]], transform, entity_name: str):
    """
    endpoint_base: gunakan **tanpa** trailing slash, ex: '/face-shape'
    """
    print(f"\n--- Seeding {entity_name} ke {endpoint_base}[/*] ---")
    ok = fail = 0
    for i, row in enumerate(items, start=1):
        try:
            payload = transform(row)

            required = [
                "name",
                "penjelasan_face_shape",
                "karakteristik",
                "tips_bentuk_wajah",
            ]
            missing = [k for k in required if payload.get(k) in (None, "", [], {})]
            if missing:
                fail += 1
                print(f"  [{i}] SKIP (missing {missing}) (source_id={row.get('id')})")
                continue

            resp = post_with_trailing_slash_fallback(endpoint_base, payload)
            if resp.status_code in (200, 201):
                ok += 1
                used = getattr(resp.request, "url_used", "unknown")
                print(f"  [{i}] OK ({used})")
            else:
                fail += 1
                short = resp.text.replace("\n", " ")
                if len(short) > 400: short = short[:400] + " ..."
                used = getattr(resp.request, "url_used", "unknown")
                print(f"  [{i}] FAIL {resp.status_code} ({used}) -> {short}")
        except Exception as e:
            fail += 1
            print(f"  [{i}] ERROR transform/post: {e}")

    print(f"\n--- Summary {entity_name} ---")
    print(f"  Success: {ok}")
    print(f"  Failed : {fail}")
    print(f"  Total  : {ok + fail}")

# ===== Main =====
if __name__ == "__main__":
    print("Starting JSON seeding (Face Shape, no ID)...")
    file_path = os.path.join(DATA_DIR, DATA_FILE)
    items = load_json_array(file_path)
    post_items("/face-shapes", items, transform_face_shape, "Face Shape")
    print("Seeding finished.")
