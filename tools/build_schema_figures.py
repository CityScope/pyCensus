"""Build the two interactive figures of the docs from the schema tree (self-contained HTML, no libraries).

    python tools/build_schema_figures.py            # writes docs/figures/schema_tree.html and docs/figures/name_mapping.html

1. ``schema_tree.html``: domain -> topic -> worldwide/regions -> country -> [subregion] -> source -> columns. Search, filter by measurement, a metadata panel
   (click a column) and a switch that shows the metadata of every listed column.
2. ``name_mapping.html``: each common column name with the regional and source names it maps to, level by level, and the columns that have no equivalent.
"""
from __future__ import annotations

import json
from pathlib import Path

from pycensus.naming import pattern_matches

PKG = Path(__file__).resolve().parents[1] / "src" / "pycensus"
OUT = Path(__file__).resolve().parents[1] / "docs" / "figures"
DOMAINS = ("geometry", "demography", "society", "economy", "transport", "land")
SHOWN = ("definition", "type", "unit", "data_type", "measurement", "subtopic", "native_levels", "original_name", "codes", "resampling_up", "resampling_down",
         "category", "relative_to", "years", "levels")


def _read(f: Path):
    return json.loads(f.read_text())


def _is_group(j) -> bool:
    return isinstance(j, dict) and j.get("level") == "group"


def _columns(j) -> dict:
    """Columns of a downloader schema as ``{name: metadata}`` (features list, ``fields`` of a cadaster source, or ``columns``)."""
    if isinstance(j, dict) and "features" in j:
        return {f["feature_name"]: f for f in j["features"]}
    if isinstance(j, list):
        return {f["feature_name"]: f for f in j}
    if isinstance(j, dict) and isinstance(j.get("fields"), dict):
        return {k: {"definition": str(v), "measurement": j.get("measurement", "")} for k, v in j["fields"].items()}
    return dict(j.get("columns", {})) if isinstance(j, dict) else {}


def _meta(c: dict) -> dict:
    return {k: c[k] for k in SHOWN if k in c and c[k] not in ("", None, [])}


def tree(folder: Path, label: str) -> dict | None:
    """Nested node of a folder: a downloader (leaf with its columns) or a group of folders."""
    sf = folder / "schema.json"
    j = _read(sf) if sf.is_file() else None
    if j is not None and not _is_group(j):
        cols = _columns(j)
        if not cols:
            return None
        return {"n": label, "kind": "source", "cols": [{"n": k, **_meta(v)} for k, v in cols.items()],
                "info": {k: j[k] for k in ("full_name", "client", "years", "levels") if isinstance(j, dict) and k in j}}
    kids = [t for p in sorted(folder.iterdir()) if p.is_dir() and p.name not in ("__pycache__", "regions", "worldwide") for t in [tree(p, p.name)] if t]
    for scope in ("worldwide", "regions"):
        if (folder / scope).is_dir():
            sub = tree(folder / scope, scope)
            if sub:
                kids.append(sub)
    if not kids:
        return None
    return {"n": label, "kind": "group", "kids": kids}


def _below(folder: Path, column: str, reached: set) -> list:
    """Nodes below column ``column`` of group ``folder``: the source columns (and part columns) whose ``country_column`` names it."""
    out = []
    for cf in sorted(p for p in folder.iterdir() if p.is_dir() and (p / "schema.json").is_file()):
        cj = _read(cf / "schema.json")
        cols = _columns(cj)
        if _is_group(cj):
            for n, m in cols.items():
                if m.get("country_column") == column:
                    out.append({"n": n, "folder": cf.name, "definition": m.get("definition", ""), "kids": _below(cf, n, reached)})
            continue
        up = cj.get("country_columns", {}) if isinstance(cj, dict) else {}
        for c, m in cols.items():
            if m.get("country_column") == column or up.get(c) == column:
                reached.add((str(cf.relative_to(PKG)), c))
                out.append({"n": c, "folder": cf.name, "source": True, "definition": m.get("definition", "")[:160],
                            "measurement": m.get("measurement", ""), "data_type": m.get("data_type", ""), "path": str(cf.relative_to(PKG))})
    return out


