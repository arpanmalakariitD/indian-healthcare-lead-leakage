# Methodology, Privacy Design, and Data Dictionary

This document specifies the audit protocol, cohort denominators, cleaning rules, de-identification controls, statistical tests, and table schema used in the Indian dental clinic WhatsApp lead-leakage study.

---

## 1. Study Design and Audit Protocol

### Sample Selection
* **Total records logged:** 62 healthcare facilities contacted across India between December 12 and December 22, 2026.
* **Primary study sample:** 61 dental clinics spanning 21 cities across Tier-1 Metro (n = 38), Tier-2 (n = 20), and Tier-3 (n = 3) markets.
* **Quarantined record:** 1 non-dental facility (`CLINIC_10`, `Hospital_IVF`) is retained in raw storage for audit completeness and excluded from all dental KPIs via `vertical = 'Dental'`.
* **Active WhatsApp cohort:** 59 dental clinics. Two dental clinics (`CLINIC_21`, `CLINIC_54`) had no active WhatsApp account on their primary listed number (`wa_account_type = 'Not_On_WA'`) and are excluded from response, pricing, and follow-up denominators.

### Two-Stage Mystery-Shop Script
1. **Stage 1 (Initial Inquiry):** A standardized high-ticket patient inquiry (dental implants, clear aligners, or braces) was sent via WhatsApp between 21:00 and 22:59 IST. Each message asked for (a) consultation fee, (b) indicative treatment price range, and (c) appointment slot availability.
2. **Stage 2 (Mild Buyer Hesitation):** For clinics that replied and offered a viable booking path, a standardized deferral message (checking timing with family before confirming) was sent. Clinics were then observed for 48 hours to measure proactive follow-up.
3. **Dataset Freeze:** All threads were closed and frozen at `2026-12-22 18:40:00 IST`.

---

## 2. Cohort Denominators

Every SQL query, Python script, and Power BI visual enforces strict denominator separation:

| Analysis Scope | Filter Rule | Sample Size (n) |
| :--- | :--- | :---: |
| Raw repository load | All rows in `dim_clinics` | 62 |
| WhatsApp infrastructure mix | `vertical = 'Dental'` | 61 |
| Reply rate, Turn-1 completeness, price disclosure | `vertical = 'Dental'` AND `wa_account_type != 'Not_On_WA'` | 59 |
| First-reply survival curve (time to reply) | Active dental with verified `inquiry_sent_ts` (excludes `CLINIC_45`, `CLINIC_60`) | 57 |
| Response latency distribution (median / IQR) | Active dental with verified `inquiry_sent_ts` AND `first_reply_ts` | 53 |
| 48-hour follow-up drop-off | Active dental with `followup_48h_eligible_flag = 1` | 47 |

---

## 3. Reproducible Data-Hygiene Rules

All corrections are applied programmatically inside `src/01_clean_and_load.py` rather than editing raw exports by hand:

* **`CLINIC_60`:** Offered an appointment slot without quoting a fee or treatment price; blank `disclosed_price_turn1_flag` and `disclosed_price_ever_flag` fields are explicitly set to `0`.
* **`CLINIC_58`:** Reached an availability dead-end (`followup_48h_eligible_flag = 0`); `followup_48h_received_flag` is cleared to `NULL` so ineligible rows never enter follow-up ratios.
* **`CLINIC_40` and `CLINIC_53`:** Never replied within the audit window; blank `pitch_grade` values are labeled `No_Reply_Unscored`.
* **Outlier retention (`CLINIC_05` at 110.40 hrs; `CLINIC_22` at 96.73 hrs):** Extreme delays are real operational failures rather than measurement errors and are kept in all tables. Sensitivity checks confirm excluding both rows shifts mean lag from 11.93 hrs to 8.34 hrs (-30.1%) while leaving median lag virtually unchanged (9.45 hrs vs. 9.42 hrs).
* **Protocol sensitivity (`protocol_clean_flag = 0`):** Three threads (`CLINIC_01`, `CLINIC_14`, `CLINIC_32`) had minor protocol deviations (split Turn-1 message or cropped send header). Restricting analysis to `protocol_clean_flag = 1` (n = 56) does not alter headline findings (48h drop-off: 79.5% vs. 78.7%; price disclosure: 39.3% vs. 40.7%).

