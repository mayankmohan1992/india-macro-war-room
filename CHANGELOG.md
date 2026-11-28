# Changelog

All notable changes to the pipeline, dataset and dashboard.
The dataset itself changes daily (see `api/v1/status.json` for the current as-of date); this file
records changes to the *project*.

## [1.2.1] — 2026-11-28

### Fixed — the key-rates snapshot was never fetched, and the daily refresh went red over it

Two consecutive daily runs (27 and 28 Nov) failed at *Verify the numbers against the RBI source tables*
with `usdinr_cross_feed`: 92.97 (20 Nov, weekly WSS) vs 95.07 (15 Oct, key rates). The dashboard was not
lying about the weekly table — it was publishing a six-week-old USD/INR as the *current* rate.

`raw/key_rates.json` was a hand-saved copy of the portal's `dbie_getPublicationDataImpala` response taken
in mid-October, and **no script ever refreshed it** — the daily fetch downloaded that same payload every
morning and then read the October file for the tile, the snapshot strip and the cross-feed checks. The
1%-over-a-date-gap band held while the rupee drifted slowly (it was at 0.92% by 13 Nov), then broke for
good once the rate moved 2.2% away from the frozen 95.07.

- `fetch_series.py` now derives `raw/key_rates.json` from the payload it already fetches, atomically and
  only after the completeness gate passes, so the tile, the strip, the checks and the portal's home page
  quote one observation. A response that has lost a required row (or the FX rate's value/date) leaves the
  previous file alone rather than replacing it with something emptier.
- `usdinr_cross_feed` reports the two failure modes apart: a snapshot lagging the weekly row by more than
  10 days is `STALE` (the file is not being refreshed), a fresh pair on different dates is compared inside
  the 1% band as before. The 28 Nov run failed with a bare 2%-off mismatch that read like a data error.
- Unit tests pin the derivation (`tests/test_key_rates_snapshot.py`), including the refusals.

USD/INR on the page: 95.07 (15 Oct) → 92.91 (27 Nov). 19/19 provenance checks, 25 verified indicators.

## [1.2.0] — 2026-11-11

### Added — producer prices and the IIP use-based split

Two of the survey's top three adopt candidates, both on the adapter that already existed:

- **OPPI** (`/api/oppi/getOppiRecords`) — producer price index, all commodities, monthly to Aug 2026
  (110.8), with a y-o-y computed from the published levels (9.8%). New tile + a chart plotting it
  against CPI, which is the pipeline-vs-shelf spread the page was missing.
- **IIP use-based categories** — capital goods, consumer durables, primary goods and the rest, monthly;
  capital-goods growth gets its own tile because it is the investment read the General index hides.

45 indicators, 32 charts, 40 sourced definitions. `mospi_oppi_yoy` joins the provenance checks
(19/19, 25 verified); `iipcap` is declared single-source because MoSPI's IIP weights are not on the
endpoint, so it cannot be tied back to the General index.

### Changed — the right gutter, and a clipped axis label fixed for every chart

The newest x-axis label is centre-anchored on the plot's right edge, and the gutter was 14px, so it hung
2-5px outside the viewBox and was clipped — on all 32 charts, reading as a truncated date. The gutter is
now 26px, which fits half a "Sept 26" label. The verifier's hover probe moved from 0.985 to 0.95 of the
card width because 0.985 now lands in the gutter (the page was right; the probe was reading past the
last observation).

### Notes — ISP tried, and dropped again on evidence

Monthly ISP exists (19 sub-sectors to Aug 2026) but publishes five months, has no overall index row, and
ignores `limit`, `year` and `month_code` — so fetching it means 33 requests that trip the 429 wall for a
five-point line. Removed rather than shipped thin; the parameter traps are recorded in `SOURCES.md`.

## [1.1.1] — 2026-11-11

### Added — observed release dates, from MoSPI's own catalogue

The data API carries no publication date, and this project refuses to model a lag. The catalogue behind
e-Sankhyiki does state one per table, and its CMS endpoint is queryable:
`/api/esankhyiki/cms/golden-sheet/list` returns 4,876 rows with `ref_period` + `release_date`.
`fetch_mospi.py` now reads them, so `ur` carries `released: 2026-10-15` (Sep 2026) and `iip`
`2026-10-28` — observed, not inferred. Exposed as `release_date` in `api/v1/`, shown in the tile
tooltip and in the history/definition panels. NAS is stated per financial year in the catalogue, so its
quarters carry no release date rather than borrowing the year's.

Two bugs found by doing this: `re` was never imported in the new catalogue helper (it raised, the
helper swallowed it and returned no dates), and the host 429s after ~10 rapid calls — pacing is now
0.6s per catalogue page with `Retry-After` handling.

### Added — `docs/catalogue-survey/`

Four parallel surveys covering all 4,876 catalogue datasets, merged into `SUMMARY.md`: the catalogue's
machine-readable route, the adopt/defer/reject verdict per product, and nine traps that each produce a
plausible wrong answer (integer-vs-name `indicator_code`, one endpoint serving two products,
`Format=JSON` required on NSS 77, two spec vintages with different field names, fiscal-month codes in
ISP, 200 responses on unknown paths).

### Corrected

- **ISP is not emptily published.** The overall index row is absent, but 19 broad sub-sector series run
  monthly to Aug 2026 — the earlier "no data at present" read was a `type_code` artefact.
- **The spec count was overstated.** 12 of the 33 catalogue products carry a real OpenAPI spec; 15 spec
  files resolve on the host, but AISHE, UDISE and NFHS have none of their own catalogue rows.

## [1.1.0] — 2026-11-11

### Added — the real-economy layer, from MoSPI's API

The war room was a monetary and financial dashboard: every one of its 38 indicators was a price, a rate
or a balance. It could not answer whether anything was actually being produced or whether anyone was
working. Five indicators now do, from the Ministry of Statistics and Programme Implementation:

- **PLFS monthly** — unemployment rate, labour force participation and worker population ratio
  (persons 15+, current weekly status), plus the rural and urban splits.
- **IIP monthly** — the General index (2022-23=100) and the y-o-y growth MoSPI publishes with it.
- **NAS quarterly** — total gross value added at constant prices, and a y-o-y computed from those levels.

`fetch_mospi.py` writes `raw/mospi.json`; `build_dashboard.py` loads it, adds five tiles and four charts
under a new **Real economy** section, and `publish_api.py` publishes them like any other indicator. No
scraper, no PDF, no key.

### Changed — the stated reference period is shown, not inferred

Every tile now carries `period_label` — the period its publisher states ("Sep 2026", "Q1 FY2026-27") —
separately from the ISO date the series is keyed on. The tile footer renders the label, so the page
never presents the first of the month as if it were the publisher's period.

### Changed — staleness is judged per cadence

The audit used one 60-day rule for everything, which made the whole new layer read "stale" on the day it
was published (a monthly print arrives ~6 weeks behind the daily rates; a quarterly one is a season
behind). Limits are now 60 days by default, 100 for monthly and 230 for quarterly series.

### Fixed — sparse-but-long chart axes carry the year

Tick labels chose between "1 Apr" and "Apr 25" by point count, so a 17-point monthly series spanning two
years was labelled "1 Apr … 1 Sept" with no year. The decision now keys on the window's span.

### Added — verification for the new layer

Two provenance checks, both real second witnesses rather than restatements: `mospi_ur_identity`
(UR = (LFPR − WPR) ÷ LFPR on all 17 published months, worst gap 0.135pp) and `mospi_iip_growth`
(published y-o-y vs growth recomputed from MoSPI's own index, worst gap 0.05pp). GVA is declared
single-source, not dressed up as verified. 18/18 checks now pass; 24 indicators verified.

### Added — a footer disclaimer about announce-vs-publish dates

The page states, at the end, that a publisher may announce a figure on one date and load it into its
database later, that the page therefore shows the database value with its stated period, and that no
date on the page should be read as an announcement date. Where a publisher revises history the page
carries the current vintage, not the original.

### Docs

`SOURCES.md` gains the MoSPI section (endpoints, parameters, and the six traps — legacy TLS, calendar vs
fiscal year, all-India-only monthly PLFS, Q4 of the next calendar year, pagination, no release date) and
the list of sources rejected for being PDF-only. `README.md` gains the layer's rationale and rules.
`GOVT_SOURCES_PLAN.md` records the recon and why ISP is absent.

## [1.0.11] — 2026-11-10

### Added — the weekly note, generated and publishable

`tools/weekly_note.py` writes one short note a week: six numbers, each carrying the date it refers to,
what it moved by, and the threshold it is measured against, plus the count of indicators in range / to
watch / in stress. Published at
**<https://mayankmohan1992.github.io/india-macro-war-room/notes/>**.

It is meant to be a citable artefact rather than a repo: a reader can check any line against
`api/v1/`, and a journalist can quote it without re-deriving anything.

Four rules are enforced in the code, not in a style guide:

- **No forecast, no causal claim.** "CPI is 1.54 points above the 4% target" is arithmetic; "food is
  driving inflation" is an argument this file cannot make, so it does not try.
- **No number without its publication date.** The note is written on a Friday and leans on prints up
  to five weeks old; it says so in a line of its own rather than implying freshness.
- **No padding.** A missing series drops the slot and the count, instead of being replaced.
- **No unit confusion.** The repo rate moves in basis points and is stored as `25.0` for +25 bp;
  liquidity is negative when the RBI absorbs; credit's `change` is against the previous *publication*,
  not against last week. Each is handled where it is used, and the first two renderings were wrong
  before review (a "+25 pp" repo move, and a liquidity line that read as a positive number).

Ships with a 1200×675 card, rendered by the Chromium CI already installs, an HTML page for each note
and `notes/index.html` — GitHub Pages serves `index.html`, not `index.md`, so the directory 404'd until
the rendered page existed.

### Fixed while reading the generated output

Reviewing the first note against the API caught four things the code could not have caught by passing:

- the repo rate's move was rendered as **+25 pp** because the table stores basis points as `25.0`;
- liquidity was shown as a positive number, hiding the fact that a positive/negative net LAF means
  injection/absorption — the value now carries the sign and the prose says which it is;
- "1.25 lakh crore less than 28 days ago" was arithmetically consistent but read as a sign error; it
  now says "fell to ₹1.44 lakh crore from ₹2.69 lakh crore";
- ages came from the API's `stale_days`, which is measured to the dataset's as-of date, not to the day
  the note is written (30 Sep is 41 days old on 10 Nov, not 32).

### Changed

- `daily.yml` writes the note on Fridays after Chromium is available, commits it separately (the data
  commit only fires when RBI published something), and refuses to let a note failure cost the day's
  refresh. The "nothing changed, discard the churn" branch excludes `notes/`.
- `scripts/build-public.sh` publishes `notes/` at `/notes/`.
- CI generates a throwaway note from the committed API and asserts six numbers, a dataset hash, and no
  forecasting language.

## [1.0.10] — 2026-11-10

### Fixed — the dashboard payload can no longer be read half-written

While the embed work was being verified, a headless verification run that started *during* a rebuild
died on `JSONDecodeError: Expecting property name enclosed in double quotes ... char 40020`. Nothing
was wrong with the build: `build_dashboard.py` wrote `dashboard/index.html` and
`dashboard/warroom_data.json` with a plain `write_text()`, which truncates the file before filling
it, so any reader that looked in that window saw a partial document.

That is the one failure a verification gate must never produce — a defect report for a defect that
does not exist — and the same class of bug `fetch_series.py` already guards against with
`_atomic_write`. Both dashboard artefacts now go through the same temp-file + `os.replace` path, so a
reader sees either the previous build or the new one.

`tests/test_atomic_write.py` pins it: a thread parses the file continuously while 120 payloads are
written over it, and every read must parse.

No numbers change; `dataset_sha256` is unchanged.

## [1.0.9] — 2026-11-10

### Added — `embed.js`: any indicator, on any page, in two lines

A 12 KB dependency-free widget that draws one tracked indicator into someone else's page — a blog
post, a class page, a company intranet — from the same static API:

```html
<div data-imwr-series="repo" data-imwr-range="10y" data-imwr-height="200"></div>
<script src="https://mayankmohan1992.github.io/india-macro-war-room/embed.js" async></script>
```

- Reads `api/v1/series/<id>.json` (CORS-enabled, no key, no quota); renders SVG, so it stays sharp at
  any size and needs no canvas or charting library.
- Lives in a shadow root: the host page's CSS cannot break the chart, and the chart cannot leak styles
  back. Light/dark follows the reader's preference; `--imwr-*` custom properties recolour it.
- Re-renders on container resize; one fetch per series per page load; no cookies, storage or beacons.
- Fails loudly in the same footprint — a missing series says so and links to the dashboard, rather
  than rendering an empty plot that looks like a missing series.
- The credit line is part of the licence and is not optional.

### Added — the instructions, in two places

- **[docs/EMBED.md](docs/EMBED.md)** — attributes, series ids, theming, the JS API (`IMWR.embed`,
  `IMWR.render`), CSP entries, self-hosting a mirror, and a troubleshooting table for the five
  failures people actually hit.
- **<https://mayankmohan1992.github.io/india-macro-war-room/embed.html>** — a live demo: the charts
  rendered, the snippet next to each one, and the theme override shown applied rather than described.

### Changed

- `scripts/build-public.sh` publishes `embed.js` at the site root and the demo at `/embed.html`.
- CI asserts the Pages artifact contains both, and that the demo loads no third-party script.

No numbers change; the dataset and its `dataset_sha256` are untouched by this release.

## [1.0.8] — 2026-11-10

The 2026-11-09 refresh failed on a recoverable network blip: RBI's WAF closed every connection for
about 40 seconds, and the client's entire retry budget was ~14 seconds (3 attempts, backoff capped at
10s). All three attempts landed inside the same outage, so report 6 was marked failed, the
completeness gate correctly refused to write `raw/`, and the run exited 1 — a false alarm that cost
the day's data. The gate behaved exactly as designed; the transport was too impatient to deserve it.

### Fixed — retry budget sized for the failure it actually meets

- `dbie_client.call()` now makes **6 attempts with a ~60s jittered, capped-backoff window**, instead
  of 3 attempts inside 14s. Jitter keeps a batch of calls from retrying in lockstep.
- A `ConnectionError`/`Timeout` now **rebuilds the connection pool** (`_reset_session()`) before the
  next attempt. A WAF drop leaves dead keep-alive sockets behind, and retrying on top of that pool
  burns the budget on failures that were already over.
- `warm_up()` retries instead of aborting the run on the first refused connection.
- The daily workflow retries the whole fetch step 3×, 60s apart. `fetch_series.py` exits 1 only when
  the gate rejects the data and writes `raw/` only after the gate passes, so a retry re-fetches from
  scratch and can never half-publish.

**The completeness gate is unchanged.** A genuinely missing table still fails the run, still leaves
`raw/` and the published dataset untouched, and still fails loudly — this release only stops a
30-60s WAF outage from being reported as one.

### Added — `tests/`

`python -m unittest discover -s tests` (stdlib only, no network) pins the behaviour: recovery after
N dropped connections, pool reset on connection errors, loud exhaustion at the budget, and a retry
window that outlasts a 15s outage. CI runs it on every push.

No numbers change beyond the normal daily refresh; `dataset_sha256` moves with the new observations.

## [1.0.7] — 2026-10-24

Corrects an overclaim in 1.0.6's own wording. The single-source line in a `?` panel read "the value is
pinned to its source cell and checked for sanity only" — that pinning and the sanity invariants are not
built yet, so the panel was claiming a check that does not exist. It now says only what is true: no
other RBI table in this pipeline reports the number, so it cannot be independently verified, and a
surprising move should be checked at the source before it drives a decision.

No numbers change. `dataset_sha256` is unchanged by the wording alone; the rebuild is otherwise
identical.

## [1.0.6] — 2026-10-24

Every gate until now compared the published documents **to each other** — `index.json` to
`latest.json`, the CSV to the series, the tile to its own points. All of them pass if the build is
consistently wrong, because none of them looks at the source table. This release adds the missing
comparison: the numbers against **raw/**.

### Added — `tools/verify_provenance.py`

Sixteen checks in three tiers, using **RBI data only** — no external or third-party source:

- **Accounting identity (11 checks, 15 indicators).** The same total is published two ways inside one
  table, so a misread or shifted column breaks it immediately:
  - M3 = currency with public + demand + time + other deposits, **and** M3 = net bank credit to govt +
    credit to commercial sector + net FX assets + govt currency liability − non-monetary liabilities —
    two independent decompositions of the same total
  - M1 + time deposits = M3 (pins the computed M1 tile to the published M3)
  - Reserve money = its three components **and** = its four sources − non-monetary liabilities
  - food credit + non-food credit = bank credit · demand + time deposits = aggregate deposits ·
    govt securities + other approved = investments
  - notes in circulation + notes held by the banking department = notes issued
  - **RBI balance sheet double entry**: liabilities total and assets total both equal the published
    total — one check that validates four published columns at once
  - each T-bill tenor total = banks + primary dealers + state govts + others
- **Cross-feed (4 checks, 4 indicators).** The same fact in two RBI feeds: the weekly WSS table and the
  portal's key-rates snapshot for repo, CRR and SLR; the weekly INR/US$ row against the daily FBIL
  reference rate (compared on value, and only asserted equal when the observation dates match).
- **Published vs derived (1 check).** RBI's published CPI inflation against the figure recomputed from
  the CPI index, 0.1pp tolerance (currently 0.05pp).

All sixteen pass on the current data, reconciling to ±₹1 lakh (rounding in the last printed unit).

### Added — the gap is now published, not hidden

`api/v1/verification.json` records, per indicator, how it was checked:

| Status | Count | Meaning |
|---|---|---|
| `verified` | **20** | covered by at least one independent check, which passed |
| `single-source` | **18** | one cell in one table, no second witness — **stated, not dressed up as a check** |

The 18 single-source indicators name their own reason (`callmoney`, `gsec`, `yld91`, `fwd3m`, `cdout`,
`cpout`, `turnover`, `wpi` and its three components, `cpirural`, `cpiurban`, `cdr`, `moneymult`,
`termspread`, `liquidity`, `rbicredit`). The WPI/CPI components could be checked against component
weights, but those are published outside DBIE, so no check is claimed for them.

### Changed

- **Every `?` panel now states its provenance** — "Verified against 2 independent RBI checks", or
  "Single source — no second witness in the RBI tables we fetch" — and the footer carries the summary
  (`20 of 38 indicators independently verified · 18 single-source`).
- **The check runs before the build** in `ci.yml`, `daily.yml` and `refresh.sh`, and fails the pipeline
  on any non-reconciling number. Verified both ways: perturbing one component of the M3 identity by
  ₹5,000 exits 1 and drops that indicator to unverified; restoring it exits 0.
- **`tools/validate_api.py`** now validates `verification.json` itself: summary counts against its own
  arrays, exact coverage of `index.json`, no failing check, and no indicator claiming `verified` that
  cites a check which did not pass.
- **`publish_api.py`** carries `verification.json` into every output directory, so CI's rebuild into a
  temp directory hashes the same file set as the committed API.

### Notes

- Column resolution in the verifier is **independent of `build_dashboard.py`** — it reads the report
  headers itself — so a bug in the build's column map cannot hide in both. It also asserts header
  length against row length (report 9 ships a non-data `Version` column), so a column shift is a hard
  error rather than a silent offset.
- Identity checks catch our mistakes (transcription, column drift, wrong sign), not RBI's. A publisher
  error that is internally consistent would pass.

## [1.0.5] — 2026-10-24

An audit-and-fix release. Most of the 33 defects were in the **gates** rather than the numbers, and
several were latent: they would have fired on the next real policy move, the next RBI outage, or the next
CI run that mattered. Each is now fixed and asserted.

### Fixed — published data

- **A policy move erased its own effective date.** When appending the fresher key-rates row, the build
  replaced the series dict instead of updating it, dropping the `step` (the change in force). For the few
  days after any real move — exactly when that branch fires — the tile lost `effective_from`/`bp` and
  dated the setting from the first row of the table: a fresh 25bp hike read "unchanged since 2011-04-01",
  scored **watch**, with no in-force date.
- **The policy-rate chip mixed two vintages.** After a mid-week announcement the strip took `value` from
  key rates but `since`/`prev`/`bp` from the older weekly statement, so it claimed a rate had been in
  force three days *before* it was announced, with `prev` equal to its own value and the previous move's
  basis points. An announcement newer than the weekly row is now dated by the announcement, with
  `prev` = the superseded weekly value and `bp` = the new move.
- **The "weekly" calendar date came from a daily observation.** `usdinr` appends the portal's daily FBIL
  rate to a weekly table; that point was reported as the newest *weekly* observation, so the header
  claimed weekly data six days fresher than any weekly statement — and fresher than daily. Each calendar
  now reports its own source table's vintage, and the header states the overall newest date explicitly
  instead of relying on a bucket happening to equal it.
- **`latest.change` contradicted the series' own history.** `rbicredit` published `change: 0.0` beside a
  `points` step and `history[0].change` of −₹6,882 cr, because the "3 months ago" lookup found nothing
  and fell back to the current value. `change` is now the actual step between the last two observations.
- **A null date became the literal string `"None"`.** `series()` stringified the date before the `except`
  could reject it, so report 6's empty leading date column produced points dated `"None"`.

### Fixed — dashboard

- **The `?` panel found the tile by definition key.** It matched a `definitions.json` key against tile
  ids, which only works where the two names coincide: 22 of 38 tiles lost their "On this dashboard"
  block, and the WPI chart opened **CPI's** value, colour and scoring rule. The clicked element
  (`.tile[data-id]` / `.card[data-chart]`) is resolved instead.
- **Definition source URLs were interpolated into `innerHTML` unescaped**, so a URL containing `&reg=48`
  rendered and copied as `&reg;=48` → `®`. Definition text and links are escaped.

### Fixed — publishing (`publish_api.py`)

- **`--check` verified nothing and overwrote what it was checking.** It built into `api/v1/` and then
  re-read the file it had just written, so the hashes always matched; there was no failing exit either.
  It now builds into a temporary directory and fails on any difference (verified both ways: passes when
  consistent, exits 1 on payload drift, and no longer touches the committed files).
- **Stale series files were never pruned**, so a dropped indicator kept being served, hashed, manifest-
  listed and CDN-cached forever — and any stray file became part of the dataset hash.
- **The dataset hash filtered on the absolute path** for a `schema` component, so checking out the repo
  under any directory named `schema` hashed *nothing* — which the daily workflow reads as "no change".
- `latest.schema.json` now requires the fields each indicator object actually carries, instead of
  accepting any object.

### Fixed — fetching (`fetch_series.py`, `dbie_client.py`, `series_lib.py`)

- **A short table overwrote the previous good one.** Each report was written to `raw/` *before* the
  completeness gate ran, so its verdict was only an exit code while the file already looked valid; a
  caller that ignored the code built a dashboard from a truncated series. Tables are now buffered, gated,
  and only then written atomically (`os.replace`), so `raw/` is untouched on any failure.
- **The fetch lock was check-then-act**, and an empty (half-written) lockfile was read as "stale pid 0":
  two simultaneous fetches both proceeded in 82% of measured trials. Acquisition is now atomic
  (`os.link` of a fully-written pid file), zombies are treated as dead, and EPERM (a live process owned by
  someone else) as alive rather than clobbering it.
- **An empty named series passed the gate.** A gateway error produced a 0-point CPI series, the gate said
  "all complete", and the published CPI figure silently vanished downstream. Zero usable points is now a
  failure that keeps the last good `named_series.json`.
- **A gateway `status: "error"` was returned as a successful result**, so transient failures burned no
  retry and callers built 0-row tables/0-point series from it. It now raises and is retried; a persistent
  4311 reports the real cause instead of "unknown call failure".
- If the portal omits `totalCount`, the table is no longer compared against itself (which made any
  truncation "complete"). `to_series()` no longer swallows `IndexError`, so a vanished column is loud.

### Fixed — gates and CI

- **`scripts/refresh.sh` always exited 1 after a successful run.** It grepped the verifier's log for
  `render OK|PROBLEMS`, but the verifier prints `PASS —`/`FAIL —`; under `set -o pipefail` the no-match
  killed the script, so cron and `&&` chains treated a good refresh as failed.
- **`scripts/refresh.sh` could never run.** It was a byte-identical copy of the root script, whose
  `cd "$(dirname "$0")"` lands in `scripts/`, where the pipeline does not exist. It is now a thin wrapper
  around the root script.
- **`refresh.sh` never published the API**, leaving a new `dashboard/` beside an `api/v1/` describing the
  previous data — the exact "site and API disagree" failure `daily.yml` was fixed for. It now runs
  `publish_api.py`, `tools/gen_docs.py` and `tools/validate_api.py` before verifying.
- **The verification gate hardcoded CRR's effective date** (`2025-12-05`). The next real CRR move would
  have failed the gate that blocks commit+deploy, with a message pointing at the strip. Every date is
  derived from the payload now.
- **The gate compared a float repr to formatted page text** (`previous setting 3.0` vs `3%`), so any
  whole-number predecessor would false-fail.
- **The chart-column count was measured and never asserted**, so a single-column desktop — the shell's
  headline claim — passed at every width.
- **The font check used `document.fonts.check()`**, which returns `true` for a family with no `@font-face`
  at all; renaming the embedded family still passed. It now requires a genuinely `loaded` face.
- **The responsive sweep wired no console/pageerror capture**, so a script error thrown in the 980px band
  — where the shell's `@media` block lives — went unnoticed.
- **The history table's newest row was compared to the tile value with a fixed `0.011` tolerance**, so
  any figure the page rounds for display — a ₹-crore value of −247,136.818 rendered as −2,47,137 — read
  as a mismatch and blocked the deploy on the next data refresh. The tolerance now follows the displayed
  precision (half of the last printed digit).
- **An unknown or renamed `data-status` made the worst-first assertion vacuous** (`indexOf` returns −1,
  which sorts first). The attribute's values are asserted before the ordering is checked.
- **CI never compared the committed dashboard to a rebuild.** Only the API hash was checked, so a broken
  `dashboard/index.html` could ship green. The rebuild must now match `HEAD`'s page byte-for-byte, build
  stamp aside.
- **`daily.yml` granted `pages: write` and `id-token: write` to the job that runs `pip install` and repo
  code.** Permissions are now per-job at least privilege.

### Fixed — validation (`tools/validate_api.py`, `tools/gen_docs.py`)

- **`settings.json`, `snapshot.json` and `dataset.json` were published but never validated.** A settings
  document could contradict the series about when a rate took effect — the disagreement class this project
  has been bitten by twice — and the suite still said PASS. All three are now cross-checked.
- **`unit`, `label` and `status` were compared in no document**, so a wrong status flipped the
  consumer-facing verdict silently. All three are now compared, in `index.json` and `latest.json`.
- **`status.json`'s own counts, verdict and point total were unchecked** (the file is excluded from its
  own hash). They are now reconciled against the payload and the files on disk.
- **Points were untyped and only the first 50 elements of a document were schema-checked.** Every point
  is now checked for shape, numeric value and an ISO date.
- **The CSV was compared only at its last row**, so a truncated series document beside an intact CSV
  passed. Every row is compared against the published points.
- **`DATA_DICTIONARY.md` rounded to 2dp** while the API published 4: USD/INR read `95.07` in the docs and
  `95.0691` in the API and CSV, breaking its own "must never drift" contract.

### Added

- **`status.json` carries `project_version`**, so a deployment can be identified at runtime
  (`curl .../status.json | jq .project_version`) without diffing hashes. It is excluded from
  `dataset_sha256`, so a version bump is not mistaken for a data change.

## [1.0.4] — 2026-10-17

### Fixed
- **Portal timestamps were being read in UTC.** They are midnight **IST**, so every date taken from a
  portal timestamp was one day early: the October policy announcement read 2026-10-06 instead of
  **2026-10-07**, CRR 2025-11-28 instead of 2025-11-29, the monthly CPI series 2026-09-29 instead of
  2026-09-30. All conversions now use IST, and the gate asserts a monthly point lands on a month end.
- **The CPI headline was a figure derived here (5.59%) rather than the publisher's own (5.54%).** The
  portal's indicator route (`dbie_getWSSReport`, `reportName: RBIB18`, `level3Code: ["Inflation"]`) publishes
  the official inflation series; the headline now uses it, the derived index-based series stays as the
  chart's long history, and the build publishes a `cross_checks` block (largest gap 0.05pp over 9 months,
  tolerance 0.1pp) which the gate enforces.

### Added
- **The portal's named-series route** is now a source (`fetch_series.py` → `raw/named_series.json`),
  documented in `docs/SOURCES.md` including the two traps: the response nests as `body.Result` (the report
  gateway uses `body.response.Result`), and portal timestamps are midnight IST.
- **A fresher USD/INR**: the daily FBIL rate from the portal's key-rates set (95.07 on 15 Oct) is appended
  to the weekly series, replacing the week-old 96.61 as the headline.
- **Both "when" dates for CRR/SLR** are now reported: RBI's effective date (key rates) and the first weekly
  statement reflecting it.

## [1.0.3] — 2026-10-17

### Changed
- **The header now states the newest observation per publication calendar** (`latest data: daily
  2026-10-11 · weekly 2026-10-09 · fortnightly 2026-09-30 · monthly 2026-09-30`) instead of a single
  maximum date. One bare date made the page look a week stale when it was just the fastest table's last
  row: the weekly statement for the week ended 9 Oct was published on 16 Oct, so 9 Oct *was* the newest
  weekly figure in existence. The same breakdown is exposed as `dataset_as_of_by_frequency` in every API
  document, documented in the methodology, and asserted by the verification gate.

## [1.0.2] — 2026-10-17

### Changed
- **The dashboard now defaults to the light theme on every machine**, instead of following the operating
  system. A visitor on a dark-mode laptop meets the same default as everyone else (the design is specified
  in light), Dark remains one click away, and an explicit choice is still stored and restored before first
  paint. The operating-system listener was removed, so a mid-session OS switch cannot change the page.

## [1.0.1] — 2026-10-17

### Fixed
- **API:** `latest.json` took `change` from the raw tile, so a policy *setting* published a week-on-week
  number (the repo rate showed `+0.25`) while `index.json` published `null` for the same field. Both
  documents now take it from the indicator document, and `tools/validate_api.py` asserts that a setting
  reports `change: null` in both.
- **Deployment:** the Pages artifact was assembled in a separate job, which checks out the SHA of the
  triggering event — i.e. the commit from *before* the run committed its refresh. The deployed dashboard
  therefore kept the previous as-of date while the repository's API already carried the new data. The
  artifact is now assembled and uploaded by the refresh job itself, and the live site and API are
  asserted to agree.

## [1.0.0] — 2026-10-17

Initial public release.

### Added
- **Pipeline** — `fetch_series.py` pulls 12 RBI DBIE tables with a completeness gate (a table that
  comes back short fails the run rather than shipping a partial series), plus the portal's key-rates
  snapshot. A PID lockfile prevents two concurrent fetches from overwriting each other.
- **38 indicators** across prices, policy, money, liquidity, credit, markets, external and fiscal
  sectors, each with a rule-based good/watch/bad read, a sparkline and its own period.
- **26 charts** with dated axes, hover readouts, latest-point markers, click-to-expand zoom/pan and
  a "which value prevailed when" table on every card.
- **Static API (`api/v1/`)** — catalogue, latest values, per-indicator series (JSON + CSV), policy
  settings with effective dates, definitions, JSON Schemas, a checksummed manifest and a status
  document for change detection.
- **Dashboard** — fixed-viewport console with independently scrolling panes, 2/3 density levels,
  light/dark theme toggle, worst-first sorting and sourced `?` definition panels.
- **Automation** — `daily.yml` refreshes, verifies and redeploys at 06:00 UTC; `ci.yml` proves the
  committed artefacts reproduce from the committed raw tables and re-runs the render gate.
- **Verification gate** — `verify_dashboard.py` renders the built page in headless Chromium and
  asserts layout, data integrity, tile-vs-series agreement, axis labels, freshness, modals and
  mobile behaviour; `tools/validate_api.py` validates the API end to end.

### Notes
- Derived figures (y-o-y, spreads, ratios, moving averages, the money multiplier) are computed at
  build time in Python rather than in the browser, so the methods are auditable and testable.
- Definitions are never written from memory: each is quoted from RBI / MoSPI / DPIIT / FBIL and
  carries its source URL.
