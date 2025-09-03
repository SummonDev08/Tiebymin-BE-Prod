import os
import json
import requests

# ========= KONFIGURASI =========
BASE_URL = "https://minecraft-server-tiebymin-be-production.dgrttk.easypanel.host/v1"
JWT_TOKEN = "YOUR_JWT_TOKEN"  # ganti token valid

DATA_DIR = "/Users/rafaelrnzo/Proj/Proj/Lantech/tiebymin-be/tiebymin-be-v2/tests/api/seed/"  # sesuaikan path
PRODUCT_COLORS_JSON = "product_colors_rows.json"

session = requests.Session()
session.headers.update({
    "Authorization": f"Bearer {JWT_TOKEN}",
    "Content-Type": "application/json",
})

# ========= UTIL =========
def normalize_str(s):
    if s is None:
        return None
    ss = str(s).strip()
    return ss if ss != "" else None

def to_int(x):
    if x is None or str(x).strip() == "":
        return 0
    return int(str(x).strip())

def to_bool(x):
    if isinstance(x, bool):
        return x
    if x is None:
        return False
    return str(x).strip().lower() in ("true", "1", "yes", "y")

# ========= TRANSFORM =========
def transform_product_color(row: dict) -> dict:
    return {
        "product_id": normalize_str(row.get("product_id")),
        "color_name": normalize_str(row.get("color_name")),
        "hex_color": normalize_str(row.get("hex_color")),
        "color_image_url": normalize_str(row.get("color_image_url")),
        "is_available": to_bool(row.get("is_available")),
        "stock_quantity": to_int(row.get("stock_quantity")),
    }

# ========= ENGINE =========
def seed_product_colors():
    file_path = os.path.join(DATA_DIR, PRODUCT_COLORS_JSON)

    if not os.path.exists(file_path):
        print(f"ERROR: File tidak ditemukan: {file_path}")
        return

    with open(file_path, "r", encoding="utf-8") as f:
        try:
            data = json.load(f)
        except json.JSONDecodeError as e:
            print(f"ERROR: JSON tidak valid: {e}")
            return

    if not isinstance(data, list):
        print("ERROR: Harus berupa JSON array (list of objects).")
        return

    ok = fail = 0
    for i, row in enumerate(data, start=1):
        try:
            payload = transform_product_color(row)
            # Validasi ringan
            missing = [k for k in ("product_id", "color_name", "hex_color") if not payload.get(k)]
            if missing:
                fail += 1
                print(f"[{i}] SKIP (missing {missing})")
                continue

            resp = session.post(f"{BASE_URL}/product-colors/", json=payload, timeout=30)
            if resp.status_code in (200, 201):
                ok += 1
                print(f"[{i}] OK: {payload['product_id']} - {payload['color_name']}")
            else:
                fail += 1
                print(f"[{i}] FAIL {resp.status_code}: {resp.text[:200]}")
        except Exception as e:
            fail += 1
            print(f"[{i}] ERROR: {e}")

    print("\n=== SUMMARY Product Colors ===")
    print(f"Success: {ok}")
    print(f"Failed : {fail}")
    print(f"Total  : {ok + fail}")

if __name__ == "__main__":
    seed_product_colors()
