"""Generates the BO5 Police response Power BI project (PBIP: TMDL semantic model + PBIR report).

Run:  python build_pbip.py
Writes next to this tools folder: BO5_Police_Response.pbip, *.SemanticModel, *.Report.
The data comes only from the original dbo tables of DW_RoadSafety; code labels and force outlines are embedded (tools/ref_data.json).
"""
import json, os, re, shutil, sys, uuid, hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = "BO5_Police_Response"
SM = os.path.join(ROOT, f"{NAME}.SemanticModel")
RP = os.path.join(ROOT, f"{NAME}.Report")
BASE_THEME = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "Fluent2-CY26SU11.json")

def gid(seed):
    """Stable GUID so re-running the generator does not churn lineage tags."""
    return str(uuid.UUID(hashlib.md5(seed.encode()).hexdigest()))

def vid(seed):
    return hashlib.md5(("v:" + seed).encode()).hexdigest()[:20]

def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)

def wjson(path, obj):
    write(path, json.dumps(obj, indent=2, ensure_ascii=False) + "\n")

for d in (SM, RP):
    if os.path.isdir(d):
        shutil.rmtree(d)

# ---------------------------------------------------------------- colours
# Team theme "Blackberry Analytics"
INK, INK2 = "#2B1B3D", "#4A3F5C"             # theme foreground / label colour
PAGE_BG, CARD_BORDER = "#F1EEF5", "#DED8E6"   # theme background / card border
GRID, NO_DATA = "#ECE8F1", "#E2DDE8"
PRIMARY, SECOND, NEGATIVE, MUTED = "#7B4FB8", "#F4A020", "#FF6B4A", "#C9C3D3"   # purple, amber, coral, lilac grey
# diverging 5 bins in the team colours: coral (below) -> soft lilac (about average) -> purple (above)
DIV = ["#FF6B4A", "#FFB3A1", "#E4DEEC", "#B59AE0", "#7B4FB8"]
STRONG_TEXT = "#FFFFFF"   # text on the two strong ends (10+ points away)
TOO_FEW = "#FFFFFF"
MIN_N = 200  # minimum collisions reported at the scene for a force to be compared

# ================================================================= SEMANTIC MODEL (TMDL)
T = "\t"

def col(name, src, dtype, hidden=False, fmt=None, sort_by=None, summarize="none", desc=None):
    out = []
    if desc:
        out.append(f"{T}/// {desc}")
    out.append(f"{T}column {q(name)}")
    out.append(f"{T*2}dataType: {dtype}")
    if fmt:
        out.append(f"{T*2}formatString: {fmt}")
    if hidden:
        out.append(f"{T*2}isHidden")
    out.append(f"{T*2}lineageTag: {gid('col'+name+src)}")
    out.append(f"{T*2}summarizeBy: {summarize}")
    out.append(f"{T*2}sourceColumn: {src}")
    if sort_by:
        out.append(f"{T*2}sortByColumn: {q(sort_by)}")
    out.append("")
    out.append(f"{T*2}annotation SummarizationSetBy = Automatic")
    out.append("")
    return "\n".join(out)

def q(name):
    safe = name.replace("_", "").isalnum()
    return name if safe else "'" + name.replace("'", "''") + "'"

SERVER, DATABASE = "SELIM", "DW_RoadSafety"   # the integrator's SQL Server; use "localhost" on any other PC that holds the warehouse

# The model reads ONLY the original warehouse tables (schema dbo), as loaded by the team's ETL-MASTER project.
# Nothing has to be created in the warehouse. Code labels and force outlines live in the model (see REF below).
def dw(item):
    # Server and Database are Power Query parameters (expressions.tmdl): Transform data > Edit parameters
    return ['Source = Sql.Database(Server, Database)',
            f'Data = Source{{[Schema = "dbo", Item = "{item}"]}}[Data]']

# Code labels (DfT data guide) and force outlines, exported once to tools/ref_data.json. They are written INTO each
# query that needs them: a query that both reads SQL Server and references another query can be stopped by
# Power BI's privacy firewall ("rebuild this data combination") on a new PC.
REF = json.load(open(os.path.join(ROOT, "tools", "ref_data.json"), encoding="utf-8"))

def m_text(v):
    v = str(v)
    assert "#(" not in v
    return '"' + v.replace('"', '""') + '"'

def m_num(v):
    return repr(float(v)) if isinstance(v, float) else str(v)

def ref(field):
    rows = [r for r in REF["ref_code"] if r["f"] == field]
    assert rows, field
    body = ", ".join(f"{{{m_text(r['c'])}, {m_text(r['l'])}, {m_text(r['s'])}, {r['o']}}}" for r in rows)
    return f"Lookup(#table(type table [c = text, l = text, s = text, o = Int64.Type], {{{body}}}))"

# Lookup(rows) returns a decoder: give it a warehouse value (code or label), get the row [c, l, s, o] or null
LOOKUP = ('Lookup = (rows as table) => let ByCode = Record.FromList(Table.ToRecords(rows), rows[c]), '
          'LabelRows = Table.Distinct(rows, {"l"}), ByLabel = Record.FromList(Table.ToRecords(LabelRows), LabelRows[l]) '
          'in (v) => if v = null then null else let t = Text.Trim(Text.From(v)) in '
          'Record.FieldOrDefault(ByCode, t, Record.FieldOrDefault(ByLabel, t, null))')

FORCES = ("#table(type table [police_force_code = text, police_force_name = text, country = text, svg_path = text, "
          "label_x = number, label_y = number], {"
          + ", ".join(f"{{{m_text(r['c'])}, {m_text(r['n'])}, {m_text(r['k'])}, {m_text(r['p'])}, {m_num(r['x'])}, {m_num(r['y'])}}}"
                      for r in REF["forces"]) + "})")
FORCE_BY_NAME = ("Record.FromList({" + ", ".join(m_text(r["c"]) for r in REF["forces"]) + "}, {"
                 + ", ".join(m_text(r["n"]) for r in REF["forces"]) + "})")

def m_partition(table, steps, select_cols):
    last = steps[-1].split(" = ", 1)[0]
    steps = steps + [f'Result = Table.SelectColumns({last}, {{' + ", ".join(f'"{c}"' for c in select_cols) + "})"]
    lines = ["let"] + [f"    {s}," for s in steps[:-1]] + [f"    {steps[-1]}", "in", "    Result"]
    body = "\n".join(f"{T*4}{l}" for l in lines)
    return f"{T}partition {q(table)} = m\n{T*2}mode: import\n{T*2}source =\n{body}\n"

def table(name, columns, steps, desc=None, hidden=False):
    srcs = [c[1] for c in columns]
    lowered = [c[0].lower() for c in columns]
    dupes = {n for n in lowered if lowered.count(n) > 1}
    assert not dupes, f"{name}: column names differ only by case: {dupes}"
    out = []
    if desc:
        out.append(f"/// {desc}")
    out.append(f"table {q(name)}")
    if hidden:
        out.append(f"{T}isHidden")
    out.append(f"{T}lineageTag: {gid('tbl'+name)}")
    out.append("")
    for c in columns:
        n, s, dt = c[0], c[1], c[2]
        kw = c[3] if len(c) > 3 else {}
        out.append(col(n, s, dt, **kw))
    out.append(m_partition(name, steps, srcs))
    out.append(f"{T}annotation PBI_ResultType = Table")
    out.append("")
    return "\n".join(out)

H = {"hidden": True}
tables = {}

def add(step, prev, col, expr, typ):
    return f'{step} = Table.AddColumn({prev}, "{col}", each {expr}, {typ})'

def label(fn, raw, part="s"):   # decoded label, or the raw value when the code is unknown
    return f'let r = {fn}([{raw}]) in if r = null then [{raw}] else Record.Field(r, "{part}")'

def sort(fn, raw):
    return f'let r = {fn}([{raw}]) in if r = null then 999 else r[o]'

def code(fn, raw):              # the STATS19 code, also when the warehouse stores the label
    return f'(let r = {fn}([{raw}]) in if r <> null then r[c] else if [{raw}] = null then "" else Text.Trim([{raw}]))'

def text_list(items):
    return "{" + ", ".join(f'"{x}"' for x in items) + "}"

# police_attended: 1 = attended, 0 = not attended, blank = self-reported. A warehouse loaded by the original
# DW_Load.dtsx stores self-reported collisions as 0 (it has no blank); the report then counts them as not attended.
FACT_STEPS = dw("Fact_Collision") + [
    'Sev = Table.Buffer(Source{[Schema = "dbo", Item = "Dim_Severity"]}[Data])',
    'SevCode = Record.FromList(List.Transform(Sev[severity_code], each Text.Trim(Text.From(_))), List.Transform(Sev[severity_key], Text.From))',
    add("Pa", "Data", "pa", "if [police_attended] = null then null else Number.From([police_attended])", "Int64.Type"),
    add("Status", "Pa", "attendance_status", 'if [pa] = 1 then "Attended" else if [pa] = 0 then "Not attended" else "Self-reported"', "type text"),
    add("StatusSort", "Status", "attendance_sort", "if [pa] = 1 then 1 else if [pa] = 0 then 2 else 3", "Int64.Type"),
    add("Ksi", "StatusSort", "ksi_weight",
        'if Record.FieldOrDefault(SevCode, Text.From([severity_key]), "") = "1" then [collision_count] '
        'else if [collision_adjusted_severity_serious] = null then 0 else [collision_adjusted_severity_serious]', "type number"),
    'Out = Table.RenameColumns(Table.RemoveColumns(Ksi, {"police_attended"}), {{"pa", "police_attended"}})',
]

