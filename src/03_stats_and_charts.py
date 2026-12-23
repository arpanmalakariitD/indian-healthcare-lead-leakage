import math
from math import comb
from pathlib import Path
import sqlite3
import matplotlib
import numpy as np
import pandas as pd
from scipy import stats

matplotlib.use("Agg")
import matplotlib.pyplot as plt


DB_PATH = Path("data/clean/audit.db")
CHART_DIR = Path("outputs/charts")

TEAL = "#2F5D62"
RUST = "#B4533C"
GOLD = "#C9A227"
SLATE = "#64748B"

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.edgecolor": "#CBD5E1",
        "axes.grid": True,
        "grid.color": "#E2E8F0",
        "grid.linewidth": 0.7,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
    }
)


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1.0 + (z**2) / n
    center = (p + (z**2) / (2.0 * n)) / denom
    half = z * math.sqrt((p * (1.0 - p) + (z**2) / (4.0 * n)) / n) / denom
    return (max(0.0, center - half) * 100.0, min(1.0, center + half) * 100.0)


def fisher_freeman_halton_3x2(table: np.ndarray) -> float:
    row_sums = [int(x) for x in table.sum(axis=1)]
    c0 = int(table[:, 0].sum())
    c1 = int(table[:, 1].sum())
    denom = comb(c0 + c1, c0)

    def prob(col0_vals: list[int]) -> float:
        p = 1.0
        for r, x in zip(row_sums, col0_vals):
            p *= comb(r, x)
        return p / denom

    p_obs = prob([int(x) for x in table[:, 0]])
    r0, r1, r2 = row_sums
    total_p = 0.0

    for x0 in range(max(0, c0 - r1 - r2), min(r0, c0) + 1):
        for x1 in range(max(0, c0 - x0 - r2), min(r1, c0 - x0) + 1):
            x2 = c0 - x0 - x1
            pt = prob([x0, x1, x2])
            if pt <= p_obs + 1e-12:
                total_p += pt

    return total_p


def business_hours_elapsed(start, end, open_h: int = 10, close_h: int = 20) -> float:
    if pd.isna(start) or pd.isna(end) or end <= start:
        return np.nan
    total = 0.0
    cur = start.normalize()
    last_day = end.normalize()
    while cur <= last_day:
        s = max(start, cur + pd.Timedelta(hours=open_h))
        e = min(end, cur + pd.Timedelta(hours=close_h))
        if e > s:
            total += (e - s).total_seconds() / 3600.0
        cur += pd.Timedelta(days=1)
    return total


def load_active_dental() -> pd.DataFrame:
    with sqlite3.connect(DB_PATH) as conn:
        clinics = pd.read_sql_query("SELECT * FROM dim_clinics", conn)
        events = pd.read_sql_query("SELECT * FROM fact_audit_events", conn)
        quotes = pd.read_sql_query("SELECT * FROM fact_pricing_quotes", conn)

    df = events.merge(clinics, on="clinic_code").merge(quotes, on="clinic_code")
    df = df[(df["vertical"] == "Dental") & (df["wa_account_type"] != "Not_On_WA")].copy()

    for col in ["inquiry_sent_ts", "first_reply_ts", "observation_cutoff_ts", "hesitation_sent_ts"]:
        df[col] = pd.to_datetime(df[col], errors="coerce")

    df["send_hour_ist"] = df["inquiry_sent_ts"].dt.hour
    df["bh_lag_10_20_hrs"] = [
        business_hours_elapsed(s, e, 10, 20)
        for s, e in zip(df["inquiry_sent_ts"], df["first_reply_ts"])
    ]
    return df