def mapping(topic: Path, glob: str, reached: set) -> dict:
    """Everything that maps up to the global name ``glob``: the country columns, and below them the part and source columns."""
    out = {"n": glob, "folder": topic.name, "definition": "", "kids": []}
    for group in _country_groups(topic):
        for n, m in _columns(_read(group / "schema.json")).items():
            if m.get("global") == glob:
                out["definition"] = out["definition"] or m.get("definition", "")
                out["kids"].append({"n": n, "folder": group.name, "definition": m.get("definition", ""), "kids": _below(group, n, reached)})
    return out


def _country_groups(topic: Path) -> list:
    """Group folders of the countries (and worldwide) of a topic."""
    out = [topic / "worldwide"] if (topic / "worldwide" / "schema.json").is_file() else []
    if (topic / "regions").is_dir():
        out += [p for p in sorted((topic / "regions").iterdir()) if (p / "schema.json").is_file() and _is_group(_read(p / "schema.json"))]
    return out


def _leaves(m: dict) -> list:
    return [m] if m.get("source") else [x for k in m.get("kids", []) for x in _leaves(k)]


def scope(path: str) -> tuple:
    """``(scope, source)`` of a source folder path relative to the package: ``worldwide``, ``national`` (``regions/<country>/<source>``) or ``local`` (a subregion, city or survey below the country)."""
    parts = path.split("/")
    if "worldwide" in parts:
        return "worldwide", parts[-1]
    if "regions" in parts:
        rest = parts[parts.index("regions") + 1:]
        return ("national" if len(rest) <= 2 else "local"), parts[-1]
    return "national", parts[-1]


ABOVE = ("worldwide", "europe")   # "countries" that are really above-country sources


def _where(path: str) -> tuple:
    """``(country, region)`` of a source folder path: region is the subregion / city folder of a local source, "" for national and above-country sources."""
    parts = path.split("/")
    if "regions" not in parts:
        return "worldwide", ""
    rest = parts[parts.index("regions") + 1:]
    return rest[0], (rest[1] if len(rest) >= 3 else "")


def resolution(m: dict) -> dict:
    """How the sources behind one common name are used, country by country.

    National level (comparison between the regions of a country), in this order: the country's national source; else a combination of local sources
    when they cover at least two regions (a quantity of one region only is of no interest above the regional level); else a source above the country
    (continental, worldwide). Below the national level every source is shown under its own ``<source>_<name>`` column.
    """
    above, by = [], {}
    for x in _leaves(m):
        country, region = _where(x["path"])
        a = {"source": x["path"].split("/")[-1], "column": x["n"], "region": region}
        (above if country in ABOVE else by.setdefault(country, {"national": [], "local": []})["local" if region else "national"]).append(a)
    rules, below = [], [f"{a['source']}_{a['column']}" if not a["column"].startswith(a["source"] + "_") else a["column"] for a in above]
    up = ", ".join(a["source"] for a in above)
    for country, g in sorted(by.items()):
        regs = sorted({a["region"] for a in g["local"]})
        if g["national"]:
            rule = ", ".join(a["source"] for a in g["national"]) + (" (local sources only below national level)" if g["local"] else "")
        elif len(regs) >= 2:
            rule = "combination of local sources: " + ", ".join(f"{a['source']} ({a['region']})" for a in g["local"])
        elif up:
            rule = f"{up} (above the country)" + (f"; {g['local'][0]['source']} ({regs[0]}) covers one region only: not shown at national level" if g["local"] else "")
        elif g["local"]:
            rule = f"not shown at national level: {g['local'][0]['source']} covers one region only ({regs[0]})"
        else:
            rule = "-"
        rules.append(f"{country}: {rule}")
        below += [f"{a['source']}_{a['column']}" if not a["column"].startswith(a["source"] + "_") else a["column"] for k in ("national", "local") for a in g[k]]
    if above and not by:
        rules.append(f"worldwide / continental: {up}")
    if above:
        rules.append("supranational (" + up + ") keeps the source in its name (<source>_<name>) next to the plain name")
    return {"rule": "; ".join(rules), "below": below}


