import sqlite3
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from scipy import stats

# --- 1. Load clean data from SQLite ---
DB_PATH = Path("data/clean/audit.db")
CHART_DIR = Path("outputs/charts")
CHART_DIR.mkdir(parents=True, exist_ok=True)

sns.set_theme(style="whitegrid", context="notebook")

with sqlite3.connect(DB_PATH) as conn:
    query = """
    SELECT
        c.clinic_code, c.city_tier, c.wa_account_type, c.google_rating,
        c.google_review_count, c.review_tier, c.clinic_scale_segment,
        e.inquiry_treatment_type, e.replied_flag, e.response_lag_hours,
        e.observed_time_hours, e.instant_auto_reply_type,
        e.answered_cost_slot_turn1, e.followup_48h_eligible_flag,
        e.followup_48h_received_flag, e.total_clinic_touches,
        p.consult_fee_inr, p.disclosed_price_ever_flag
    FROM fact_audit_events e
    LEFT JOIN dim_clinics c ON e.clinic_code = c.clinic_code
    LEFT JOIN fact_pricing_quotes p ON e.audit_id = p.audit_id
    WHERE c.vertical = 'Dental'
      AND c.wa_account_type != 'Not_On_WA'
    """
    df = pd.read_sql_query(query, conn)

print(f"Loaded {len(df)} active Dental WhatsApp clinics for statistical testing.\n")

# --- 2. TEST A: Tier-1 Metro vs. Tier-2/3 Response Lag (Mann-Whitney U) ---
# Why Mann-Whitney U instead of a t-test?
# Response times are heavily skewed (a few 30h+ outliers pull the mean up).
# Mann-Whitney U compares medians/ranks without assuming a bell curve.
t1_lag = df.loc[df["city_tier"] == "Tier_1_Metro", "response_lag_hours"].dropna()
t23_lag = df.loc[df["city_tier"].isin(["Tier_2", "Tier_3"]), "response_lag_hours"].dropna()

u_stat, p_lag = stats.mannwhitneyu(t1_lag, t23_lag, alternative="two-sided")
print("=== TEST A: Response Lag (Tier-1 Metro vs. Tier-2/3) ===")
print(f"Tier-1 Metro: n={len(t1_lag)}, median={t1_lag.median():.2f}h, mean={t1_lag.mean():.2f}h")
print(f"Tier-2/3:     n={len(t23_lag)}, median={t23_lag.median():.2f}h, mean={t23_lag.mean():.2f}h")
print(f"Mann-Whitney U={u_stat:.1f}, p-value={p_lag:.4f} -> {'Significant (<0.05)' if p_lag < 0.05 else 'Not significant (>=0.05)'}\n")

# --- 3. TEST B: Price Disclosure by Account Type (Chi-Square / Contingency) ---
ct_price = pd.crosstab(df["wa_account_type"], df["disclosed_price_ever_flag"])
chi2, p_price, dof, _ = stats.chi2_contingency(ct_price)
print("=== TEST B: Price Disclosure vs. WhatsApp Account Type ===")
print(ct_price)
print(f"Chi-Square={chi2:.2f}, dof={dof}, p-value={p_price:.4f} -> {'Significant (<0.05)' if p_price < 0.05 else 'Not significant (>=0.05)'}\n")

# --- 4. TEST C: 48h Follow-Up vs. City Tier (Fisher's Exact Test) ---
# Fisher's Exact works accurately even on small closed samples.
fu = df[(df["followup_48h_eligible_flag"] == 1) & (df["followup_48h_received_flag"].notna())].copy()
fu["tier_group"] = np.where(fu["city_tier"] == "Tier_1_Metro", "Tier_1_Metro", "Tier_2_3")
ct_fu = pd.crosstab(fu["tier_group"], fu["followup_48h_received_flag"])
odds_ratio, p_fu = stats.fisher_exact(ct_fu)
print("=== TEST C: 48h Follow-Up Rate (Tier-1 Metro vs. Tier-2/3) ===")
print(ct_fu)
print(f"Fisher's Exact odds_ratio={odds_ratio:.2f}, p-value={p_fu:.4f} -> {'Significant (<0.05)' if p_fu < 0.05 else 'Not significant (>=0.05)'}\n")

