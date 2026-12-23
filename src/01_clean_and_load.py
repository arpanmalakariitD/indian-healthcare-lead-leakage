from pathlib import Path
import sqlite3
import numpy as np
import pandas as pd


RAW_CSV = Path("data/raw/raw_audit_export.csv")
CLEAN_DIR = Path("data/clean")
DB_PATH = CLEAN_DIR / "audit.db"

TS_COLS = [
    "inquiry_sent_ts",
    "first_reply_ts",
    "observation_cutoff_ts",
    "hesitation_sent_ts",
]

FLAG_COLS = [
    "sunday_open_flag",
    "replied_flag",
    "disclosed_price_turn1_flag",
    "disclosed_price_ever_flag",
    "followup_48h_eligible_flag",
    "followup_48h_received_flag",
    "offline_device_flag",
    "protocol_clean_flag",
    "clinic_open_next_day_flag",
]

STATE_CODES = {
    "West Bengal": "WB",
    "Bihar": "BR",
    "Jharkhand": "JH",
    "Odisha": "OD",
    "Maharashtra": "MH",
    "Karnataka": "KA",
    "Tamil Nadu": "TN",
    "Telangana": "TS",
    "Delhi": "DL",
    "Haryana": "HR",
    "Uttar Pradesh": "UP",
    "Rajasthan": "RJ",
    "Madhya Pradesh": "MP",
    "Kerala": "KL",
}


def parse_flag(series: pd.Series) -> pd.Series:
    def _convert(val):
        if pd.isna(val):
            return pd.NA
        if isinstance(val, (bool, np.bool_)):
            return int(val)
        if isinstance(val, (int, float, np.integer, np.floating)):
            return int(val) if val in (0, 1) else pd.NA
        text = str(val).strip().lower()
        if text in ("true", "1", "yes"):
            return 1
        if text in ("false", "0", "no"):
            return 0
        return pd.NA

    return series.map(_convert).astype("Int64")


def apply_audit_fixes(df: pd.DataFrame) -> list[str]:
    notes = []

    # CLINIC_60 offered a slot without quoting fees or treatment prices
    m60 = df["clinic_code"] == "CLINIC_60"
    if m60.any() and df.loc[m60, "disclosed_price_ever_flag"].isna().any():
        df.loc[m60, ["disclosed_price_turn1_flag", "disclosed_price_ever_flag"]] = False
        notes.append("CLINIC_60: filled blank price disclosure flags with 0")

    # CLINIC_58 was an availability dead-end, so 48h follow-up eligibility is 0
    m58 = df["clinic_code"] == "CLINIC_58"
    if m58.any() and df.loc[m58, "followup_48h_received_flag"].notna().any():
        df.loc[m58, "followup_48h_received_flag"] = np.nan
        notes.append("CLINIC_58: cleared followup_48h_received_flag to NULL")

    # Non-responding clinics left blank in the sheet get an explicit status
    m_nr = df["clinic_code"].isin(["CLINIC_40", "CLINIC_53"]) & df["pitch_grade"].isna()
    if m_nr.any():
        df.loc[m_nr, "pitch_grade"] = "No_Reply_Unscored"
        notes.append("CLINIC_40, CLINIC_53: set blank pitch_grade to No_Reply_Unscored")

    return notes


