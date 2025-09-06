# seed_celebrities.py

import os
import json
import uuid
import requests
from typing import Any, Dict, List, Optional

# ========= KONFIG =========
BASE_URL = "https://minecraft-server-tiebymin-be-production.dgrttk.easypanel.host/v1"
DATA_DIR = "/Users/rafaelrnzo/Proj/Proj/Lantech/tiebymin-be/tiebymin-be-v2/tests/api/seed"
DATA_FILE = "celebrities_rows.json"  # ganti sesuai nama file data kamu
JWT_TOKEN = "YOUR_JWT_TOKEN"

SEND_TIMESTAMPS = False  # biar server yang generate

session = requests.Session()
session.headers.update({
    "Authorization": f"Bearer {JWT_TOKEN}",
    "Content-Type": "application/json",
    "Accept": "application/json",
})

# ========= Helpers =========
def normalize_str(v: Any) -> Optional[str]:
    if v is None:
        return None
    s = str(v).strip()
    return s if s else None

def to_uuid_opt(v: Any) -> Optional[str]:
    s = normalize_str(v)
    if not s:
        return None
    try:
        return str(uuid.UUID(s))
    except Exception:
        return None

def load_json_array(file_path: str) -> List[Dict[str, Any]]:
    with open(file_path, "r", encoding="utf-8") as f:
        data = json.load(f)
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and "items" in data and isinstance(data["items"], list):
            return data["items"]
        raise ValueError("JSON harus berupa array of objects.")

# ========= Transform =========
def transform_celebrity(row: Dict[str, Any]) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "name": normalize_str(row.get("name")),
        "picture_url": normalize_str(row.get("picture_url")),
        "description": normalize_str(row.get("description")),
        "similarity_text": normalize_str(row.get("similarity_text")),
        "faceshape_id": to_uuid_opt(row.get("faceshape_id")),
        "color_analysis_id": to_uuid_opt(row.get("color_analysis_id")),
    }
    if not SEND_TIMESTAMPS:
        payload.pop("created_at", None)
        payload.pop("updated_at", None)
    return {k: v for k, v in payload.items() if v is not None}

# ========= POST util (fallback slash) =========
def post_with_trailing_slash_fallback(endpoint_no_slash: str, payload: Dict[str, Any]) -> requests.Response:
    url1 = f"{BASE_URL}{endpoint_no_slash}"
    resp = session.post(url1, json=payload, timeout=60)
    if resp.status_code == 404:
        alt = endpoint_no_slash + ("/" if not endpoint_no_slash.endswith("/") else "")
        if alt == endpoint_no_slash:
            alt = endpoint_no_slash.rstrip("/")
        if alt != endpoint_no_slash:
            url2 = f"{BASE_URL}{alt}"
            resp2 = session.post(url2, json=payload, timeout=60)
            resp2.request.url_used = url2  # type: ignore
            return resp2
    resp.request.url_used = url1  # type: ignore
    return resp

# ========= Loop seeding =========
def post_items(endpoint_base: str, items: List[Dict[str, Any]]):
    print(f"\n--- Seeding Celebrities ke {endpoint_base}[/*] ---")
    ok = fail = 0
    for i, row in enumerate(items, start=1):
        try:
            payload = transform_celebrity(row)
            required = ["name", "picture_url", "description", "similarity_text"]
            missing = [k for k in required if payload.get(k) in (None, "", [], {})]
            if missing:
                fail += 1
                print(f"  [{i}] SKIP (missing {missing}) (source_id={row.get('id')})")
                continue
            resp = post_with_trailing_slash_fallback("/celebrities", payload)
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

    print(f"\n--- Summary Celebrities ---")
    print(f"  Success: {ok}")
    print(f"  Failed : {fail}")
    print(f"  Total  : {ok + fail}")

# ========= Main =========
if __name__ == "__main__":
    print("Starting JSON seeding (Celebrities)...")
    file_path = os.path.join(DATA_DIR, DATA_FILE)
    items = load_json_array(file_path)
    post_items("/celebrities", items)
    print("Seeding finished.")
