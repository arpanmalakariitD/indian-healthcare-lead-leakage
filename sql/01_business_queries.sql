-- =========================================================================
-- PROJECT: Indian Dental Clinic WhatsApp Lead-Leakage Audit (n = 61)
-- DATABASE: data/clean/audit.db
-- RULE: Always filter vertical = 'Dental' so Hospital_IVF stays quarantined.
-- =========================================================================

-- Q1: INFRASTRUCTURE DEFICIT (What WhatsApp tech do clinics run?)
SELECT
    wa_account_type,
    COUNT(*) AS clinic_count,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 1) AS share_pct
FROM dim_clinics
WHERE vertical = 'Dental'
GROUP BY wa_account_type
ORDER BY clinic_count DESC;


-- Q2: TURN-1 AUTO-REPLY REALITY (Among 59 active WhatsApp clinics)
SELECT
    COALESCE(e.instant_auto_reply_type, 'Missing_Check') AS auto_reply_type,
    COUNT(*) AS clinic_count,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 1) AS share_of_active_pct
FROM fact_audit_events e
LEFT JOIN dim_clinics c ON e.clinic_code = c.clinic_code
WHERE c.vertical = 'Dental'
  AND c.wa_account_type != 'Not_On_WA'
GROUP BY auto_reply_type
ORDER BY clinic_count DESC;


-- Q3: RESPONSE LATENCY & SLA BUCKETS BY CITY TIER (Using a CTE + CASE WHEN)
WITH lag_buckets AS (
    SELECT
        c.city_tier,
        e.clinic_code,
        e.replied_flag,
        e.response_lag_hours,
        CASE
            WHEN e.replied_flag = 0 THEN 'No_Reply_48h+'
            WHEN e.response_lag_hours IS NULL THEN 'Replied_Lag_Missing'
            WHEN e.response_lag_hours <= 1 THEN 'Under_1h'
            WHEN e.response_lag_hours <= 12 THEN '1h_to_12h'
            WHEN e.response_lag_hours <= 24 THEN '12h_to_24h'
            ELSE 'Over_24h'
        END AS sla_bucket
    FROM fact_audit_events e
    LEFT JOIN dim_clinics c ON e.clinic_code = c.clinic_code
    WHERE c.vertical = 'Dental'
      AND c.wa_account_type != 'Not_On_WA'
)
SELECT
    city_tier,
    COUNT(*) AS active_clinics,
    SUM(CASE WHEN sla_bucket = 'Under_1h' THEN 1 ELSE 0 END) AS under_1h,
    SUM(CASE WHEN sla_bucket = '1h_to_12h' THEN 1 ELSE 0 END) AS from_1_to_12h,
    SUM(CASE WHEN sla_bucket = '12h_to_24h' THEN 1 ELSE 0 END) AS from_12_to_24h,
    SUM(CASE WHEN sla_bucket = 'Over_24h' THEN 1 ELSE 0 END) AS over_24h,
    SUM(CASE WHEN sla_bucket = 'No_Reply_48h+' THEN 1 ELSE 0 END) AS no_reply_48h,
    ROUND(AVG(response_lag_hours), 2) AS avg_lag_hrs
FROM lag_buckets
GROUP BY city_tier
ORDER BY active_clinics DESC;


-- Q4: TURN-1 CONVERSION FRICTION (Did they answer Fee + Price + Slot?)
SELECT
    COALESCE(e.answered_cost_slot_turn1, 'Unknown') AS turn1_completeness,
    COUNT(*) AS clinic_count,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 1) AS share_pct
FROM fact_audit_events e
LEFT JOIN dim_clinics c ON e.clinic_code = c.clinic_code
WHERE c.vertical = 'Dental'
  AND c.wa_account_type != 'Not_On_WA'
GROUP BY turn1_completeness
ORDER BY clinic_count DESC;


-- Q5: PRICING OPACITY BY ACCOUNT TYPE (Do better tools disclose prices?)
SELECT
    c.wa_account_type,
    COUNT(*) AS active_clinics,
    SUM(CASE WHEN p.disclosed_price_turn1_flag = 1 THEN 1 ELSE 0 END) AS price_turn1,
    SUM(CASE WHEN p.disclosed_price_ever_flag = 1 THEN 1 ELSE 0 END) AS price_ever,
    ROUND(SUM(CASE WHEN p.disclosed_price_ever_flag = 1 THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 1) AS pct_disclosed_ever,
    ROUND(AVG(p.consult_fee_inr), 0) AS avg_consult_fee_inr
FROM fact_pricing_quotes p
LEFT JOIN dim_clinics c ON p.clinic_code = c.clinic_code
WHERE c.vertical = 'Dental'
  AND c.wa_account_type != 'Not_On_WA'
GROUP BY c.wa_account_type
ORDER BY active_clinics DESC;


-- Q6: THE 48-HOUR POST-HESITATION RECOVERY CLIFF (Closed Tests Only)
SELECT
    c.city_tier,
    COUNT(*) AS closed_48h_tests,
    SUM(CASE WHEN e.followup_48h_received_flag = 1 THEN 1 ELSE 0 END) AS followed_up_48h,
    SUM(CASE WHEN e.followup_48h_received_flag = 0 THEN 1 ELSE 0 END) AS dropped_lead_48h,
    ROUND(SUM(CASE WHEN e.followup_48h_received_flag = 0 THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 1) AS drop_off_rate_pct
FROM fact_audit_events e
LEFT JOIN dim_clinics c ON e.clinic_code = c.clinic_code
WHERE c.vertical = 'Dental'
  AND e.followup_48h_eligible_flag = 1
  AND e.followup_48h_received_flag IS NOT NULL
GROUP BY c.city_tier
ORDER BY closed_48h_tests DESC;