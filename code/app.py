"""
BLACKOUT BAROMETER: ZIMBABWE
File 3 of 3 -> app.py  (the DASHBOARD: the pretty plate)

Run it with:   py -m streamlit run code/app.py
(First run build_warehouse.py once, so the warehouse exists.)
"""
import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from analysis import DB_PATH, compare_years, load_data, pick_k, run_clustering, run_tree

st.set_page_config(page_title="Blackout Barometer: Zimbabwe", layout="wide")

if not DB_PATH.exists():
    st.error("The warehouse is not built yet. Run:  py code/build_warehouse.py")
    st.stop()

df = load_data()
years_available = sorted(df.year.unique())

# ------------------------------------------------------------------ HEADER
st.title("Blackout Barometer: Zimbabwe")
st.write(
    "**Problem:** When ZESA cuts the power, firms lose money, but not equally. "
    "**Purpose:** find out which firms are hit hardest and why, and whether things changed "
    f"between 2016 and 2025. We use the World Bank Enterprise Survey ({len(df)} firms in total), "
    "stored in a data warehouse and analysed with data mining."
)

# ------------------------------------------------------------------ FILTERS
st.sidebar.header("Filter the firms")
sectors = st.sidebar.multiselect("Sector", sorted(df.sector_name.unique()), default=sorted(df.sector_name.unique()))
sizes = st.sidebar.multiselect("Size", sorted(df.size_name.unique()), default=sorted(df.size_name.unique()))
regions = st.sidebar.multiselect("Region", sorted(df.region_name.unique()), default=sorted(df.region_name.unique()))
years = st.sidebar.multiselect("Survey year (for section 1)", years_available, default=years_available)

base = df[df.sector_name.isin(sectors) & df.size_name.isin(sizes) & df.region_name.isin(regions)]
view = base[base.year.isin(years)]

if view.empty:
    st.warning("No firms match these filters.")
    st.stop()

# ------------------------------------------------------------------ 1. BIG PICTURE
st.header("1. The big picture")
st.caption("Section 1 counts the firms we surveyed. Section 2 is the real picture, using weights.")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Firms", len(view))
c2.metric("Had power cuts", f"{view.had_outages.mean() * 100:.0f}%")
c3.metric("Avg cuts / month (all firms)", f"{view.outages_per_month.mean():.1f}")
c4.metric("Own a generator", f"{view.has_generator.mean() * 100:.0f}%")

left, right = st.columns(2)
with left:
    st.subheader("Hours without power per month, by sector")
    st.bar_chart(view.groupby("sector_name")["outage_hours_per_month"].mean())
with right:
    st.subheader("Firms with HIGH loss (5%+ of sales), by sector (%)")
    st.bar_chart(view.groupby("sector_name")["high_loss"].mean() * 100)

left, right = st.columns(2)
with left:
    st.subheader("Hours without power per month, by size")
    st.bar_chart(view.groupby("size_name")["outage_hours_per_month"].mean())
with right:
    st.subheader("Hours without power per month, by region")
    st.bar_chart(view.groupby("region_name")["outage_hours_per_month"].mean())

st.caption(
    "Note: firms that own generators report MORE loss on average than firms without. That does "
    "not mean generators cause loss. This may be because firms that suffer cuts are the ones "
    "that buy generators. The data cannot prove it."
)

# ------------------------------------------------------------------ 2. 2016 vs 2025
st.header("2. Did things change? 2016 vs 2025")
if len(years_available) < 2:
    st.info("Only one survey year is in the warehouse.")
