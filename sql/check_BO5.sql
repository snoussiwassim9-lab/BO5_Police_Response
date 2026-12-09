/* BO5 checks: run after reset_dim.dtsx + DW_Load.dtsx.
   Every "warehouse" number must equal the "staging" number next to it. */
USE DW_RoadSafety;
SET NOCOUNT ON;

-- 1. Row counts
SELECT 'Fact_Collision' AS tbl, COUNT(*) AS rows_ FROM dbo.Fact_Collision
UNION ALL SELECT 'Dim_Date', COUNT(*) FROM dbo.Dim_Date
UNION ALL SELECT 'Dim_Time', COUNT(*) FROM dbo.Dim_Time
UNION ALL SELECT 'Dim_Location', COUNT(*) FROM dbo.Dim_Location
UNION ALL SELECT 'Dim_Road', COUNT(*) FROM dbo.Dim_Road
UNION ALL SELECT 'Dim_Conditions', COUNT(*) FROM dbo.Dim_Conditions
UNION ALL SELECT 'Dim_Severity', COUNT(*) FROM dbo.Dim_Severity;

-- 2. The self-reported fix: police_attended must be 1, 0 or NULL (NULL = self-reported)
SELECT police_attended, SUM(collision_count) AS collisions
FROM dbo.Fact_Collision GROUP BY police_attended ORDER BY police_attended;

-- 3. Attendance rate per year: warehouse (through the BI views) vs staging
WITH dw AS (
    SELECT d.year,
           SUM(CASE WHEN f.police_attended = 1 THEN f.collision_count ELSE 0 END) AS attended,
           SUM(CASE WHEN f.police_attended IS NOT NULL THEN f.collision_count ELSE 0 END) AS scene,
           SUM(f.collision_count) AS all_collisions
    FROM bi.vw_Fact_Collision AS f
    JOIN bi.vw_Dim_Time AS t ON t.time_key = f.time_key
    JOIN bi.vw_Dim_Date AS d ON d.date_key = t.date_key
    GROUP BY d.year),
sa AS (
    SELECT CAST(collision_year AS int) AS year,
           SUM(CASE WHEN did_police_officer_attend_scene_of_accident = '1' THEN 1 ELSE 0 END) AS attended,
           SUM(CASE WHEN did_police_officer_attend_scene_of_accident IN ('1','2') THEN 1 ELSE 0 END) AS scene,
           COUNT(*) AS all_collisions
    FROM SA_RoadSafety.dbo.SA_Collision
    GROUP BY collision_year)
SELECT sa.year,
       sa.all_collisions AS staging_collisions, dw.all_collisions AS warehouse_collisions,
       CAST(100.0 * sa.attended / NULLIF(sa.scene, 0) AS decimal(5,1)) AS staging_rate,
       CAST(100.0 * dw.attended / NULLIF(dw.scene, 0) AS decimal(5,1)) AS warehouse_rate
FROM sa LEFT JOIN dw ON dw.year = sa.year
ORDER BY sa.year;
-- Expected staging_rate: 2020 76.1 · 2021 80.6 · 2022 82.8 · 2023 86.1 · 2024 88.2

-- 4. Every force and label decodes (no raw codes left)
SELECT police_force_code, police_force_name, COUNT(*) AS locations
FROM bi.vw_Dim_Location
WHERE police_force_name = police_force_code OR police_force_name IS NULL
GROUP BY police_force_code, police_force_name;   -- expected: no rows
