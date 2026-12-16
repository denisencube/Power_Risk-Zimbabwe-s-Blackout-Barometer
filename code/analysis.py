"""
BLACKOUT BAROMETER: ZIMBABWE
File 2 of 3 -> analysis.py  (the DATA MINING part)

Two techniques:
    A) CLUSTERING      - sort similar firms into piles (nobody tells the computer the piles)
    B) CLASSIFICATION  - learn to guess "will this firm have HIGH loss?" (a decision tree)

Run it with:   python code/analysis.py
(app.py also imports the functions below, so the dashboard uses the same code.)
"""
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import accuracy_score, confusion_matrix, precision_score, recall_score, silhouette_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier, export_text

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "warehouse" / "blackout_barometer.db"

# The measurements the clustering will look at
CLUSTER_FEATURES = ["outages_per_month", "hours_per_outage", "loss_pct_sales",
                    "has_generator", "generator_share_pct"]
# The clues the decision tree may use to guess high loss (loss itself is NOT allowed: that
# would be cheating, like looking at the answer before the exam)
TREE_FEATURES = ["outages_per_month", "hours_per_outage", "has_generator",
                 "generator_share_pct", "log_workers", "sector_id", "size_id", "region_id"]


def load_data() -> pd.DataFrame:
    """Ask the WAREHOUSE for one big readable table (joins the star back together)."""
    con = sqlite3.connect(DB_PATH)
    sql = """
        SELECT f.*, s.sector_name, z.size_name, r.region_name
        FROM fact_outages f
        JOIN dim_sector s ON f.sector_id = s.sector_id
        JOIN dim_size   z ON f.size_id   = z.size_id
        JOIN dim_region r ON f.region_id = r.region_id
    """
    df = pd.read_sql(sql, con)
    con.close()
    df["log_workers"] = np.log1p(df["workers"])   # logs tame very big firms
    return df


# ----------------------------------------------------------- 2016 vs 2025
def weighted_mean(df: pd.DataFrame, col: str) -> float:
    """Average that counts each firm by its SURVEY WEIGHT (how many firms it stands for)."""
    d = df.dropna(subset=[col, "weight"])
    return float((d[col] * d["weight"]).sum() / d["weight"].sum()) if len(d) else float("nan")


def compare_years(df: pd.DataFrame, by: str | None = None) -> pd.DataFrame:
    """Key measures for each year (optionally split by sector/size/region).
    Uses survey weights so each year's firms are scaled to the firms they represent."""
    keys = ["year"] if by is None else [by, "year"]
    rows = []
    for key, g in df.groupby(keys):
        key = key if isinstance(key, tuple) else (key,)
        row = dict(zip(keys, key))
        row["firms"] = len(g)
        row["% with power cuts"] = 100 * weighted_mean(g, "had_outages")
        row["Cuts per month"] = weighted_mean(g, "outages_per_month")
        row["Hours without power / month"] = weighted_mean(g, "outage_hours_per_month")
        row["% with generator"] = 100 * weighted_mean(g, "has_generator")
        row["% with high loss (5%+ of sales)"] = 100 * weighted_mean(g, "high_loss")
        # Loss: frequency x severity. Severity = firms that HAD cuts and answered.
        freq = weighted_mean(g, "had_outages")
        severity = weighted_mean(g[g["had_outages"] == 1], "loss_pct_sales")
        row["Loss when cuts happen (% of sales)"] = severity
        row["Expected loss per firm (% of sales)"] = freq * severity
        rows.append(row)
    return pd.DataFrame(rows).round(1)


# ------------------------------------------------------------------ CLUSTERING
def run_clustering(df: pd.DataFrame, k: int = 3):
    """Sort firms into k piles with K-means. Returns (df_with_cluster_column, profile_table)."""
    data = df.dropna(subset=CLUSTER_FEATURES).copy()        # firms with all answers
    X = StandardScaler().fit_transform(data[CLUSTER_FEATURES])   # put all columns on same scale
    model = KMeans(n_clusters=k, random_state=42, n_init=10).fit(X)
    data["cluster"] = model.labels_

    # Give each pile a plain-language NAME by looking at what is typical in it
    profile = data.groupby("cluster")[CLUSTER_FEATURES].mean()
    profile["firms"] = data.groupby("cluster").size()
    names = {}
    for c, row in profile.iterrows():
        if row["loss_pct_sales"] >= profile["loss_pct_sales"].max() - 1e-9:
            names[c] = "Hardest hit"
        elif row["has_generator"] >= 0.5:
            names[c] = "Some cuts, generator backup"
        else:
            names[c] = "Few short cuts, no generator"
    # if two piles ended up with the same name, add the pile number to tell them apart
    seen = {}
    for c, n in names.items():
        seen.setdefault(n, []).append(c)
    for n, cs in seen.items():
        if len(cs) > 1:
            for c in cs:
                names[c] = f"{n} (group {c})"
    data["cluster_name"] = data["cluster"].map(names)
    profile.insert(0, "cluster_name", profile.index.map(names))
    return data, profile.round(2)


