# BO5 · Police response dashboards

Power BI project (PBIP) for business objective BO5: *Understand which collisions police officers attend, and where attendance is lacking.*

## Open it on another PC (integration)
The report reads the views of schema `bi`, not the `dbo` tables directly. Those views do not exist in a freshly loaded warehouse.
Without them, Refresh fails with *"The key didn't match any rows in the table"*.
1. In SSMS, connected to the server that holds the loaded warehouse, run `sql/bi_layer_BO5.sql`.
   It only adds schema `bi` (lookup tables + views) and never changes `dbo`. It can be run again safely.
   If the database is not called `DW_RoadSafety`, change the `USE` line at the top first.
2. Optional: run `sql/check_BO5.sql` to compare the warehouse with staging.
3. Double-click `BO5_Police_Response.pbip`, then go to **Transform data → Edit parameters**.
   The defaults (Server `localhost`, Database `DW_RoadSafety`) work when the warehouse is on the same PC as Power BI.
   Change **Server** only for a warehouse on another PC or a named instance (e.g. `MYPC\SQLEXPRESS`).
4. Click **Apply changes**, then **Refresh**.
5. To share a single file: File → Save as → `.pbix`.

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
- Colours: purple = above the comparison, coral = below, lilac grey = within 3 points.

## Data pipeline it relies on
- `ETL-MASTER/DW_Load.dtsx`: `police_attended` = 1 (attended), 0 (not attended), NULL (self-reported).
- `sql/bi_layer_BO5.sql` (copy of `ETL-MASTER/SQL-KIT/bi_layer_BO5.sql`): decoded labels, force outlines and the `bi` views.
- `sql/check_BO5.sql`: checks after each load.

## Rebuild the project files
`python tools/build_pbip.py` regenerates the semantic model and the report.
Changes made in Power BI Desktop are lost if you rebuild, so pick one way of editing.
