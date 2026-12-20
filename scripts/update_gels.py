import csv
import io
import json
import os
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

OUTPUT_PATH = Path("public/gels.json")

MOSHIMO_CONFIGS = {
    "amazon": ("5327126", "170", "185", "4062"),
    "rakuten": ("5327114", "54", "54", "616"),
    "yahoo": ("5327131", "1225", "1925", "18502"),
}


def fetch_text(url: str, timeout: int = 20) -> str:
    import urllib.request

    req = urllib.request.Request(
        url,
        headers={"User-Agent": "GelDBUpdater/1.0 (+https://github.com/)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return res.read().decode("utf-8-sig")


def to_int(value: str | None, default: int = 0) -> int:
    if value is None:
        return default
    cleaned = str(value).strip().replace(",", "")
    if not cleaned:
        return default
    try:
        return int(float(cleaned))
    except ValueError:
        return default


def to_float(value: str | None, default: float = 0.0) -> float:
    if value is None:
        return default
    cleaned = str(value).strip().replace(",", "")
    if not cleaned:
        return default
    try:
        return float(cleaned)
    except ValueError:
        return default


def build_moshimo_search_urls(query: str) -> dict[str, str]:
    q = (query or "").strip()
    if not q:
        return {"amazon_url": "", "rakuten_url": "", "yahoo_url": ""}

    plus_q = urllib.parse.quote(q, safe="").replace("%20", "+")
    targets = {
        "amazon": f"https://www.amazon.co.jp/s?k={plus_q}",
        "rakuten": f"https://search.rakuten.co.jp/search/mall/{plus_q}/",
        "yahoo": f"https://shopping.yahoo.co.jp/search/{plus_q}/0/",
    }

    urls = {}
    for mall, target in targets.items():
        a_id, p_id, pc_id, pl_id = MOSHIMO_CONFIGS[mall]
        encoded_target = urllib.parse.quote(target, safe="")
        urls[f"{mall}_url"] = (
            "https://af.moshimo.com/af/c/click"
            f"?a_id={a_id}&p_id={p_id}&pc_id={pc_id}&pl_id={pl_id}&url={encoded_target}"
        )
    return urls


def load_existing_items(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        items = data.get("items", []) if isinstance(data, dict) else []
        return {item["id"]: item for item in items if "id" in item}
    except Exception:
        return {}


def detect_delimiter(text: str) -> str:
    first_line = text.splitlines()[0] if text.splitlines() else ""
    return "\t" if first_line.count("\t") > first_line.count(",") else ","


def main() -> int:
    csv_url = os.environ.get("SHEET_CSV_URL", "").strip()
    if not csv_url:
        print("ERROR: SHEET_CSV_URL is required.", file=sys.stderr)
        return 1

    include_expired = os.environ.get("INCLUDE_EXPIRED", "").strip().lower() in {"1", "true", "yes"}

    raw_text = fetch_text(csv_url)
    delimiter = detect_delimiter(raw_text)
    reader = csv.DictReader(io.StringIO(raw_text), delimiter=delimiter)
    existing_map = load_existing_items(OUTPUT_PATH)

    now_iso = datetime.now(timezone.utc).isoformat()
    result_items = []

    for row in reader:
        item_id = (row.get("id") or "").strip()
        name = (row.get("name") or "").strip()
        if not item_id or not name:
            continue

        status = (row.get("status") or "active").strip() or "active"
        if status == "expired" and not include_expired:
            continue

        brand = (row.get("brand") or "").strip()
        jan_code = (row.get("jan_code") or "").strip()
        units = max(1, to_int(row.get("units"), 1))
        weight_g = to_float(row.get("weight_g"), 0.0)
        kcal = to_float(row.get("kcal"), 0.0)
        carb_g = to_float(row.get("carb_g"), 0.0)
        caffeine_mg = to_int(row.get("caffeine_mg"), 0)
        magnesium_mg = to_int(row.get("magnesium_mg"), 0)
        amino_g = to_float(row.get("amino_g"), 0.0)
        texture = (row.get("texture") or "").strip()
        drinkability_rating = (row.get("drinkability_rating") or "").strip()
        taste_note = (row.get("taste_note") or "").strip()
        review_url = (row.get("review_url") or "").strip()

        prev = existing_map.get(item_id, {})

        # catalog_price を優先（互換で price 列もフォールバック）、空なら前回JSONを維持
        raw_price = row.get("catalog_price")
        if raw_price is None or not str(raw_price).strip():
            raw_price = row.get("price")
        row_price = to_int(raw_price, 0)
        price = row_price if row_price > 0 else to_int(prev.get("price"), 0)

        price_no_tax_raw = (row.get("price_no_tax") or "").strip()
        price_no_tax = to_int(price_no_tax_raw, 0) if price_no_tax_raw else None

        search_query = (row.get("search_query") or "").strip() or name
        generated_urls = build_moshimo_search_urls(search_query)

        amazon_url = (row.get("amazon_url") or "").strip() or generated_urls["amazon_url"]
        rakuten_url = (row.get("rakuten_url") or "").strip() or generated_urls["rakuten_url"]
        yahoo_url = (row.get("yahoo_url") or "").strip() or generated_urls["yahoo_url"]
        aff_url = amazon_url or prev.get("aff_url", "")

        shop_name = prev.get("shop_name", "")
        free_shipping = bool(prev.get("free_shipping", False))
        price_updated_at = now_iso if row_price > 0 else prev.get("price_updated_at", "")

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
                "status": status,
                "units": units,
                "weight_g": weight_g,
                "kcal": kcal,
                "carb_g": carb_g,
                "caffeine_mg": caffeine_mg,
                "magnesium_mg": magnesium_mg,
                "amino_g": amino_g,
                "texture": texture,
                "drinkability_rating": drinkability_rating,
                "taste_note": taste_note,
                "review_url": review_url,
                "price": price,
                "price_no_tax": price_no_tax,
                "amazon_url": amazon_url,
                "rakuten_url": rakuten_url,
                "yahoo_url": yahoo_url,
                "aff_url": aff_url,
                "shop_name": shop_name,
                "free_shipping": free_shipping,
                "price_source": "sheet_msrp" if row_price > 0 else "manual_or_cache",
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
