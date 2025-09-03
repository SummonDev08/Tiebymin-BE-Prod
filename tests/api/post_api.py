import os
import json
import requests
import ast
from typing import Any, Dict, List, Optional

# ========== KONFIGURASI ==========
BASE_URL = "https://minecraft-server-tiebymin-be-production.dgrttk.easypanel.host/v1"
DATA_DIR = "/Users/rafaelrnzo/Proj/Proj/Lantech/tiebymin-be/tiebymin-be-v2/tests/api/seed/"  # sesuaikan
PRODUCTS_JSON = "products_rows.json"  # nama file JSON
JWT_TOKEN = "YOUR_JWT_TOKEN"  # ganti dgn token login /v1/auth/login

# Jika API kamu mengizinkan client mengirim 'id', 'created_at', 'updated_at', set True
INCLUDE_ID_AND_TIMESTAMPS = True

session = requests.Session()
session.headers.update({
    "Authorization": f"Bearer {JWT_TOKEN}",
    "Content-Type": "application/json",
    "Accept": "application/json",
})

# ========== UTIL ==========
def to_bool(v: Any) -> Optional[bool]:
    if v is None: return None
    if isinstance(v, bool): return v
    return str(v).strip().lower() in ("true", "1", "yes", "y")

def to_float(v: Any) -> Optional[float]:
    if v is None: return None
    s = str(v).strip()
    if s == "": return None
    return float(s.replace(",", ""))

def to_int(v: Any) -> Optional[int]:
    if v is None: return None
    s = str(v).strip()
    if s == "": return None
    return int(s.replace(",", ""))

def normalize_str(v: Any) -> Optional[str]:
    if v is None: return None
    s = str(v).strip()
    return s if s != "" else None

def parse_images(v: Any) -> List[str]:
    """
    Terima:
      - list[str] langsung
      - '["url1","url2"]' (JSON string)
      - "['url1','url2']" (python literal)
      - 'https://...' (single URL)
    Return: list[str]
    """
    if v is None: return []
    if isinstance(v, list):
        return [str(x).strip() for x in v]

    s = str(v).strip()
    if s == "": return []

    # coba JSON
    try:
        obj = json.loads(s)
        if isinstance(obj, list):
            return [str(x).strip() for x in obj]
        if isinstance(obj, str):
            return [obj.strip()]
    except json.JSONDecodeError:
        pass

    # coba python literal
    try:
        obj = ast.literal_eval(s)
        if isinstance(obj, list):
            return [str(x).strip() for x in obj]
        if isinstance(obj, str):
            return [obj.strip()]
    except Exception:
        pass

    # fallback: single URL
    return [s]

# ========== TRANSFORM ==========
def transform_product(row: Dict[str, Any]) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "name": normalize_str(row.get("name")),
        "description": normalize_str(row.get("description")),
        "original_price": to_float(row.get("original_price")) or 0.0,
        "current_price": to_float(row.get("current_price")) or 0.0,
        "discount_percentage": to_float(row.get("discount_percentage")),
        "average_rating": to_float(row.get("average_rating")) or 0.0,
        "total_reviews": to_int(row.get("total_reviews")) or 0,
        "size_range": normalize_str(row.get("size_range")),
        "brand": normalize_str(row.get("brand")),
        "category": normalize_str(row.get("category")),
        "product_link": normalize_str(row.get("product_link")),
        "images": parse_images(row.get("images")),
        "is_active": bool(to_bool(row.get("is_active"))),
        "stock_quantity": to_int(row.get("stock_quantity")) or 0,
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
        # kalau file berisi object { "items": [...] }
        if isinstance(data, dict) and "items" in data and isinstance(data["items"], list):
            return data["items"]
        raise ValueError("JSON harus berupa array of objects.")

def post_items(endpoint: str, items: List[Dict[str, Any]], transform, entity_name: str):
    print(f"\n--- Seeding {entity_name} ke {endpoint} ---")
    ok = fail = 0
    for i, row in enumerate(items, start=1):
        try:
            payload = transform(row)

            # Validasi ringan
            required = ["name", "current_price", "category", "product_link", "images"]
            missing = [k for k in required if payload.get(k) in (None, "", [], {})]
            if missing:
                fail += 1
                nm = row.get("name") or payload.get("name")
                print(f"  [{i}] SKIP (missing {missing}) name={nm}")
                continue

            resp = session.post(f"{BASE_URL}{endpoint}", json=payload, timeout=60)
            if resp.status_code in (200, 201):
                ok += 1
                print(f"  [{i}] OK: {payload.get('name')}")
            else:
                fail += 1
                short = resp.text.replace("\n", " ")
                if len(short) > 400: short = short[:400] + " ..."
                print(f"  [{i}] FAIL {resp.status_code}: {payload.get('name')} -> {short}")
        except Exception as e:
            fail += 1
            print(f"  [{i}] ERROR transform/post: {e}")

    print(f"\n--- Summary {entity_name} ---")
    print(f"  Success: {ok}")
    print(f"  Failed : {fail}")
    print(f"  Total  : {ok + fail}")

if __name__ == "__main__":
    print("Starting JSON seeding...")
    file_path = os.path.join(DATA_DIR, PRODUCTS_JSON)
    try:
        products = load_json_array(file_path)
    except Exception as e:
        print(f"ERROR read JSON: {e}")
        raise

    post_items("/products/", products, transform_product, "Products")
    print("Seeding finished.")