def mappings() -> dict:
    """Per topic: the mapped common names (trees) and the columns with no equivalent."""
    res = {}
    for dom in DOMAINS:
        if not (PKG / dom).is_dir():
            continue
        for topic in sorted(p for p in (PKG / dom).iterdir() if p.is_dir() and p.name != "__pycache__"):
            groups = _country_groups(topic)
            if not groups:
                continue
            reached: set = set()
            names = sorted({m["global"] for g in groups for m in _columns(_read(g / "schema.json")).values() if m.get("global")})
            maps = [mapping(topic, n, reached) for n in names]
            maps = [m for m in maps if m["kids"]]
            # a source column has an equivalent when its common name groups it with a column of another source
            shared, alone = [], []
            for m in maps:
                srcs = _leaves(m)
                if len({x["path"] for x in srcs}) >= 2:
                    shared.append(m)
                else:
                    alone += [{"path": x["path"], "n": x["n"]} for x in srcs]
            seen = {(a["path"], a["n"]) for a in alone}
            for sf in sorted(topic.rglob("schema.json")):
                j = _read(sf)
                if _is_group(j) or "regions" not in sf.parts and "worldwide" not in sf.parts:
                    continue
                rel = str(sf.parent.relative_to(PKG))
                for c in _columns(j):
                    if (rel, c) not in reached and (rel, c) not in seen:
                        alone.append({"path": rel, "n": c})
            for m in shared:
                m["resolution"] = resolution(m)
            maps = shared
            res[f"{dom}/{topic.name}"] = {"maps": maps, "unmapped": alone}
    return res


