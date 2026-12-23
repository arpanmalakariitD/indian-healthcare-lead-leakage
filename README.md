# WhatsApp Lead Leakage in Indian Dental Clinics

Primary mystery-shop audit, SQLite/SQL diagnostic, statistical analysis, and Power BI dashboard measuring high-ticket patient lead leakage across **61 Indian dental clinics** in 21 cities (**59 active on WhatsApp**; data frozen December 22, 2026).

---

## Executive Takeaway

Indian dental clinics rarely lose WhatsApp leads at the first message. They lose them between the first reply and the booked chair.

* **78.7% follow-up drop-off (37/47; 95% CI: 65.1% to 88.0%):** Nearly four out of five eligible clinics went completely silent for 48 hours after a prospective implant, aligner, or braces patient expressed mild hesitation. Drop-off exceeded 73% in every city tier (Tier-1 Metro: 79.3%, Tier-2: 73.3%, Tier-3: 100.0%).
* **76.3% incomplete first replies (45/59):** Although 93.2% (55/59) eventually replied, only 23.7% (14/59) answered consultation fee, indicative treatment pricing, and appointment availability on Turn 1. Overall, 59.3% (35/59) never shared a treatment price range anywhere in the thread.
* **85.2% unautomated intake (52/61):** Most audited dental clinics run on Personal WhatsApp (44.3%) or the basic WhatsApp Business App (41.0%) rather than Meta Cloud API (11.5%). Among clinics with verified send timestamps (n = 57), 61.4% had still not replied at 1 hour, 43.9% were waiting past 12 hours, and 10.5% crossed 48 hours.
* **Tooling without workflow fails at similar rates:** Even clinics on Meta Cloud API dropped 71.4% (5/7) of hesitant leads (exact Fisher-Freeman-Halton p = 0.8934 across account types).

Read the full consulting brief in [`docs/executive_memo.md`](docs/executive_memo.md) and the audit protocol, privacy controls, and schema in [`docs/methodology_and_dictionary.md`](docs/methodology_and_dictionary.md).

---

## Headline Metrics

| Metric | Cohort | Result | Statistical Note |
| :--- | :--- | :---: | :--- |
| Unautomated WA setup (Personal + Business App) | All dental (n = 61) | 85.2% (52/61) | 95% CI: 74.3% to 92.0% |
| First reply received in audit window | Active WA (n = 59) | 93.2% (55/59) | 95% CI: 83.8% to 97.3% |
| First-reply latency (median / IQR) | Timed replies (n = 53) | 9.45 hrs | IQR: 0.15 to 14.00 hrs |
| Turn-1 complete (fee, price range, slot) | Active WA (n = 59) | 23.7% (14/59) | 95% CI: 14.7% to 36.0% |
| Treatment price disclosed ever | Active WA (n = 59) | 40.7% (24/59) | Infra exact test p = 0.4565 |
| 48-hour follow-up drop-off after hesitation | Closed eligible (n = 47) | 78.7% (37/47) | Tier-1 vs. Tier-2/3 Fisher p = 1.0000 |

---

## Power BI Interactive Dashboard (`powerbi/dental_lead_leakage.pbix`)

### Page 1: Executive Overview
![Executive Overview Dashboard](outputs/charts/dashboard_p1_overview.png)

### Page 2: Response Latency and First-Turn Friction
![Latency and Friction Dashboard](outputs/charts/dashboard_p2_latency.png)

### Page 3: Pricing Transparency and Clinic-Level Audit Log
![Pricing and Audit Log Dashboard](outputs/charts/dashboard_p3_pricing.png)

---

## Statistical Visuals (`src/03_stats_and_charts.py`)

