"""Read 3 source files → produce de-identified data/*.json for the dashboard."""
from __future__ import annotations
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "source"
OUT = ROOT.parent / "data"
OUT.mkdir(exist_ok=True)

# Standard 5 device categories
CATS = ["iPad", "Android", "Chromebook", "Windows", "Mac"]

# ---------- helpers ----------

def categorize_f1(os_, model) -> str | None:
    """Map File 1 row to one of CATS, or None to skip."""
    os_ = ("" if pd.isna(os_) else str(os_)).strip()
    m = ("" if pd.isna(model) else str(model)).lower()
    if os_ == "iOS":
        return "iPad"
    if os_ == "ChromeOS":
        return "Chromebook"
    if os_ == "Windows":
        return "Windows"
    if os_ in ("MacOS", "macOS"):
        return "Mac"
    if os_ == "Android":
        return "Android"
    return None


def school_type(sch_id: str, name: str) -> tuple[str, str]:
    """Return (category: 公立/私立/其他, level: 國小/國中/高中/高職/特殊/幼兒園/其他)."""
    name = name or ""
    is_private = ("私立" in name) or ("財團法人" in name)
    category = "私立" if is_private else "公立"
    if "推動辦公室" in name or sch_id == "309999":
        return ("行政", "行政")
    if "幼兒園" in name or "幼稚園" in name:
        level = "幼兒園"
    elif "特殊教育" in name or "啟聰" in name or "啟明" in name:
        level = "特殊"
    elif "實驗中學" in name or "實驗高級" in name:
        level = "高中"
    elif "實驗國民小學" in name or "實驗國小" in name:
        level = "國小"
    elif "國民小學" in name or "國小" in name:
        level = "國小"
    elif "國民中學" in name or "國中" in name:
        level = "國中"
    elif "高級商業" in name or "高級工業" in name or "高級工農" in name or "職業學校" in name:
        level = "高職"
    elif "高級中學" in name or "高中" in name or "高級中等" in name:
        level = "高中"
    else:
        level = "其他"
    return (category, level)


def district_from_name(name: str) -> str:
    """Extract 行政區 from school name e.g. '臺北市松山區XX' → '松山'."""
    m = re.search(r"臺北市([一-鿿]{2})區", name or "")
    if m:
        return m.group(1)
    return ""


def safe_int(v) -> int:
    try:
        if pd.isna(v):
            return 0
        return int(float(v))
    except (ValueError, TypeError):
        return 0


def compute_err(self_n: int, online_n: int) -> float:
    denom = max(self_n, online_n, 1)
    return abs(self_n - online_n) / denom


# ---------- load File 1: 計畫載具清單 ----------

def load_file1():
    print("→ 讀 File 1 計畫載具清單 …")
    path = SRC / "20260511_計畫載具清單.xlsx"
    df = pd.read_excel(path, sheet_name="計畫總載具清單(各縣市)", engine="openpyxl")
    df = df[df["city"] == "臺北市"].copy()
    df["sch_id"] = df["sch_id"].astype(str)
    df["category"] = df.apply(
        lambda r: categorize_f1(r.get("operatingSystem", ""), r.get("model", "")),
        axis=1,
    )
    df = df.dropna(subset=["category"])

    # Aggregate online count by school × category
    online = (
        df.groupby(["sch_id", "sch_name", "category"]).size()
        .unstack(fill_value=0).reset_index()
    )
    for c in CATS:
        if c not in online.columns:
            online[c] = 0

    # Brand/model breakdown by school (for drilldown)
    df["brand"] = df["model"].astype(str).str.extract(
        r"^(Apple|Samsung|ASUS|Acer|HP|Dell|Lenovo|Microsoft|Google|iPad)", expand=False
    ).fillna("其他")
    # Refine: iPad's brand should be Apple
    df.loc[df["category"] == "iPad", "brand"] = "Apple"

    # Last sync recency
    now = pd.Timestamp.now()
    df["lastsynctime"] = pd.to_datetime(df["lastsynctime"], errors="coerce")
    df["sync_age_days"] = (now - df["lastsynctime"]).dt.days

    return df, online


# ---------- load File 2: 教育局調查表 ----------