TEMPLATE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>__TITLE__</title>
<style>
:root{--bg:#fff;--fg:#1f2328;--mut:#6b7280;--line:#d8dde3;--acc:#2a6df4;--chip:#eef2f7;--hl:#fff4cc}
@media (prefers-color-scheme:dark){:root{--bg:#14171c;--fg:#e6e8eb;--mut:#9aa3ad;--line:#2d333b;--acc:#6ea0ff;--chip:#222831;--hl:#4a3f12}}
*{box-sizing:border-box}body{margin:0;font:14px/1.45 system-ui,sans-serif;background:var(--bg);color:var(--fg)}
header{position:sticky;top:0;background:var(--bg);border-bottom:1px solid var(--line);padding:8px 12px;display:flex;gap:12px;flex-wrap:wrap;align-items:center;z-index:5}
input[type=search]{padding:5px 8px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg);min-width:240px}
select,button{padding:4px 8px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg)}
main{display:flex;min-height:calc(100vh - 50px)}#tree{flex:1;padding:10px 14px;overflow:auto}#panel{word-break:break-word;width:340px;border-left:1px solid var(--line);padding:12px;position:sticky;top:50px;align-self:flex-start;max-height:calc(100vh - 50px);overflow:auto}
details{margin-left:16px}summary{cursor:pointer;padding:1px 0}summary .c{color:var(--mut);font-size:12px;margin-left:6px}
.col{margin-left:34px;padding:1px 4px;cursor:pointer;border-radius:4px;display:block}.col:hover,.col.sel{background:var(--chip)}
.badge{font-size:11px;padding:0 5px;border-radius:8px;background:var(--chip);color:var(--mut);margin-left:6px}.badge.count{color:#1a7f37}.badge.estimate{color:#9a6700}.badge.model{color:#8250df}.badge.derived{color:var(--acc)}.badge.real{color:#1a7f37;border:1px solid #1a7f37}.badge.survey{color:#0969da;border:1px solid #0969da}
.meta{margin:2px 0 4px 34px;color:var(--mut);font-size:12px;border-left:2px solid var(--line);padding-left:8px}
.hit{background:var(--hl)}dl{margin:0}dt{font-weight:600;margin-top:6px}dd{margin:0;color:var(--mut);word-break:break-word}
.row{margin:2px 0}.nm{font-weight:600}.src{color:var(--acc)}.none{color:#b42318}
</style></head><body>
<header><b>__TITLE__</b>__CONTROLS__</header><main><div id="tree"></div><div id="panel">__PANEL__</div></main>
<script>const DATA=__DATA__;__SCRIPT__</script></body></html>"""

TREE_JS = """
const tree=document.getElementById('tree'),panel=document.getElementById('panel');
const q=document.getElementById('q'),meas=document.getElementById('meas'),dtype=document.getElementById('dtype'),showMeta=document.getElementById('showmeta');
const esc=s=>String(s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
function count(n){return n.kind==='source'?n.cols.length:n.kids.reduce((a,k)=>a+count(k),0)}
function metaHtml(c){return Object.entries(c).filter(([k])=>k!=='n').map(([k,v])=>`<div><b>${esc(k)}</b>: ${esc(Array.isArray(v)?v.join(', '):v)}</div>`).join('')}
function show(c,path,el){document.querySelectorAll('.col.sel').forEach(e=>e.classList.remove('sel'));el.classList.add('sel');
 panel.innerHTML=`<h3>${esc(c.n)}</h3><div class="mut">${esc(path)}</div><dl>`+Object.entries(c).filter(([k])=>k!=='n').map(([k,v])=>`<dt>${esc(k)}</dt><dd>${esc(Array.isArray(v)?v.join(', '):v)}</dd>`).join('')+'</dl>'}
function build(n,path,open){const t=q.value.trim().toLowerCase(),m=meas.value;
 if(n.kind==='source'){const cols=n.cols.filter(c=>(!m||c.measurement===m)&&(!dtype.value||c.data_type===dtype.value)&&(!t||(c.n+' '+(c.definition||'')+' '+path).toLowerCase().includes(t)));if(!cols.length)return null;
  const d=document.createElement('details');d.open=open||!!t;const s=document.createElement('summary');s.innerHTML=`<b>${esc(n.n)}</b><span class="c">${cols.length} columns</span>`;d.appendChild(s);
  if(n.info&&n.info.full_name){const i=document.createElement('div');i.className='meta';i.textContent=n.info.full_name;d.appendChild(i)}
  cols.forEach(c=>{const e=document.createElement('div');const a=document.createElement('a');a.className='col';a.innerHTML=`${esc(c.n)}<span class="badge ${c.data_type||''}" title="real = a census, register or sensor; survey = a sample estimate; model = modelled or inferred">${esc(c.data_type||'')}</span><span class="badge ${c.measurement||''}">${esc(c.measurement||'')}</span>`;
   a.onclick=()=>show(c,path+'/'+n.n,a);e.appendChild(a);if(showMeta.checked){const mm=document.createElement('div');mm.className='meta';mm.innerHTML=metaHtml(c);e.appendChild(mm)}d.appendChild(e)});return d}
 const kids=n.kids.map(k=>build(k,path+'/'+n.n,false)).filter(Boolean);if(!kids.length)return null;
 const d=document.createElement('details');d.open=open||!!t||!!m;const s=document.createElement('summary');s.innerHTML=`${esc(n.n)}<span class="c">${count(n)} columns</span>`;d.appendChild(s);kids.forEach(k=>d.appendChild(k));return d}
function render(){tree.innerHTML='';DATA.forEach(dm=>{const d=build(dm,'',true);if(d)tree.appendChild(d)})}
[q,meas,dtype,showMeta].forEach(e=>e.addEventListener('input',render));render();
"""

MAP_JS = """
const tree=document.getElementById('tree'),q=document.getElementById('q'),only=document.getElementById('only');
const esc=s=>String(s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
function leaves(n){return n.source?1:n.kids.reduce((a,k)=>a+leaves(k),0)}
function node(n,depth){if(n.source)return `<div class="row" style="margin-left:${depth*18}px"><span class="src">${esc(n.n)}</span> <span class="badge ${n.data_type||''}">${esc(n.data_type||'')}</span><span class="badge ${n.measurement||''}">${esc(n.measurement||'')}</span> <span class="badge">${esc(n.folder)}</span><div class="meta" style="margin-left:0">${esc(n.definition||'')}</div></div>`;
 return `<div class="row" style="margin-left:${depth*18}px"><span class="nm">${esc(n.n)}</span> <span class="badge">${esc(n.folder)}</span></div>`+n.kids.map(k=>node(k,depth+1)).join('')}
function render(){const t=q.value.trim().toLowerCase();tree.innerHTML='';
 Object.entries(DATA).forEach(([topic,v])=>{const maps=v.maps.filter(m=>!t||JSON.stringify(m).toLowerCase().includes(t));
  const alone=v.unmapped.filter(u=>!t||(u.path+u.n).toLowerCase().includes(t));if(!maps.length&&!alone.length)return;
  const d=document.createElement('details');d.open=!!t;d.innerHTML=`<summary><b>${esc(topic)}</b><span class="c">${maps.length} common names, ${v.unmapped.length} columns with no equivalent</span></summary>`;
  if(!only.checked)maps.forEach(m=>{const e=document.createElement('details');e.innerHTML=`<summary>${esc(m.n)}<span class="c">${leaves(m)} source columns</span></summary><div class="meta">${esc(m.definition||'')}</div>`+(m.resolution?`<div class="meta"><b>Which one is used:</b> ${esc(m.resolution.rule)}.<br><b>Below national level (metro area, municipality, district):</b> every source, as ${esc(m.resolution.below.join(', '))}</div>`:'')+m.kids.map(k=>node(k,1)).join('');d.appendChild(e)});
  if(alone.length){const e=document.createElement('details');e.open=!!t||only.checked;e.innerHTML=`<summary class="none">No equivalent<span class="c">${alone.length}</span></summary>`+alone.map(u=>`<div class="row" style="margin-left:18px"><span class="none">${esc(u.n)}</span> <span class="badge">${esc(u.path)}</span></div>`).join('');d.appendChild(e)}
  tree.appendChild(d)})}
[q,only].forEach(e=>e.addEventListener('input',render));render();
"""


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    data = [t for d in DOMAINS if (PKG / d).is_dir() for t in [tree(PKG / d, d)] if t]
    controls = ('<input id="q" type="search" placeholder="Search columns, definitions, sources"><select id="meas"><option value="">all measurements</option>'
                '<option>count</option><option>estimate</option><option>model</option><option>derived</option></select>'
                '<select id="dtype"><option value="">all data types</option><option value="real">real data</option><option value="survey">survey</option><option value="model">model</option></select>'
                '<label><input id="showmeta" type="checkbox"> show metadata of every column</label>')
    panel = "<p class='mut'>Click a column to see its metadata. <b>Data type</b>: <i>real</i> = a census, register or sensor (everything counted); <i>survey</i> = an estimate from a sample, with sampling error; <i>model</i> = modelled, imputed or inferred (WorldPop, built-surface population, phone data). A derived column takes the worst type of the columns it is derived from (real is the best, model the worst). Measurement: count = an actual count, estimate = a survey estimate, model = modelled, derived = computed from other columns.</p>"
    (OUT / "schema_tree.html").write_text(TEMPLATE.replace("__TITLE__", "Topics, regions, sources and columns").replace("__CONTROLS__", controls)
                                          .replace("__PANEL__", panel).replace("__SCRIPT__", TREE_JS).replace("__DATA__", json.dumps(data, ensure_ascii=False, separators=(",", ":"))))
    controls2 = '<input id="q" type="search" placeholder="Search names"><label><input id="only" type="checkbox"> only columns with no equivalent</label>'
    (OUT / "name_mapping.html").write_text(TEMPLATE.replace("__TITLE__", "Common names and the columns they map to").replace("__CONTROLS__", controls2)
                                           .replace("__PANEL__", "<p class='mut'><b>Which column name is used at which comparison level:</b> world = global names; national (inside a country) = the plain common name from the country's <i>national</i> source; local (metro area, municipality, district) = every source under its own prefix <code>source_name</code>; between two selected places = the common name: in one region every shared source (each prefixed); in different regions the shared national source plus the shared supranational ones; with no shared source, each place's own. See <i>Column names, duplicate sources and comparison levels</i>.</p><p class='mut'>Each common name resolves level by level (topic, regions, country, source) to the source columns. Columns that no common name groups with another source are listed as having no equivalent.</p>")
                                           .replace("__SCRIPT__", MAP_JS).replace("__DATA__", json.dumps(mappings(), ensure_ascii=False, separators=(",", ":"))))
    for f in OUT.glob("*.html"):
        print(f, f"{f.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