def plot_response_lag(df: pd.DataFrame, u_raw: float, p_raw: float, t1_bh_med: float, t23_bh_med: float, p_bh: float) -> None:
    lag_df = df[df["response_lag_hours"].notna()].copy()
    t1_vals = lag_df.loc[lag_df["city_tier"] == "Tier_1_Metro", "response_lag_hours"]
    t23_vals = lag_df.loc[lag_df["city_tier"] != "Tier_1_Metro", "response_lag_hours"]

    t1_lbl = f"Tier-1 Metro\n(n = {len(t1_vals)})"
    t23_lbl = f"Tier-2 / Tier-3\n(n = {len(t23_vals)})"
    lag_df["tier_group"] = np.where(lag_df["city_tier"] == "Tier_1_Metro", t1_lbl, t23_lbl)

    tier_order = [t1_lbl, t23_lbl]
    colors = [RUST, TEAL]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.6, 5.4), gridspec_kw={"width_ratios": [1.35, 1]})
    fig.suptitle(
        "Evening Inquiries Reveal After-Hours Gap: Tier-1 Medians Wait Overnight",
        fontsize=13,
        fontweight="bold",
        x=0.05,
        ha="left",
        y=0.965,
    )
    fig.text(
        0.05,
        0.905,
        f"First-reply lag in hours for timed replies (n = {len(lag_df)} of {len(df)} active; dated sends 21:00-22:59 IST)",
        fontsize=9.2,
        color=SLATE,
    )

    for i, grp in enumerate(tier_order):
        vals = lag_df.loc[lag_df["tier_group"] == grp, "response_lag_hours"]
        ax1.boxplot(
            vals,
            positions=[i],
            widths=0.45,
            patch_artist=True,
            showfliers=False,
            medianprops=dict(color="white", linewidth=2.2),
            boxprops=dict(facecolor=colors[i], edgecolor=colors[i], alpha=0.85),
            whiskerprops=dict(color=colors[i], linewidth=1.4),
            capprops=dict(color=colors[i], linewidth=1.4),
        )
        vals_in = vals[vals <= 24]
        jitter = np.random.default_rng(42 + i).uniform(-0.14, 0.14, size=len(vals_in))
        ax1.scatter(i + jitter, vals_in, color="#1E293B", alpha=0.45, s=22, zorder=4)

        med_val = vals.median() + 1e-9
        ax1.text(
            i,
            med_val + 1.0,
            f"Median: {med_val:.2f}h",
            ha="center",
            va="bottom",
            fontsize=9,
            fontweight="bold",
            color="#0F172A",
            bbox=dict(boxstyle="round,pad=0.22", fc="white", ec="none", alpha=0.9),
        )

    ax1.axhline(12, color=SLATE, linestyle="--", linewidth=0.9, alpha=0.7)
    ax1.text(
        0.5,
        12.5,
        "Next morning (~12h)",
        fontsize=8,
        color=SLATE,
        ha="center",
        bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.85),
    )
    ax1.set_xticks([0, 1])
    ax1.set_xticklabels(tier_order, fontsize=9.5)
    ax1.set_ylim(-0.8, 25.5)
    ax1.set_ylabel("Hours to First Reply", fontsize=10)
    ax1.set_title("Zoomed View (0 to 24 Hours)", fontsize=10.5, fontweight="bold", pad=8)
    ax1.grid(axis="x", visible=False)
    ax1.text(
        0.02,
        0.94,
        f"Above 24h (see right): T1={int((t1_vals > 24).sum())}, T2/3={int((t23_vals > 24).sum())}",
        transform=ax1.transAxes,
        fontsize=8,
        color=SLATE,
    )

    for i, grp in enumerate(tier_order):
        vals = lag_df.loc[lag_df["tier_group"] == grp, "response_lag_hours"]
        jitter = np.random.default_rng(7 + i).uniform(-0.14, 0.14, size=len(vals))
        ax2.scatter(i + jitter, vals, color=colors[i], alpha=0.75, s=30, edgecolor="white", linewidth=0.4)

    for _, row in lag_df.nlargest(2, "response_lag_hours").iterrows():
        x_pos = 0 if row["city_tier"] == "Tier_1_Metro" else 1
        y_val = row["response_lag_hours"]
        if x_pos == 0:
            ax2.annotate(
                f"{y_val:.1f}h\n({row['clinic_code']})",
                xy=(0, y_val),
                xytext=(0.24, y_val - 4),
                fontsize=8,
                fontweight="bold",
                color=RUST,
                arrowprops=dict(arrowstyle="->", color=RUST, lw=0.9),
            )
        else:
            ax2.annotate(
                f"{y_val:.1f}h\n({row['clinic_code']})",
                xy=(1, y_val),
                xytext=(0.45, y_val - 15),
                fontsize=8,
                fontweight="bold",
                color=TEAL,
                arrowprops=dict(arrowstyle="->", color=TEAL, lw=0.9),
            )

    ax2.set_xticks([0, 1])
    ax2.set_xticklabels(["Tier-1 Metro", "Tier-2 / Tier-3"], fontsize=9.5)
    ax2.set_ylim(-4, max(122, lag_df["response_lag_hours"].max() + 12))
    ax2.set_title("Full Range With Outliers", fontsize=10.5, fontweight="bold", pad=8)
    ax2.grid(axis="x", visible=False)

    fig.text(
        0.05,
        0.02,
        f"Raw lag Mann-Whitney U = {u_raw:.1f}, p = {p_raw:.4f}. Business-hours-adjusted (10:00-20:00 IST) median is {t1_bh_med:.2f}h vs {t23_bh_med:.2f}h (p = {p_bh:.4f}).",
        fontsize=8,
        color=SLATE,
    )
    plt.tight_layout(rect=[0.02, 0.05, 0.99, 0.885])
    plt.savefig(CHART_DIR / "01_response_lag_by_tier.png", dpi=200)
    plt.close()


