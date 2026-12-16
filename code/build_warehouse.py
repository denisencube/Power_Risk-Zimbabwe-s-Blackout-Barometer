"""
BLACKOUT BAROMETER: ZIMBABWE
File 1 of 3 -> build_warehouse.py

What this file does (the 3 jobs, like a kitchen):
    1. COLLECT   - read the World Bank survey table
    2. CLEAN     - fix wrong / missing answers
    3. STORE     - put everything neatly in a data warehouse (star shape)

Run it with:   python code/build_warehouse.py
"""
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

# Where things live. Path(__file__) = this file, so it works from anywhere.
ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "warehouse" / "blackout_barometer.db"

# ---------------------------------------------------------------------------
# COLUMN MAP (the table you were asked to fill in).
# We checked BOTH questionnaires: the electricity questions use the SAME column
# names in 2016 and 2025 (c6 ... c11), so one map works for both years.
# The three "stratification" columns (sector, size, region) are different between
# the years, so we read their WORDS (labels) and translate them in one place below.
# ---------------------------------------------------------------------------
COLUMNS = {
    "had_outages": "c6",        # 1 = yes, 2 = no
    "outages_per_month": "c7",  # number of power cuts in a typical month
    "hours": "c8a",             # average length of a cut: hours part
    "minutes": "c8b",           # average length of a cut: minutes part
    "loss_pct": "c9a",          # yearly loss from cuts, % of sales
    "generator": "c10",         # 1 = yes, 2 = no
    "generator_share": "c11",   # % of electricity that comes from generator
    "workers": "l1",            # permanent full-time workers
    "sales": "d2",              # yearly sales in local currency (NOT comparable across years)
    "sector": "stratificationsectorcode",
    "size": "stratificationsizecode",
    "region": "stratificationregioncode",
    "weight": "wmedian",        # survey weight
}

WAVES = {
    2016: {"file": ROOT / "data" / "2016" / "Zimbabwe-2016-full-data.dta", **COLUMNS},
    2025: {"file": ROOT / "data" / "2025" / "Zimbabwe-2025-full-data.dta", **COLUMNS},
}

# The shared labels both years are translated into (so the years can be compared)
SECTOR_NAMES = {1: "Manufacturing", 2: "Retail", 3: "Other Services"}
SIZE_NAMES = {1: "Small (5-19)", 2: "Medium (20-99)", 3: "Large (100+)"}
REGION_NAMES = {1: "Harare", 2: "West (incl. Bulawayo)", 3: "East"}

# Translation from each survey's own words to our shared words.
# 2016 split manufacturing into 3 groups; 2025 has one. We merge them.
# 2016 had 4 regions (Harare, Bulawayo, Midlands, Manicaland); 2025 has Harare/West/East,
# where West = Bulawayo + Matabeleland + Midlands and East = Manicaland + Mashonaland + Masvingo.
SECTOR_TRANSLATE = {
    "Manufacturing": 1, "Food": 1, "Textiles & Garments": 1, "Other Manufacturing": 1,
    "Retail": 2,
    "Other Services": 3,
}
REGION_TRANSLATE = {
    "Harare": 1,
    "West": 2, "Bulawayo": 2, "Midlands": 2,
    "East": 3, "Manicaland": 3,
}


def size_translate(label: str) -> int:
    return {"Small": 1, "Medium": 2, "Large": 3}[str(label).split()[0]]


def clean_wave(year: int, cfg: dict) -> pd.DataFrame:
    """COLLECT + CLEAN one survey year. Returns a tidy table: 1 row = 1 business."""
    raw = pd.read_stata(cfg["file"], convert_categoricals=False)  # COLLECT (numbers)
    # Read the same three columns again, this time as WORDS (the file stores the words too)
    words = pd.read_stata(cfg["file"], convert_categoricals=True,
                          columns=[cfg["sector"], cfg["size"], cfg["region"]])

    out = pd.DataFrame()
    out["sector_id"] = words[cfg["sector"]].astype(str).map(SECTOR_TRANSLATE)
    out["size_id"] = words[cfg["size"]].astype(str).map(size_translate)
    out["region_id"] = words[cfg["region"]].astype(str).map(REGION_TRANSLATE)
    out["year"] = year

    # CLEAN step A: in this survey, -9 means "don't know". It is NOT a number.
    # We turn every negative answer into a blank (NaN) so it cannot spoil results.
    def num(col):
        s = pd.to_numeric(raw[col], errors="coerce")
        return s.where(s >= 0)

    had = raw[cfg["had_outages"]]          # 1 yes, 2 no, -9 don't know
    outages = num(cfg["outages_per_month"])
    hours = num(cfg["hours"])
    minutes = num(cfg["minutes"])
    loss = num(cfg["loss_pct"])

    # CLEAN step B: a firm that said "no power cuts" skipped the later questions.
    # Logically, no cuts = 0 cuts, 0 hours, 0 loss. We fill those zeros in.
    no_cuts = had == 2
    outages = outages.mask(no_cuts, 0)
    hours = hours.mask(no_cuts, 0)
    minutes = minutes.mask(no_cuts, 0)
    loss = loss.mask(no_cuts, 0)

    hours = hours.mask(outages == 0, 0)        # 0 cuts per month -> length question skipped
    minutes = minutes.mask(outages == 0, 0)

    out["had_outages"] = had.map({1: 1, 2: 0})                  # -9 becomes blank
    out["outages_per_month"] = outages
    out["hours_per_outage"] = hours + minutes.fillna(0) / 60    # hours + minutes/60
    out["loss_pct_sales"] = loss
    out["has_generator"] = raw[cfg["generator"]].map({1: 1, 2: 0})
    share = num(cfg["generator_share"])
    out["generator_share_pct"] = share.where(out["has_generator"] == 1, 0)  # no generator -> 0 %
    out["workers"] = num(cfg["workers"])
    out["sales_lcu"] = num(cfg["sales"])
    out["weight"] = raw[cfg["weight"]]

    # TRANSFORM: make new useful columns.
    # Hours without power in a month = (cuts per month) x (hours per cut)
    out["outage_hours_per_month"] = out["outages_per_month"] * out["hours_per_outage"]
    # "High loss" = firm lost 5% of sales or more (our own simple rule)
    out["high_loss"] = np.where(out["loss_pct_sales"].isna(), np.nan,
                                (out["loss_pct_sales"] >= 5).astype(float))

    # Safety check: every firm must have been translated into our shared labels
    assert out[["sector_id", "size_id", "region_id"]].notna().all().all(), "unmapped sector/size/region label"

    # CLEAN step C: remove exact duplicate rows (there should be none)
    return out.drop_duplicates()


