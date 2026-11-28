# Methodology

How every number in this repository is produced, and what it does and does not mean. The guiding rule:
**all analysis happens in the build step, in Python, and is written down here** — the dashboard and the
API only render what the build already decided.

## 1. Pipeline

```
fetch_series.py      RBI DBIE  ──►  raw/*.json          (12 tables + the key-rates snapshot)
build_dashboard.py   raw/      ──►  dashboard/warroom_data.json + dashboard/index.html
publish_api.py       payload   ──►  api/v1/**            (JSON + CSV, schemas, manifest, status)
tools/gen_docs.py    payload   ──►  docs/DATA_DICTIONARY.md, docs/DEFINITIONS.md
verify_dashboard.py  renders the built page in headless Chromium and asserts it works
tools/validate_api.py validates the API end to end
```

### Fetching

- Whole tables are pulled with `pageSize=0` and a paging fallback; **`versionRows` is a partition with
  arbitrary keys**, so every block is concatenated (reading only the first silently loses half a table).
- Tab names and region names arrive with non-breaking spaces and must be normalised before being sent
  back, or the API answers `status: success` with an empty array.
- **Completeness gate:** a table whose row count is short of its own `totalCount` fails the run. One
  report (id 6, SCB cash balances) is a known partial response and is listed explicitly as an exception
  rather than silently tolerated; it is not used by any indicator.
- **PID lockfile:** two concurrent fetches writing `raw/` would clobber each other, and because every
  consumer reads files by name, the result would be a dashboard built on blank series with no error
  anywhere. A stale lock from a dead process is detected and taken over.

### Derived maths (all in `build_dashboard.py`)

| derived figure | rule |
|---|---|
| **y-o-y growth** | `value / value_12_months_earlier − 1`, where the base is the observation closest to 12 months back within a tolerance of 20–35 days depending on the series' frequency. Never "12 rows earlier" — the calendar is the reference, not the row count. |
| **spread** | Difference between two rates **taken from the same table and the same date**, e.g. call money minus the weekly repo. Comparing a weekly table value with a mid-week announcement invents a dislocation that is pure calendar mismatch. |
| **credit-deposit ratio** | Bank credit ÷ aggregate deposits × 100, matched on the same reporting date. |
| **money multiplier** | M3 ÷ reserve money, pairing each M3 observation with the reserve-money observation within 7 days. Derived here; RBI publishes the components, not the ratio. |
| **term spread** | 10-year G-sec par yield − 91-day T-bill primary yield, both from the same weekly table so the legs share a vintage. |
| **1-month average liquidity** | Mean of the last 22 working days of daily net LFO operations. |
| **staleness** | `newest observation anywhere on the page − this series' last observation`, in days. |
| **frequency** | Median gap between consecutive observations, bucketed (≤3 daily, ≤9 weekly, ≤20 fortnightly, ≤45 monthly, ≤120 quarterly). |

### Publication calendars (why "latest data" is not one date)

| calendar | indicators | typical lag when you read the page |
|---|---|---|
| daily | liquidity operations (net LFO, SDF/MSF balances) | a few days |
| weekly | policy rates, call money, G-Sec/T-bill yields, forward premia, T-bill outstanding, turnover, RBI balance sheet, money stock | up to a week — the supplement is published weekly |
| fortnightly | SCB credit and deposits, credit-deposit ratio, CD/CP outstanding | up to two weeks |
| monthly | CPI, WPI, M3/M1/reserve money | about a month (prices are released with a one-month lag) |

The build therefore records `dataset_as_of_by_frequency` alongside the overall newest observation, the
header renders that breakdown, and each tile carries its own period. The daily refresh re-checks the
portal every morning; if a table has not been republished, the dataset hash is unchanged and nothing is
committed — which is the correct outcome, not a failure.

### Freshness policy: settings, readings, stale and dead series

RBI does not always report every line: **a nil balance is published as a blank cell**, so a column can
simply stop having observations while its table keeps publishing rows. Three rules follow, and they are
enforced by the build and asserted by the verifier:

