import os
import json
import uuid
import requests
from typing import Any, Dict, List, Optional

# ========== KONFIG ==========
BASE_URL = "https://minecraft-server-tiebymin-be-production.dgrttk.easypanel.host/v1"
DATA_DIR = "/Users/rafaelrnzo/Proj/Proj/Lantech/tiebymin-be/tiebymin-be-v2/tests/api/seed/"  # sesuaikan path
DATA_FILE = "color_analysis_rows.json"
JWT_TOKEN = "YOUR_JWT_TOKEN"

INCLUDE_ID_AND_TIMESTAMPS = True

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

def normalize_list_str(v: Any) -> Optional[List[str]]:
    """
    Bisa terima:
      - list[str]
      - string JSON list, mis. '["#AAA", "#BBB"]'
      - string dipisah koma, mis. '#AAA, #BBB'
    """
    if v is None:
        return None
    if isinstance(v, list):
        return [s.strip() for s in v if normalize_str(s)]
    if isinstance(v, str):
        v = v.strip()
        if not v:
            return None
        # coba parse sebagai JSON
        try:
            parsed = json.loads(v)
            if isinstance(parsed, list):
                return [normalize_str(x) for x in parsed if normalize_str(x)]
        except Exception:
            pass
        # fallback split koma
        parts = [p.strip() for p in v.split(",")]
        return [p for p in parts if p]
    return None

def normalize_list_list_str(v: Any) -> Optional[List[List[str]]]:
    """
    Untuk best_colour_combination.
    Bisa terima:
      - list[list[str]]
      - string JSON list, mis. '[[\"#111\",\"#222\"],[\"#333\",\"#444\"]]'
    """
    if v is None:
        return None
    if isinstance(v, list):
        out: List[List[str]] = []
        for item in v:
            if isinstance(item, list):
                inner = [normalize_str(x) for x in item if normalize_str(x)]
                if inner:
                    out.append(inner)
        return out if out else None
    if isinstance(v, str):
        v = v.strip()
        if not v:
            return None
        try:
            parsed = json.loads(v)
            return normalize_list_list_str(parsed)
        except Exception:
            return None
    return None

# ===== Transform =====
def transform_color_analysis(row: Dict[str, Any]) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "name": normalize_str(row.get("name")),
        "penjelasan_color_analysis": normalize_str(row.get("penjelasan_color_analysis")),
        "make_up_tips": normalize_str(row.get("make_up_tips")),
        "tips_warna_kulit_pakaian": normalize_str(row.get("tips_warna_kulit_pakaian")),
        "best_colour": normalize_list_str(row.get("best_colour")) or [],
        "worst_colour": normalize_list_str(row.get("worst_colour")) or [],
        "neutral_colour": normalize_list_str(row.get("neutral_colour")) or [],
        "best_colour_combination": normalize_list_list_str(row.get("best_colour_combination")) or [],
        "personality": normalize_str(row.get("personality")),
        "karakteristik": normalize_str(row.get("karakteristik")),
        "is_active": to_bool(row.get("is_active")) if to_bool(row.get("is_active")) is not None else True,
        "color_tips_summary": normalize_str(row.get("color_tips_summary")),
    }

    if INCLUDE_ID_AND_TIMESTAMPS:
        _id = normalize_str(row.get("id"))
        if _id:
            payload["id"] = _id
        else:
            # fallback auto-generate UUID v4
            payload["id"] = str(uuid.uuid4())

        created_at = normalize_str(row.get("created_at"))
        updated_at = normalize_str(row.get("updated_at"))
        if created_at:
            payload["created_at"] = created_at
        if updated_at:
            payload["updated_at"] = updated_at

    return payload

# ===== I/O & POST =====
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

            required = ["id", "name", "penjelasan_color_analysis", "make_up_tips",
                        "tips_warna_kulit_pakaian", "best_colour", "worst_colour",
                        "neutral_colour", "best_colour_combination", "personality", "karakteristik"]
            missing = [k for k in required if payload.get(k) in (None, "", [], {})]
            if missing:
                fail += 1
                print(f"  [{i}] SKIP (missing {missing}) id={row.get('id')}")
                continue

            resp = session.post(f"{BASE_URL}{endpoint}", json=payload, timeout=60)
            if resp.status_code in (200, 201):
                ok += 1
                print(f"  [{i}] OK: id={payload.get('id')}")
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
    print("Starting JSON seeding (Color Analysis)...")
    file_path = os.path.join(DATA_DIR, DATA_FILE)
    items = load_json_array(file_path)
    post_items("/color-analysis/", items, transform_color_analysis, "Color Analysis")
    print("Seeding finished.")