def pick_k(df: pd.DataFrame, k_range=range(2, 7)) -> pd.DataFrame:
    """Try several pile counts; a higher silhouette score = neater piles."""
    data = df.dropna(subset=CLUSTER_FEATURES)
    X = StandardScaler().fit_transform(data[CLUSTER_FEATURES])
    rows = []
    for k in k_range:
        labels = KMeans(n_clusters=k, random_state=42, n_init=10).fit_predict(X)
        rows.append({"k (number of piles)": k, "silhouette": round(silhouette_score(X, labels), 3)})
    return pd.DataFrame(rows)


# -------------------------------------------------------------- CLASSIFICATION
def run_tree(df: pd.DataFrame, max_depth: int = 3):
    """Learn to guess high_loss. Returns a dict with the model, accuracy, rules, etc."""
    data = df.dropna(subset=TREE_FEATURES + ["high_loss"]).copy()
    X, y = data[TREE_FEATURES], data["high_loss"].astype(int)

    # Learn on 80% of firms, then TEST on the 20% the tree has never seen
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
    tree = DecisionTreeClassifier(max_depth=max_depth, class_weight="balanced",
                                  min_samples_leaf=5, random_state=42).fit(X_tr, y_tr)
    pred = tree.predict(X_te)

    majority = max(y_te.mean(), 1 - y_te.mean())   # accuracy of always guessing "most common"
    importance = pd.Series(tree.feature_importances_, index=TREE_FEATURES)
    return {
        "tree": tree,
        "n_firms": len(data),
        "share_high_loss": round(y.mean() * 100, 1),
        "accuracy": round(accuracy_score(y_te, pred) * 100, 1),
        "baseline": round(majority * 100, 1),
        "recall": round(recall_score(y_te, pred) * 100, 1),        # of REAL high-loss firms, how many did we catch?
        "precision": round(precision_score(y_te, pred, zero_division=0) * 100, 1),  # of our "high loss" alarms, how many were right?
        "n_test": len(y_te),
        "confusion": confusion_matrix(y_te, pred),
        "rules": export_text(tree, feature_names=TREE_FEATURES),
        "importance": importance[importance > 0].sort_values(ascending=False).round(3),
    }


if __name__ == "__main__":
    df = load_data()
    print("=== 2016 vs 2025 (survey-weighted) ===")
    print(compare_years(df).to_string(index=False))
    print(compare_years(df, by="sector_name").to_string(index=False))
    print("\n=== A) CLUSTERING ===")
    print(pick_k(df).to_string(index=False))
    clustered, profile = run_clustering(df, k=3)
    print("\nFirms used:", len(clustered))
    print(profile.to_string())
    print("\nSector mix inside each pile:")
    print(pd.crosstab(clustered["cluster_name"], clustered["sector_name"]).to_string())
    print("\nYear mix inside each pile:")
    print(pd.crosstab(clustered["cluster_name"], clustered["year"]).to_string())

    print("\n=== B) CLASSIFICATION (decision tree) ===")
    r = run_tree(df)
    print("Firms used:", r["n_firms"], "| share with high loss:", r["share_high_loss"], "%")
    print("Accuracy on unseen firms:", r["accuracy"], "%  (always-guess-'no' baseline:", r["baseline"], "%)")
    print("Recall (real high-loss firms caught):", r["recall"], "% | Precision (alarms that were right):", r["precision"], "% | test firms:", r["n_test"])
    print("Confusion matrix [[true no, wrong yes],[missed yes, true yes]]:\n", r["confusion"])
    print("\nMost useful clues:\n", r["importance"].to_string())
    print("\nTree rules:\n", r["rules"])