1. **A policy setting is dated by when it took effect.** CRR, SLR and the repo rate hold one value for
   months while the weekly table repeats it in every row. `effective_from` is the date of the last
   actual change; the tile, the `?` panel, the history table and the snapshot strip all read
   *"in force since &lt;date&gt;"*, and the size of the move is reported in basis points. (Where the
   portal's own snapshot timestamp and the published series disagree — they did, by a week, for CRR and
   SLR — the published series wins.)

   That date is computed from the **whole fetched table**, never from the chart window, and every
   surface reads the same field. It did not: the chart window is the last 260 weekly rows
   (2021-10 onward) while the table holds 811 (2011 onward), so a step-detection run on the trimmed
   window dated SLR *"in force since 2021-10-22"* — the window's first row — when the last real change
   in the source was **2020-04-17**, and the snapshot strip, which reads the full table, said
   2020-04-17 on the same screen. Settings therefore keep their entire history, `effective_from` is
   always a date the published document contains, and the verifier fails if a tile and its strip chip
   disagree about when the value took effect.

   Scoring follows the same rule as before: the colour reads the **last move**, and a move older than
   400 days is not today's stance, so such a setting is reported as unchanged and scored neutral.
2. **A stale reading is labelled, not smoothed over.** Beyond ~60 days the tile shows `stale Nd` with
   its last reported date instead of a change figure — comparing an old observation with "three months
   ago" would compare it with itself. (Monthly series lag ~36 days by design and are not flagged.)
3. **A dead series is never plotted.** No observation for over ~400 days marks a series dead: it is
   dropped from any chart and the reason is stated in the caption. The Cash Management Bills line, last
   published in Aug-2020, is the live example.

### The headline is the publisher's figure; derived series are cross-checked against it

For CPI the portal publishes an inflation series directly (`cpi_yoy_official`). It is the headline because
it is the number quoted publicly and compared with the RBI's target, and because a y-o-y recomputed from
the published index differs from it by up to ~0.05pp: the index is released rounded to one decimal, so a
computed y-o-y carries a quantisation of about ±0.05pp. The derived series (`cpi_yoy`, ~150 months) is
what the chart draws, and the build publishes a `cross_checks` block with the largest gap over the
overlapping months — currently 0.05pp over 9 months, tolerance 0.1pp. A gap beyond tolerance fails the
verification gate, so a genuine derivation error cannot hide behind "rounding".

The same principle applies to freshness: the weekly table's INR–US$ row lags up to a week, while the
portal's key-rates set carries the daily FBIL rate, so the daily rate is appended to that series and the
tile shows the newest daily rate (92.91 for 27 Nov) rather than the week-old 92.97 for 20 Nov.

That key-rates set is **re-derived on every fetch** from the `dbie_getPublicationDataImpala` response
(`fetch_series.py` → `raw/key_rates.json`). It used to be a hand-saved copy that nothing refreshed, which
is how the tile came to publish a 15 Oct rate in late November and how `usdinr_cross_feed` began failing:
the cross-feed band is 1% and the rupee had moved 2.2% away from the frozen number. The check now
separates the two failure modes — a snapshot lagging the weekly row by more than 10 days is reported as
STALE (the file is not being refreshed), a fresh pair on different dates is compared inside the 1% band.

### Two defensible "when" dates for a policy setting

