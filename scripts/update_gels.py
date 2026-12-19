import csv
import io
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

OUTPUT_PATH = Path("public/gels.json")


def fetch_text(url: str, timeout: int = 20) -> str:
    import urllib.request

    req = urllib.request.Request(
        url,
        headers={"User-Agent": "GelDBUpdater/1.0 (+https://github.com/)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return res.read().decode("utf-8-sig")


def to_int(value: str, default: int = 0) -> int:
    if value is None:
        return default
    cleaned = str(value).strip().replace(",", "")
    if not cleaned:
        return default
    try:
        return int(float(cleaned))
    except ValueError:
        return default


def to_float(value: str, default: float = 0.0) -> float:
    if value is None:
        return default
    cleaned = str(value).strip().replace(",", "")
    if not cleaned:
        return default
    try:
        return float(cleaned)
    except ValueError:
        return default


def load_existing_items(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        items = data.get("items", []) if isinstance(data, dict) else []
        return {item["id"]: item for item in items if "id" in item}
    except Exception:
        return {}


def main() -> int:
    csv_url = os.environ.get("SHEET_CSV_URL", "").strip()
    if not csv_url:
        print("ERROR: SHEET_CSV_URL is required.", file=sys.stderr)
        return 1

    csv_text = fetch_text(csv_url)
    reader = csv.DictReader(io.StringIO(csv_text))
    existing_map = load_existing_items(OUTPUT_PATH)

    now_iso = datetime.now(timezone.utc).isoformat()
    result_items = []

    for row in reader:
        item_id = (row.get("id") or "").strip()
        name = (row.get("name") or "").strip()
        if not item_id or not name:
            continue

        brand = (row.get("brand") or "").strip()
        jan_code = (row.get("jan_code") or "").strip()
        units = max(1, to_int(row.get("units"), 1))
        weight_g = to_float(row.get("weight_g"), 0.0)
        kcal = to_float(row.get("kcal"), 0.0)
        carb_g = to_float(row.get("carb_g"), 0.0)
        caffeine_mg = to_int(row.get("caffeine_mg"), 0)
        magnesium_mg = to_int(row.get("magnesium_mg"), 0)
        texture = (row.get("texture") or "").strip()
        use_case = (row.get("use_case") or "").strip()
        drinkability = (row.get("drinkability") or "").strip()
        stomach_score = to_int(row.get("stomach_score"), 0)
        taste_note = (row.get("taste_note") or "").strip()
        review_url = (row.get("review_url") or "").strip()
        manual_url = (row.get("rakuten_aff_id") or "").strip()

        prev = existing_map.get(item_id, {})
        price = to_int(prev.get("price"), 0)
        aff_url = manual_url or prev.get("aff_url", "")
        shop_name = prev.get("shop_name", "")
        free_shipping = bool(prev.get("free_shipping", False))
        price_updated_at = prev.get("price_updated_at", "")

        total_kcal = kcal * units
        total_carb = carb_g * units

        price_per_100kcal = round((price / total_kcal) * 100, 1) if price > 0 and total_kcal > 0 else None
        price_per_carb_g = round(price / total_carb, 1) if price > 0 and total_carb > 0 else None
        kcal_per_g = round(kcal / weight_g, 2) if kcal > 0 and weight_g > 0 else None

        result_items.append(
            {
                "id": item_id,
                "name": name,
                "brand": brand,
                "jan_code": jan_code,
                "units": units,
                "weight_g": weight_g,
                "kcal": kcal,
                "carb_g": carb_g,
                "caffeine_mg": caffeine_mg,
                "magnesium_mg": magnesium_mg,
                "texture": texture,
                "use_case": use_case,
                "drinkability": drinkability,
                "stomach_score": stomach_score,
                "taste_note": taste_note,
                "review_url": review_url,
                "price": price,
                "aff_url": aff_url,
                "shop_name": shop_name,
                "free_shipping": free_shipping,
                "price_source": "manual_or_cache",
                "price_updated_at": price_updated_at,
                "metrics": {
                    "price_per_100kcal": price_per_100kcal,
                    "price_per_carb_g": price_per_carb_g,
                    "kcal_per_g": kcal_per_g,
                },
            }
        )

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    output_payload = {
        "generated_at": now_iso,
        "count": len(result_items),
        "items": result_items,
    }
    OUTPUT_PATH.write_text(
        json.dumps(output_payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {len(result_items)} items to {OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
