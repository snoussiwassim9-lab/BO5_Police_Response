"""Add the BO5 pages and measures to the team's integrated report (RoadSafety_Integration.pbip).

Run:  python tools/integrate_bo5.py <path to the team repo's integration folder>
      (run tools/build_pbip.py first: this script reads the generated BO5 project next to it)

Only ADDS objects, the other modules are not changed:
  model  : tables 'BO5 Measures', 'BO5 Police Force', 'BO5 Weekday', 'BO5 Trend Year'
           + 2 relationships (Dim_Location[police_force] -> 'BO5 Police Force', Dim_Date[day_of_week] -> 'BO5 Weekday')
  report : pages bo5_overview, bo5_where, bo5_when (same sidebar, header and background as the other modules)
           + the 3 page buttons on the existing BO5 home page, whose status text now points to them.
BO5 reads the team's existing tables (Fact_Collision, Dim_Date, Dim_Time, Dim_Location, Dim_Severity,
Dim_Conditions, Dim_Road). Re-running the script replaces the previous BO5 additions.
"""
import copy, hashlib, json, os, re, shutil, sys, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)
SRC_SM = os.path.join(SRC, "BO5_Police_Response.SemanticModel", "definition")
SRC_RP = os.path.join(SRC, "BO5_Police_Response.Report", "definition")
DST = os.path.abspath(sys.argv[1])
DST_SM = os.path.join(DST, "RoadSafety_Integration.SemanticModel", "definition")
DST_RP = os.path.join(DST, "RoadSafety_Integration.Report", "definition")
T = "\t"

def gid(seed):
    return str(uuid.UUID(hashlib.md5(("bo5-integration:" + seed).encode()).hexdigest()))

def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()

def write(p, text):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)

def rjson(p):
    return json.loads(read(p))

def wjson(p, obj):
    write(p, json.dumps(obj, indent=2, ensure_ascii=False) + "\n")

# ============================================================== MODEL
TABLES = ["BO5 Measures", "BO5 Police Force", "BO5 Weekday", "BO5 Trend Year"]

# --- measures: same DAX, pointed at the team's tables
dax = read(os.path.join(SRC_SM, "tables", "BO5 Measures.tmdl"))
KSI = ("SUMX ( Fact_Collision, IF ( TRIM ( RELATED ( Dim_Severity[severity_code] ) ) = \"1\", "
       "Fact_Collision[collision_count], Fact_Collision[collision_adjusted_severity_serious] ) )")
REPL = [
    ("SUM ( 'Fact Collision'[ksi_weight] )", KSI),
    # police_attended is a true/false column in the team model (blank = self-reported, when the warehouse records it)
    ("'Fact Collision'[police_attended] = 1", "Fact_Collision[police_attended] = TRUE ()"),
    ("'Fact Collision'[police_attended] = 0", "Fact_Collision[police_attended] = FALSE ()"),
    ("'Fact Collision'[police_attended]", "Fact_Collision[police_attended]"),
    ("'Fact Collision'[collision_count]", "Fact_Collision[collision_count]"),
    ("'Fact Collision'", "Fact_Collision"),
    ("'Date'[Year]", "Dim_Date[year]"),
    ("'Date'", "Dim_Date"),
    ("'Location'[Local authority]", "Dim_Location[local_authority_name]"),
    ("'Location'[Urban or rural]", "Dim_Location[urban_rural]"),
    ("'Severity'[Severity]", "Dim_Severity[severity_label]"),
    ("'Severity'[severity_sort]", "Dim_Severity[severity_code]"),
    ("'Severity'", "Dim_Severity"),
    ("'Police Force'", "'BO5 Police Force'"),
    ("'Trend Year'", "'BO5 Trend Year'"),
    # the team model already has a [Collisions] measure (BO3)
    ("measure Collisions = ", "measure 'BO5 Collisions' = "),
    ("[Collisions]", "[BO5 Collisions]"),
]
for a, b in REPL:
    dax = dax.replace(a, b)