def build_warehouse(df: pd.DataFrame) -> None:
    """STORE: build the STAR-shaped warehouse inside a SQLite file."""
    DB_PATH.parent.mkdir(exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()          # start fresh each time
    con = sqlite3.connect(DB_PATH)

    # The points of the star: DIMENSION tables (the LABELS)
    pd.DataFrame({"sector_id": list(SECTOR_NAMES), "sector_name": list(SECTOR_NAMES.values())}) \
        .to_sql("dim_sector", con, index=False)
    pd.DataFrame({"size_id": list(SIZE_NAMES), "size_name": list(SIZE_NAMES.values())}) \
        .to_sql("dim_size", con, index=False)
    pd.DataFrame({"region_id": list(REGION_NAMES), "region_name": list(REGION_NAMES.values())}) \
        .to_sql("dim_region", con, index=False)
    pd.DataFrame({"year": sorted(df["year"].unique())}).to_sql("dim_year", con, index=False)

    # The middle of the star: the FACT table (the NUMBERS)
    fact = df.reset_index(drop=True)
    fact.insert(0, "firm_id", fact.index + 1)
    fact.to_sql("fact_outages", con, index=False)
    con.commit()
    con.close()


def run_example_queries() -> None:
    """QUERY: ask the warehouse questions in SQL (this is the 'reporting' part)."""
    con = sqlite3.connect(DB_PATH)
    queries = {
        "0) 2016 vs 2025: share of firms with power cuts, and average hours without power per month":
        """SELECT y.year,
                  COUNT(*)                                       AS firms,
                  ROUND(100.0 * AVG(f.had_outages), 1)           AS pct_with_power_cuts,
                  ROUND(AVG(f.outage_hours_per_month), 1)        AS avg_hours_without_power_per_month
           FROM fact_outages f JOIN dim_year y ON f.year = y.year
           GROUP BY y.year""",
        "1) Firms per sector, how often power cuts happen, and hours without power":
        """SELECT s.sector_name,
                  COUNT(*)                                  AS firms,
                  ROUND(AVG(f.outages_per_month), 1)        AS avg_cuts_per_month,
                  ROUND(AVG(f.outage_hours_per_month), 1)   AS avg_hours_without_power_per_month
           FROM fact_outages f JOIN dim_sector s ON f.sector_id = s.sector_id
           GROUP BY s.sector_name""",
        "2) Average yearly loss (% of sales): firms WITH vs WITHOUT a generator":
        """SELECT CASE f.has_generator WHEN 1 THEN 'Has generator' ELSE 'No generator' END AS generator,
                  COUNT(f.loss_pct_sales)            AS firms_with_loss_answer,
                  ROUND(AVG(f.loss_pct_sales), 2)    AS avg_loss_pct_sales
           FROM fact_outages f
           WHERE f.has_generator IS NOT NULL
           GROUP BY f.has_generator""",
        "3) Share of firms with HIGH loss (5%+ of sales), by size":
        """SELECT z.size_name,
                  COUNT(f.high_loss)                   AS firms_with_answer,
                  ROUND(100.0 * AVG(f.high_loss), 1)   AS pct_high_loss
           FROM fact_outages f JOIN dim_size z ON f.size_id = z.size_id
           GROUP BY z.size_name""",
    }
    for title, sql in queries.items():
        print("\n" + title)
        print(pd.read_sql(sql, con).to_string(index=False))
    con.close()


if __name__ == "__main__":
    frames = [clean_wave(year, cfg) for year, cfg in WAVES.items()]
    data = pd.concat(frames, ignore_index=True)          # stack the years together
    print("Rows loaded:", len(data), "->", data.groupby("year").size().to_dict())
    print("Blank (missing) answers per column:\n", data.isna().sum().to_string())
    build_warehouse(data)
    print("\nWarehouse built at:", DB_PATH)
    run_example_queries()