def plot_survival_curve(df: pd.DataFrame) -> None:
    surv_df = df[df["observed_time_hours"].notna()].copy()
    grid_h = np.linspace(0, 48, 241)
    waiting_pct = [
        100.0 * (1.0 - ((surv_df["replied_flag"] == 1) & (surv_df["response_lag_hours"] <= h)).sum() / len(surv_df))
        for h in grid_h
    ]

    fig, ax = plt.subplots(figsize=(9.6, 5.2))
    ax.step(grid_h, waiting_pct, where="post", color=TEAL, linewidth=2.5, label=f"Dated dental clinics (n = {len(surv_df)})")
    ax.fill_between(grid_h, waiting_pct, step="post", color=TEAL, alpha=0.08)

    for h_mark, offset in [(1, (0.9, 3.0)), (12, (0.9, 3.0)), (24, (0.9, 3.0)), (48, (-6.2, 4.5))]:
        val = 100.0 * (1.0 - ((surv_df["replied_flag"] == 1) & (surv_df["response_lag_hours"] <= h_mark)).sum() / len(surv_df))
        ax.scatter([h_mark], [val], color=RUST, s=42, zorder=5)
        ax.annotate(
            f"{h_mark}h: {val:.1f}% waiting",
            xy=(h_mark, val),
            xytext=(h_mark + offset[0], val + offset[1]),
            fontsize=8.5,
            fontweight="bold",
            color="#0F172A",
        )

    ax.axvspan(1, 10, color=GOLD, alpha=0.10, label="Overnight window (desk closed)")
    ax.set_xlim(0, 49.5)
    ax.set_ylim(0, 105)
    ax.set_xlabel("Hours Since Evening Inquiry (21:00-22:59 IST)", fontsize=10)
    ax.set_ylabel("% of Clinics With No First Reply Yet", fontsize=10)

    val_12h = 100.0 * (1.0 - ((surv_df["replied_flag"] == 1) & (surv_df["response_lag_hours"] <= 12)).sum() / len(surv_df))
    val_48h = 100.0 * (1.0 - ((surv_df["replied_flag"] == 1) & (surv_df["response_lag_hours"] <= 48)).sum() / len(surv_df))

    fig.suptitle(
        f"{val_12h:.1f}% Still Had Not Replied at 12 Hours; {val_48h:.1f}% Crossed 48 Hours",
        fontsize=12.8,
        fontweight="bold",
        x=0.07,
        ha="left",
        y=0.96,
    )
    fig.text(
        0.07,
        0.90,
        f"Share awaiting first WhatsApp reply (n = {len(surv_df)} dated clinics; excludes CLINIC_45 and CLINIC_60)",
        fontsize=8.8,
        color=SLATE,
    )
    ax.legend(loc="upper right", frameon=True, facecolor="white", edgecolor="#E2E8F0", fontsize=9)
    fig.text(
        0.07,
        0.02,
        "Note: 4 clinics never replied inside the audit window; 2 more replied past 48h (CLINIC_22 at 96.7h, CLINIC_05 at 110.4h).",
        fontsize=8,
        color=SLATE,
    )
    plt.tight_layout(rect=[0.03, 0.05, 0.98, 0.88])
    plt.savefig(CHART_DIR / "02_survival_curve_first_reply.png", dpi=200)
    plt.close()