### 1. First-Reply Lag by City Tier (Zoomed 0 to 24h and Full Outlier Range)
All dated inquiries went out between 21:00 and 22:59 IST. Tier-1 Metro clinics showed a higher raw median lag (11.17 hrs vs. 1.18 hrs in Tier-2/3; Mann-Whitney U = 380.5, p = 0.4235), reflecting an after-hours desk gap rather than slower daytime responses (10:00 to 20:00 IST business-hours median is 0.00 hrs in both groups, p = 0.6026). Extreme outliers (`CLINIC_05` at 110.40 hrs and `CLINIC_22` at 96.73 hrs) are retained as genuine service failures.

![Response Lag by City Tier](outputs/charts/01_response_lag_by_tier.png)

### 2. First-Reply Survival Curve (0 to 48 Hours)
![First-Reply Survival Curve](outputs/charts/02_survival_curve_first_reply.png)

### 3. Treatment Price Disclosure by WhatsApp Infrastructure (95% Wilson CI)
Because expected cell counts fall below 5 in the `Meta_Cloud_API` group (n = 7), an exact 3x2 Fisher-Freeman-Halton test is used (p = 0.4565) rather than an asymptotic Chi-Square test.

![Price Disclosure by WhatsApp Setup](outputs/charts/03_price_disclosure_by_infra.png)

---

## Architecture and Privacy Design

The pipeline transforms raw mystery-shop logs into a normalized 3-table Star Schema (`dim_clinics`, `fact_audit_events`, `fact_pricing_quotes`) exported to both CSV and SQLite (`data/clean/audit.db`).

* **Raw data excluded from Git:** `data/raw/` is blocked in `.gitignore`.
* **De-identification enforced in code:** `src/01_clean_and_load.py` strips clinic names and private notes (verified by runtime assertions), masks Tier-3 town names (`Tier_3_WB`), and nulls exact Google ratings and review counts to prevent Google Maps re-identification while retaining `review_tier` and `clinic_scale_segment`.
* **Audited hygiene rules:** Programmatic fixes reconcile `CLINIC_60` blank price flags, `CLINIC_58` ineligible follow-up flag, and `CLINIC_40`/`CLINIC_53` blank pitch grades, verified by `Q6` in `sql/01_business_queries.sql`.

---

## Repository Structure

```text
indian-healthcare-lead-leakage/
├── data/
│   ├── clean/
│   │   ├── audit.db
│   │   ├── dim_clinics.csv
│   │   ├── fact_audit_events.csv
│   │   └── fact_pricing_quotes.csv
│   └── raw/                             # Ignored by Git (private raw export)
├── docs/
│   ├── executive_memo.md                # 1-page consulting brief and sensitivity model
│   └── methodology_and_dictionary.md    # Protocol, denominators, privacy rules, schema
├── outputs/
│   └── charts/                          # 3 Python figures + 3 Power BI dashboard views
├── powerbi/
│   └── dental_lead_leakage.pbix         # 3-page interactive Power BI report
├── sql/
│   └── 01_business_queries.sql          # 6 diagnostic queries (CTEs, SQL median, QA)
├── src/
│   ├── 01_clean_and_load.py             # ETL, privacy hardening, Star Schema build
│   ├── 02_run_sql.py                    # SQLite query runner
│   └── 03_stats_and_charts.py           # Exact tests, Wilson CIs, matplotlib charts
├── .gitignore
└── README.md
```

---

## How to Reproduce

Run from the repository root using Python 3.10+ (`pandas`, `numpy`, `scipy`, `matplotlib`):

```powershell
# 1. Run ETL, privacy rules, and rebuild data/clean CSVs + SQLite DB (requires local data/raw/raw_audit_export.csv)
python src/01_clean_and_load.py

# 2. Execute all 6 SQL diagnostic and integrity checks against data/clean/audit.db
python src/02_run_sql.py

# 3. Recompute statistical tests and regenerate the 3 charts in outputs/charts/
python src/03_stats_and_charts.py
```

*Note: External reviewers without `data/raw/` can run Steps 2 and 3 directly against the anonymized `data/clean/audit.db` included in this repository.*