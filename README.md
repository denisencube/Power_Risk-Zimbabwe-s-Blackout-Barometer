# Power Risk: Zimbabwe's Blackout Barometer

When the power goes off, Zimbabwean firms lose money, but not all firms lose the same amount. This project uses World Bank survey data to ask:

- How exposed are firms to power cuts?
- Which firms are hit hardest?
- Did things change between **2016** and **2025**?

It combines two ideas into one project:

1. **Blackout Barometer** is a small data warehouse, two data mining methods (clustering and a decision tree) and an interactive dashboard.
2. **Power Risk** is a risk view of the same data: how often cuts happen (frequency), how much firms lose when they happen (severity), and the two multiplied together (expected loss per firm).

## The risk idea in plain words

| Term | Meaning here |
|---|---|
| Frequency | The share of firms that had power cuts |
| Severity | Among firms that had cuts and answered, the average % of yearly sales lost |
| Expected loss per firm | Frequency x Severity. Firms with no cuts count as zero loss |

This is the same idea insurers use: how often something happens, times how much it costs.

## What the data shows

All figures below are **survey-weighted**, so they describe Zimbabwe's formal firms and not just the firms we happened to interview.

- **Power cuts became less common.** About **76.5%** of firms had cuts in 2016 and about **52.5%** in 2025. These match the figures published by the World Bank.
- **Expected loss fell a lot in manufacturing and retail, but hardly changed in other services.**

| Sector | 2016 | 2025 |
|---|---|---|
| Manufacturing | about 9.0% of sales | about 2.4% |
| Retail | about 6.8% | about 0.4% |
| Other Services | about 4.8% | about 4.1% |

Each sector has only about 100 to 120 firms per year, so read these as **direction, not exact amounts**.

**What the data mining found** (plain counts of the firms surveyed, not weighted):

- **Clustering** found a small "Hardest hit" group of 56 firms. They average about 17 cuts a month, about 14 hours per cut, and about 28% of sales lost. 49 of the 56 are from 2016 and only 7 from 2025.
- **The decision tree** catches about 9 in 10 badly hit firms (recall 92%), but about half of its "high loss" alarms are false (precision 49%). On plain accuracy it does no better than always guessing "no high loss" (74% vs 76%), so treat it as a rough guide. The most useful clue it found was the length of each cut.

## How the project is built

```
Survey files  ->  build_warehouse.py  ->  warehouse (SQLite)  ->  analysis.py  ->  app.py (dashboard)
 (cleaning)         (star schema)           fact + dimension       (weighted         (4 sections)
                                            tables                  comparison,
                                                                    clustering, tree)
```

- **Warehouse:** one fact table (`fact_outages`, one row per firm) and dimension tables for sector, size, region and year.
- **Weighted comparison:** 2016 vs 2025 using the survey weight.
- **Clustering (K-means):** sorts firms into 3 piles by how often and how long their power is cut, how much they lose, and generator use.
- **Decision tree:** learns to guess which firms lose 5% or more of sales. It is tested on 20% of firms it has never seen, and judged by how many badly hit firms it catches, not by plain accuracy.
- **Dashboard (Streamlit):** filters by sector, size, region and year, plus all of the above.

## What this project does not claim

- It compares two **separate samples**. It does not follow the same firms over time.
- It does not say **why** firms lose more or less. For example, firms with generators report more loss, but that is probably because firms with more cuts are the ones that buy generators. The data cannot prove it.
- Small groups can move by chance, so no exact ranking of sectors is claimed.
- Loss figures are the managers' own estimates, not audited accounts.

See [METHODOLOGY.md](METHODOLOGY.md) for every cleaning rule and limit.

## Run it yourself

You need Python 3.10 or newer.

**1. Get the data.** It is not included in this repo. Download it free from [enterprisesurveys.org](https://www.enterprisesurveys.org) (create an account, then Data > Download Datasets) and follow the World Bank's terms of use. Take the Zimbabwe 2016 and 2025 files in Stata format and place them like this:

```
data/2016/Zimbabwe-2016-full-data.dta
data/2025/Zimbabwe-2025-full-data.dta
```

**2. Install the tools** (from the project folder):

```
py -m pip install -r requirements.txt
```

**3. Build the warehouse, then open the dashboard:**

```
py code/build_warehouse.py
py code/analysis.py
py -m streamlit run code/app.py
```

On Mac or Linux, use `python3` instead of `py`.

## Folder layout

```
power-risk-blackout-barometer/
├── README.md
├── METHODOLOGY.md
├── requirements.txt
├── .gitignore
├── code/
│   ├── build_warehouse.py   collect, clean, store (star schema)
│   ├── analysis.py          weighted comparison, clustering, decision tree
│   └── app.py               Streamlit dashboard
├── data/                    survey files are here
└── warehouse/               created when you run build_warehouse.py
```

## Data source

The World Bank, Enterprise Surveys, Zimbabwe 2016 and 2025. https://www.enterprisesurveys.org

---
*Built by Denise, BCom (Hons) Actuarial Science, NUST.*
