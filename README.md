# BO5 · Police response dashboards

Power BI project (PBIP) for business objective BO5: *Understand which collisions police officers attend, and where attendance is lacking.*

## Open it
The report reads only the original warehouse tables (`DW_RoadSafety`, schema `dbo`: `Fact_Collision`, `Dim_Date`, `Dim_Time`, `Dim_Location`, `Dim_Road`, `Dim_Conditions`, `Dim_Severity`), as loaded by the ETL-MASTER project.
Nothing has to be created in the warehouse. Code labels (e.g. `1` → Fatal) and the police force map outlines are stored inside the model.
1. Close Power BI Desktop, then `git pull`.
2. Double-click `BO5_Police_Response.pbip` and click **Refresh**.
   The defaults are Server `SELIM` (the integration PC) and Database `DW_RoadSafety`.
   On another PC: **Transform data → Edit parameters**, set **Server** (`localhost`, or `MYPC\SQLEXPRESS` for a named instance), **Apply changes**, **Refresh**.
3. To share a single file: File → Save as → `.pbix`.

## Pages
| Page | Question it answers |
|---|---|
| 1 · Overview | How often do officers attend, and is it improving? (KPIs, trend 2020–2024, what happened to each collision, severity, plain-language summary) |
| 2 · Where | Which police forces attend least often? (map, ranking, detail by force and local authority) |
| 3 · When & which | At what times and for which collisions is attendance lacking? (weekday × hour heatmap, urban/rural, light, weather, speed limit) |

## Definitions (also shown when hovering a measure in the Data pane)
- **Attendance rate** = attended ÷ collisions reported at the scene. Self-reported collisions are excluded when the warehouse records them.
- **KSI attendance rate** = the same, weighted by adjusted severity (fatal = 1, otherwise the adjusted probability of a serious injury).
- **Gap between forces** = highest − lowest force rate, forces with at least 200 collisions reported at the scene.
- Colours: purple = above the comparison, coral = below, lilac grey = within 3 points.

## Self-reported collisions depend on the warehouse version
- Original `DW_Load.dtsx`: `police_attended` = 1 (attended) or 0 (everything else). Self-reported collisions count as not attended, so the rate is about 69% every year. The summary text says so.
- Updated `DW_Load.dtsx` (BO5 fix): 1 / 0 / NULL (NULL = self-reported). The report then leaves them out of the rate, which rises from 76% (2020) to 88% (2024).
The report works with both; nothing has to be changed in Power BI.

## Rebuild the project files
`python tools/build_pbip.py` regenerates the semantic model and the report (labels come from `tools/ref_data.json`).
Changes made in Power BI Desktop are lost if you rebuild, so pick one way of editing.
