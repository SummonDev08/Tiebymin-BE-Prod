import os
import json
import requests
from typing import Any, Dict, List, Optional

# ========== KONFIG ==========
BASE_URL = "https://minecraft-server-tiebymin-be-production.dgrttk.easypanel.host/v1"
DATA_DIR = "/Users/rafaelrnzo/Proj/Proj/Lantech/tiebymin-be/tiebymin-be-v2/tests/api/seed/"  # sesuaikan
DATA_FILE = "product_color_analysis_compatibility_rows.json"
JWT_TOKEN = "YOUR_JWT_TOKEN"  # ganti dgn token hasil /v1/auth/login

# Kalau API izinkan client kirim id/timestamps, set True
INCLUDE_ID_AND_TIMESTAMPS = True

session = requests.Session()
session.headers.update({
    "Authorization": f"Bearer {JWT_TOKEN}",
    "Content-Type": "application/json",
    "Accept": "application/json",
})

# ========== UTIL ==========
def normalize_str(v: Any) -> Optional[str]:
    if v is None: return None
    s = str(v).strip()
    return s if s != "" else None

def to_int(v: Any) -> Optional[int]:
    if v is None: return None
    s = str(v).strip()
    if s == "": return None
    return int(s)

# ========== TRANSFORM ==========
def transform_pca_compat(row: Dict[str, Any]) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "product_color_id": normalize_str(row.get("product_color_id")),
        "color_analysis_id": normalize_str(row.get("color_analysis_id")),
        "compatibility_score": to_int(row.get("compatibility_score")) or 0,
        "compatibility_reason": normalize_str(row.get("compatibility_reason")),
    }

    if INCLUDE_ID_AND_TIMESTAMPS:
        _id = normalize_str(row.get("id"))
        if _id: payload["id"] = _id
        created_at = normalize_str(row.get("created_at"))
        updated_at = normalize_str(row.get("updated_at"))
        if created_at: payload["created_at"] = created_at
        if updated_at: payload["updated_at"] = updated_at

    return payload

# ========== ENGINE ==========
def load_json_array(file_path: str) -> List[Dict[str, Any]]:
    with open(file_path, "r", encoding="utf-8") as f:
        data = json.load(f)
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and "items" in data and isinstance(data["items"], list):
            return data["items"]
        raise ValueError("JSON harus berupa array of objects.")

def post_items(endpoint: str, items: List[Dict[str, Any]], transform, entity_name: str):
    print(f"\n--- Seeding {entity_name} ke {endpoint} ---")
    ok = fail = 0
    for i, row in enumerate(items, start=1):
        try:
            payload = transform(row)

            # Validasi minimal
            required = ["product_color_id", "color_analysis_id", "compatibility_score"]
            missing = [k for k in required if payload.get(k) in (None, "", [], {})]
            if missing:
                fail += 1
                print(f"  [{i}] SKIP (missing {missing}) id={row.get('id')}")
                continue

            resp = session.post(f"{BASE_URL}{endpoint}", json=payload, timeout=60)
            if resp.status_code in (200, 201):
                ok += 1
                print(f"  [{i}] OK: id={payload.get('id') or '(server-gen)'}")
            else:
                fail += 1
                short = resp.text.replace("\n", " ")
                if len(short) > 400: short = short[:400] + " ..."
                print(f"  [{i}] FAIL {resp.status_code}: id={payload.get('id')} -> {short}")
        except Exception as e:
            fail += 1
            print(f"  [{i}] ERROR transform/post: {e}")

    print(f"\n--- Summary {entity_name} ---")
    print(f"  Success: {ok}")
    print(f"  Failed : {fail}")
    print(f"  Total  : {ok + fail}")

if __name__ == "__main__":
    print("Starting JSON seeding (Product-ColorAnalysis Compatibility)...")
    file_path = os.path.join(DATA_DIR, DATA_FILE)
    items = load_json_array(file_path)
    # prefix yang kamu minta:
    post_items("/product-color-analysis-compatibility/", items, transform_pca_compat,
               "Product Color Analysis Compatibility")
    print("Seeding finished.")
