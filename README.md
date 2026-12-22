# Indian Dental Clinic WhatsApp Lead-Leakage Audit (n = 61)

> **Governing Question:** Where and why do high-ticket Indian dental clinics (₹30,000–₹2,85,000 procedures) leak inbound WhatsApp demand—and do those operational gaps justify a standalone B2B lead-recovery SaaS?

## 1. Executive Summary (Key Findings)
- **Primary Field Experiment:** Audited 61 homogeneous Indian dental clinics across Tier-1 Metro and Tier-2/3 cities (all anonymized as `CLINIC_01`–`CLINIC_61`; 1 IVF clinic quarantined).
- **Working Snapshot** *(to be refreshed at final 48h dataset freeze)*:
  - **Infrastructure Deficit:** 44.3% run unautomated Personal WhatsApp, 41.0% WA Business App, 11.5% Meta Cloud API, and 3.3% are not on WhatsApp.
  - **Turn-1 Friction:** Only 23.7% answered all three buyer decision variables (consultation fee, treatment price range, and slot) on Turn 1.
  - **Systemic 48h Drop-Off:** High drop-off across both Tier-1 Metro (`66.7%`) and Tier-2/3 (`71.4%`–`100%`) closed tests (`p = 0.6989`, Fisher's Exact).
  - **Pricing Opacity:** Upgrading to Meta Cloud API did not yield a statistically significant jump in price disclosure (`p = 0.5000`, Chi-Square).

## 2. Repository Structure
```text
├── data/clean/          # Anonymized 3-table Star Schema CSVs + SQLite audit.db
├── sql/                 # 6 business-grade SQL queries (CTEs, Window Functions)
├── src/                 # Reproducible Python ETL, SQL runner, and statistical tests
├── outputs/charts/      # Publication-grade charts (lag, survival curve, opacity)
├── powerbi/             # Interactive 3-page executive dashboard
└── docs/                # Executive memo & data dictionary