def load_file2():
    print("→ 讀 File 2 教育局調查表 …")
    path = SRC / "【教育局】各級學校數位學習載具使用現況與資源需求調查表_1150504_莊子琳.xlsx"
    status = pd.read_excel(path, sheet_name="填報狀況資料", engine="openpyxl", header=0)
    status.columns = ["代碼", "單位名稱", "填報狀況", "填表日期", "填表時間", "填表者", "燈號"]
    status["代碼"] = status["代碼"].astype(str)

    units = pd.read_excel(path, sheet_name="單位資料", engine="openpyxl", header=0)
    # First row of units is "代碼 / 單位名稱 / B4 / B5 / B6 / B7 / B8 / B9 / B11 / B13"
    units.columns = [str(c) for c in units.columns]
    units = units.rename(columns={
        "代碼": "代碼",
        "單位名稱": "單位名稱",
        "B4": "iPad", "B5": "Android", "B6": "Chromebook",
        "B7": "Windows", "B8": "Mac",
        "B9": "充電車", "B11": "MDM方式", "B13": "需求類型",
    })
    units["代碼"] = units["代碼"].astype(str)
    for c in CATS + ["充電車"]:
        units[c] = units[c].apply(safe_int)

    return status, units


# ---------- load File 3: 精進方案私校清冊 ----------

def load_file3():
    print("→ 讀 File 3 精進方案私校清冊 …")
    path = SRC / "精進方案_私立國中小設備清冊1140731更新.ods"
    sheets = pd.read_excel(path, sheet_name=None, engine="odf")
    # Each sheet name is e.g. "臺北市私立育達高級中等學校(國小部)_4項"
    rows = []
    for sheet_name, df in sheets.items():
        # Strip trailing "_NN項"
        school_name = re.sub(r"_\d+項$", "", sheet_name)
        if df.empty:
            continue
        df = df.copy()
        df["__school"] = school_name
        rows.append(df)
    if not rows:
        return pd.DataFrame()
    big = pd.concat(rows, ignore_index=True)
    # Standardize columns - they may be: 序號, 放置學校/機關名稱, 財產編號, 財產名稱, 財產分號, 廠牌, 型式, 設備序號, 廠商, 備註
    # Some sheets may have extra/missing columns; rename by position
    expected = ["序號", "放置學校", "財產編號", "財產名稱", "財產分號", "廠牌", "型式", "設備序號", "廠商", "備註"]
    big.columns = expected[: len(big.columns)] + list(big.columns[len(expected):])

    # Categorize by 財產名稱 + 型式
    def cat_f3(row):
        name = str(row.get("財產名稱", ""))
        typ = str(row.get("型式", "")).lower()
        if "充電器" in name or "充電車" in typ:
            return "充電車"
        if "ipad" in typ:
            return "iPad"
        if "chromebook" in typ:
            return "Chromebook"
        if "windows" in typ or "win10" in typ or "win11" in typ:
            return "Windows"
        if "mac" in typ:
            return "Mac"
        if "android" in typ:
            return "Android"
        if "平板" in typ:
            # 平板 without explicit OS — check 廠牌
            brand = str(row.get("廠牌", "")).lower()
            if "apple" in brand:
                return "iPad"
            if "asus" in brand or "acer" in brand:
                return "Chromebook"  # default guess for non-Apple tablets in 精進
            return "Android"
        return "其他"

    big["category"] = big.apply(cat_f3, axis=1)
    return big


# ---------- merge & build ----------