---

## 4. Privacy and De-Identification Controls

Raw clinic records are excluded from Git via `.gitignore` (`data/raw/`). Before exporting public tables to `data/clean/`, `src/01_clean_and_load.py` applies four safeguards:

1. **Direct identifier removal:** `private_clinic_name` and `notes_private` are stripped before export, enforced by runtime assertions.
2. **Small-town masking:** Tier-3 town names are masked to state-level tokens (for example, `Tier_3_WB`) so small markets cannot be fingerprinted.
3. **Quasi-identifier suppression:** Exact `google_rating` and `google_review_count` values are nulled in public exports because unique `(city, rating, review_count)` pairs can re-identify clinics on Google Maps. The columns remain present as nulls to preserve Power BI schema compatibility, while bucketed `review_tier` and `clinic_scale_segment` preserve analytical scale.
4. **Pseudonymous keys:** Clinics are referenced strictly by sequential surrogate keys (`CLINIC_01` to `CLINIC_62`).

---

## 5. Statistical Methods

* **Skewed latency metrics:** Reported using median and interquartile range (IQR) instead of arithmetic mean. Tier comparisons use two-sided **Mann-Whitney U** tests on both raw elapsed lag and business-hours-adjusted lag (10:00 to 20:00 IST).
* **Small-sample categorical comparisons:** Where 3x2 contingency tables contain expected cell counts below 5 (for example, `Meta_Cloud_API` n = 7 yields min expected count = 2.85), **exact Fisher-Freeman-Halton** tests are used in place of asymptotic Chi-Square tests. Two-by-two comparisons use **Fisher's exact test**.
* **Uncertainty bounds:** Proportions include **95% Wilson score confidence intervals**, which maintain accurate coverage for small samples and proportions near 0% or 100%.

---

## 6. Star Schema Data Dictionary

### `dim_clinics` (62 rows, 1 row per facility)

| Column | Type | Description |
| :--- | :--- | :--- |
| `clinic_code` | TEXT (PK) | Pseudonymous clinic ID (`CLINIC_01` to `CLINIC_62`). |
| `vertical` | TEXT | Facility category (`Dental` or quarantined `Hospital_IVF`). |
| `city` | TEXT | City name for Tier-1/Tier-2; masked state token (`Tier_3_WB`) for Tier-3. |
| `state` | TEXT | Indian state or union territory. |
| `city_tier` | TEXT | Market tier (`Tier_1_Metro`, `Tier_2`, `Tier_3`). |
| `branch_count` | REAL | Reported number of clinic locations (nullable if unverified). |
| `wa_account_type` | TEXT | Verified WhatsApp setup (`Personal`, `WA_Business_App`, `Meta_Cloud_API`, `Not_On_WA`, `Unknown`). |
| `sunday_open_flag` | INTEGER | `1` if clinic lists Sunday operating hours, `0` otherwise. |
| `website_sla_promise_hrs` | REAL | Advertised response SLA on website in hours (mostly null). |
| `google_rating` | REAL | Nulled in public release for privacy; retained for schema stability. |
| `google_review_count` | INTEGER | Nulled in public release for privacy; retained for schema stability. |
| `review_tier` | TEXT | Google review volume bucket (`<300`, `300-999`, `1000+`). |
| `clinic_scale_segment` | TEXT | Operational tier (`Small_Local_Boutique`, `Established_Specialist_Clinic`, `Multi_Branch_Flagship`, `Enterprise_Chain_Hospital`). |