left = re.findall(r"'(Fact Collision|Date|Time|Location|Road|Conditions|Severity|Trend Year|Police Force)'", dax)
assert not left, left
dax = dax.replace("/// All BO5 measures.", "/// BO5 · Police response: all measures.")

# --- police forces with the map outlines (embedded, no database)
pf = read(os.path.join(SRC_SM, "tables", "Police Force.tmdl"))
pf = pf.replace("table 'Police Force'", "table 'BO5 Police Force'").replace("partition 'Police Force'", "partition 'BO5 Police Force'")
pf = pf.replace("/// The 44 police forces", "/// BO5: the 44 police forces")

def calc_table(name, desc, cols, source):
    out = [f"/// {desc}", f"table '{name}'", f"{T}lineageTag: {gid('t' + name)}", ""]
    for c in cols:
        out += [f"{T}column {c['q']}", f"{T*2}dataType: {c['type']}"]
        if c.get("fmt"):
            out.append(f"{T*2}formatString: {c['fmt']}")
        if c.get("hidden"):
            out.append(f"{T*2}isHidden")
        out += [f"{T*2}lineageTag: {gid('c' + name + c['name'])}", f"{T*2}summarizeBy: none",
                f"{T*2}isNameInferred", f"{T*2}sourceColumn: [{c['name']}]"]
        if c.get("sort"):
            out.append(f"{T*2}sortByColumn: {c['sort']}")
        out += ["", f"{T*2}annotation SummarizationSetBy = Automatic", ""]
    out += [f"{T}partition '{name}' = calculated", f"{T*2}mode: import", f"{T*2}source = {source}", ""]
    return "\n".join(out)

DAYS = [("1", "Sun", 7), ("2", "Mon", 1), ("3", "Tue", 2), ("4", "Wed", 3), ("5", "Thu", 4), ("6", "Fri", 5), ("7", "Sat", 6)]
weekday = calc_table(
    "BO5 Weekday", "BO5: weekday names in Monday-to-Sunday order, linked to Dim_Date[day_of_week] (STATS19: 1 = Sunday).",
    [{"name": "day_of_week", "q": "day_of_week", "type": "string", "hidden": True},
     {"name": "Weekday", "q": "Weekday", "type": "string", "sort": "weekday_sort"},
     {"name": "weekday_sort", "q": "weekday_sort", "type": "int64", "hidden": True}],
    'DATATABLE ( "day_of_week", STRING, "Weekday", STRING, "weekday_sort", INTEGER, { '
    + ", ".join(f'{{ "{a}", "{b}", {c} }}' for a, b, c in DAYS) + " } )")
trend = calc_table(
    "BO5 Trend Year", "BO5: years for the trend charts. Not linked, so the trends always show every year.",
    [{"name": "Year", "q": "Year", "type": "int64", "fmt": "0"}],
    'DISTINCT ( SELECTCOLUMNS ( Dim_Date, "Year", Dim_Date[year] ) )')

tdir = os.path.join(DST_SM, "tables")
write(os.path.join(tdir, "BO5 Measures.tmdl"), dax)
write(os.path.join(tdir, "BO5 Police Force.tmdl"), pf)
write(os.path.join(tdir, "BO5 Weekday.tmdl"), weekday)
write(os.path.join(tdir, "BO5 Trend Year.tmdl"), trend)

# --- relationships (appended; previous BO5 ones removed first)
RELS = [("Dim_Location.police_force", "'BO5 Police Force'.police_force_code"),
        ("Dim_Date.day_of_week", "'BO5 Weekday'.day_of_week")]
rp = os.path.join(DST_SM, "relationships.tmdl")
rel = read(rp)
for a, b in RELS:
    rel = re.sub(rf"\nrelationship {gid('r' + a)}\n(\t[^\n]*\n)+", "\n", rel)
rel = rel.rstrip("\n") + "\n" + "".join(
    f"\nrelationship {gid('r' + a)}\n{T}fromColumn: {a}\n{T}toColumn: {b}\n" for a, b in RELS)