else:
    st.write(
        "These figures use **survey weights**, so each firm counts for the number of similar firms "
        "it represents. (Plain averages would let the survey's sampling plan distort the comparison.) "
        "The sector, size and region filters on the left still apply."
    )
    overall = compare_years(base)
    st.dataframe(overall.set_index("year"))

    measures = ["% with power cuts", "Hours without power / month", "% with high loss (5%+ of sales)"]
    cols = st.columns(len(measures))
    for col, m in zip(cols, measures):
        with col:
            st.subheader(m)
            st.bar_chart(overall.set_index("year")[m])

    st.subheader("By sector")
    by_sector = compare_years(base, by="sector_name")
    pick = st.selectbox("Measure", measures[:3] + ["% with generator", "Loss when cuts happen (% of sales)", "Expected loss per firm (% of sales)"])
    st.bar_chart(by_sector.pivot(index="sector_name", columns="year", values=pick))
    with st.expander("See the table"):
        st.dataframe(by_sector.set_index(["sector_name", "year"]))

    with st.expander("Read this before drawing conclusions (fair-comparison notes)"):
        st.markdown(
            "- **Different samples.** 2016 asked 600 firms in 4 regions (Harare, Bulawayo, Midlands, Manicaland). "
            "2025 asked 360 firms across Harare, West and East. We merged regions into those three groups, "
            "so 'East' in 2016 is Manicaland only.\n"
            "- **Sectors merged.** 2016 split manufacturing into food, garments and other. We merged them to match 2025.\n"
            "- **More 'don't know' answers in 2016.** 61 firms with power cuts could not say how many a month, "
            "so those firms are left out of the cut and hours figures.\n"
            "- **Money is not compared.** Sales and losses in local currency are not comparable across the "
            "currency changes, so we only compare percentages and hours.\n"
            "- **Small groups are shaky.** A sector in one year may have only about 100 firms, so differences "
            "of a few points can be chance. This shows direction, not exact amounts."
        )

# ------------------------------------------------------------------ 3. CLUSTERING
st.header("3. Data mining A: clustering (sorting firms into piles)")
clustered, profile = run_clustering(df, k=3)
st.write("The computer sorted firms from both years into 3 piles using cuts per month, length of cuts, loss, "
         "and generator use. We named each pile by looking at what is typical inside it.")
st.dataframe(profile.rename(columns={
    "cluster_name": "Pile", "outages_per_month": "Cuts / month", "hours_per_outage": "Hours per cut",
    "loss_pct_sales": "Loss % of sales", "has_generator": "Share with generator",
    "generator_share_pct": "% power from generator", "firms": "Firms"}))

fig, ax = plt.subplots(figsize=(7, 4))
for name, grp in clustered.groupby("cluster_name"):
    ax.scatter(grp.outages_per_month, grp.hours_per_outage, label=name, alpha=0.6)
ax.set_xlabel("Power cuts per month")
ax.set_ylabel("Hours per cut")
ax.legend()
st.pyplot(fig)

left, right = st.columns(2)
with left:
    st.write("**Which sectors are in each pile?**")
    st.dataframe(pd.crosstab(clustered.cluster_name, clustered.sector_name))
with right:
    st.write("**Which survey year are the firms from?**")
    st.dataframe(pd.crosstab(clustered.cluster_name, clustered.year))
with st.expander("Why 3 piles? (silhouette check)"):
    st.write("A higher silhouette score means neater piles. We chose 3 because the piles are easy to "
             "explain, and its score is still decent.")
    st.dataframe(pick_k(df), hide_index=True)

# ------------------------------------------------------------------ 4. CLASSIFICATION
st.header("4. Data mining B: classification (guessing which firms lose a lot)")
r = run_tree(df)
st.write(
    f"We taught a decision tree to guess whether a firm loses **5% or more of its sales** to power cuts. "
    f"It learned from 80% of {r['n_firms']} firms and was tested on the other 20% ({r['n_test']} firms it had never seen)."
)
a, b, c = st.columns(3)
a.metric("Real high-loss firms it caught (recall)", f"{r['recall']}%")
b.metric("Its 'high loss' alarms that were right (precision)", f"{r['precision']}%")
c.metric("Plain accuracy", f"{r['accuracy']}%", help=f"Always guessing 'no' would score {r['baseline']}%")
st.caption(
    f"Honest note: always guessing 'no loss' would score {r['baseline']}% accuracy, because only "
    f"{r['share_high_loss']}% of firms have high loss. So we judge the tree on how many real high-loss "
    "firms it catches. Missing a badly hit firm is worse than a false alarm. The test group is small, "
    "so treat the numbers as a guide, not a promise."
)
st.write("**What the tree learned (its 20-questions rules):**")
st.code(r["rules"])
st.write("**Most useful clues:**")
st.bar_chart(r["importance"])
