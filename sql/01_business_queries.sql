-- Q1: WhatsApp infrastructure mix across all dental clinics (n = 61)
WITH dental AS (
    SELECT clinic_code, wa_account_type
    FROM dim_clinics
    WHERE vertical = 'Dental'
)
SELECT
    wa_account_type,
    COUNT(*) AS clinics,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS share_pct
FROM dental
GROUP BY wa_account_type
ORDER BY clinics DESC;

-- Q2: First-reply latency by city tier with exact SQL median (timed replies only)
WITH timed AS (
    SELECT
        c.city_tier,
        e.response_lag_hours,
        ROW_NUMBER() OVER (PARTITION BY c.city_tier ORDER BY e.response_lag_hours) AS rn,
        COUNT(*) OVER (PARTITION BY c.city_tier) AS cnt
    FROM dim_clinics c
    JOIN fact_audit_events e ON c.clinic_code = e.clinic_code
    WHERE c.vertical = 'Dental'
      AND c.wa_account_type != 'Not_On_WA'
      AND e.response_lag_hours IS NOT NULL
),
medians AS (
    SELECT
        city_tier,
        ROUND(AVG(response_lag_hours), 2) AS median_lag_hrs
    FROM timed
    WHERE rn IN ((cnt + 1) / 2, (cnt + 2) / 2)
    GROUP BY city_tier
)
SELECT
    t.city_tier,
    COUNT(*) AS timed_replies,
    m.median_lag_hrs,
    ROUND(AVG(t.response_lag_hours), 2) AS mean_lag_hrs,
    ROUND(MIN(t.response_lag_hours), 2) AS min_lag_hrs,
    ROUND(MAX(t.response_lag_hours), 2) AS max_lag_hrs
FROM timed t
JOIN medians m ON t.city_tier = m.city_tier
GROUP BY t.city_tier, m.median_lag_hrs
ORDER BY m.median_lag_hrs DESC;

-- Q3: Turn-1 completeness on fee, price range, and slot (active dental, n = 59)
SELECT
    e.answered_cost_slot_turn1,
    COUNT(*) AS clinics,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS share_pct
FROM dim_clinics c
JOIN fact_audit_events e ON c.clinic_code = e.clinic_code
WHERE c.vertical = 'Dental'
  AND c.wa_account_type != 'Not_On_WA'
GROUP BY e.answered_cost_slot_turn1
ORDER BY clinics DESC;

-- Q4: 48-hour follow-up drop-off by city tier (eligible closed tests, n = 47)
SELECT
    c.city_tier,
    COUNT(*) AS closed_48h_tests,
    SUM(CASE WHEN e.followup_48h_received_flag = 0 THEN 1 ELSE 0 END) AS dropped_count,
    SUM(CASE WHEN e.followup_48h_received_flag = 1 THEN 1 ELSE 0 END) AS followed_up_count,
    ROUND(
        100.0 * SUM(CASE WHEN e.followup_48h_received_flag = 0 THEN 1 ELSE 0 END) / COUNT(*),
        1
    ) AS dropoff_pct
FROM dim_clinics c
JOIN fact_audit_events e ON c.clinic_code = e.clinic_code
WHERE c.vertical = 'Dental'
  AND c.wa_account_type != 'Not_On_WA'
  AND e.followup_48h_eligible_flag = 1
GROUP BY c.city_tier
ORDER BY dropoff_pct DESC;

-- Q5: Treatment price disclosure by WhatsApp infrastructure (active dental, n = 59)
SELECT
    c.wa_account_type,
    COUNT(*) AS active_clinics,
    SUM(COALESCE(p.disclosed_price_ever_flag, 0)) AS disclosed_count,
    ROUND(
        100.0 * SUM(COALESCE(p.disclosed_price_ever_flag, 0)) / COUNT(*),
        1
    ) AS disclosed_pct
FROM dim_clinics c
JOIN fact_pricing_quotes p ON c.clinic_code = p.clinic_code
WHERE c.vertical = 'Dental'
  AND c.wa_account_type != 'Not_On_WA'
GROUP BY c.wa_account_type
ORDER BY disclosed_pct DESC;

-- Q6: Pipeline integrity and denominator check (expected: 59, 0, 0, 0)
SELECT
    (
        SELECT COUNT(*)
        FROM dim_clinics
        WHERE vertical = 'Dental' AND wa_account_type != 'Not_On_WA'
    ) AS active_dental,
    (
        SELECT COUNT(*)
        FROM fact_pricing_quotes p
        JOIN dim_clinics c ON c.clinic_code = p.clinic_code
        WHERE c.vertical = 'Dental'
          AND c.wa_account_type != 'Not_On_WA'
          AND p.disclosed_price_ever_flag IS NULL
    ) AS null_price_flags,
    (
        SELECT COUNT(*)
        FROM fact_audit_events e
        JOIN dim_clinics c ON c.clinic_code = e.clinic_code
        WHERE c.vertical = 'Dental'
          AND c.wa_account_type != 'Not_On_WA'
          AND e.followup_48h_eligible_flag = 0
          AND e.followup_48h_received_flag IS NOT NULL
    ) AS bad_48h_flags,
    (
        SELECT COUNT(*)
        FROM fact_audit_events
        WHERE experiment_status != 'Closed'
    ) AS open_rows;