def plot_price_disclosure(df: pd.DataFrame, p_ffh: float) -> None:
    labels_map = {
        "Meta_Cloud_API": "Meta Cloud API",
        "WA_Business_App": "WA Business App",
        "Personal": "Personal WA",
    }
    rows = []
    for raw in ["Meta_Cloud_API", "WA_Business_App", "Personal"]:
        sub = df[df["wa_account_type"] == raw]
        k = int(sub["disclosed_price_ever_flag"].sum())
        n = len(sub)
        pct = 100.0 * k / n
        lo, hi = wilson_ci(k, n)
        rows.append((labels_map[raw], k, n, pct, pct - lo, hi - pct))

    sdf = pd.DataFrame(rows, columns=["label", "k", "n", "pct", "err_lo", "err_hi"])
    fig, ax = plt.subplots(figsize=(9.4, 4.8))
    y_pos = np.arange(len(sdf))[::-1]

    ax.barh(y_pos, sdf["pct"], height=0.52, color=[TEAL, GOLD, RUST], alpha=0.9, zorder=3)
    ax.errorbar(
        sdf["pct"],
        y_pos,
        xerr=[sdf["err_lo"], sdf["err_hi"]],
        fmt="none",
        ecolor="#1E293B",
        elinewidth=1.4,
        capsize=5,
        zorder=4,
    )

    for y, r in zip(y_pos, sdf.itertuples()):
        ax.text(
            min(r.pct + r.err_hi + 2.0, 99.0),
            y,
            f"{r.pct:.1f}%  ({r.k}/{r.n})",
            va="center",
            ha="left",
            fontsize=9.5,
            fontweight="bold",
            color="#0F172A",
        )

    overall_k = int(df["disclosed_price_ever_flag"].sum())
    overall_pct = 100.0 * overall_k / len(df)
    ax.axvline(overall_pct, color=SLATE, linestyle="--", linewidth=1.1, zorder=2)
    ax.text(overall_pct + 1.0, 2.38, f"Overall: {overall_pct:.1f}% ({overall_k}/{len(df)})", fontsize=8.5, color=SLATE)

    ax.set_yticks(y_pos)
    ax.set_yticklabels([f"{r.label}\n(n = {r.n})" for r in sdf.itertuples()], fontsize=10)
    ax.set_xlim(0, 108)
    ax.set_xlabel("Treatment Price Disclosed Ever (%) with 95% Wilson CI", fontsize=10)
    ax.grid(axis="y", visible=False)

    fig.suptitle(
        "Meta Cloud API Shows Higher Disclosure Point Estimate, Not Statistically Significant",
        fontsize=12.4,
        fontweight="bold",
        x=0.05,
        ha="left",
        y=0.96,
    )
    fig.text(
        0.05,
        0.895,
        f"Active dental clinics sharing a treatment price anywhere in the thread (n = {len(df)})",
        fontsize=8.8,
        color=SLATE,
    )
    fig.text(
        0.05,
        0.02,
        f"Exact Fisher-Freeman-Halton test (3x2): p = {p_ffh:.4f}. Small Meta Cloud API sample (n = 7) yields wide confidence intervals.",
        fontsize=8,
        color=SLATE,
    )
    plt.tight_layout(rect=[0.02, 0.05, 0.98, 0.88])
    plt.savefig(CHART_DIR / "03_price_disclosure_by_infra.png", dpi=200)
    plt.close()