def build_tables(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    pub = df.sort_values("clinic_code").reset_index(drop=True).copy()

    # Mask small Tier-3 towns to prevent Maps fingerprinting
    t3 = pub["city_tier"] == "Tier_3"
    pub.loc[t3, "city"] = pub.loc[t3, "state"].map(
        lambda s: f"Tier_3_{STATE_CODES.get(s, 'IN')}"
    )

    # Null exact ratings and review counts; keep columns so Power BI schema refreshes cleanly
    pub["google_rating"] = pd.NA
    pub["google_review_count"] = pd.NA

    for col in TS_COLS:
        pub[col] = pub[col].dt.strftime("%Y-%m-%d %H:%M:%S")

    pub["audit_id"] = [f"AUD_{i:03d}" for i in range(1, len(pub) + 1)]
    pub["quote_id"] = list(range(1, len(pub) + 1))

    dim_clinics = pub[
        [
            "clinic_code",
            "vertical",
            "city",
            "state",
            "city_tier",
            "branch_count",
            "wa_account_type",
            "sunday_open_flag",
            "website_sla_promise_hrs",
            "google_rating",
            "google_review_count",
            "review_tier",
            "clinic_scale_segment",
        ]
    ].copy()

    fact_audit_events = pub[
        [
            "audit_id",
            "clinic_code",
            "audit_batch",
            "inquiry_treatment_type",
            "inquiry_sent_ts",
            "replied_flag",
            "first_reply_ts",
            "observation_cutoff_ts",
            "instant_auto_reply_type",
            "answered_cost_slot_turn1",
            "hesitation_sent_ts",
            "followup_48h_eligible_flag",
            "followup_48h_received_flag",
            "total_clinic_touches",
            "offline_device_flag",
            "protocol_clean_flag",
            "pitch_grade",
            "send_day_of_week",
            "clinic_open_next_day_flag",
            "experiment_status",
            "response_lag_hours",
            "observed_time_hours",
        ]
    ].copy()

    fact_pricing_quotes = pub[
        [
            "quote_id",
            "audit_id",
            "clinic_code",
            "disclosed_price_turn1_flag",
            "disclosed_price_ever_flag",
            "consult_fee_inr",
            "quoted_price_min_inr",
            "quoted_price_max_inr",
            "quoted_price_unit",
        ]
    ].copy()

    return dim_clinics, fact_audit_events, fact_pricing_quotes


def main() -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(RAW_CSV)

    fix_log = apply_audit_fixes(df)

    for col in TS_COLS:
        df[col] = pd.to_datetime(df[col], errors="coerce")

    df["response_lag_hours"] = (
        (df["first_reply_ts"] - df["inquiry_sent_ts"]).dt.total_seconds() / 3600.0
    ).round(2)
    df["observed_time_hours"] = (
        (df["observation_cutoff_ts"] - df["inquiry_sent_ts"]).dt.total_seconds() / 3600.0
    ).round(2)

    valid_lags = df["response_lag_hours"].dropna()
    assert (valid_lags >= 0).all(), "Negative response lag detected in timestamps."

    for col in FLAG_COLS:
        if col in df.columns:
            df[col] = parse_flag(df[col])

    df["quoted_price_unit"] = df["quoted_price_unit"].fillna("Not_Quoted")

    dim_clinics, fact_audit_events, fact_pricing_quotes = build_tables(df)

    exported_cols = (
        set(dim_clinics.columns)
        | set(fact_audit_events.columns)
        | set(fact_pricing_quotes.columns)
    )
    assert "private_clinic_name" not in exported_cols, "Private clinic name leaked into export."
    assert "notes_private" not in exported_cols, "Private notes leaked into export."

    dim_clinics.to_csv(CLEAN_DIR / "dim_clinics.csv", index=False)
    fact_audit_events.to_csv(CLEAN_DIR / "fact_audit_events.csv", index=False)
    fact_pricing_quotes.to_csv(CLEAN_DIR / "fact_pricing_quotes.csv", index=False)

    if DB_PATH.exists():
        DB_PATH.unlink()

    with sqlite3.connect(DB_PATH) as conn:
        dim_clinics.to_sql("dim_clinics", conn, index=False, if_exists="replace")
        fact_audit_events.to_sql("fact_audit_events", conn, index=False, if_exists="replace")
        fact_pricing_quotes.to_sql("fact_pricing_quotes", conn, index=False, if_exists="replace")

    dental = dim_clinics[dim_clinics["vertical"] == "Dental"]
    active = dental[dental["wa_account_type"] != "Not_On_WA"]
    print(f"Loaded {len(dim_clinics)} rows ({len(dental)} dental, {len(active)} active on WhatsApp).")
    print(f"Exported clean CSVs and SQLite database to {CLEAN_DIR}.")
    for line in fix_log:
        print(f"Fix applied: {line}")


if __name__ == "__main__":
    main()