write(rp, rel)

# --- model.tmdl: table references and query order
mp = os.path.join(DST_SM, "model.tmdl")
model = read(mp)
for t in TABLES:
    model = model.replace(f"ref table '{t}'\n", "")
model = model.replace("\nref cultureInfo", "".join(f"ref table '{t}'\n" for t in TABLES) + "\nref cultureInfo", 1) \
    if "\nref cultureInfo" in model else model.rstrip("\n") + "\n" + "".join(f"ref table '{t}'\n" for t in TABLES)
m = re.search(r"annotation PBI_QueryOrder = (\[.*\])", model)
order = [q for q in json.loads(m.group(1)) if q not in ("BO5 Measures", "BO5 Police Force")] + ["BO5 Measures", "BO5 Police Force"]
model = model.replace(m.group(0), "annotation PBI_QueryOrder = " + json.dumps(order, ensure_ascii=False).replace(", ", ","))
write(mp, model)

# ============================================================== REPORT
PAGES = [("a600c40cd85d17226d90", "bo5_overview", "BO5 · 1 Overview", "Overview"),
         ("6d0c740a974a8fef5585", "bo5_where", "BO5 · 2 Where", "Where"),
         ("5b9f915f1ccf5bf386f7", "bo5_when", "BO5 · 3 When & which", "When & which")]
FIELD = {  # (BO5 project entity, property) -> (team model entity, property)
    ("Date", "Year"): ("Dim_Date", "year"),
    ("Date", "Weekday"): ("BO5 Weekday", "Weekday"),
    ("Time", "Hour"): ("Dim_Time", "hour"),
    ("Severity", "Severity"): ("Dim_Severity", "severity_label"),
    ("Location", "Urban or rural"): ("Dim_Location", "urban_rural"),
    ("Location", "Local authority"): ("Dim_Location", "local_authority_name"),
    ("Conditions", "Light"): ("Dim_Conditions", "light_label"),
    ("Conditions", "Weather group"): ("Dim_Conditions", "Weather"),
    ("Road", "Speed limit"): ("Dim_Road", "Speed Limit"),
    ("Trend Year", "Year"): ("BO5 Trend Year", "Year"),
    ("BO5 Measures", "Collisions"): ("BO5 Measures", "BO5 Collisions"),
}
ENTITY = {"Police Force": "BO5 Police Force", "Trend Year": "BO5 Trend Year", "Date": "Dim_Date", "Time": "Dim_Time",
          "Location": "Dim_Location", "Road": "Dim_Road", "Conditions": "Dim_Conditions", "Severity": "Dim_Severity"}
MISSING = {"'Missing'": "'Unknown'", "'Unknown (self reported)'": "'Unknown'"}  # team columns call missing values "Unknown"

def map_field(ent, prop):
    if (ent, prop) in FIELD:
        return FIELD[(ent, prop)]
    assert ent in ("BO5 Measures", "Police Force"), f"no mapping for {ent}.{prop}"
    return ENTITY.get(ent, ent), prop

def translate(node, alias=None):
    alias = alias or {}
    if isinstance(node, dict):
        if isinstance(node.get("From"), list):
            alias = dict(alias, **{f["Name"]: f["Entity"] for f in node["From"] if "Entity" in f})
        if "Property" in node and isinstance(node.get("Expression"), dict) and "SourceRef" in node["Expression"]:
            sr = node["Expression"]["SourceRef"]
            ent = sr.get("Entity") or alias.get(sr.get("Source"))
            if ent:
                new_ent, new_prop = map_field(ent, node["Property"])
                node["Property"] = new_prop
                if "Entity" in sr:
                    sr["Entity"] = new_ent
        for k, v in list(node.items()):
            if k == "From" and isinstance(v, list):
                for f in v:   # filters only use Date[Year], Location, Road, Conditions columns: plain table renames
                    if "Entity" in f:
                        f["Entity"] = ENTITY.get(f["Entity"], f["Entity"])
                translate(v, alias)
            elif k in ("queryRef", "nativeQueryRef", "metadata") and isinstance(v, str):
                node[k] = map_ref(v)
            elif k == "groupName" and isinstance(v, str) and not v.startswith("bo5_"):
                node[k] = "bo5_" + v
            else:
                translate(v, alias)
    elif isinstance(node, list):
        for x in node:
            translate(x, alias)