DATE_STEPS = dw("Dim_Date") + [
    add("MonthName", "Data", "month_name", text_list("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()) + "{[month] - 1}", "type text"),
    add("WeekdaySort", "MonthName", "weekday_sort", "Date.DayOfWeek([full_date], Day.Monday) + 1", "Int64.Type"),
    add("WeekdayName", "WeekdaySort", "weekday_name", text_list("Mon Tue Wed Thu Fri Sat Sun".split()) + "{[weekday_sort] - 1}", "type text"),
    add("DayType", "WeekdayName", "day_type", 'if [weekday_sort] >= 6 then "Weekend" else "Weekday"', "type text"),
]

LOCATION_STEPS = dw("Dim_Location") + [
    LOOKUP,
    'LA = ' + ref("local_authority_ons_district"),
    'UR = ' + ref("urban_or_rural_area"),
    'ForceByName = ' + FORCE_BY_NAME,
    add("Force", "Data", "police_force_code",
        'let v = if [police_force] = null then "" else Text.Trim([police_force]) in Record.FieldOrDefault(ForceByName, v, v)', "type text"),
    add("LocalAuthority", "Force", "local_authority", label("LA", "local_authority_ons_district", "l"), "type text"),
    add("Urban", "LocalAuthority", "urban_or_rural", label("UR", "urban_or_rural_area"), "type text"),
    add("UrbanSort", "Urban", "urban_or_rural_sort", sort("UR", "urban_or_rural_area"), "Int64.Type"),
]

ROAD_STEPS = dw("Dim_Road") + [
    LOOKUP,
    'RC = ' + ref("first_road_class"), 'RT = ' + ref("road_type"), 'SL = ' + ref("speed_limit"),
    add("RoadClass", "Data", "road_class", label("RC", "first_road_class"), "type text"),
    add("RoadClassSort", "RoadClass", "road_class_sort", sort("RC", "first_road_class"), "Int64.Type"),
    add("RoadType", "RoadClassSort", "road_type_label", label("RT", "road_type"), "type text"),
    add("RoadTypeSort", "RoadType", "road_type_sort", sort("RT", "road_type"), "Int64.Type"),
    add("Speed", "RoadTypeSort", "speed_limit_label", label("SL", "speed_limit"), "type text"),
    add("SpeedSort", "Speed", "speed_limit_sort", sort("SL", "speed_limit"), "Int64.Type"),
    'Out = Table.RenameColumns(Table.RemoveColumns(SpeedSort, {"road_type", "speed_limit"}), '
    '{{"road_type_label", "road_type"}, {"speed_limit_label", "speed_limit"}})',
]

CONDITIONS_STEPS = dw("Dim_Conditions") + [
    LOOKUP,
    'LC = ' + ref("light_conditions"), 'WC = ' + ref("weather_conditions"), 'RS = ' + ref("road_surface_conditions"),
    add("Light", "Data", "light_label", label("LC", "light_conditions"), "type text"),
    add("LightSort", "Light", "light_sort", sort("LC", "light_conditions"), "Int64.Type"),
    add("LightGroup", "LightSort", "light_group",
        f'let k = {code("LC", "light_conditions")} in if k = "1" then "Daylight" '
        'else if List.Contains({"4", "5", "6", "7"}, k) then "Darkness" else "Missing"', "type text"),
    add("Weather", "LightGroup", "weather_label", label("WC", "weather_conditions"), "type text"),
    add("WeatherSort", "Weather", "weather_sort", sort("WC", "weather_conditions"), "Int64.Type"),
    add("WeatherGroup", "WeatherSort", "weather_group",
        f'let k = {code("WC", "weather_conditions")} in if List.Contains({{"1", "4"}}, k) then "Fine" '
        'else if List.Contains({"2", "5"}, k) then "Rain" else if List.Contains({"3", "6"}, k) then "Snow" '
        'else if k = "7" then "Fog or mist" else if k = "8" then "Other" else "Unknown"', "type text"),
    add("Surface", "WeatherGroup", "road_surface", label("RS", "road_surface_conditions"), "type text"),
    add("SurfaceSort", "Surface", "road_surface_sort", sort("RS", "road_surface_conditions"), "Int64.Type"),
    'Out = Table.RenameColumns(Table.RemoveColumns(SurfaceSort, {"light_conditions", "weather_conditions"}), '
    '{{"light_label", "light_conditions"}, {"weather_label", "weather_conditions"}})',
]

SEVERITY_STEPS = dw("Dim_Severity") + [
    add("SevSort", "Data", "severity_sort", "Number.From(Text.Trim([severity_code]))", "Int64.Type"),
    add("Ksi", "SevSort", "ksi_group", 'if List.Contains({"1", "2"}, Text.Trim([severity_code])) then "KSI" else "Slight"', "type text"),
]

tables["Fact Collision"] = table("Fact Collision", [
    ("time_key", "time_key", "int64", H),
    ("location_key", "location_key", "int64", H),
    ("road_key", "road_key", "int64", H),
    ("conditions_key", "conditions_key", "int64", H),
    ("severity_key", "severity_key", "int64", H),
    ("collision_count", "collision_count", "int64", H),
    ("police_attended", "police_attended", "int64", {"hidden": True, "desc": "1 = an officer attended, 0 = no officer attended, blank = self-reported (no officer expected) or missing."}),
    ("Attendance status", "attendance_status", "string", {"sort_by": "attendance_sort", "desc": "Attended, Not attended or Self-reported."}),
    ("attendance_sort", "attendance_sort", "int64", H),
    ("ksi_weight", "ksi_weight", "double", {"hidden": True, "desc": "Adjusted KSI weight: 1 for a fatal collision, otherwise the adjusted probability that it was serious."}),
    ("is_covid_year", "is_covid_year", "boolean", H),
], FACT_STEPS, "One row per collision group, from DW_RoadSafety.dbo.Fact_Collision.")

tables["Date"] = table("Date", [
    ("date_key", "date_key", "int64", H),
    ("Date", "full_date", "dateTime", {"fmt": "dd mmm yyyy"}),
    ("Year", "year", "int64", {"fmt": "0"}),
    ("month_number", "month", "int64", H),
    ("Month", "month_name", "string", {"sort_by": "month_number"}),
    ("weekday_sort", "weekday_sort", "int64", H),
    ("Weekday", "weekday_name", "string", {"sort_by": "weekday_sort"}),
    ("Day type", "day_type", "string"),
], DATE_STEPS, "Calendar of the collision date (dbo.Dim_Date).")

tables["Time"] = table("Time", [
    ("time_key", "time_key", "int64", H),
    ("date_key", "date_key", "int64", H),
    ("Hour", "hour", "int64", {"fmt": "0", "desc": "Hour of the day when the collision happened (0 = midnight to 00:59)."}),
    ("Time band", "time_band", "string"),
], dw("Dim_Time"), "Time of day of the collision. Linked to Date (snowflake, as in the warehouse).")

tables["Location"] = table("Location", [
    ("location_key", "location_key", "int64", H),
    ("police_force_code", "police_force_code", "string", H),
    ("Local authority", "local_authority", "string"),
    ("urban_or_rural_sort", "urban_or_rural_sort", "int64", H),
    ("Urban or rural", "urban_or_rural", "string", {"sort_by": "urban_or_rural_sort"}),
], LOCATION_STEPS, "Where the collision happened (dbo.Dim_Location).")

tables["Police Force"] = table("Police Force", [
    ("police_force_code", "police_force_code", "string", H),
    ("Police force", "police_force_name", "string"),
    ("Country", "country", "string"),
    ("svg_path", "svg_path", "string", H),
    ("label_x", "label_x", "double", H),
    ("label_y", "label_y", "double", H),
], ["Data = " + FORCES], "The 44 police forces of Great Britain, with the outline used by the map.")

tables["Road"] = table("Road", [
    ("road_key", "road_key", "int64", H),
    ("road_class_sort", "road_class_sort", "int64", H),
    ("Road class", "road_class", "string", {"sort_by": "road_class_sort"}),
    ("road_type_sort", "road_type_sort", "int64", H),
    ("Road type", "road_type", "string", {"sort_by": "road_type_sort"}),
    ("speed_limit_sort", "speed_limit_sort", "int64", H),
    ("Speed limit", "speed_limit", "string", {"sort_by": "speed_limit_sort"}),
], ROAD_STEPS, "Road where the collision happened (dbo.Dim_Road).")

tables["Conditions"] = table("Conditions", [
    ("conditions_key", "conditions_key", "int64", H),
    ("light_sort", "light_sort", "int64", H),
    ("Light", "light_conditions", "string", {"sort_by": "light_sort"}),
    ("Light group", "light_group", "string"),
    ("weather_sort", "weather_sort", "int64", H),
    ("Weather", "weather_conditions", "string", {"sort_by": "weather_sort"}),
    ("Weather group", "weather_group", "string"),
    ("road_surface_sort", "road_surface_sort", "int64", H),
    ("Road surface", "road_surface", "string", {"sort_by": "road_surface_sort"}),
], CONDITIONS_STEPS, "Light, weather and road surface at the time of the collision.")

tables["Severity"] = table("Severity", [
    ("severity_key", "severity_key", "int64", H),
    ("severity_sort", "severity_sort", "int64", H),
    ("Severity", "severity_label", "string", {"sort_by": "severity_sort"}),
    ("KSI group", "ksi_group", "string"),
], SEVERITY_STEPS, "Collision severity: Fatal, Serious or Slight (dbo.Dim_Severity).")

tables["Trend Year"] = table("Trend Year", [
    ("Year", "year", "int64", {"fmt": "0"}),
], dw("Dim_Date") + ['Years = Table.Distinct(Table.SelectColumns(Data, {"year"}))'],
    "Years for the trend charts. Not linked to the year slicer, so the trend always shows every year.")

# ---------------------------------------------------------------- measures
F = "'Fact Collision'"
def fmt_pct(v):  # helper used inside DAX strings
    return v

MEAS = []  # (folder, name, expression, format, description, extra props)
def M(folder, name, expr, fmt=None, desc=None, **extra):
    MEAS.append((folder, name, expr.strip("\n"), fmt, desc, extra))

M("1 Counts", "Collisions", f"SUM ( {F}[collision_count] )", "#,0",
  "All collisions in the current filters, including self-reported ones.")
M("1 Counts", "Attended", f"CALCULATE ( [Collisions], {F}[police_attended] = 1 )", "#,0",
  "Collisions where a police officer attended the scene.")
# In DAX a blank equals 0 under "=", so the blank (self-reported) rows must be excluded explicitly
M("1 Counts", "Not Attended", f"CALCULATE ( [Collisions], {F}[police_attended] = 0, NOT ISBLANK ( {F}[police_attended] ) )", "#,0",
  "Collisions reported at the scene where no police officer attended.")
M("1 Counts", "Self-Reported", f"CALCULATE ( [Collisions], ISBLANK ( {F}[police_attended] ) )", "#,0",
  "Collisions reported later by the public on a self-completion form: no officer was expected at the scene.")
M("1 Counts", "Scene Collisions", "[Attended] + [Not Attended]", "#,0",
  "Collisions reported at the scene (attended + not attended). This is the base of the attendance rate.")

M("2 Rates", "Attendance Rate", "DIVIDE ( [Attended], [Scene Collisions] )", "0.0%",
  "Attended ÷ collisions reported at the scene. Self-reported collisions are excluded (BO5 KPI definition).")
M("2 Rates", "Attendance Rate (0%)", "[Attendance Rate]", "0%",
  "Same as Attendance Rate, rounded to whole percents for compact tables.")
M("2 Rates", "KSI Attendance Rate", f"""
		VAR AttendedKSI = CALCULATE ( SUM ( {F}[ksi_weight] ), {F}[police_attended] = 1 )
		VAR SceneKSI = CALCULATE ( SUM ( {F}[ksi_weight] ), NOT ISBLANK ( {F}[police_attended] ) )
		RETURN DIVIDE ( AttendedKSI, SceneKSI )""", "0.0%",
  "Attendance rate for collisions where someone was killed or seriously injured, using adjusted severity (fatal = 1, otherwise the adjusted probability of a serious injury).")
M("2 Rates", "Self-Reported Share", "DIVIDE ( [Self-Reported] + 0, [Collisions] )", "0.0%",
  "Share of all collisions that were self-reported (no officer expected).")
M("2 Rates", "Not Attended Share", "DIVIDE ( [Not Attended], [Collisions] )", "0.0%",
  "Share of all collisions reported at the scene with no officer attending.")
M("2 Rates", "Attended Share", "DIVIDE ( [Attended], [Collisions] )", "0.0%",
  "Share of all collisions attended by an officer.")

M("3 Comparisons", "National Attendance Rate", """
		CALCULATE (
			[Attendance Rate],
			REMOVEFILTERS ( 'Police Force' ),
			REMOVEFILTERS ( 'Location'[Local authority] )
		)""", "0.0%",
  "Attendance rate for all of Great Britain, with the same year, severity and urban/rural filters.")
M("3 Comparisons", "Gap vs National (pts)", """
		IF (
			NOT ISBLANK ( [Attendance Rate] ),
			( [Attendance Rate] - [National Attendance Rate] ) * 100
		)""", "+0.0;-0.0;0.0",
  "Difference from the national attendance rate, in percentage points. Negative = attended less often.")
M("3 Comparisons", "Selection Average Rate", "CALCULATE ( [Attendance Rate], ALLSELECTED () )", "0.0%",
  "Attendance rate of everything in the current selection (all bars or cells of the chart together).")
M("3 Comparisons", "Gap vs Selection (pts)", """
		IF (
			NOT ISBLANK ( [Attendance Rate] ),
			( [Attendance Rate] - [Selection Average Rate] ) * 100
		)""", "+0.0;-0.0;0.0",
  "Difference from the average of the current selection, in percentage points.")

YEAR_CUR = "MAX ( 'Date'[Year] )"
M("4 Year", "Change vs Previous Year (pts)", f"""
		VAR SelectedYear = {YEAR_CUR}
		VAR ThisYear = CALCULATE ( [Attendance Rate], REMOVEFILTERS ( 'Date' ), 'Date'[Year] = SelectedYear )
		VAR LastYear = CALCULATE ( [Attendance Rate], REMOVEFILTERS ( 'Date' ), 'Date'[Year] = SelectedYear - 1 )
		RETURN IF ( NOT ISBLANK ( ThisYear ) && NOT ISBLANK ( LastYear ), ( ThisYear - LastYear ) * 100 )""",
  "+0.0;-0.0;0.0",
  "Attendance rate of the latest selected year minus the year before, in percentage points.")

def trend(base):
    return f"""
		CALCULATE (
			{base},
			REMOVEFILTERS ( 'Date' ),
			TREATAS ( VALUES ( 'Trend Year'[Year] ), 'Date'[Year] )
		)"""
M("5 Trend", "Trend Attendance Rate", trend("[Attendance Rate]"), "0.0%",
  "Attendance rate per year for the trend chart (ignores the year slicer).")
M("5 Trend", "Trend KSI Attendance Rate", trend("[KSI Attendance Rate]"), "0.0%",
  "KSI attendance rate per year for the trend chart (ignores the year slicer).")
M("5 Trend", "Trend Attended Share", trend("[Attended Share]"), "0%", "Share of all collisions attended, per year.")
M("5 Trend", "Trend Not Attended Share", trend("[Not Attended Share]"), "0%", "Share of all collisions not attended, per year.")
M("5 Trend", "Trend Self-Reported Share", trend("[Self-Reported Share]"), "0%", "Share of all collisions self-reported, per year.")

FORCE_TABLE = f"""CALCULATETABLE (
				FILTER (
					ADDCOLUMNS (
						VALUES ( 'Police Force'[Police force] ),
						"@Rate", [Attendance Rate],
						"@Scene", [Scene Collisions]
					),
					[@Scene] >= {MIN_N} && NOT ISBLANK ( [@Rate] )
				),
				REMOVEFILTERS ( 'Police Force' ),
				REMOVEFILTERS ( 'Location'[Local authority] )
			)"""
M("6 Forces", "Force Gap (pts)", f"""
		VAR Forces = {FORCE_TABLE}
		RETURN IF ( COUNTROWS ( Forces ) >= 2, ( MAXX ( Forces, [@Rate] ) - MINX ( Forces, [@Rate] ) ) * 100 )""",
  "0.0", f"Best force rate minus worst force rate, in percentage points. Only forces with at least {MIN_N} collisions reported at the scene are compared.")
for which, order in (("Lowest", "ASC"), ("Highest", "DESC")):
    M("6 Forces", f"{which} Force", f"""
		VAR Forces = {FORCE_TABLE}
		RETURN MAXX ( TOPN ( 1, Forces, [@Rate], {order} ), 'Police Force'[Police force] )""", None,
      f"Police force with the {which.lower()} attendance rate (at least {MIN_N} collisions reported at the scene).")
    M("6 Forces", f"{which} Force Rate", f"""
		VAR Forces = {FORCE_TABLE}
		RETURN MAXX ( TOPN ( 1, Forces, [@Rate], {order} ), [@Rate] )""", "0.0%",
      f"Attendance rate of the {which.lower()} force.")
    M("6 Forces", f"{which} Force Label", f"""
		VAR Name = [{which} Force]
		RETURN IF ( NOT ISBLANK ( Name ), Name & "  ·  " & FORMAT ( [{which} Force Rate], "0.0%", "en-US" ) )""", None,
      f"Name and rate of the {which.lower()} force, for the KPI card.")

def colour_measure(gap_measure):
    return f"""
		VAR Gap = [{gap_measure}]
		VAR Scene = [Scene Collisions]
		RETURN
			SWITCH (
				TRUE (),
				ISBLANK ( Gap ), BLANK (),
				Scene < {MIN_N}, "{NO_DATA}",
				Gap <= -10, "{DIV[0]}",
				Gap <= -3, "{DIV[1]}",
				Gap < 3, "{DIV[2]}",
				Gap < 10, "{DIV[3]}",
				"{DIV[4]}"
			)"""
M("7 Colours", "Colour vs National", colour_measure("Gap vs National (pts)"), None,
  "Colour of a force compared with the national rate: purple = above, coral = below, lilac grey = within 3 points.")
M("7 Colours", "Colour vs Selection", colour_measure("Gap vs Selection (pts)"), None,
  "Colour of a bar or cell compared with the average of the current selection.")

def text_colour_measure(gap_measure):
    return f"""
		VAR Gap = [{gap_measure}]
		VAR Scene = [Scene Collisions]
		RETURN IF ( NOT ISBLANK ( Gap ) && Scene >= {MIN_N} && ABS ( Gap ) >= 10, "{STRONG_TEXT}", "{INK}" )"""
M("7 Colours", "Text Colour vs National", text_colour_measure("Gap vs National (pts)"), None,
  "White text on the strong coral and purple cells, dark text elsewhere.")
M("7 Colours", "Text Colour vs Selection", text_colour_measure("Gap vs Selection (pts)"), None,
  "White text on the strong coral and purple cells, dark text elsewhere.")

# used inside a DAX string literal: closes the string, inserts the formatted percentage, reopens it
PCT = lambda x: f'" & FORMAT ( {x}, "0.0%", "en-US" ) & "'
M("8 Text", "Summary Core", f"""
		-- what is selected
		VAR FirstYear = CALCULATE ( MIN ( 'Date'[Year] ), 'Fact Collision' )
		VAR LastYear = CALCULATE ( MAX ( 'Date'[Year] ), 'Fact Collision' )
		VAR Period = IF ( FirstYear = LastYear, "In " & LastYear, "From " & FirstYear & " to " & LastYear )
		VAR SevPicked = ISFILTERED ( 'Severity' )
		VAR SevList =
			LOWER (
				CONCATENATEX (
					VALUES ( 'Severity'[Severity] ), 'Severity'[Severity], " and ",
					CALCULATE ( MIN ( 'Severity'[severity_sort] ) ), ASC
				)
			)
		VAR AreaPicked = ISFILTERED ( 'Location'[Urban or rural] )
		VAR AreaList = LOWER ( CONCATENATEX ( VALUES ( 'Location'[Urban or rural] ), 'Location'[Urban or rural], " and " ) )
		VAR ForcePicked = ISFILTERED ( 'Police Force' )
		VAR ForceCount = COUNTROWS ( VALUES ( 'Police Force'[Police force] ) )
		VAR ForceName = SELECTEDVALUE ( 'Police Force'[Police force] )
		VAR WhatText = IF ( SevPicked, SevList & " collisions", "collisions" )
		VAR WhereText =
			IF (
				ForcePicked,
				IF ( ForceCount = 1, " in the " & ForceName & " police force area", " in the " & ForceCount & " selected police forces" ),
				" across Great Britain"
			)
		VAR AreaText = IF ( AreaPicked, ", " & AreaList & " areas only", "" )
		-- the numbers
		VAR Rate = [Attendance Rate]
		VAR Scene = [Scene Collisions]
		VAR Attended = [Attended]
		VAR NotAttended = [Not Attended]
		VAR KSI = [KSI Attendance Rate]
		VAR SelfRep = [Self-Reported Share]
		VAR Headline =
			Period & ", police officers attended {PCT("Rate")} of the "
				& FORMAT ( Scene, "#,0", "en-US" ) & " " & WhatText & " reported at the scene" & WhereText & AreaText
				& " (" & FORMAT ( Attended, "#,0", "en-US" ) & " attended, " & FORMAT ( NotAttended, "#,0", "en-US" ) & " not attended)."
		-- one comparison, chosen from what is selected
		VAR GapNat = [Gap vs National (pts)]
		VAR Forces = {FORCE_TABLE}
		VAR RankLow = COUNTROWS ( FILTER ( Forces, [@Rate] < Rate ) ) + 1
		VAR ForceCmp =
			IF (
				ABS ( GapNat ) < 0.05, " That is in line with the national rate.",
				" That is " & FORMAT ( ABS ( GapNat ), "0.0", "en-US" ) & " points " & IF ( GapNat > 0, "above", "below" )
					& " the national rate of {PCT("[National Attendance Rate]")}."
			)
				& IF (
					ForceCount = 1 && Scene >= {MIN_N} && COUNTROWS ( Forces ) > 0,
					" It ranks " & RankLow & " out of " & COUNTROWS ( Forces ) & " forces, counting from the lowest attendance."
				)
		VAR AllSev = CALCULATE ( [Attendance Rate], REMOVEFILTERS ( 'Severity' ) )
		VAR SevGap = ( Rate - AllSev ) * 100
		VAR SevCmp =
			" Across all severities the rate is {PCT("AllSev")}, so these collisions are attended "
				& IF ( ABS ( SevGap ) < 0.05, "about as often.", FORMAT ( ABS ( SevGap ), "0.0", "en-US" ) & " points " & IF ( SevGap > 0, "more", "less" ) & " often." )
		VAR AllArea = CALCULATE ( [Attendance Rate], REMOVEFILTERS ( 'Location'[Urban or rural] ) )
		VAR AreaGap = ( Rate - AllArea ) * 100
		VAR AreaCmp =
			" Urban and rural areas together reach {PCT("AllArea")}, so this is "
				& IF ( ABS ( AreaGap ) < 0.05, "about the same.", FORMAT ( ABS ( AreaGap ), "0.0", "en-US" ) & " points " & IF ( AreaGap > 0, "higher.", "lower." ) )
		VAR Change = [Change vs Previous Year (pts)]
		VAR FirstRate = CALCULATE ( [Attendance Rate], REMOVEFILTERS ( 'Date' ), 'Date'[Year] = FirstYear )
		VAR LastRate = CALCULATE ( [Attendance Rate], REMOVEFILTERS ( 'Date' ), 'Date'[Year] = LastYear )
		VAR TimeCmp =
			IF (
				FirstYear = LastYear,
				IF (
					NOT ISBLANK ( Change ),
					IF (
						ABS ( Change ) < 0.05, " That is unchanged from " & ( LastYear - 1 ) & ".",
						" That is " & FORMAT ( ABS ( Change ), "0.0", "en-US" ) & " points " & IF ( Change > 0, "higher", "lower" ) & " than in " & ( LastYear - 1 ) & "."
					)
				),
				" The yearly rate went from {PCT("FirstRate")} in " & FirstYear & " to {PCT("LastRate")} in " & LastYear & "."
			)
		VAR Comparison = SWITCH ( TRUE (), ForcePicked, ForceCmp, SevPicked, SevCmp, AreaPicked, AreaCmp, TimeCmp )
		-- context
		VAR KSIText = IF ( NOT SevPicked && NOT ISBLANK ( KSI ), " When someone was killed or seriously injured, officers attended {PCT("KSI")}." )
		VAR SelfText =
			IF (
				SelfRep > 0,
				" " & FORMAT ( SelfRep, "0%", "en-US" )
					& " of all collisions here were self-reported by the public, so no officer was expected; they are not counted in the rate.",
				" This warehouse does not record self-reported collisions separately, so they are counted as not attended."
			)
		VAR Low = [Lowest Force]
		VAR LowText = IF ( NOT ForcePicked && NOT ISBLANK ( Low ), " Lowest attendance: " & Low & " ({PCT("[Lowest Force Rate]")})." )
		RETURN
			IF (
				ISBLANK ( Rate ),
				"No collisions reported at the scene match this selection. Clear a filter or click the same bar again to go back.",
				Headline & Comparison & KSIText & SelfText & LowText
			)""", None,
  "Text behind Summary Text, for the filters in place.", isHidden=None)

M("8 Text", "Summary Text", """
		VAR YearClicked = ISFILTERED ( 'Trend Year'[Year] )
		RETURN
			IF (
				YearClicked,
				CALCULATE (
					[Summary Core],
					REMOVEFILTERS ( 'Date' ),
					TREATAS ( VALUES ( 'Trend Year'[Year] ), 'Date'[Year] )
				),
				[Summary Core]
			)""", None,
  "Plain-language description of what is selected on the Overview page: the slicers, a bar clicked in the severity chart, or a year clicked in either trend chart.")

# The map: an SVG drawn from the force outlines stored in the warehouse
def svg_fill():
    return "\n".join([
        "SWITCH (",
        "\t\t\t\t\tTRUE (),",
        f"\t\t\t\t\tISBLANK ( [@Rate] ) || [@Scene] < {MIN_N}, \"%23FFFFFF\",",
        f"\t\t\t\t\tGap <= -10, \"%23{DIV[0][1:]}\",",
        f"\t\t\t\t\tGap <= -3, \"%23{DIV[1][1:]}\",",
        f"\t\t\t\t\tGap < 3, \"%23{DIV[2][1:]}\",",
        f"\t\t\t\t\tGap < 10, \"%23{DIV[3][1:]}\",",
        f"\t\t\t\t\t\"%23{DIV[4][1:]}\"",
        "\t\t\t\t)"])

legend_rows = [(DIV[0], "10+ points below"), (DIV[1], "3 to 10 below"), (DIV[2], "Within 3 points"),
               (DIV[3], "3 to 10 above"), (DIV[4], "10+ points above"), (TOO_FEW, f"Under {MIN_N} collisions")]
legend = "<text x='252' y='18' font-size='9' font-weight='600' fill='%232B1B3D'>Compared with</text>"
legend += "<text x='252' y='29' font-size='9' font-weight='600' fill='%232B1B3D'>the national rate</text>"
for i, (c, label) in enumerate(legend_rows):
    y = 40 + i * 13
    legend += (f"<rect x='252' y='{y}' width='11' height='9' rx='2' fill='%23{c[1:]}' stroke='%23C9C3D3' stroke-width='0.5'/>"
               f"<text x='268' y='{y + 8}' font-size='8.5' fill='%234A3F5C'>{label}</text>")
legend += "<text x='252' y='132' font-size='9' font-weight='600' fill='%232B1B3D'>Lowest attendance</text>"

M("9 Map", "Map SVG", f"""
		VAR National = [National Attendance Rate]
		VAR HasSelection = ISFILTERED ( 'Police Force' )
		VAR Selected = VALUES ( 'Police Force'[police_force_code] )
		VAR Forces =
			CALCULATETABLE (
				ADDCOLUMNS (
					SUMMARIZE ( 'Police Force', 'Police Force'[police_force_code], 'Police Force'[Police force], 'Police Force'[svg_path], 'Police Force'[label_x], 'Police Force'[label_y] ),
					"@Rate", [Attendance Rate],
					"@Scene", [Scene Collisions]
				),
				REMOVEFILTERS ( 'Police Force' ),
				REMOVEFILTERS ( 'Location'[Local authority] )
			)
		VAR Shapes =
			CONCATENATEX (
				Forces,
				VAR Gap = ( [@Rate] - National ) * 100
				VAR Fill =
				{svg_fill()}
				VAR Opacity = IF ( HasSelection && NOT ( 'Police Force'[police_force_code] IN Selected ), "0.3", "1" )
				VAR Stroke = IF ( ISBLANK ( [@Rate] ) || [@Scene] < {MIN_N}, "%23C9C3D3", "%23FFFFFF" )
				RETURN
					"<path d='" & 'Police Force'[svg_path] & "' fill='" & Fill & "' fill-opacity='" & Opacity
						& "' stroke='" & Stroke & "' stroke-width='0.6'/>",
				""
			)
		VAR Lowest = TOPN ( 3, FILTER ( Forces, [@Scene] >= {MIN_N} && NOT ISBLANK ( [@Rate] ) ), [@Rate], ASC )
		VAR Markers =
			CONCATENATEX (
				Lowest,
				VAR Rank = RANKX ( Lowest, [@Rate], , ASC )
				VAR X = ROUND ( 'Police Force'[label_x], 0 )
				VAR Y = ROUND ( 'Police Force'[label_y], 0 )
				VAR ListY = 132 + Rank * 14
				RETURN
					"<circle cx='" & X & "' cy='" & Y & "' r='6' fill='%232B1B3D' stroke='%23FFFFFF' stroke-width='1'/>"
						& "<text x='" & X & "' y='" & ( Y + 3 ) & "' font-size='8' font-weight='700' fill='%23FFFFFF' text-anchor='middle'>" & Rank & "</text>"
						& "<circle cx='258' cy='" & ( ListY - 3 ) & "' r='5.5' fill='%232B1B3D'/>"
						& "<text x='258' y='" & ListY & "' font-size='7.5' font-weight='700' fill='%23FFFFFF' text-anchor='middle'>" & Rank & "</text>"
						& "<text x='268' y='" & ListY & "' font-size='8.5' fill='%232B1B3D'>" & 'Police Force'[Police force] & " "
						& SUBSTITUTE ( FORMAT ( [@Rate], "0%", "en-US" ), "%", "%25" ) & "</text>",
				"",
				[@Rate], ASC
			)
		RETURN
			"data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 365 550' font-family='Segoe UI, sans-serif'>"
				& Shapes & "{legend}" & Markers & "</svg>"
""", None,
  "Map of Great Britain with each police force coloured by its attendance rate compared with the national rate. The three lowest forces are numbered.",
  dataCategory="ImageUrl")

def prefix_vars(expr):
    """Rename every DAX variable X to _X so no variable can collide with a DAX keyword or
    function (Name, Rank, Rate...). Text inside [...], '...' and "..." is left untouched."""
    names = set(re.findall(r"\bVAR\s+([A-Za-z]\w*)", expr))
    if not names:
        return expr
    out, i, n = [], 0, len(expr)
    while i < n:
        ch = expr[i]
        if ch in "[\"'":
            close = {"[": "]", '"': '"', "'": "'"}[ch]
            j = i + 1
            while j < n:
                if expr[j] == close:
                    if ch in "\"'" and j + 1 < n and expr[j + 1] == close:  # doubled quote = escaped
                        j += 2
                        continue
                    break
                j += 1
            out.append(expr[i:j + 1])
            i = j + 1
        elif ch.isalpha() or ch == "_":
            j = i
            while j < n and (expr[j].isalnum() or expr[j] == "_"):
                j += 1
            word = expr[i:j]
            out.append("_" + word if word in names else word)
            i = j
        else:
            out.append(ch)
            i += 1
    return "".join(out)

def measure_block(folder, name, expr, fmt, desc, extra):
    expr = prefix_vars(expr)
    out = []
    if desc:
        out.append(f"{T}/// {desc}")
    if "\n" in expr:
        out.append(f"{T}measure {q(name)} =")
        # TMDL: expression lines sit one level deeper than the measure's properties (3 tabs)
        lines = [l for l in expr.split("\n")]
        indents = [len(l) - len(l.lstrip("\t")) for l in lines if l.strip()]
        base = min(indents)
        out.append("\n".join((T * 3 + l[base:]) if l.strip() else "" for l in lines))
    else:
        out.append(f"{T}measure {q(name)} = {expr}")
    if fmt:
        out.append(f"{T*2}formatString: {fmt}")
    out.append(f"{T*2}displayFolder: {folder}")
    out.append(f"{T*2}lineageTag: {gid('m'+name)}")
    for k, v in extra.items():
        out.append(f"{T*2}{k}" if v is None else f"{T*2}{k}: {v}")
    out.append("")
    return "\n".join(out)

_mnames = [m[1].lower() for m in MEAS]
assert len(_mnames) == len(set(_mnames)), "duplicate measure names"
meas_tbl = ["/// All BO5 measures. Hover a measure in the Data pane to read its definition.",
            "table 'BO5 Measures'", f"{T}lineageTag: {gid('tblmeasures')}", ""]
for m in MEAS:
    meas_tbl.append(measure_block(*m))
meas_tbl.append(f"{T}column Placeholder")
meas_tbl.append(f"{T*2}dataType: string")
meas_tbl.append(f"{T*2}isHidden")
meas_tbl.append(f"{T*2}lineageTag: {gid('placeholder')}")
meas_tbl.append(f"{T*2}summarizeBy: none")
meas_tbl.append(f"{T*2}sourceColumn: Placeholder")
meas_tbl.append("")
meas_tbl.append(f"{T*2}annotation SummarizationSetBy = Automatic")
meas_tbl.append("")
meas_tbl.append(f"{T}partition 'BO5 Measures' = m")
meas_tbl.append(f"{T*2}mode: import")
meas_tbl.append(f"{T*2}source = #table(type table [Placeholder = text], {{}})")
meas_tbl.append("")
meas_tbl.append(f"{T}annotation PBI_ResultType = Table")
meas_tbl.append("")
tables["BO5 Measures"] = "\n".join(meas_tbl)

for name, text in tables.items():
    write(os.path.join(SM, "definition", "tables", f"{name}.tmdl"), text)

rels = [
    ("Fact Collision", "time_key", "Time", "time_key"),
    ("Time", "date_key", "Date", "date_key"),
    ("Fact Collision", "location_key", "Location", "location_key"),
    ("Location", "police_force_code", "Police Force", "police_force_code"),
    ("Fact Collision", "road_key", "Road", "road_key"),
    ("Fact Collision", "conditions_key", "Conditions", "conditions_key"),
    ("Fact Collision", "severity_key", "Severity", "severity_key"),
]
write(os.path.join(SM, "definition", "relationships.tmdl"), "\n".join(
    f"relationship {gid('rel'+a+b+c)}\n{T}fromColumn: {q(a)}.{q(b)}\n{T}toColumn: {q(c)}.{q(d)}\n"
    for a, b, c, d in rels))

write(os.path.join(SM, "definition", "database.tmdl"), f"database\n{T}compatibilityLevel: 1600\n")
PARAMS = [("Server", SERVER, "SQL Server instance that holds the warehouse, e.g. MYPC or MYPC\\SQLEXPRESS"),
          ("Database", DATABASE, "Warehouse database (the original dbo tables loaded by ETL-MASTER; nothing extra is needed)")]
write(os.path.join(SM, "definition", "expressions.tmdl"), "\n".join(
    f"/// {desc}\n"
    f'expression {name} = "{value}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'
    f"{T}lineageTag: {gid('param'+name)}\n\n"
    f"{T}annotation PBI_ResultType = Text\n"
    for name, value, desc in PARAMS))
order = [p[0] for p in PARAMS] + list(tables)
write(os.path.join(SM, "definition", "model.tmdl"), "\n".join([
    "model Model",
    f"{T}culture: en-US",
    f"{T}defaultPowerBIDataSourceVersion: powerBI_V3",
    f"{T}discourageImplicitMeasures",
    f"{T}sourceQueryCulture: en-US",
    f"{T}dataAccessOptions",
    f"{T*2}legacyRedirects",
    f"{T*2}returnErrorValuesAsNull",
    "",
    "annotation __PBI_TimeIntelligenceEnabled = 0",
    "",
    "annotation PBI_QueryOrder = " + json.dumps(order),
    "",
] + [f"ref table {q(t)}" for t in tables] + [""]))

wjson(os.path.join(SM, "definition.pbism"), {
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
    "version": "4.2", "settings": {}})
wjson(os.path.join(SM, ".platform"), {
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
    "metadata": {"type": "SemanticModel", "displayName": NAME},
    "config": {"version": "2.0", "logicalId": gid("sm-logical")}})

# ================================================================= REPORT (PBIR)
SCH = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
VC = f"{SCH}/visualContainer/2.15.0/schema.json"
MT = "BO5 Measures"

def lit(v):
    if isinstance(v, bool):
        return {"expr": {"Literal": {"Value": "true" if v else "false"}}}
    if isinstance(v, (int, float)):
        return {"expr": {"Literal": {"Value": f"{v}D"}}}
    return {"expr": {"Literal": {"Value": "'" + str(v).replace("'", "''") + "'"}}}

def colr(hexv):
    return {"solid": {"color": lit(hexv)}}

def meas(name):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": MT}}, "Property": name}}

def column(entity, prop):
    return {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}

def proj(field, display=None, active=None):
    kind = "Measure" if "Measure" in field else "Column"
    ent = field[kind]["Expression"]["SourceRef"]["Entity"]
    prop = field[kind]["Property"]
    p = {"field": field, "queryRef": f"{ent}.{prop}", "nativeQueryRef": prop}
    if display:
        p["displayName"] = display
    if active is not None:
        p["active"] = active
    return p

def qref(field):
    kind = "Measure" if "Measure" in field else "Column"
    return f'{field[kind]["Expression"]["SourceRef"]["Entity"]}.{field[kind]["Property"]}'

def container(title=None, subtitle=None, show_title=True):
    o = {}
    if title is not None:
        o["title"] = [{"properties": {"show": lit(show_title), "text": lit(title)}}]
    else:
        o["title"] = [{"properties": {"show": lit(False)}}]
    if subtitle:
        o["subTitle"] = [{"properties": {"show": lit(True), "text": lit(subtitle)}}]
    return o

class Page:
    def __init__(self, key, display):
        self.name = vid("page" + key)
        self.display = display
        self.visuals = []
        self.z = 0

    def add(self, key, x, y, w, h, visual, vco=None, filters=None):
        self.z += 1000
        v = {"$schema": VC, "name": vid(self.name + key),
             "position": {"x": x, "y": y, "z": self.z, "height": h, "width": w, "tabOrder": self.z},
             "visual": visual}
        if vco:
            v["visual"]["visualContainerObjects"] = vco
        v["visual"]["drillFilterOtherVisuals"] = True
        if filters:
            v["filterConfig"] = {"filters": filters}
        self.visuals.append(v)
        return v

def textbox(paragraphs):
    return {"visualType": "textbox", "objects": {"general": [{"properties": {"paragraphs": paragraphs}}]}}

def run(text, size="10pt", color=INK2, bold=False, italic=False):
    st = {"fontSize": size, "color": color, "fontFamily": "Segoe UI"}
    if bold:
        st["fontWeight"] = "bold"
    if italic:
        st["fontStyle"] = "italic"
    return {"value": text, "textStyle": st}

# Team page background (1920x1080, scaled to 1280x720): dark bar 0-67 px with a green line to 69 px,
# logo at x 1097-1253, team strip from 692 px. Content sits between 72 and 690.
BG_IMAGE = "team_page_background.png"
BG_ITEM = "team_page_background5839201746.png"

def header(page, title, question):
    page.add("header", 24, 6, 1050, 58, textbox([
        {"textRuns": [run(title, "16pt", "#FFFFFF", bold=True)]},
        {"textRuns": [run(question, "10pt", "#D9CFEA")]}]))

def footer(page, text):
    page.add("footer", 24, 664, 1232, 26, textbox([{"textRuns": [run(text, "7.5pt", INK2, italic=True)]}]))

def slicer(entity, prop, sync, default=None, title=None):
    vis = {"visualType": "slicer",
           "query": {"queryState": {"Values": {"projections": [proj(column(entity, prop), active=True)]}}},
           "objects": {"data": [{"properties": {"mode": lit("Dropdown")}}],
                       "header": [{"properties": {"show": lit(True), "fontColor": colr(INK2), "textSize": lit(9)}}],
                       "items": [{"properties": {"fontColor": colr(INK), "textSize": lit(10)}}]},
           "syncGroup": {"groupName": sync, "fieldChanges": True, "filterChanges": True}}
    if default is not None:
        vis["objects"]["general"] = [{"properties": {"filter": {"filter": {
            "Version": 2,
            "From": [{"Name": "s", "Entity": entity, "Type": 0}],
            "Where": [{"Condition": {"In": {
                "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "s"}}, "Property": prop}}],
                "Values": [[{"Literal": {"Value": default}}]]}}}]}}}}]
    return vis

def slicer_row(page, note):
    page.add("sl-year", 24, 76, 170, 60, slicer("Date", "Year", "year", default="2024L"))
    page.add("sl-sev", 206, 76, 170, 60, slicer("Severity", "Severity", "severity"))
    page.add("sl-ur", 388, 76, 170, 60, slicer("Location", "Urban or rural", "urban"))
    page.add("sl-force", 570, 76, 230, 60, slicer("Police Force", "Police force", "force"))
    page.add("howto", 820, 80, 436, 54, textbox([{"textRuns": [run("How to read: ", "9pt", INK, bold=True), run(note, "9pt", INK2)]}]))

def card(measure, title, subtitle, size=20):
    return ({"visualType": "card",
             "query": {"queryState": {"Values": {"projections": [proj(meas(measure))]}}},
             "objects": {"labels": [{"properties": {"fontSize": lit(size), "color": colr(INK)}}],
                         "categoryLabels": [{"properties": {"show": lit(False)}}],
                         "wordWrap": [{"properties": {"show": lit(True)}}]}},
            container(title, subtitle))

def bar_chart(kind, cat, values, title, subtitle, fill_measure=None, colors=None, sort=None,
              axis=(0, 1), labels=True, legend=False):
    vis = {"visualType": kind,
           "query": {"queryState": {
               "Category": {"projections": [proj(cat, active=True)]},
               "Y": {"projections": [proj(f, d) for f, d in values]}}},
           "objects": {
               "labels": [{"properties": {"show": lit(labels), "fontSize": lit(8), "color": colr(INK)}}],
               "valueAxis": [{"properties": {"show": lit(False), "start": lit(axis[0]), "end": lit(axis[1]),
                                              "gridlineShow": lit(False)}}],
               "categoryAxis": [{"properties": {"fontSize": lit(9), "labelColor": colr(INK2), "showAxisTitle": lit(False)}}],
               "legend": [{"properties": {"show": lit(legend), "position": lit("Top")}}]}}
    dp = []
    if fill_measure:
        dp.append({"properties": {"fill": {"solid": {"color": {"expr": meas(fill_measure)}}}},
                   "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}})
    if colors:
        for f, c in colors:
            dp.append({"properties": {"fill": colr(c)}, "selector": {"metadata": qref(f)}})
    if dp:
        vis["objects"]["dataPoint"] = dp
    if sort:
        vis["query"]["sortDefinition"] = {"sort": [{"field": sort[0], "direction": sort[1]}], "isDefaultSort": False}
    return vis, container(title, subtitle)

def exclude_filter(entity, prop, values, key):
    return {"name": vid("f" + key), "field": column(entity, prop), "type": "Categorical",
            "filter": {"Version": 2, "From": [{"Name": "x", "Entity": entity, "Type": 0}],
                       "Where": [{"Condition": {"Not": {"Expression": {"In": {
                           "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "x"}}, "Property": prop}}],
                           "Values": [[{"Literal": {"Value": "'" + v + "'"}}] for v in values]}}}}}]}}

HOWTO_RATE = "Attendance rate = attended ÷ collisions reported at the scene. Purple = better than average, coral = worse."

# ---------------------------------------------------------------- page 1: overview
p1 = Page("overview", "1 · Overview")
header(p1, "Police response · Overview", "How often do officers attend the scene of a collision, and is it improving?")
slicer_row(p1, HOWTO_RATE + " Hover any chart for exact values.")
cw, cg, cy, ch = (1232 - 4 * 12) / 5, 12, 144, 100
kpis = [("Attendance Rate", "Attendance rate", "Attended ÷ reported at the scene"),
        ("KSI Attendance Rate", "KSI attendance rate", "Killed or seriously injured (adjusted)"),
        ("Change vs Previous Year (pts)", "Change vs previous year", "Attendance rate, in points"),
        ("Not Attended", "Not attended", "Reported at the scene, no officer"),
        ("Self-Reported Share", "Self-reported", "Of all collisions; no officer expected")]
for i, (m, t, s) in enumerate(kpis):
    vis, vco = card(m, t, s)
    p1.add(f"kpi{i}", 24 + i * (cw + cg), cy, cw, ch, vis, vco)

trend_cat = column("Trend Year", "Year")
vis = {"visualType": "lineChart",
       "query": {"queryState": {
           "Category": {"projections": [proj(trend_cat, active=True)]},
           "Y": {"projections": [proj(meas("Trend Attendance Rate"), "All collisions"),
                                 proj(meas("Trend KSI Attendance Rate"), "Killed or seriously injured")]}},
           "sortDefinition": {"sort": [{"field": trend_cat, "direction": "Ascending"}], "isDefaultSort": False}},
       "objects": {
           "categoryAxis": [{"properties": {"axisType": lit("Categorical"), "showAxisTitle": lit(False),
                                            "labelColor": colr(INK2), "fontSize": lit(9)}}],
           "valueAxis": [{"properties": {"start": lit(0.5), "end": lit(1), "showAxisTitle": lit(False),
                                         "labelColor": colr(INK2), "fontSize": lit(9), "gridlineColor": colr(GRID)}}],
           "lineStyles": [{"properties": {"showMarker": lit(True), "strokeWidth": lit(2), "markerSize": lit(5)}}],
           "labels": [{"properties": {"show": lit(True), "fontSize": lit(8), "color": colr(INK), "labelPrecision": {"expr": {"Literal": {"Value": "0L"}}}}}],
           "legend": [{"properties": {"show": lit(True), "position": lit("Top"), "labelColor": colr(INK2)}}],
           "dataPoint": [{"properties": {"fill": colr(PRIMARY)}, "selector": {"metadata": qref(meas("Trend Attendance Rate"))}},
                         {"properties": {"fill": colr(SECOND)}, "selector": {"metadata": qref(meas("Trend KSI Attendance Rate"))}}]}}
p1.add("trend", 24, 252, 610, 216, vis, container("Attendance rate by year", "All years shown; the year filter does not apply to this chart"))

vis, vco = bar_chart("columnChart", trend_cat,
                     [(meas("Trend Attended Share"), "Attended"), (meas("Trend Not Attended Share"), "Not attended"),
                      (meas("Trend Self-Reported Share"), "Self-reported")],
                     "What happened to each collision, by year",
                     "Self-reported collisions had no officer expected, so they are left out of the rate",
                     colors=[(meas("Trend Attended Share"), PRIMARY), (meas("Trend Not Attended Share"), NEGATIVE),
                             (meas("Trend Self-Reported Share"), MUTED)],
                     sort=(trend_cat, "Ascending"), legend=True)
p1.add("mix", 646, 252, 610, 216, vis, vco)

vis, vco = card("Summary Text", "What you are looking at", "Changes with the filters, and when you click a year or a severity bar", size=10)
p1.add("summary", 24, 476, 610, 184, vis, vco)

sev = column("Severity", "Severity")
vis, vco = bar_chart("clusteredBarChart", sev, [(meas("Attendance Rate"), "Attendance rate")],
                     "Attendance rate by severity", "More serious collisions are attended more often",
                     colors=[(meas("Attendance Rate"), PRIMARY)], sort=(sev, "Ascending"))
p1.add("severity", 646, 476, 610, 184, vis, vco)
footer(p1, "Attendance rate = collisions an officer attended ÷ collisions reported at the scene; self-reported collisions are excluded (BO5 KPI). "
           "KSI = killed or seriously injured, using adjusted severity. Source: DfT STATS19, DW_RoadSafety warehouse.")

# ---------------------------------------------------------------- page 2: where
p2 = Page("where", "2 · Where")
header(p2, "Police response · Where", "Which police forces attend least often?")
slicer_row(p2, "Each force is compared with the national rate under the same filters. Click a force to filter the page.")
kw = (1232 - 3 * 12) / 4
for i, (m, t, s) in enumerate([
        ("National Attendance Rate", "National attendance rate", "All of Great Britain"),
        ("Lowest Force Label", "Lowest attendance", f"Forces with {MIN_N}+ scene collisions"),
        ("Highest Force Label", "Highest attendance", f"Forces with {MIN_N}+ scene collisions"),
        ("Force Gap (pts)", "Gap between forces", "Highest minus lowest, in points")]):
    vis, vco = card(m, t, s, size=14 if "Label" in m else 20)
    p2.add(f"k{i}", 24 + i * (kw + 12), 144, kw, 90, vis, vco)

vis = {"visualType": "tableEx",
       "query": {"queryState": {"Values": {"projections": [proj(meas("Map SVG"), "Attendance compared with the national rate")]}}},
       "objects": {"grid": [{"properties": {"imageHeight": lit(380), "imageWidth": lit(253),
                                            "gridVertical": lit(False), "gridHorizontal": lit(False),
                                            "outlineWeight": lit(0)}}],
                   "columnHeaders": [{"properties": {"fontColor": colr(INK), "fontSize": lit(10), "backColor": colr("#FFFFFF"),
                                                     "outline": lit("None")}}],
                   "values": [{"properties": {"backColorPrimary": colr("#FFFFFF"), "backColorSecondary": colr("#FFFFFF")}}]}}
p2.add("map", 24, 242, 330, 418, vis, container(None))

force = column("Police Force", "Police force")
vis, vco = bar_chart("clusteredBarChart", force, [(meas("Attendance Rate"), "Attendance rate")],
                     "Attendance rate by police force", "Lowest first. Colour = compared with the national rate",
                     fill_measure="Colour vs National", sort=(meas("Attendance Rate"), "Ascending"))
vis["objects"]["categoryAxis"][0]["properties"]["maxMarginFactor"] = lit(40)
p2.add("ranking", 366, 242, 430, 418, vis, vco)

vals = [(meas("Scene Collisions"), "At the scene"), (meas("Attendance Rate"), "Rate"),
        (meas("KSI Attendance Rate"), "KSI rate"), (meas("Gap vs National (pts)"), "vs national"),
        (meas("Self-Reported Share"), "Self-reported")]
vis = {"visualType": "pivotTable",
       "query": {"queryState": {
           "Rows": {"projections": [proj(force, active=True), proj(column("Location", "Local authority"), active=False)]},
           "Values": {"projections": [proj(f, d) for f, d in vals]}},
           "sortDefinition": {"sort": [{"field": meas("Attendance Rate"), "direction": "Ascending"}], "isDefaultSort": False}},
       "objects": {
           "values": [{"properties": {"backColor": {"solid": {"color": {"expr": meas("Colour vs National")}}},
                                      "fontColor": {"solid": {"color": {"expr": meas("Text Colour vs National")}}}},
                       "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": qref(meas("Gap vs National (pts)"))}},
                      {"properties": {"fontSize": lit(9)}}],
           "columnHeaders": [{"properties": {"fontSize": lit(9), "fontColor": colr(INK), "backColor": colr("#FFFFFF")}}],
           "rowHeaders": [{"properties": {"fontSize": lit(9), "fontColor": colr(INK)}}],
           "grid": [{"properties": {"rowPadding": lit(3), "gridHorizontalColor": colr(GRID)}}]}}
p2.add("detail", 808, 242, 448, 418, vis,
       container("Detail by force", "Expand a force (+) to see its local authorities"))
footer(p2, f"Forces with fewer than {MIN_N} collisions reported at the scene are drawn in white and left out of the gap. "
           "The Metropolitan Police records almost no 'No' answers, so its rate is close to 100%. Orkney and Shetland are not drawn. "
           "Boundaries: ONS (2023, 2024).")

# ---------------------------------------------------------------- page 3: when and which
p3 = Page("when", "3 · When & which")
header(p3, "Police response · When and which", "At what times, and for which kinds of collision, is attendance lacking?")
slicer_row(p3, "Colours compare each cell or bar with the average of your selection: purple = attended more often, coral = less often.")
vis = {"visualType": "pivotTable",
       "query": {"queryState": {
           "Rows": {"projections": [proj(column("Date", "Weekday"), active=True)]},
           "Columns": {"projections": [proj(column("Time", "Hour"), active=True)]},
           "Values": {"projections": [proj(meas("Attendance Rate (0%)"), "Attendance rate")]}}},
       "objects": {
           "values": [{"properties": {"backColor": {"solid": {"color": {"expr": meas("Colour vs Selection")}}},
                                      "fontColor": {"solid": {"color": {"expr": meas("Text Colour vs Selection")}}}},
                       "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": qref(meas("Attendance Rate (0%)"))}},
                      {"properties": {"fontSize": lit(8), "fontColor": colr(INK)}}],
           "subTotals": [{"properties": {"rowSubtotals": lit(False), "columnSubtotals": lit(False)}}],
           "columnHeaders": [{"properties": {"fontSize": lit(8), "fontColor": colr(INK2), "alignment": lit("Center")}}],
           "rowHeaders": [{"properties": {"fontSize": lit(9), "fontColor": colr(INK)}}],
           "grid": [{"properties": {"gridVertical": lit(True), "gridVerticalColor": colr("#FFFFFF"), "gridVerticalWeight": lit(2),
                                    "gridHorizontal": lit(True), "gridHorizontalColor": colr("#FFFFFF"), "gridHorizontalWeight": lit(2),
                                    "rowPadding": lit(6)}}]}}
p3.add("heat", 24, 144, 860, 252, vis, container("Attendance rate by weekday and hour", "Hour of the collision, 0 = midnight"))

ur = column("Location", "Urban or rural")
vis, vco = bar_chart("clusteredBarChart", ur, [(meas("Attendance Rate"), "Attendance rate")],
                     "Urban or rural", "Rural collisions are attended more often",
                     fill_measure="Colour vs Selection", sort=(ur, "Ascending"))
p3.add("urban", 896, 144, 360, 252, vis, vco, filters=[exclude_filter("Location", "Urban or rural", ["Unallocated", "Missing"], "ur")])

bw = (1232 - 2 * 12) / 3
for i, (ent, prop, title, sub, excl) in enumerate([
        ("Conditions", "Light", "Light conditions", "Darkness versus daylight", ["Missing"]),
        ("Conditions", "Weather group", "Weather", "Rain, snow, fog and fine weather", ["Unknown", "Other"]),
        ("Road", "Speed limit", "Speed limit", "From 20 mph streets to 70 mph roads", ["Missing", "Unknown (self reported)"])]):
    c = column(ent, prop)
    vis, vco = bar_chart("clusteredBarChart", c, [(meas("Attendance Rate"), "Attendance rate")], title, sub,
                         fill_measure="Colour vs Selection", sort=(c, "Ascending"))
    p3.add(f"which{i}", 24 + i * (bw + 12), 404, bw, 256, vis, vco, filters=[exclude_filter(ent, prop, excl, f"w{i}")])
footer(p3, "Each bar or cell is compared with the average of everything selected on this page (purple = higher, coral = lower, lilac grey = within 3 points). "
           "Missing and unknown values are hidden. Source: DfT STATS19, DW_RoadSafety warehouse.")

# ---------------------------------------------------------------- write report files
pages = [p1, p2, p3]
DEF = os.path.join(RP, "definition")
wjson(os.path.join(DEF, "version.json"), {"$schema": f"{SCH}/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
THEME_NAME = "BO5_Police_Response_theme.json"
wjson(os.path.join(DEF, "report.json"), {
    "$schema": f"{SCH}/report/3.4.0/schema.json",
    "themeCollection": {
        "baseTheme": {"name": "Fluent2-CY26SU11", "reportVersionAtImport": {"visual": "2.15.0", "report": "3.4.0", "page": "2.3.1"}, "type": "SharedResources"},
        "customTheme": {"name": THEME_NAME, "reportVersionAtImport": {"visual": "2.15.0", "report": "3.4.0", "page": "2.3.1"}, "type": "RegisteredResources"}},
    "objects": {"outspacePane": [{"properties": {"expanded": lit(False)}}]},
    "resourcePackages": [
        {"name": "SharedResources", "type": "SharedResources",
         "items": [{"name": "Fluent2-CY26SU11", "path": "BaseThemes/Fluent2-CY26SU11.json", "type": "BaseTheme"}]},
        {"name": "RegisteredResources", "type": "RegisteredResources",
         "items": [{"name": THEME_NAME, "path": THEME_NAME, "type": "CustomTheme"},
                   {"name": BG_ITEM, "path": BG_ITEM, "type": "Image"}]}],
    "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": "AllowSummarized",
                 "defaultDrillFilterOtherVisuals": True, "allowChangeFilterTypes": True,
                 "useEnhancedTooltips": True, "useDefaultAggregateDisplayName": True}})
wjson(os.path.join(DEF, "pages", "pages.json"), {
    "$schema": f"{SCH}/pagesMetadata/1.1.0/schema.json",
    "pageOrder": [p.name for p in pages], "activePageName": p1.name})
for p in pages:
    wjson(os.path.join(DEF, "pages", p.name, "page.json"), {
        "$schema": f"{SCH}/page/2.1.0/schema.json", "name": p.name, "displayName": p.display,
        "displayOption": "FitToPage", "height": 720, "width": 1280,
        "objects": {"background": [{"properties": {
            "image": {"image": {
                "name": lit(BG_IMAGE),
                "url": {"expr": {"ResourcePackageItem": {"PackageName": "RegisteredResources", "PackageType": 1, "ItemName": BG_ITEM}}},
                "scaling": lit("Fit")}},
            "transparency": lit(0)}}]}})
    for v in p.visuals:
        wjson(os.path.join(DEF, "pages", p.name, "visuals", v["name"], "visual.json"), v)

shutil.copy(BASE_THEME, os.path.join(RP, "StaticResources", "SharedResources", "BaseThemes", "Fluent2-CY26SU11.json")
            if os.makedirs(os.path.join(RP, "StaticResources", "SharedResources", "BaseThemes"), exist_ok=True) is None else None)

theme = {
    # Team theme "Blackberry Analytics" (values as supplied), plus BO5 layout details
    "name": "Blackberry Analytics",
    "dataColors": ["#FF6B4A", "#7B4FB8", "#1FB871", "#F4A020", "#E74C3C", "#3A86D4", "#2B1B3D", "#9A92A8"],
    "background": "#F1EEF5", "foreground": "#2B1B3D", "tableAccent": "#1FB871",
    "good": "#1FB871", "neutral": "#F4C430", "bad": "#E74C3C",
    "maximum": "#FF6B4A", "center": "#A67CD8", "minimum": "#F3E9FF",
    "textClasses": {
        "callout": {"fontSize": 22, "fontFace": "Segoe UI Semibold", "color": INK},
        "title": {"fontSize": 11, "fontFace": "Segoe UI Semibold", "color": "#2B1B3D"},
        "header": {"fontSize": 10, "fontFace": "Segoe UI Semibold", "color": INK},
        "label": {"fontSize": 9, "fontFace": "Segoe UI", "color": "#4A3F5C"}},
    "visualStyles": {
        "*": {"*": {
            "background": [{"show": True, "color": {"solid": {"color": "#FFFFFF"}}, "transparency": 0}],
            "border": [{"show": True, "color": {"solid": {"color": "#DED8E6"}}, "radius": 8}],
            "dropShadow": [{"show": False}],
            "padding": [{"top": 8, "bottom": 8, "left": 12, "right": 12}],
            "title": [{"show": True, "fontColor": {"solid": {"color": "#2B1B3D"}}, "fontSize": 11,
                       "fontFamily": "Segoe UI Semibold", "alignment": "left"}],
            "subTitle": [{"fontColor": {"solid": {"color": INK2}}, "fontSize": 9, "fontFamily": "Segoe UI"}],
            "valueAxis": [{"gridlineColor": {"solid": {"color": GRID}}, "gridlineStyle": "solid",
                           "labelColor": {"solid": {"color": INK2}}, "fontSize": 9}],
            "categoryAxis": [{"labelColor": {"solid": {"color": INK2}}, "fontSize": 9}],
            "legend": [{"labelColor": {"solid": {"color": INK2}}, "fontSize": 9}]}},
        "page": {"*": {
            "background": [{"color": {"solid": {"color": PAGE_BG}}, "transparency": 0}],
            "outspace": [{"color": {"solid": {"color": PAGE_BG}}, "transparency": 0}]}},
        "textbox": {"*": {"background": [{"show": False}], "border": [{"show": False}], "padding": [{"top": 0, "bottom": 0, "left": 0, "right": 0}]}},
        "slicer": {"*": {"border": [{"show": True, "color": {"solid": {"color": CARD_BORDER}}, "radius": 8}],
                         "padding": [{"top": 4, "bottom": 4, "left": 10, "right": 10}]}}}}
wjson(os.path.join(RP, "StaticResources", "RegisteredResources", THEME_NAME), theme)
shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), BG_IMAGE),
            os.path.join(RP, "StaticResources", "RegisteredResources", BG_ITEM))

wjson(os.path.join(RP, "definition.pbir"), {
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
    "version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
wjson(os.path.join(RP, ".platform"), {
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
    "metadata": {"type": "Report", "displayName": NAME},
    "config": {"version": "2.0", "logicalId": gid("rp-logical")}})
wjson(os.path.join(ROOT, f"{NAME}.pbip"), {
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
    "version": "1.0", "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
    "settings": {"enableAutoRecovery": True}})
write(os.path.join(ROOT, ".gitignore"), "**/.pbi/localSettings.json\n**/.pbi/cache.abf\n*.bak_*\n")
print("pages", len(pages), "visuals", sum(len(p.visuals) for p in pages), "measures", len(MEAS))