### `fact_audit_events` (62 rows, 1 row per audit thread)

| Column | Type | Description |
| :--- | :--- | :--- |
| `audit_id` | TEXT (PK) | Sequential audit key (`AUD_001` to `AUD_062`). |
| `clinic_code` | TEXT (FK) | Links to `dim_clinics.clinic_code`. |
| `audit_batch` | TEXT | Collection wave identifier. |
| `inquiry_treatment_type` | TEXT | Procedure requested (`Dental_Implants`, `Invisalign_Aligners`, `Braces_Ortho`). |
| `inquiry_sent_ts` | TEXT | Stage-1 inquiry timestamp in IST (`YYYY-MM-DD HH:MM:SS`; null on 2 scrolled captures). |
| `replied_flag` | INTEGER | `1` if clinic sent a reply within the audit window, `0` otherwise. |
| `first_reply_ts` | TEXT | First substantive reply timestamp in IST. |
| `observation_cutoff_ts` | TEXT | Observation close timestamp in IST. |
| `instant_auto_reply_type` | TEXT | Classification of any automated Turn-1 greeting or away message. |
| `answered_cost_slot_turn1` | TEXT | Turn-1 completeness (`Yes`, `Partial`, `No`). |
| `hesitation_sent_ts` | TEXT | Stage-2 buyer hesitation timestamp in IST. |
| `followup_48h_eligible_flag` | INTEGER | `1` if thread entered the 48-hour follow-up test, `0` otherwise. |
| `followup_48h_received_flag` | INTEGER | `1` if clinic followed up within 48 hours, `0` if silent, `NULL` if ineligible. |
| `total_clinic_touches` | INTEGER | Total clinic-initiated messages or calls logged. |
| `offline_device_flag` | INTEGER | `1` if single-tick/offline device delay occurred, `0` otherwise. |
| `protocol_clean_flag` | INTEGER | `1` for clean single-shot execution, `0` for minor capture/protocol deviation. |
| `pitch_grade` | TEXT | Commercial opportunity bucket (`A_Jackpot`, `B_Strong`, `C_Low_Priority`, `C_Disqualify`, `No_Reply_Unscored`). |
| `send_day_of_week` | TEXT | Weekday of Stage-1 inquiry. |
| `clinic_open_next_day_flag` | INTEGER | `1` if clinic was listed open the following calendar day, `0` otherwise. |
| `experiment_status` | TEXT | Audit state (`Closed` across all rows). |
| `response_lag_hours` | REAL | Derived hours from `inquiry_sent_ts` to `first_reply_ts` (2 decimals). |
| `observed_time_hours` | REAL | Derived hours from `inquiry_sent_ts` to `observation_cutoff_ts` (2 decimals). |

### `fact_pricing_quotes` (62 rows, 1 row per audit thread)

| Column | Type | Description |
| :--- | :--- | :--- |
| `quote_id` | INTEGER (PK) | Sequential quote key (`1` to `62`). |
| `audit_id` | TEXT (FK) | Links to `fact_audit_events.audit_id`. |
| `clinic_code` | TEXT (FK) | Links to `dim_clinics.clinic_code`. |
| `disclosed_price_turn1_flag` | INTEGER | `1` if treatment price range was shared in Turn 1, `0` otherwise. |
| `disclosed_price_ever_flag` | INTEGER | `1` if treatment price range was shared anywhere in the thread, `0` otherwise. |
| `consult_fee_inr` | REAL | Quoted consultation fee in INR (`0` = free scan/consult; `NULL` = undisclosed). |
| `quoted_price_min_inr` | REAL | Lowest indicative treatment price quoted in INR. |
| `quoted_price_max_inr` | REAL | Highest indicative treatment price quoted in INR. |
| `quoted_price_unit` | TEXT | Pricing basis (`Per_Implant`, `Full_Aligner_Case`, `Not_Quoted`). |