def map_ref(ref):  # "Entity.Property" or "Sum(Entity.Property)"
    def one(m):
        ent, prop = m.group(1), m.group(2)
        e2, p2 = map_field(ent, prop)
        return f"{e2}.{p2}"
    names = "|".join(re.escape(e) for e in sorted({k[0] for k in FIELD} | set(ENTITY), key=len, reverse=True))
    return re.sub(rf"\b({names})\.([^()]+?)(?=\)|$)", one, ref)

def fix_missing_literals(filters):
    text = json.dumps(filters, ensure_ascii=False)
    for a, b in MISSING.items():
        text = text.replace(json.dumps(a)[1:-1], json.dumps(b)[1:-1])
    obj = json.loads(text)
    def dedupe(n):
        if isinstance(n, dict):
            for k, v in n.items():
                if k == "Values" and isinstance(v, list):
                    seen, out = set(), []
                    for x in v:
                        s = json.dumps(x, sort_keys=True)
                        if s not in seen:
                            seen.add(s)
                            out.append(x)
                    n[k] = out
                else:
                    dedupe(v)
        elif isinstance(n, list):
            for x in n:
                dedupe(x)
    dedupe(obj)
    return obj

K = 1240 / 1232  # our content width -> theirs
def place(pos):
    x, y, w, h = pos["x"], pos["y"], pos["width"], pos["height"]
    if y < 70:                       # BO5 title -> the team's header slot on the dark bar
        x, y, w, h = 208, 8, 960, 54
    elif y >= 660:                   # BO5 footnote -> just above the team's footer strip
        x, y, w, h = 220, 664, 1240, 26
    else:
        x, w = 220 + (x - 24) * K, w * K
    pos.update({"x": round(x, 2), "y": y, "width": round(w, 2), "height": h})

pages_dir = os.path.join(DST_RP, "pages")
home = os.path.join(pages_dir, "bo5_home")
home_page = rjson(os.path.join(home, "page.json"))
SIDEBAR = ["sb_title", "sb_lbl_mod", "sb_btn_bo1", "sb_btn_bo2", "sb_btn_bo3", "sb_btn_bo4", "sb_btn_bo5", "sb_lbl_pages"]
SUB_ON = rjson(os.path.join(pages_dir, "p1", "visuals", "sb_sub_1", "visual.json"))   # BO4: current page style
SUB_OFF = rjson(os.path.join(pages_dir, "p1", "visuals", "sb_sub_2", "visual.json"))  # BO4: other page style

def set_literal(node, key, value):
    """Set the Literal under node[key] (first match, depth-first)."""
    if isinstance(node, dict):
        if key in node and isinstance(node[key], dict) and "expr" in node[key]:
            node[key]["expr"]["Literal"]["Value"] = value
            return True
        return any(set_literal(v, key, value) for v in node.values())
    if isinstance(node, list):
        return any(set_literal(x, key, value) for x in node)
    return False

def sub_button(i, label, target, active):
    v = copy.deepcopy(SUB_ON if active else SUB_OFF)
    v["name"] = f"sb_sub_{i + 1}"
    v["position"].update({"y": 428 + 36 * i, "z": 311 + i, "tabOrder": 311 + i})
    assert set_literal(v, "text", f"'  ›  {label}'")
    assert set_literal(v, "navigationSection", f"'{target}'")
    assert set_literal(v, "tooltip", f"'BO5 · {label}'")
    return v

