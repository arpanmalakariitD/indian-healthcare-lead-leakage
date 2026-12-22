import sqlite3
from pathlib import Path
import pandas as pd

# --- 1. File paths (easy to reuse when you scale to n=150+ later) ---
RAW_PATH = Path("data/raw/raw_audit_export.csv")
CLEAN_DIR = Path("data/clean")
CLEAN_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = CLEAN_DIR / "audit.db"

# --- 2. Load raw CSV safely ---
# keep_default_na=False prevents pandas from turning the literal text "None"
# (active WhatsApp, zero auto-reply) into NaN (blank/missing).
df = pd.read_csv(RAW_PATH, keep_default_na=False)

# Convert true empty strings to proper missing values (None/NaN) in numeric/date columns
def to_num(series):
    return pd.to_numeric(series.replace("", pd.NA), errors="coerce")

def to_bool_int(series):
    mapping = {"TRUE": 1, "True": 1, "true": 1, "1": 1, "FALSE": 0, "False": 0, "false": 0, "0": 0}
    return series.astype(str).str.strip().map(mapping)

def to_ts(series):
    return pd.to_datetime(series.replace("", pd.NA), errors="coerce")

# --- 3. Clean & standardize key fields ---
df["branch_count"] = to_num(df["branch_count"])
df["website_sla_promise_hrs"] = to_num(df["website_sla_promise_hrs"])
df["google_rating"] = to_num(df["google_rating"])
df["google_review_count"] = to_num(df["google_review_count"])
df["consult_fee_inr"] = to_num(df["consult_fee_inr"])
df["quoted_price_min_inr"] = to_num(df["quoted_price_min_inr"])
df["quoted_price_max_inr"] = to_num(df["quoted_price_max_inr"])
df["total_clinic_touches"] = to_num(df["total_clinic_touches"])

for flag_col in [
    "sunday_open_flag", "replied_flag", "disclosed_price_turn1_flag",
    "disclosed_price_ever_flag", "followup_48h_eligible_flag",
    "followup_48h_received_flag", "offline_device_flag",
    "protocol_clean_flag", "proof_screenshot_saved", "clinic_open_next_day_flag"
]:
    df[flag_col] = to_bool_int(df[flag_col])

for ts_col in ["inquiry_sent_ts", "first_reply_ts", "observation_cutoff_ts", "hesitation_sent_ts"]:
    df[ts_col] = to_ts(df[ts_col])

# Normalize blank strings in categorical fields
df["instant_auto_reply_type"] = df["instant_auto_reply_type"].replace("", pd.NA)
df["answered_cost_slot_turn1"] = df["answered_cost_slot_turn1"].replace("", pd.NA)
df["quoted_price_unit"] = df["quoted_price_unit"].replace("", pd.NA)
df["pitch_grade"] = df["pitch_grade"].replace("", pd.NA)

# Compute exact response lag (hours) directly from timestamps (zero manual spreadsheet drift)
df["response_lag_hours"] = (
    (df["first_reply_ts"] - df["inquiry_sent_ts"]).dt.total_seconds() / 3600.0
).round(2)

# Survival-analysis helper: observation duration (hours) up to reply OR cutoff
end_ts = df["first_reply_ts"].fillna(df["observation_cutoff_ts"])
df["observed_time_hours"] = (
    (end_ts - df["inquiry_sent_ts"]).dt.total_seconds() / 3600.0
).round(2)

# --- 4. Split into 3 anonymized Star-Schema tables (NO private clinic names or private notes!) ---
dim_clinics = df[[
    "clinic_code", "vertical", "city", "state", "city_tier",
    "branch_count", "wa_account_type", "sunday_open_flag",
    "website_sla_promise_hrs", "google_rating", "google_review_count",
    "review_tier", "clinic_scale_segment"
]].drop_duplicates(subset=["clinic_code"]).copy()

# Create stable audit_id (supports future re-audits / Batch 5-10!)
df["audit_id"] = df["clinic_code"].astype(str) + "_" + df["audit_batch"].astype(str)

fact_audit_events = df[[
    "audit_id", "clinic_code", "audit_batch", "inquiry_treatment_type",
    "send_day_of_week", "clinic_open_next_day_flag",
    "inquiry_sent_ts", "replied_flag", "first_reply_ts", "observation_cutoff_ts",
    "response_lag_hours", "observed_time_hours",
    "instant_auto_reply_type", "answered_cost_slot_turn1",
    "hesitation_sent_ts", "followup_48h_eligible_flag", "followup_48h_received_flag",
    "total_clinic_touches", "offline_device_flag", "protocol_clean_flag",
    "pitch_grade", "experiment_status"
]].copy()

df["quote_id"] = "Q_" + df["audit_id"].astype(str)

fact_pricing_quotes = df[[
    "quote_id", "audit_id", "clinic_code",
    "consult_fee_inr", "disclosed_price_turn1_flag", "disclosed_price_ever_flag",
    "quoted_price_min_inr", "quoted_price_max_inr", "quoted_price_unit"
]].copy()

# --- 5. Save anonymized public CSVs (safe for GitHub & Power BI) ---
dim_clinics.to_csv(CLEAN_DIR / "dim_clinics.csv", index=False)
fact_audit_events.to_csv(CLEAN_DIR / "fact_audit_events.csv", index=False)
fact_pricing_quotes.to_csv(CLEAN_DIR / "fact_pricing_quotes.csv", index=False)

# --- 6. Build SQLite database (for SQL querying) ---
with sqlite3.connect(DB_PATH) as conn:
    dim_clinics.to_sql("dim_clinics", conn, if_exists="replace", index=False)
    fact_audit_events.to_sql("fact_audit_events", conn, if_exists="replace", index=False)
    fact_pricing_quotes.to_sql("fact_pricing_quotes", conn, if_exists="replace", index=False)

print("=== BUILD SUCCESSFUL ===")
print(f"dim_clinics rows:         {len(dim_clinics)}")
print(f"fact_audit_events rows:   {len(fact_audit_events)}")
print(f"fact_pricing_quotes rows: {len(fact_pricing_quotes)}")
print(f"Database saved to:        {DB_PATH}")
print("\nVerticals:")
print(dim_clinics["vertical"].value_counts().to_string())
print("\nDental Auto-Reply counts (check that 'None' is preserved!):")
dental_events = fact_audit_events.merge(dim_clinics[["clinic_code", "vertical"]], on="clinic_code")
print(dental_events[dental_events["vertical"] == "Dental"]["instant_auto_reply_type"].value_counts(dropna=False).to_string())