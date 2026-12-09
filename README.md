# BO5 · Police response dashboards

Power BI project (PBIP) for business objective BO5: *Understand which collisions police officers attend, and where attendance is lacking.*

## Open it
1. Double-click `BO5_Police_Response.pbip` (Power BI Desktop).
2. Click **Refresh**. Data comes from SQL Server `DESKTOP-RMMOO2D`, database `DW_RoadSafety`, schema `bi`.
   To point at another server: change `SERVER` / `DATABASE` at the top of `tools/build_pbip.py` and rerun it.
3. To share a single file: File → Save as → `.pbix`.

## Pages
| Page | Question it answers |
|---|---|
| 1 · Overview | How often do officers attend, and is it improving? (KPIs, trend 2020–2024, what happened to each collision, severity, plain-language summary) |
| 2 · Where | Which police forces attend least often? (map, ranking, detail by force and local authority) |
| 3 · When & which | At what times and for which collisions is attendance lacking? (weekday × hour heatmap, urban/rural, light, weather, speed limit) |

## Definitions (also shown when hovering a measure in the Data pane)
- **Attendance rate** = attended ÷ collisions reported at the scene. Self-reported collisions are excluded.
- **KSI attendance rate** = the same, weighted by adjusted severity (fatal = 1, otherwise the adjusted probability of a serious injury).
- **Gap between forces** = highest − lowest force rate, forces with at least 200 collisions reported at the scene.
- Colours: blue = above the comparison, terracotta = below, grey = within 3 points.

## Data pipeline it relies on
- `ETL-MASTER/DW_Load.dtsx`: `police_attended` = 1 (attended), 0 (not attended), NULL (self-reported).
- `ETL-MASTER/SQL-KIT/bi_layer_BO5.sql`: decoded labels, force outlines and the `bi` views.
- `ETL-MASTER/SQL-KIT/check_BO5.sql`: checks after each load.

## Rebuild the project files
`python tools/build_pbip.py` regenerates the semantic model and the report.
Changes made in Power BI Desktop are lost if you rebuild, so pick one way of editing.