For CRR and SLR the portal's key-rates set carries RBI's own **effective** date (the setting's own stamp),
while the weekly statement is the first published row *reflecting* it. Both are reported: the tile and the
history table use the weekly-series change date, the snapshot strip carries both (`announced_from` from key
rates, `since` from the series). For CRR that is 29 Nov 2025 (effective, key rates) and 5 Dec 2025 (first
weekly statement) — a one-week difference that is a fact about publication, not a disagreement.

### Scoring bands — conventional readings, not official verdicts

Each indicator gets `good` / `watch` / `bad` from explicit thresholds. They are published on the
dashboard (*How each colour is decided*), in every tile's `?` panel, and in the API as
`scoring_rule` + `status_reason`, so a reader can disagree with a specific rule rather than with a
colour. The main bands:

| indicator | green | watch | red |
|---|---|---|---|
| CPI inflation | 2.0–4.5% | 1.5–2 / 4.5–6 | <1.5 or >6 (the RBI's 4% ±2% band) |
| WPI inflation | 0–3% | <0 or 3–6 | >6 |
| policy rate | last move was a cut | no change | last move was a hike |
| M3 growth | 9–15% | 7–9 / >15 | <7 |
| bank / non-food credit growth | 10–16% | 8–10 / 16–20 | <8 or >20 |
| aggregate deposit growth | 10–14% | 8–10 / >14 | <8 |
| credit-deposit ratio | 70–85% | 65–70 / 85–95 | <65 or >95 |
| liquidity (1-month avg net ops) | easing ≥ ₹25k cr vs a quarter ago | ±₹25k cr | draining > ₹25k cr |
| call money vs repo | \|spread\| ≤ 0.25pp | 0.25–0.75pp | >0.75pp |
| 10-year G-sec / 91-day T-bill | −20bp or better over 3 months | within ±20bp | +20bp or worse |
| net FX assets / FCA growth | >5% y-o-y | 0–5% | <0% |
| 3-month forward premia | 0–4.5% | 4.5–6% | >6% (or <0, unusual) |
| term spread | 0.5–2.5pp | 0–0.5 / >2.5 | <0 (inverted) |
| notes in circulation growth | 3–10% | <3 / 10–14% | >14% |

A negative *level* of liquidity is **not** scored as stress: since the SDF began absorbing surplus
liquidity in 2022, permanent absorption is the normal stance, so only the *direction* versus a quarter
ago is scored. The roll-up verdict counts how many of seven core indicators are off-colour — it is a
summary of the rules above, not a forecast and not an RBI judgement.

## 2. Verification gate

`verify_dashboard.py` loads the built page in headless Chromium and asserts, exiting non-zero on any
failure:

**Shell** — zero console/page errors; on desktop the window never scrolls while the two panes scroll
independently (scrolling one leaves the other and `window.scrollY` untouched); no dead space at 7
viewport widths; 2-column grids on desktop, 1 on mobile.

**Data integrity** — every tile in the DOM with a status and a value; **every tile's value and date
equal the last observation of the series it names** (this is what catches a chart plotting a different
series than the headline); sparklines, snapshot chips and rule rows all present.

**Charts** — every card draws geometry, has a dated x-axis and a labelled y-axis, a visible legend and a
visible expand control; hover reads out the date and the value for that date and tracks the cursor;
co-plotted series are date-aligned, not index-aligned; **no two text nodes in a chart overlap**;
**the newest observation is both labelled on the axis and marked with a dot**; no chart plots a series
from the dead-series list.

**Freshness** — stale tiles display their staleness; `effective_from` is a real observation; the setting
is constant in every row from that date onward; the bp move reconciles with the previous setting.

**Interaction** — clicking a card opens its history table (headers correct, newest row equal to the
card's value, close button and Esc work, clicks inside the modal do not hijack it); clicking a chart
opens the full-size modal which zooms, pans, resets and closes; the theme toggle switches palette and
chart colours and persists; the mobile hamburger drawer opens and closes over a backdrop.

`tools/validate_api.py` then validates every API document against its JSON Schema, cross-checks the
index/latest/series/CSV against the dashboard payload (including `settings.json`, `snapshot.json` and
`dataset.json`), type-checks every published point, verifies `status.json`'s own counts, and checks the
manifest hashes and the `dataset_sha256`.

## 3. How each number is checked

`tools/verify_provenance.py` re-reads `raw/` and checks the published figures against a property that is
**independent of the build** — never against another published copy of themselves. It runs before the
build in `ci.yml`, `daily.yml` and `refresh.sh`, and exits non-zero if any number does not reconcile.
Everything it uses comes from RBI's own tables; there is no external or third-party source.

**Tier 1 — accounting identity (11 checks, 15 indicators).** The same total is published two different
ways inside one table, so a misread, shifted or wrongly-signed column breaks the identity immediately:

| Identity | Indicators covered |
|---|---|
| M3 = currency with public + demand + time + other deposits | `m3`, `m1` |
| M3 = net bank credit to govt + credit to commercial sector + net FX assets + govt currency liability − non-monetary liabilities (a **second, independent decomposition** of the same total) | `m3`, `fxa` |
| M1 + time deposits = M3 (pins the computed M1 tile to the published M3) | `m1` |
| Reserve money = currency in circulation + bankers' deposits + other deposits | `rm`, `bankdep` |
| Reserve money = its four sources − non-monetary liabilities | `rm` |
| food credit + non-food credit = bank credit | `credit`, `food`, `nonfood` |
| demand + time deposits = aggregate deposits | `deposit` |
| government securities + other approved securities = investments | `invest` |
| notes in circulation + held in the banking department = notes issued | `notes` |
| **double entry**: RBI liabilities total = assets total = the published total | `fca`, `gold`, `rupeesec`, `notes` |
| each T-bill tenor total = banks + primary dealers + state govts + others | `tbill` |

**Tier 2 — two RBI feeds for the same fact (4 checks).** `repo`, `crr` and `slr` appear in both the
weekly WSS table and the portal's key-rates snapshot; `usdinr` appears as the weekly WSS row and as the
daily FBIL reference rate. Different endpoints, so a transcription error in one shows as a disagreement.
The FX pair are different observation dates, so equality is only asserted when the dates match and the
difference is reported otherwise.

**Tier 3 — published figure vs one recomputed from the index (1 check).** RBI's published CPI inflation
against the y-o-y figure recomputed from the CPI index, 0.1pp tolerance (currently 0.05pp).

Current result: **16/16 checks pass**, reconciling to ±₹1 lakh (rounding in the last printed unit), and
**20 of 38 indicators are covered** by at least one passing check.

### The other 18 are declared, not dressed up

`api/v1/verification.json` records, per indicator, either the checks that passed or an explicit
`single-source` status with the reason: `callmoney`, `gsec`, `yld91`, `fwd3m`, `cdout`, `cpout`,
`turnover`, `wpi`, `wpifuel`, `wpimanu`, `wpiprim`, `cpirural`, `cpiurban`, `cdr`, `moneymult`,
`termspread`, `liquidity`, `rbicredit`. Each `?` panel says so in words and the footer carries the
counts, so the gap is visible without opening anything. The WPI and CPI component tiles *could* be
checked against component weights, but those weights are published outside DBIE, so no check is
claimed for them.

Column resolution in the verifier is **independent of `build_dashboard.py`** — it reads the report
headers itself — so a bug in the build's column map cannot hide in both places. It also asserts header
length against row length (report 9 ships a non-data `Version` column), so a column shift is a hard
error rather than a silent offset.

## 4. Why the numbers can still be wrong

- **Identities catch our mistakes, not the publisher's.** A transcription, column drift or wrong sign
  breaks an identity; a publisher error that is internally consistent does not.
- **The publisher revises.** Weekly and fortnightly figures are provisional and get revised; a value
  today may differ from the same date a month ago. Every API document carries both `dataset_as_of` and
  `retrieved_at`, and `status.json` carries a content hash, so a consumer can detect a revision.
- **Base years change.** CPI moved from 2012=100 to 2024=100 and WPI to 2022-23; the build uses the
  current-base columns and states the base year in the caption. Publishing a stale base silently
  produced a 1.33% "headline" during development instead of the true 4.82%.
- **Column renames are fatal, not silent.** Series are mapped by item code, and a missing code raises
  instead of falling back to a default or a column index.
- **Nothing is invented.** Where a figure cannot be sourced or derived, the UI says so ("definition
  pending", "stale Nd", "no data in this window") rather than showing something plausible.

## 5. Reproducibility

The committed `raw/` tables plus the committed code reproduce the committed `api/` and `dashboard/`
byte-for-byte apart from retrieval timestamps; CI rebuilds them on every push and compares the
`dataset_sha256`, failing if they diverge. That is why the daily workflow can safely commit only when
the data changes.
