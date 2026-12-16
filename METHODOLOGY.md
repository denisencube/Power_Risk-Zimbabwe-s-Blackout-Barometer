# Methodology

## Data source

World Bank Enterprise Surveys, Zimbabwe:

- **2016 wave:** 600 firms (reference ID ZWE_2016_ES_v01_M)
- **2025 wave:** 360 firms, interviewed between November 2025 and January 2026 (reference ID ZWE_2025_WBES_v01_M)

Firm owners and top managers of formal, non-agricultural private firms with 5 or more employees were interviewed. The samples are designed to represent these firms across sectors, sizes and regions.

The raw survey files are not included in this repo. See the README for how to download them.

## Why 2016 and 2025

2016 was during the years of heavy load-shedding. 2025 was after ZESA reported a long period of steadier supply. Asking the same questions in both years shows whether firms' exposure to power cuts changed.

## Survey questions used

| Column | Question |
|---|---|
| `c6` | Did the firm have a power cut in the last financial year? |
| `c7` | How many cuts in a typical month? |
| `c8a`, `c8b` | How long does a typical cut last (hours and minutes)? |
| `c9a` | Yearly loss from cuts, as % of sales |
| `c10`, `c11` | Does the firm own a generator, and what share of its power comes from it? |
| `l1` | Number of permanent full-time workers |
| stratification columns | Sector, size and region |
| `wmedian` | Survey weight |

## Cleaning rules

Done in `code/build_warehouse.py`.

1. **"Don't know" is blank, not a number.** The survey stores "don't know" as -9. Every negative answer is turned into a blank so it can never be averaged in as a real value.
2. **No cuts means zeros.** A firm that said it had no power cuts skipped the later questions. We set its cuts, hours and loss to 0.
3. **Hours without power per month** = cuts per month x hours per cut.
4. **High loss** means a loss of 5% of sales or more. This is our own simple rule.
5. **Sectors merged.** 2016 split manufacturing into food, textiles and garments, and other manufacturing. We merged them into one "Manufacturing" group to match 2025. Both years then use Manufacturing, Retail and Other Services.
6. **Regions merged.** 2016 had four regions (Harare, Bulawayo, Midlands, Manicaland) and 2025 has three (Harare, West, East). We grouped both years into Harare, West (including Bulawayo) and East. In 2016, "East" is Manicaland only.
7. **Money is not compared.** Sales and losses in local currency cannot be compared across currency changes, so only percentages and hours are compared.

## Weights

The samples are designed so that some groups are over-represented. A plain average would let the sampling plan distort the result. The survey weight (`wmedian`) says how many real firms each interviewed firm stands for, and all 2016 vs 2025 figures use it.

**Check:** with this weight, the share of firms with power cuts is 76.5% (2016) and 52.5% (2025). These match the World Bank's published figures. The unweighted shares are 78.3% and 54.7%.

## Measures

- **Frequency** = weighted share of firms with a power cut.
- **Severity** = weighted average loss (% of sales) among firms that had cuts **and** answered the loss question.
- **Expected loss per firm** = Frequency x Severity.

Expected loss is calculated this way, and not as a plain average over all firms, because some firms with cuts did not answer the loss question. Dropping them while keeping every no-cut firm would make the average too small. For example, the plain method gave 1.9% for 2025 manufacturing, but the correct figure is about 2.4%.

## Data mining methods

- **Clustering:** K-means with 3 piles, using cuts per month, hours per cut, loss, generator ownership and generator share. Features are put on the same scale first. A silhouette check compares 2 to 6 piles. We chose 3 because the piles are easy to explain and the score is still decent. Only firms with all five answers are used.
- **Decision tree:** depth limited to 3, trained on 80% of firms and tested on the other 20%. Loss itself is not allowed as a clue, because that would be looking at the answer. Because high-loss firms are the minority, the tree is judged by recall (how many badly hit firms it catches) and precision (how many of its alarms were right), not plain accuracy.

## Limits

- **Two separate samples.** The data does not follow the same firms from 2016 to 2025.
- **Small groups.** A sector in one year may have only about 100 firms, and some size groups are much smaller. Small differences can be chance.
- **Missing answers.** Some firms with cuts could not say how many cuts they had or what they lost. They are left out of those measures. The same applies to the "high loss" share.
- **Self-reported.** Losses are the managers' own estimates.
- **The tree and the clusters are guides.** The test group is small, so the numbers are not promises.
- **No causes.** The results describe what happened, not why.
