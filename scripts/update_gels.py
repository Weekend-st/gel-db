import csv
import io
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

RAKUTEN_API_URL = "https://app.rakuten.co.jp/services/api/IchibaItem/Search/20220601"
OUTPUT_PATH = Path("public/gels.json")


def fetch_text(url: str, timeout: int = 20) -> str:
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


def load_existing_prices(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        items = data.get("items", []) if isinstance(data, dict) else []
        return {item["id"]: item for item in items if "id" in item}
    except Exception:
        return {}


def query_rakuten(app_id: str, affiliate_id: str, keyword: str) -> dict | None:
    params = {
        "applicationId": app_id,
        "keyword": keyword,
        "hits": 5,
        "sort": "+itemPrice",  # 安い順
        "format": "json",
        "formatVersion": 2,
    }
    if affiliate_id:
        params["affiliateId"] = affiliate_id

    url = f"{RAKUTEN_API_URL}?{urllib.parse.urlencode(params)}"
    raw = fetch_text(url)
    payload = json.loads(raw)
    items = payload.get("Items") or []
    if not items:
        return None

    top = items[0]
    price = to_int(top.get("itemPrice"), 0)
    if price <= 0:
        return None

    aff_url = top.get("affiliateUrl") or top.get("itemUrl") or ""
    shop_name = top.get("shopName") or ""
    postage_flag = to_int(top.get("postageFlag"), 0)  # 0:送料込, 1:送料別

    return {
        "price": price,
        "aff_url": aff_url,
        "shop_name": shop_name,
        "free_shipping": postage_flag == 0,
        "matched_title": top.get("itemName") or "",
    }


def main() -> int:
    csv_url = os.environ.get("SHEET_CSV_URL", "").strip()
    app_id = os.environ.get("RAKUTEN_APP_ID", "").strip()
    aff_id = os.environ.get("RAKUTEN_AFF_ID", "").strip()

    if not csv_url:
        print("ERROR: SHEET_CSV_URL is required.", file=sys.stderr)
        return 1
    if not app_id:
        print("ERROR: RAKUTEN_APP_ID is required.", file=sys.stderr)
        return 1

    csv_text = fetch_text(csv_url)
    reader = csv.DictReader(io.StringIO(csv_text))
    existing_map = load_existing_prices(OUTPUT_PATH)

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
        manual_aff_url = (row.get("rakuten_aff_id") or "").strip()

        prev = existing_map.get(item_id, {})
        rakuten_hit = None

        # 1) JANコード検索 -> 2) ブランド+商品名検索の順で試行
        queries = [q for q in [jan_code, f"{brand} {name}".strip()] if q]
        for q in queries:
            try:
                rakuten_hit = query_rakuten(app_id, aff_id, q)
                time.sleep(1.1)  # APIレート制限配慮
                if rakuten_hit:
                    break
            except Exception as exc:
                print(f"WARN: Rakuten API error for {item_id} ({q}): {exc}", file=sys.stderr)
                time.sleep(1.1)

        if rakuten_hit:
            price = rakuten_hit["price"]
            aff_url = rakuten_hit["aff_url"] or manual_aff_url
            shop_name = rakuten_hit["shop_name"]
            free_shipping = rakuten_hit["free_shipping"]
            price_source = "rakuten_api"
            price_updated_at = now_iso
        else:
            price = to_int(prev.get("price"), 0)
            aff_url = manual_aff_url or prev.get("aff_url", "")
            shop_name = prev.get("shop_name", "")
            free_shipping = bool(prev.get("free_shipping", False))
            price_source = "fallback_cache" if price > 0 else "none"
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
                "price_source": price_source,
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