# --- 5. CHART 1: Response Lag Distribution (Box + Strip Plot) ---
plot_lag = df.dropna(subset=["response_lag_hours"]).copy()
plot_lag["tier_group"] = np.where(plot_lag["city_tier"] == "Tier_1_Metro", "Tier-1 Metro", "Tier-2 / Tier-3")

plt.figure(figsize=(8, 5))
sns.boxplot(data=plot_lag, x="tier_group", y="response_lag_hours", width=0.45, color="#dbeafe", showfliers=False)
sns.stripplot(data=plot_lag, x="tier_group", y="response_lag_hours", color="#1e3a8a", size=6, alpha=0.75, jitter=True)
plt.axhline(1, color="#16a34a", linestyle="--", linewidth=1.2, label="1-Hour Target SLA")
plt.axhline(12, color="#dc2626", linestyle=":", linewidth=1.2, label="12-Hour SLA Breach")
plt.title("Inbound WhatsApp Response Lag by City Tier (Dental Clinics)", fontsize=13, fontweight="bold")
plt.xlabel("")
plt.ylabel("Response Lag (Hours)")
plt.legend()
plt.tight_layout()
plt.savefig(CHART_DIR / "01_response_lag_by_tier.png", dpi=200)
plt.close()

# --- 6. CHART 2: WhatsApp Survival Curve (% Still Waiting for Reply) ---
# Right-censored manual step curve: at each hour t, probability clinic hasn't replied yet.
surv_df = df.dropna(subset=["observed_time_hours"]).sort_values("observed_time_hours").copy()
times = np.sort(surv_df["observed_time_hours"].unique())
s_probs = [1.0]
t_axis = [0.0]
surv = 1.0
for t in times:
    at_risk = (surv_df["observed_time_hours"] >= t).sum()
    events = ((surv_df["observed_time_hours"] == t) & (surv_df["replied_flag"] == 1)).sum()
    if at_risk > 0 and events > 0:
        surv *= (1.0 - events / at_risk)
    t_axis.append(t)
    s_probs.append(surv)

plt.figure(figsize=(8.5, 5))
plt.step(t_axis, [p * 100 for p in s_probs], where="post", color="#0f172a", linewidth=2.2, label="Still Awaiting First Reply")
plt.fill_between(t_axis, [p * 100 for p in s_probs], step="post", alpha=0.12, color="#3b82f6")
plt.axvline(1, color="#16a34a", linestyle="--", linewidth=1.2, label="1-Hour Mark")
plt.axvline(12, color="#f59e0b", linestyle="--", linewidth=1.2, label="12-Hour Mark")
plt.axvline(24, color="#dc2626", linestyle=":", linewidth=1.2, label="24-Hour Mark")
plt.xlim(0, 48)
plt.ylim(0, 105)
plt.title("Kaplan-Meier Style Survival Curve: Time Until First Reply", fontsize=13, fontweight="bold")
plt.xlabel("Hours Since Initial WhatsApp Inquiry")
plt.ylabel("% of Clinics Still Silent")
plt.legend()
plt.tight_layout()
plt.savefig(CHART_DIR / "02_survival_curve_first_reply.png", dpi=200)
plt.close()

# --- 7. CHART 3: Conversion Friction & Price Opacity Stacked Bar ---
infra_summary = (
    df.groupby("wa_account_type")["disclosed_price_ever_flag"]
    .agg(disclosed_pct=lambda s: s.mean() * 100, n="count")
    .reset_index()
    .sort_values("disclosed_pct", ascending=False)
)

plt.figure(figsize=(8, 4.8))
bars = plt.bar(infra_summary["wa_account_type"], infra_summary["disclosed_pct"], color=["#0f766e", "#2563eb", "#64748b"])
for bar, (_, row) in zip(bars, infra_summary.iterrows()):
    plt.text(
        bar.get_x() + bar.get_width() / 2, bar.get_height() + 1.8,
        f"{row['disclosed_pct']:.1f}% (n={int(row['n'])})", ha="center", fontweight="bold"
    )
plt.ylim(0, 75)
plt.title("Price Disclosure Rate by WhatsApp Infrastructure Type", fontsize=13, fontweight="bold")
plt.xlabel("")
plt.ylabel("% of Clinics Disclosing Treatment Price")
plt.tight_layout()
plt.savefig(CHART_DIR / "03_price_disclosure_by_infra.png", dpi=200)
plt.close()

print(f"=== SAVED 3 CHARTS TO {CHART_DIR} ===")