def add_sidebar(page_dir, current):
    for name in SIDEBAR:
        shutil.copytree(os.path.join(home, "visuals", name), os.path.join(page_dir, "visuals", name), dirs_exist_ok=True)
    for i, (_, target, _, label) in enumerate(PAGES):
        wjson(os.path.join(page_dir, "visuals", f"sb_sub_{i + 1}", "visual.json"), sub_button(i, label, target, target == current))

for src_name, name, display, _ in PAGES:
    out = os.path.join(pages_dir, name)
    if os.path.isdir(out):
        shutil.rmtree(out)
    page = rjson(os.path.join(SRC_RP, "pages", src_name, "page.json"))
    page.update({"name": name, "displayName": display, "width": 1480, "height": 720,
                 "displayOption": home_page.get("displayOption", "FitToPage")})
    page["objects"] = copy.deepcopy(home_page["objects"])          # the team background with sidebar
    if "filterConfig" in page:
        translate(page["filterConfig"])
    wjson(os.path.join(out, "page.json"), page)
    vdir = os.path.join(SRC_RP, "pages", src_name, "visuals")
    for v in os.listdir(vdir):
        vis = rjson(os.path.join(vdir, v, "visual.json"))
        translate(vis)
        if "filterConfig" in vis:
            vis["filterConfig"] = fix_missing_literals(vis["filterConfig"])
        place(vis["position"])
        wjson(os.path.join(out, "visuals", v, "visual.json"), vis)
    add_sidebar(out, name)

# --- BO5 home page: page buttons instead of "Module planned", status text updated
note = os.path.join(home, "visuals", "sb_note")
if os.path.isdir(note):
    shutil.rmtree(note)
for i, (_, target, _, label) in enumerate(PAGES):
    wjson(os.path.join(home, "visuals", f"sb_sub_{i + 1}", "visual.json"), sub_button(i, label, target, False))
sp = os.path.join(home, "visuals", "bo5_home_status", "visual.json")
status = rjson(sp)
paras = status["visual"]["objects"]["general"][0]["properties"]["paragraphs"]
def run(text, size, color, bold=False):
    st = {"fontSize": size, "color": color}
    if bold:
        st["fontWeight"] = "bold"
    return {"textRuns": [{"value": text, "textStyle": st}]}
paras[:] = [
    run("STATUS", "9pt", "#6E6480", True),
    run(" ", "6pt", "#2B1B3D"),
    {"textRuns": [{"value": "Module built: 3 pages. ", "textStyle": {"fontWeight": "bold", "fontSize": "14pt", "color": "#7B4FB8"}},
                  {"value": "Use the page buttons in the sidebar: 1 Overview (rate, trend, severity, summary), "
                            "2 Where (map and ranking of the 44 police forces), 3 When & which (weekday × hour, urban/rural, light, weather, speed limit).",
                   "textStyle": {"fontSize": "12pt", "color": "#2B1B3D"}}]},
    run(" ", "6pt", "#2B1B3D"),
    {"textRuns": [{"value": "Data: ", "textStyle": {"fontWeight": "bold", "fontSize": "10pt", "color": "#6E6480"}},
                  {"value": "Fact_Collision (police_attended, collision_count), Dim_Date, Dim_Time, Dim_Location, Dim_Severity, Dim_Conditions, Dim_Road. "
                            "Measures are in the table 'BO5 Measures'.", "textStyle": {"fontSize": "10pt", "color": "#2B1B3D"}}]},
]
wjson(sp, status)

# --- page order: BO5 pages right after the BO5 home page
pj = os.path.join(pages_dir, "pages.json")
meta = rjson(pj)
order = [p for p in meta["pageOrder"] if p not in [p[1] for p in PAGES]]
i = order.index("bo5_home") + 1
meta["pageOrder"] = order[:i] + [p[1] for p in PAGES] + order[i:]
wjson(pj, meta)

print("BO5 integrated:", ", ".join(p[1] for p in PAGES), "| tables:", ", ".join(TABLES))