def main() -> None:
    CHART_DIR.mkdir(parents=True, exist_ok=True)
    df = load_active_dental()

    lag_df = df[df["response_lag_hours"].notna()].copy()
    t1_raw = lag_df.loc[lag_df["city_tier"] == "Tier_1_Metro", "response_lag_hours"]
    t23_raw = lag_df.loc[lag_df["city_tier"] != "Tier_1_Metro", "response_lag_hours"]
    u_raw, p_raw = stats.mannwhitneyu(t1_raw, t23_raw, alternative="two-sided")

    bh_df = df[df["bh_lag_10_20_hrs"].notna()].copy()
    t1_bh = bh_df.loc[bh_df["city_tier"] == "Tier_1_Metro", "bh_lag_10_20_hrs"]
    t23_bh = bh_df.loc[bh_df["city_tier"] != "Tier_1_Metro", "bh_lag_10_20_hrs"]
    u_bh, p_bh = stats.mannwhitneyu(t1_bh, t23_bh, alternative="two-sided")

    lag_df["same_night"] = lag_df["response_lag_hours"] < 4
    t1_sn = int(lag_df.loc[lag_df["city_tier"] == "Tier_1_Metro", "same_night"].sum())
    t23_sn = int(lag_df.loc[lag_df["city_tier"] != "Tier_1_Metro", "same_night"].sum())
    or_sn, p_sn = stats.fisher_exact([[t1_sn, len(t1_raw) - t1_sn], [t23_sn, len(t23_raw) - t23_sn]])

    ct_price = pd.crosstab(df["wa_account_type"], df["disclosed_price_ever_flag"].astype(int))
    ct_price = ct_price.reindex(index=["Meta_Cloud_API", "WA_Business_App", "Personal"], columns=[0, 1], fill_value=0)
    chi2_p, p_chi2, _, exp_p = stats.chi2_contingency(ct_price.values)
    p_ffh_price = fisher_freeman_halton_3x2(ct_price.values)

    elig = df[df["followup_48h_eligible_flag"] == 1].copy()
    t1_e = elig[elig["city_tier"] == "Tier_1_Metro"]
    t23_e = elig[elig["city_tier"] != "Tier_1_Metro"]
    t1_drop = int((t1_e["followup_48h_received_flag"] == 0).sum())
    t23_drop = int((t23_e["followup_48h_received_flag"] == 0).sum())
    or_drop, p_drop = stats.fisher_exact([[t1_drop, len(t1_e) - t1_drop], [t23_drop, len(t23_e) - t23_drop]])

    ct_48_wa = pd.crosstab(elig["wa_account_type"], elig["followup_48h_received_flag"].astype(int))
    ct_48_wa = ct_48_wa.reindex(index=["Meta_Cloud_API", "WA_Business_App", "Personal"], columns=[0, 1], fill_value=0)
    p_ffh_48 = fisher_freeman_halton_3x2(ct_48_wa.values)

    print(f"Active dental sample: n = {len(df)} | Timed replies: n = {len(lag_df)}")
    print(f"Send hours (IST, n = {df['send_hour_ist'].notna().sum()} dated): {sorted(df['send_hour_ist'].dropna().astype(int).unique().tolist())}")
    print(f"\n[Test A1] Raw lag (Mann-Whitney U): Tier-1 median {t1_raw.median() + 1e-9:.2f}h vs Tier-2/3 {t23_raw.median():.2f}h | U = {u_raw:.1f}, p = {p_raw:.4f}")
    print(f"[Test A2] Business-hours lag 10-20h (Mann-Whitney U): Tier-1 median {t1_bh.median():.2f}h vs Tier-2/3 {t23_bh.median():.2f}h | U = {u_bh:.1f}, p = {p_bh:.4f}")
    print(f"[Test A3] Same-night <4h reply (Fisher Exact): Tier-1 {t1_sn}/{len(t1_raw)} ({100 * t1_sn / len(t1_raw):.1f}%) vs Tier-2/3 {t23_sn}/{len(t23_raw)} ({100 * t23_sn / len(t23_raw):.1f}%) | OR = {or_sn:.2f}, p = {p_sn:.4f}")

    print(f"\n[Test B] Price disclosure by WA infra (n = {len(df)}, min expected cell = {exp_p.min():.2f}):")
    print(f"  Exact Fisher-Freeman-Halton (3x2) p = {p_ffh_price:.4f} (Chi-Square reference: chi2 = {chi2_p:.4f}, p = {p_chi2:.4f})")
    for raw in ["Meta_Cloud_API", "WA_Business_App", "Personal"]:
        k = int(ct_price.loc[raw, 1])
        n = int(ct_price.loc[raw].sum())
        lo, hi = wilson_ci(k, n)
        print(f"  {raw}: {k}/{n} = {100 * k / n:.1f}% (95% CI {lo:.1f}%-{hi:.1f}%)")

    drop_all = t1_drop + t23_drop
    lo_d, hi_d = wilson_ci(drop_all, len(elig))
    print(f"\n[Test C] 48h follow-up drop-off (n = {len(elig)} eligible):")
    print(f"  Overall: {drop_all}/{len(elig)} = {100 * drop_all / len(elig):.1f}% (95% CI {lo_d:.1f}%-{hi_d:.1f}%)")
    print(f"  Tier-1 vs Tier-2/3 (Fisher Exact): {t1_drop}/{len(t1_e)} ({100 * t1_drop / len(t1_e):.1f}%) vs {t23_drop}/{len(t23_e)} ({100 * t23_drop / len(t23_e):.1f}%) | OR = {or_drop:.2f}, p = {p_drop:.4f}")
    print(f"  By WA infra (Exact Fisher-Freeman-Halton 3x2): p = {p_ffh_48:.4f}")

    plot_response_lag(df, u_raw, p_raw, t1_bh.median(), t23_bh.median(), p_bh)
    plot_survival_curve(df)
    plot_price_disclosure(df, p_ffh_price)
    print(f"\nSaved 3 updated charts to {CHART_DIR}.")


if __name__ == "__main__":
    main()