def main():
    f1_df, online = load_file1()
    status, units = load_file2()
    f3 = load_file3()

    # School name → list of (sch_id from File 1/2) for fuzzy matching File 3
    name_to_id = {}
    for _, r in status.iterrows():
        name_to_id[r["單位名稱"]] = r["代碼"]
    # Also include File 1's sch_name
    for _, r in f1_df[["sch_id", "sch_name"]].drop_duplicates().iterrows():
        name_to_id.setdefault(r["sch_name"], r["sch_id"])

    # Map File 3 sheet school names → sch_id by keyword + section disambiguation
    def fuzzy_match(name: str) -> str | None:
        if not name:
            return None
        section = ""
        if "(國小部)" in name:
            section = "國小"
        elif "(國中部)" in name:
            section = "國中"
        # Extract keyword: 私立XXX… or first 2-3 chars
        m = re.search(r"私立([一-鿿]{2,3})(?:女子|男子)?(?:高級|國民|高中|中學|小學)", name)
        if not m:
            m = re.search(r"^([一-鿿]{2,3})(?:高中|高級|國民)", name)
        if not m:
            return None
        keyword = m.group(1)
        candidates = [(n, sid) for n, sid in name_to_id.items() if keyword in n]
        if not candidates:
            return None
        if len(candidates) == 1:
            return candidates[0][1]
        # Disambiguate by section
        if section == "國小":
            for _, sid in candidates:
                if len(sid) >= 4 and sid[3] == "6":
                    return sid
        elif section == "國中":
            for _, sid in candidates:
                if len(sid) >= 4 and sid[3] == "5":
                    return sid
        return candidates[0][1]

    if not f3.empty:
        f3["sch_id_matched"] = f3["__school"].apply(fuzzy_match)
        unmatched = f3[f3["sch_id_matched"].isna()]["__school"].unique()
        if len(unmatched):
            print(f"  ⚠️ {len(unmatched)} 校未對應到代碼: {list(unmatched)[:5]}")

    # Aggregate File 3 by sch_id × category
    if not f3.empty:
        f3_agg = (
            f3.dropna(subset=["sch_id_matched"])
              .groupby(["sch_id_matched", "category"]).size()
              .unstack(fill_value=0).reset_index().rename(columns={"sch_id_matched": "sch_id"})
        )
        for c in CATS:
            if c not in f3_agg.columns:
                f3_agg[c] = 0
    else:
        f3_agg = pd.DataFrame(columns=["sch_id"] + CATS)

    # Build schools.json
    schools = []
    status_by_id = {r["代碼"]: r for _, r in status.iterrows()}
    units_by_id = {r["代碼"]: r for _, r in units.iterrows()}
    online_by_id = {r["sch_id"]: r for _, r in online.iterrows()}
    jingjin_by_id = {r["sch_id"]: r for _, r in f3_agg.iterrows()}

    all_ids = set(status_by_id) | set(units_by_id) | set(online_by_id)

    for sid in sorted(all_ids):
        st = status_by_id.get(sid)
        un = units_by_id.get(sid)
        on = online_by_id.get(sid)
        jj = jingjin_by_id.get(sid)

        name = None
        if st is not None:
            name = st.get("單位名稱")
        if not name and un is not None:
            name = un.get("單位名稱")
        if not name and on is not None:
            name = on["sch_name"]
        if not name:
            continue

        cat, level = school_type(sid, name)
        if cat == "行政":
            # Skip 推動辦公室 / 行政單位 from main list
            continue
        if level == "幼兒園":
            # Exclude kindergartens from main table (out of scope)
            continue

        reported = st is not None and str(st.get("填報狀況", "")).startswith("Y")
        light_raw = str(st.get("燈號", "") if st is not None else "")
        light_letter = light_raw[0] if light_raw else ""  # G / Y / R

        devices = {}
        worst_err = 0.0
        any_data = False
        for c in CATS:
            self_n = safe_int(un[c]) if un is not None else 0
            online_n = safe_int(on[c]) if on is not None else 0
            jingjin_n = safe_int(jj[c]) if jj is not None else 0
            # Adjusted self = 自填 + 精進（精進在 File 2 是被排除的）
            adjusted = self_n + jingjin_n
            err = compute_err(adjusted, online_n)
            if self_n or online_n or jingjin_n:
                any_data = True
            if adjusted or online_n:
                worst_err = max(worst_err, err)
            devices[c] = {
                "self": self_n,
                "online": online_n,
                "jingjin": jingjin_n,
                "diff": online_n - adjusted,
                "err": round(err, 4),
            }

        # Consistency light
        if not reported:
            consistency = "U"  # 未填報
        elif worst_err <= 0.05:
            consistency = "G"
        elif worst_err <= 0.20:
            consistency = "Y"
        else:
            consistency = "R"

        # 充電車 (extra)
        charger_self = safe_int(un["充電車"]) if un is not None else 0
        charger_jingjin = safe_int(jj.get("充電車", 0)) if jj is not None else 0

        schools.append({
            "sch_id": sid,
            "sch_name": name,
            "category": cat,
            "level": level,
            "district": district_from_name(name),
            "reported": reported,
            "fill_date": str(st["填表日期"]) if st is not None and reported else "",
            "filing_light": light_letter,
            "consistency_light": consistency,
            "worst_err": round(worst_err, 4),
            "has_jingjin": bool(jj is not None and any(safe_int(jj.get(c, 0)) for c in CATS)),
            "devices": devices,
            "charger": {"self": charger_self, "jingjin": charger_jingjin},
            "mdm_mode": safe_int(un["MDM方式"]) if un is not None else 0,
            "demand_type": safe_int(un["需求類型"]) if un is not None else 0,
        })

    # Build overview.json
    totals = {
        "school_count": len(schools),
        "reported": sum(1 for s in schools if s["reported"]),
        "green": sum(1 for s in schools if s["consistency_light"] == "G"),
        "yellow": sum(1 for s in schools if s["consistency_light"] == "Y"),
        "red": sum(1 for s in schools if s["consistency_light"] == "R"),
        "unreported": sum(1 for s in schools if s["consistency_light"] == "U"),
        "private_count": sum(1 for s in schools if s["category"] == "私立"),
        "with_jingjin": sum(1 for s in schools if s["has_jingjin"]),
    }
    by_device = {}
    for c in CATS:
        by_device[c] = {
            "self": sum(s["devices"][c]["self"] for s in schools),
            "online": sum(s["devices"][c]["online"] for s in schools),
            "jingjin": sum(s["devices"][c]["jingjin"] for s in schools),
        }
        by_device[c]["diff"] = by_device[c]["online"] - by_device[c]["self"]

    overview = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_dates": {
            "計畫載具清單": "2026-05-11",
            "教育局調查表": "115-05-04",
            "精進方案私校清冊": "114-07-31",
        },
        "totals": totals,
        "by_device": by_device,
        "levels": sorted({s["level"] for s in schools}),
        "districts": sorted(d for d in {s["district"] for s in schools} if d),
    }

    # Build device_models.json (drilldown)
    print("→ 建立 drilldown 資料 …")
    drilldown = {}
    for sid, sub in f1_df.groupby("sch_id"):
        # Top brands
        brands = sub["brand"].value_counts().head(10).to_dict()
        # Top models (mask if too specific - keep model name as-is, no serial)
        models = (
            sub["model"].fillna("(unknown)").value_counts().head(8)
            .reset_index().rename(columns={"index": "name", "model": "count"})
        )
        models.columns = ["name", "count"]
        models_list = models.to_dict(orient="records")

        # Sync age summary
        ages = sub["sync_age_days"].dropna()
        sync = {
            "within_7d": int((ages <= 7).sum()),
            "within_30d": int((ages.between(8, 30)).sum()),
            "older": int((ages > 30).sum()),
            "unknown": int(sub["sync_age_days"].isna().sum()),
        }
        drilldown[str(sid)] = {
            "by_brand": brands,
            "top_models": models_list,
            "last_sync_summary": sync,
        }

    # Add jingjin breakdown if available
    if not f3.empty:
        for sid, sub in f3.dropna(subset=["sch_id_matched"]).groupby("sch_id_matched"):
            sid_s = str(sid)
            entry = drilldown.setdefault(sid_s, {})
            jj_models = (
                sub.groupby(["category", "廠牌", "型式"]).size()
                .reset_index(name="count").sort_values("count", ascending=False).head(10)
                .to_dict(orient="records")
            )
            entry["jingjin_breakdown"] = jj_models

    # Write outputs
    (OUT / "schools.json").write_text(
        json.dumps(schools, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    (OUT / "overview.json").write_text(
        json.dumps(overview, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (OUT / "device_models.json").write_text(
        json.dumps(drilldown, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )

    print(f"\n✅ 產出完成（{datetime.now():%Y-%m-%d %H:%M:%S}）")
    print(f"   schools.json      {len(schools)} 校")
    print(f"   overview.json     KPI 摘要")
    print(f"   device_models.json {len(drilldown)} 校 drilldown")
    print(f"\n📊 燈號分布：🟢 {totals['green']}  🟡 {totals['yellow']}  🔴 {totals['red']}  ⚫ 未填 {totals['unreported']}")


if __name__ == "__main__":
    main()
