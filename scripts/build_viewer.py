#!/usr/bin/env python3
"""
Open Laws India — Dataset viewer
================================
Writes one self-contained HTML page (no network, no libraries) for browsing a
built dataset: every Central and State/UT Act, the Constitution and the
subordinate legislation made under them, organised by jurisdiction, with
filters (decade, document type, text status, source), search, sorting, and a
detail panel per Act listing its rules and notifications with links to the
source PDFs (India Code, the archive.org mirror, the Hub backup).

    python scripts/build_viewer.py [--data-dir data] [--output viewer/index.html]

Open the output in a browser. It is rebuilt from data/, so it never drifts
from the release it shows.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], 1)}
CORPUS_DATE = re.compile(r"(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+),?\s+(\d{4})")


def rows(data: Path, name: str, columns: list[str] | None = None) -> list[dict]:
    path = data / f"{name}.parquet"
    return pq.read_table(path if path.exists() else data / name, columns=columns).to_pylist()


def optional_rows(data: Path, name: str, columns: list[str] | None = None) -> list[dict]:
    """A table added after the viewer's first version: empty when the build predates it."""
    exists = (data / f"{name}.parquet").exists() or (data / name).is_dir()
    return rows(data, name, columns) if exists else []


def corpus_date(act: dict) -> str:
    """ISO assent date of a corpus Act ("[27th March, 1855.]" in enactment_date)."""
    if act.get("assent_date"):
        return str(act["assent_date"])[:10]
    m = CORPUS_DATE.search(act.get("enactment_date") or "")
    if m and m[2].lower() in MONTHS:
        return f"{m[3]}-{MONTHS[m[2].lower()]:02d}-{int(m[1]):02d}"
    return ""


def dataset(data: Path) -> dict:
    manifest = json.loads((data / "manifest.json").read_text(encoding="utf-8"))
    jurisdictions = sorted(rows(data, "jurisdictions"),
                           key=lambda j: (j["type"] != "union", j["valid_to"] is not None, j["name"]))
    jidx = {j["code"]: i for i, j in enumerate(jurisdictions)}
    acts: list[list] = []
    for a in rows(data, "indian_central_acts"):
        number = re.search(r"(\d+)", a["act_number"] or "")
        acts.append([a["work_id"], jidx["IN-CENTRAL"], "corpus", a["doc_type"] or "act", int(a["act_id"][1:5]),
                     number[1] if number else "", a["title"], corpus_date(a), a["section_count"] or 0,
                     "verbatim", int(bool(a["is_repealed"])), a["category"] or "", "", ""])
    for a in rows(data, "indian_central_acts_supplement"):
        acts.append([a["work_id"], jidx["IN-CENTRAL"], a["source"], a["doc_type"], a["act_year"], a["act_number"],
                     a["title"], a["enactment_date"] or "", a["section_count"] or 0, a["text_status"], 0,
                     a["ministry"] or a["department"] or "", a["source_url"] or "", a["source_sha256"] or ""])
    for a in rows(data, "indian_state_acts"):
        source = "state" if a.get("source", "india_code_mirror") == "india_code_mirror" else a["source"]
        acts.append([a["work_id"], jidx[a["jurisdiction"]], source, a["doc_type"], a["act_year"], a["act_number"],
                     a["title"], a["enactment_date"] or "", a["section_count"] or 0, a["text_status"], 0,
                     a["department"] or "", a["source_url"] or "", a["source_sha256"] or ""])
    acts.sort(key=lambda a: (a[1], -(a[4] or 0), a[6]))
    widx = {a[0]: i for i, a in enumerate(acts)}
    act_ids = {a["act_id"]: widx[a["work_id"]] for a in rows(data, "indian_central_acts", ["act_id", "work_id"])}
    amendments = [[widx[r["amending_work_id"]],
                   widx.get(r["amended_work_id"], act_ids.get(r["amended_act_id"], -1)),
                   r["operation"], r["amended_citation"]]
                  for r in optional_rows(data, "state_act_amendments")]
    constitution = [[r["amendment_number"] or 0, r["amendment_year"], r["host_section"], r["operation"],
                     r["wef_date"] or ""] for r in optional_rows(data, "constitution_amendment_events")]
    regulator_rows = optional_rows(data, "regulator_instruments", [
        "regulator", "regulator_name", "gazette_date", "title", "instrument_type", "text_status", "source_sha256",
        "pdf_url", "source_url", "egazette_url"])
    regulators = sorted({(r["regulator"], r["regulator_name"]) for r in regulator_rows})
    ridx = {code: i for i, (code, _) in enumerate(regulators)}
    instruments = sorted([[ridx[r["regulator"]], r["gazette_date"] or "", r["title"] or "(untitled notification)",
                           r["instrument_type"], r["text_status"], r["pdf_url"], r["egazette_url"] or "",
                           r["source_url"]] for r in regulator_rows], key=lambda r: (r[0], r[1]), reverse=True)
    history = [[widx[r["work_id"]], r["section_key"], r["version_number"], r["valid_from"] or "",
                r["earliest_from"] or "", r["text_status"], r["change_summary"] or ""]
               for r in optional_rows(data, "work_section_versions", [
                   "work_id", "section_key", "version_number", "valid_from", "earliest_from", "text_status",
                   "change_summary"]) if r["work_id"] in widx and (r["version_number"] > 1)]
    commencements = [[widx[r["work_id"]], r["commencement_date"], r["provisions"][:300], r["territory"] or "",
                      r["listing_url"]]
                     for r in optional_rows(data, "commencement_notifications") if r["work_id"] in widx]
    missing = [[r["act_year"], r["act_number"]] for r in optional_rows(data, "central_act_index", [
        "act_year", "act_number", "status"]) if r["status"] == "missing"]
    texts = {}
    for t in rows(data, "subordinate_legislation_texts", ["source_sha256", "text_status", "language"]):
        texts[t["source_sha256"]] = t["text_status"]
    categories: list[str] = []
    cidx: dict[str, int] = {}
    subordinate = []
    for s in rows(data, "subordinate_legislation"):
        c = cidx.setdefault(s["category"], len(categories))
        if c == len(categories):
            categories.append(s["category"])
        subordinate.append([widx.get(s["parent_work_id"], -1), jidx[s["parent_jurisdiction"]], c,
                            s["issued_date"] or "", s["title"], s["source_sha256"] or "",
                            texts.get(s["source_sha256"], "no_document"), s["pdf_url"] or ""])
    subordinate.sort(key=lambda s: (s[1], s[0], s[3]), reverse=False)
    return {"version": manifest["version"], "built": manifest.get("generated_at") or manifest.get("timestamp", ""),
            "jurisdictions": [[j["code"], j["name"], j["type"], int(j["valid_to"] is not None)] for j in jurisdictions],
            "acts": acts, "categories": categories, "subordinate": subordinate, "amendments": amendments,
            "constitution": constitution, "regulators": [list(r) for r in regulators], "instruments": instruments,
            "history": history, "commencements": commencements, "missing": missing}


PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Open Laws India __VERSION__ — dataset viewer</title>
<style>
:root{--bg:#fafaf8;--panel:#fff;--ink:#1d1d1b;--muted:#6b6b66;--line:#e4e3de;--accent:#1f5fbf;--accent-soft:#e8effa;--chip:#f0efea;--ok:#2f7d4f;--warn:#a5641b;--bad:#b3362f}
@media (prefers-color-scheme:dark){:root{--bg:#16171a;--panel:#1e2024;--ink:#e9e8e4;--muted:#9a9a94;--line:#30323a;--accent:#7aa7ff;--accent-soft:#22314d;--chip:#2a2c32;--ok:#6cc08f;--warn:#e0a15a;--bad:#ee7a72}}
*{box-sizing:border-box}
body{margin:0;font:14px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif;background:var(--bg);color:var(--ink)}
header{display:flex;align-items:baseline;gap:16px;padding:14px 20px;border-bottom:1px solid var(--line);background:var(--panel);position:sticky;top:0;z-index:5}
header h1{font-size:17px;margin:0;font-weight:650}
header .meta{color:var(--muted);font-size:12.5px}
nav.tabs{display:flex;gap:4px;margin-left:auto}
nav.tabs button{border:1px solid var(--line);background:none;color:var(--ink);padding:6px 12px;border-radius:7px;cursor:pointer;font:inherit}
nav.tabs button.on{background:var(--accent-soft);border-color:var(--accent);color:var(--accent);font-weight:600}
main{display:grid;grid-template-columns:270px 1fr;min-height:calc(100vh - 54px)}
aside{border-right:1px solid var(--line);background:var(--panel);overflow:auto;max-height:calc(100vh - 54px);position:sticky;top:54px}
aside input{width:calc(100% - 24px);margin:12px;padding:7px 9px;border:1px solid var(--line);border-radius:7px;background:var(--bg);color:var(--ink);font:inherit}
aside h3{font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);margin:14px 14px 4px}
aside a{display:flex;justify-content:space-between;gap:8px;padding:5px 14px;color:var(--ink);text-decoration:none;cursor:pointer}
aside a:hover{background:var(--chip)}
aside a.on{background:var(--accent-soft);color:var(--accent);font-weight:600}
aside a .n{color:var(--muted);font-variant-numeric:tabular-nums;font-size:12.5px}
section.content{padding:16px 20px;min-width:0}
.filters{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:12px}
.filters input[type=search]{flex:1 1 260px;padding:8px 10px;border:1px solid var(--line);border-radius:7px;background:var(--panel);color:var(--ink);font:inherit}
.filters select{padding:7px 8px;border:1px solid var(--line);border-radius:7px;background:var(--panel);color:var(--ink);font:inherit}
.summary{color:var(--muted);margin:0 0 10px;font-size:13px}
.summary b{color:var(--ink)}
table{width:100%;border-collapse:collapse;background:var(--panel);border:1px solid var(--line)}
th,td{text-align:left;padding:7px 10px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:12px;color:var(--muted);font-weight:600;cursor:pointer;user-select:none;white-space:nowrap;background:var(--panel)}
th.sorted{color:var(--accent)}
td.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
tbody tr{cursor:pointer}
tbody tr:hover{background:var(--chip)}
.chip{display:inline-block;padding:1px 7px;border-radius:10px;background:var(--chip);font-size:11.5px;white-space:nowrap}
.st-verbatim,.st-extracted{color:var(--ok)}
.st-no_text_layer,.st-legacy_font{color:var(--warn)}
.st-no_document,.st-not_a_pdf,.st-extraction_failed{color:var(--bad)}
.rep{color:var(--bad);font-size:11.5px;margin-left:6px}
.pager{display:flex;gap:8px;align-items:center;justify-content:flex-end;margin:10px 0;color:var(--muted)}
.pager button{border:1px solid var(--line);background:var(--panel);color:var(--ink);padding:5px 10px;border-radius:6px;cursor:pointer;font:inherit}
.pager button:disabled{opacity:.4;cursor:default}
#detail{position:fixed;top:0;right:0;width:min(620px,100%);height:100vh;background:var(--panel);border-left:1px solid var(--line);box-shadow:-8px 0 24px rgba(0,0,0,.12);overflow:auto;padding:20px 22px;transform:translateX(105%);transition:transform .18s ease;z-index:10}
#detail.open{transform:none}
#detail h2{font-size:17px;margin:0 30px 6px 0}
#detail .close{position:absolute;top:14px;right:16px;border:none;background:none;font-size:22px;color:var(--muted);cursor:pointer}
dl{display:grid;grid-template-columns:150px 1fr;gap:5px 12px;margin:14px 0}
dt{color:var(--muted)}
dd{margin:0;word-break:break-word}
a.link{color:var(--accent)}
.sub{border-top:1px solid var(--line);padding:7px 0}
.sub .t{font-size:13px}
.sub .m{color:var(--muted);font-size:12px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin-bottom:16px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px}
.card .v{font-size:22px;font-weight:650;font-variant-numeric:tabular-nums}
.card .l{color:var(--muted);font-size:12.5px}
h2.sec{font-size:15px;margin:18px 0 8px}
.empty{padding:30px;text-align:center;color:var(--muted)}
@media (max-width:820px){main{grid-template-columns:1fr}aside{position:static;max-height:none}}
</style>
</head>
<body>
<header>
  <h1>Open Laws India</h1>
  <span class="meta" id="meta"></span>
  <nav class="tabs" id="tabs">
    <button data-tab="overview">Overview</button>
    <button data-tab="acts">Acts</button>
    <button data-tab="sub">Rules &amp; notifications</button>
    <button data-tab="reg">Regulators</button>
  </nav>
</header>
<main>
  <aside>
    <input type="search" id="jfilter" placeholder="Find a State or UT">
    <div id="jlist"></div>
  </aside>
  <section class="content" id="content"></section>
</main>
<div id="detail"><button class="close" id="close" aria-label="Close">×</button><div id="dbody"></div></div>
<script id="data" type="application/json">__DATA__</script>
<script>
const D = JSON.parse(document.getElementById('data').textContent);
const J = D.jurisdictions, A = D.acts, S = D.subordinate, C = D.categories;
const R = D.regulators, I = D.instruments, M = D.amendments, K = D.constitution;
const H = D.history || [], CM = D.commencements || [], MISSING = D.missing || [];
const byWork = (rows) => { const m = new Map(); rows.forEach(r => { if (!m.has(r[0])) m.set(r[0], []); m.get(r[0]).push(r); }); return m; };
const historyByAct = byWork(H), commencementsByAct = byWork(CM);
const TEXT_LABEL = {substituted:'new text printed', inserted:'section inserted', amended_not_reconstructed:'amended (see clauses)', omitted:'omitted', repealed:'repealed', consolidated:'reprint text'};
// instrument fields
const IR=0,ID8=1,IT=2,IK=3,IX=4,IP=5,IE=6,IU=7;
const amends = new Map(), amendedBy = new Map();
M.forEach(m => { if (!amends.has(m[0])) amends.set(m[0], []); amends.get(m[0]).push(m);
  if (m[1] >= 0) { if (!amendedBy.has(m[1])) amendedBy.set(m[1], []); amendedBy.get(m[1]).push(m); } });
const instTitleLower = I.map(x => x[IT].toLowerCase());
const instByR = R.map(() => 0); I.forEach(x => instByR[x[IR]]++);
// act fields
const ID=0,JI=1,SRC=2,TYPE=3,YEAR=4,NUM=5,TITLE=6,DATE=7,SECS=8,STATUS=9,REP=10,DEPT=11,URL=12,SHA=13;
// subordinate fields
const SW=0,SJ=1,SC=2,SD=3,ST=4,SS=5,SX=6,SU=7;
const PAGE = 100;
const fmt = n => n.toLocaleString('en-IN');
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const SOURCE_LABEL = {corpus:'Central corpus (verbatim)', india_code_mirror:'India Code mirror', prs:'PRS gazette copy', egazette:'Gazette of India', constitution:'Constitution', state:'India Code mirror', state_gazette:'State Gazette'};
const STATUS_LABEL = {verbatim:'verbatim text', extracted:'text extracted', no_text_layer:'scan, no text', legacy_font:'legacy font', no_document:'no document', not_a_pdf:'not a PDF', extraction_failed:'extraction failed'};
const TYPE_LABEL = {union:'Centre', state:'States', union_territory:'Union territories'};
const actTitleLower = A.map(a => (a[TITLE] + ' ' + a[ID] + ' ' + a[DEPT]).toLowerCase());
const subTitleLower = S.map(s => s[ST].toLowerCase());
const actsByJ = J.map(() => 0), subByJ = J.map(() => 0);
A.forEach(a => actsByJ[a[JI]]++); S.forEach(s => subByJ[s[SJ]]++);
const subByWork = new Map();
S.forEach((s, i) => { if (s[SW] >= 0) { if (!subByWork.has(s[SW])) subByWork.set(s[SW], []); subByWork.get(s[SW]).push(i); } });

let st = {tab:'overview', j:-1, r:-1, q:'', decade:'', type:'', status:'', source:'', cat:'', sort:'year', dir:-1, page:0};
function readHash(){ try { Object.assign(st, JSON.parse(decodeURIComponent(location.hash.slice(1)) || '{}')); } catch(e){} }
function writeHash(){ history.replaceState(null, '', '#' + encodeURIComponent(JSON.stringify(st))); }

function hfPdf(sha){ return `https://huggingface.co/datasets/kanoonhq/open-laws-pdfs/resolve/main/pdfs/${sha.slice(0,2)}/${sha}.pdf`; }
function gazettePdf(sha){ return `https://huggingface.co/datasets/kanoonhq/open-laws/resolve/main/pdfs/${sha}.pdf`; }
function mirrorPdf(sha){ return `https://archive.org/download/india-central-state-acts/pdfs-${sha.slice(0,2)}.zip/${sha}.pdf`; }

function sidebar(){
  const f = document.getElementById('jfilter').value.toLowerCase();
  if (st.tab === 'reg') {
    let h = `<a class="${st.r<0?'on':''}" data-r="-1"><span>All regulators</span><span class="n">${fmt(I.length)}</span></a><h3>Regulators</h3>`;
    R.forEach((r, i) => { if (r[1].toLowerCase().includes(f)) h += `<a class="${st.r===i?'on':''}" data-r="${i}"><span>${esc(r[1])}</span><span class="n">${fmt(instByR[i])}</span></a>`; });
    const el = document.getElementById('jlist'); el.innerHTML = h;
    el.querySelectorAll('a').forEach(a => a.onclick = () => { st.r = +a.dataset.r; st.page = 0; render(); });
    return;
  }
  const count = st.tab === 'sub' ? subByJ : actsByJ;
  const total = count.reduce((x, y) => x + y, 0);
  let h = `<a class="${st.j<0?'on':''}" data-j="-1"><span>All of India</span><span class="n">${fmt(total)}</span></a>`;
  for (const type of ['union','state','union_territory']) {
    for (const hist of [0, 1]) {
      const items = J.map((j, i) => [j, i]).filter(([j, i]) => j[2] === type && j[3] === hist && count[i] > 0 && j[1].toLowerCase().includes(f));
      if (!items.length) continue;
      h += `<h3>${TYPE_LABEL[type]}${hist ? ' (former)' : ''}</h3>`;
      for (const [j, i] of items) h += `<a class="${st.j===i?'on':''}" data-j="${i}"><span>${esc(j[1])}</span><span class="n">${fmt(count[i])}</span></a>`;
    }
  }
  const el = document.getElementById('jlist'); el.innerHTML = h;
  el.querySelectorAll('a').forEach(a => a.onclick = () => { st.j = +a.dataset.j; st.page = 0; render(); });
}

function options(values, cur, all, label = v => v){
  return `<option value="">${all}</option>` + values.map(v => `<option value="${esc(v)}" ${String(v)===String(cur)?'selected':''}>${esc(label(v))}</option>`).join('');
}
function uniq(arr){ return [...new Set(arr)].filter(v => v !== '' && v != null).sort(); }

function filteredActs(){
  const q = st.q.toLowerCase().trim();
  return A.map((a, i) => i).filter(i => { const a = A[i];
    return (st.j < 0 || a[JI] === st.j) && (!st.decade || Math.floor(a[YEAR] / 10) * 10 === +st.decade)
      && (!st.type || a[TYPE] === st.type) && (!st.status || a[STATUS] === st.status)
      && (!st.source || a[SRC] === st.source) && (!q || actTitleLower[i].includes(q)); });
}
function filteredSubs(){
  const q = st.q.toLowerCase().trim();
  return S.map((s, i) => i).filter(i => { const s = S[i];
    return (st.j < 0 || s[SJ] === st.j) && (!st.cat || C[s[SC]] === st.cat) && (!st.status || s[SX] === st.status)
      && (!st.decade || (s[SD] && Math.floor(+s[SD].slice(0, 4) / 10) * 10 === +st.decade)) && (!q || subTitleLower[i].includes(q)); });
}

function filteredInstruments(){
  const q = st.q.toLowerCase().trim();
  return I.map((x, i) => i).filter(i => { const x = I[i];
    return (st.r < 0 || x[IR] === st.r) && (!st.type || x[IK] === st.type) && (!st.status || x[IX] === st.status)
      && (!st.decade || (x[ID8] && Math.floor(+x[ID8].slice(0, 4) / 10) * 10 === +st.decade)) && (!q || instTitleLower[i].includes(q)); });
}
function renderRegulators(){
  const ids = filteredInstruments();
  const scope = st.r < 0 ? I : I.filter(x => x[IR] === st.r);
  const keys = {year: i => I[i][ID8], title: i => I[i][IT].toLowerCase(), reg: i => R[I[i][IR]][1]};
  ids.sort(sorter(keys[st.sort] || keys.year));
  const page = ids.slice(st.page * PAGE, (st.page + 1) * PAGE);
  const decades = uniq(scope.filter(x => x[ID8]).map(x => Math.floor(+x[ID8].slice(0, 4) / 10) * 10));
  let h = `<div class="filters"><input type="search" data-f="q" placeholder="Search regulations, rules and notifications" value="${esc(st.q)}">
    <select data-f="type">${options(uniq(scope.map(x => x[IK])), st.type, 'All kinds')}</select>
    <select data-f="decade">${options(decades, st.decade, 'All decades', d => d + 's')}</select>
    <select data-f="status">${options(uniq(scope.map(x => x[IX])), st.status, 'Any text status', v => STATUS_LABEL[v] || v)}</select></div>
    <p class="summary"><b>${fmt(ids.length)}</b> of ${fmt(scope.length)} instruments ${st.r < 0 ? 'the regulators' : esc(R[st.r][1])} published in the Gazette of India.</p>`;
  if (!ids.length) return h + `<div class="empty">Nothing matches these filters.</div>`;
  h += pager(ids.length) + `<table><thead><tr>${th('year','Gazette date')}${th('title','Title')}<th>Kind</th>${st.r<0?th('reg','Regulator'):''}<th>Text</th><th>Links</th></tr></thead><tbody>`;
  for (const i of page) { const x = I[i];
    h += `<tr><td class="num">${esc(x[ID8])}</td><td>${esc(x[IT])}</td><td><span class="chip">${esc(x[IK])}</span></td>${st.r<0?`<td>${esc(R[x[IR]][0].toUpperCase())}</td>`:''}
      <td class="st-${x[IX]}">${esc(STATUS_LABEL[x[IX]] || x[IX])}</td><td>${[link(x[IP], 'PDF'), link(x[IE], 'eGazette'), link(x[IU], 'Item')].filter(Boolean).join(' · ')}</td></tr>`; }
  return h + `</tbody></table>` + pager(ids.length);
}

function sorter(keyFn){ return (x, y) => { const a = keyFn(x), b = keyFn(y); return (a < b ? -1 : a > b ? 1 : 0) * st.dir; }; }
function pager(n){
  const pages = Math.max(1, Math.ceil(n / PAGE)); st.page = Math.min(st.page, pages - 1);
  return `<div class="pager"><span>${fmt(st.page * PAGE + (n ? 1 : 0))}–${fmt(Math.min(n, (st.page + 1) * PAGE))} of ${fmt(n)}</span>
    <button data-p="-1" ${st.page ? '' : 'disabled'}>‹ Prev</button><button data-p="1" ${st.page < pages - 1 ? '' : 'disabled'}>Next ›</button></div>`;
}
function wire(){
  const c = document.getElementById('content');
  c.querySelectorAll('[data-f]').forEach(el => el.oninput = () => { st[el.dataset.f] = el.value; st.page = 0; renderContent(); writeHash(); });
  c.querySelectorAll('.pager button').forEach(b => b.onclick = () => { st.page += +b.dataset.p; renderContent(); writeHash(); window.scrollTo(0, 0); });
  c.querySelectorAll('th[data-s]').forEach(th => th.onclick = () => { st.dir = st.sort === th.dataset.s ? -st.dir : 1; st.sort = th.dataset.s; renderContent(); writeHash(); });
  c.querySelectorAll('tr[data-a]').forEach(tr => tr.onclick = () => showAct(+tr.dataset.a));
  c.querySelectorAll('tr[data-s2]').forEach(tr => tr.onclick = () => showSub(+tr.dataset.s2));
  c.querySelectorAll('[data-goto]').forEach(el => el.onclick = () => { st.tab = el.dataset.goto; st.j = +el.dataset.j; st.page = 0; render(); });
}
function th(key, label, cls = ''){ return `<th data-s="${key}" class="${cls} ${st.sort===key?'sorted':''}">${label}${st.sort===key?(st.dir>0?' ↑':' ↓'):''}</th>`; }

function renderActs(){
  const ids = filteredActs();
  const scope = st.j < 0 ? A : A.filter(a => a[JI] === st.j);
  const keys = {year: i => A[i][YEAR] * 1e4 + (+A[i][NUM] || 0), title: i => A[i][TITLE].toLowerCase(), secs: i => A[i][SECS], jur: i => J[A[i][JI]][1]};
  ids.sort(sorter(keys[st.sort] || keys.year));
  const page = ids.slice(st.page * PAGE, (st.page + 1) * PAGE);
  const decades = uniq(scope.map(a => Math.floor(a[YEAR] / 10) * 10));
  let h = `<div class="filters"><input type="search" data-f="q" placeholder="Search titles, IDs, departments" value="${esc(st.q)}">
    <select data-f="decade">${options(decades, st.decade, 'All decades', d => d + 's')}</select>
    <select data-f="type">${options(uniq(scope.map(a => a[TYPE])), st.type, 'All types')}</select>
    <select data-f="source">${options(uniq(scope.map(a => a[SRC])), st.source, 'All sources', v => SOURCE_LABEL[v] || v)}</select>
    <select data-f="status">${options(uniq(scope.map(a => a[STATUS])), st.status, 'Any text status', v => STATUS_LABEL[v] || v)}</select></div>
    <p class="summary"><b>${fmt(ids.length)}</b> of ${fmt(scope.length)} in ${st.j < 0 ? 'all of India' : esc(J[st.j][1])}. Click a row for details, sources and its rules and notifications.</p>`;
  if (!ids.length) return h + `<div class="empty">Nothing matches these filters.</div>`;
  h += pager(ids.length) + `<table><thead><tr>${th('year','Year','num')}<th>No.</th>${th('title','Title')}${st.j<0?th('jur','Jurisdiction'):''}<th>Type</th><th>Source</th>${th('secs','Sections','num')}<th>Text</th><th>Rules etc.</th></tr></thead><tbody>`;
  for (const i of page) { const a = A[i];
    h += `<tr data-a="${i}"><td class="num">${a[YEAR] || ''}</td><td class="num">${esc(a[NUM])}</td><td>${esc(a[TITLE])}${a[REP]?'<span class="rep">repealed</span>':''}</td>${st.j<0?`<td>${esc(J[a[JI]][1])}</td>`:''}
      <td><span class="chip">${esc(a[TYPE])}</span></td><td><span class="chip">${esc(SOURCE_LABEL[a[SRC]] || a[SRC])}</span></td><td class="num">${fmt(a[SECS])}</td>
      <td class="st-${a[STATUS]}">${esc(STATUS_LABEL[a[STATUS]] || a[STATUS])}</td><td class="num">${fmt((subByWork.get(i) || []).length)}</td></tr>`; }
  return h + `</tbody></table>` + pager(ids.length);
}

function renderSubs(){
  const ids = filteredSubs();
  const scope = st.j < 0 ? S : S.filter(s => s[SJ] === st.j);
  const keys = {year: i => S[i][SD], title: i => S[i][ST].toLowerCase(), jur: i => J[S[i][SJ]][1], act: i => S[i][SW] >= 0 ? A[S[i][SW]][TITLE] : ''};
  ids.sort(sorter(keys[st.sort] || keys.year));
  const page = ids.slice(st.page * PAGE, (st.page + 1) * PAGE);
  const decades = uniq(scope.filter(s => s[SD]).map(s => Math.floor(+s[SD].slice(0, 4) / 10) * 10));
  let h = `<div class="filters"><input type="search" data-f="q" placeholder="Search rule and notification titles" value="${esc(st.q)}">
    <select data-f="cat">${options(uniq(scope.map(s => C[s[SC]])), st.cat, 'All categories')}</select>
    <select data-f="decade">${options(decades, st.decade, 'All decades', d => d + 's')}</select>
    <select data-f="status">${options(uniq(scope.map(s => s[SX])), st.status, 'Any text status', v => STATUS_LABEL[v] || v)}</select></div>
    <p class="summary"><b>${fmt(ids.length)}</b> of ${fmt(scope.length)} rules, notifications, orders and other subordinate legislation in ${st.j < 0 ? 'all of India' : esc(J[st.j][1])}.</p>`;
  if (!ids.length) return h + `<div class="empty">Nothing matches these filters.</div>`;
  h += pager(ids.length) + `<table><thead><tr>${th('year','Issued')}${th('title','Title')}<th>Category</th>${th('act','Made under')}${st.j<0?th('jur','Jurisdiction'):''}<th>Text</th></tr></thead><tbody>`;
  for (const i of page) { const s = S[i];
    h += `<tr data-s2="${i}"><td class="num">${esc(s[SD])}</td><td>${esc(s[ST])}</td><td><span class="chip">${esc(C[s[SC]])}</span></td>
      <td>${s[SW] >= 0 ? esc(A[s[SW]][TITLE]) : ''}</td>${st.j<0?`<td>${esc(J[s[SJ]][1])}</td>`:''}<td class="st-${s[SX]}">${esc(STATUS_LABEL[s[SX]] || s[SX])}</td></tr>`; }
  return h + `</tbody></table>` + pager(ids.length);
}

function renderOverview(){
  const sections = A.reduce((n, a) => n + a[SECS], 0);
  const withText = A.filter(a => a[STATUS] === 'verbatim' || a[STATUS] === 'extracted').length;
  let h = `<div class="grid">
    <div class="card"><div class="v">${fmt(A.filter(a => J[a[JI]][2] === 'union').length)}</div><div class="l">Central Acts, the Constitution and other Central works</div></div>
    <div class="card"><div class="v">${fmt(A.filter(a => J[a[JI]][2] !== 'union').length)}</div><div class="l">State and UT Acts</div></div>
    <div class="card"><div class="v">${fmt(S.length)}</div><div class="l">Rules, notifications and orders</div></div>
    <div class="card"><div class="v">${fmt(sections)}</div><div class="l">Section rows across all Acts</div></div>
    <div class="card"><div class="v">${fmt(I.length)}</div><div class="l">Regulators' gazetted instruments</div></div>
    <div class="card"><div class="v">${fmt(M.length)}</div><div class="l">State amendment and repeal links</div></div>
    <div class="card"><div class="v">${Math.round(100 * withText / A.length)}%</div><div class="l">Acts with usable text</div></div></div>
    <h2 class="sec">By jurisdiction</h2>
    <table><thead><tr><th>Jurisdiction</th><th>Kind</th><th class="num">Acts</th><th class="num">Sections</th><th class="num">With text</th><th class="num">Rules etc.</th><th class="num">Years</th></tr></thead><tbody>`;
  J.forEach((j, i) => {
    const acts = A.filter(a => a[JI] === i); if (!acts.length && !subByJ[i]) return;
    const years = acts.map(a => a[YEAR]).filter(y => y >= 1700);
    const text = acts.filter(a => a[STATUS] === 'verbatim' || a[STATUS] === 'extracted').length;
    h += `<tr><td><a class="link" data-goto="acts" data-j="${i}">${esc(j[1])}</a></td><td>${esc(TYPE_LABEL[j[2]] || j[2])}${j[3]?' (former)':''}</td>
      <td class="num"><a class="link" data-goto="acts" data-j="${i}">${fmt(acts.length)}</a></td><td class="num">${fmt(acts.reduce((n, a) => n + a[SECS], 0))}</td>
      <td class="num">${acts.length ? Math.round(100 * text / acts.length) + '%' : ''}</td>
      <td class="num">${subByJ[i] ? `<a class="link" data-goto="sub" data-j="${i}">${fmt(subByJ[i])}</a>` : ''}</td>
      <td class="num">${years.length ? Math.min(...years) + '–' + Math.max(...years) : ''}</td></tr>`;
  });
  if (MISSING.length) {
    const years = new Map(); MISSING.forEach(([y, n]) => { if (!years.has(y)) years.set(y, []); years.get(y).push(n); });
    h += `</tbody></table><h2 class="sec">Acts of Parliament not yet in the dataset (${fmt(MISSING.length)})</h2><p class="summary">Numbers missing below the highest Act number held for each year (from 1950). None of the sources this project can crawl has them.</p><table><thead><tr><th>Year</th><th>Act numbers missing</th></tr></thead><tbody>`;
    for (const [y, ns] of [...years.entries()].sort((x, y) => y[0] - x[0])) h += `<tr><td class="num">${y}</td><td>${ns.join(', ')}</td></tr>`;
  }
  h += `</tbody></table><h2 class="sec">Central works by source</h2><table><thead><tr><th>Source</th><th class="num">Works</th><th class="num">Sections</th></tr></thead><tbody>`;
  for (const src of uniq(A.filter(a => J[a[JI]][2] === 'union').map(a => a[SRC]))) {
    const acts = A.filter(a => a[SRC] === src && J[a[JI]][2] === 'union');
    h += `<tr><td>${esc(SOURCE_LABEL[src] || src)}</td><td class="num">${fmt(acts.length)}</td><td class="num">${fmt(acts.reduce((n, a) => n + a[SECS], 0))}</td></tr>`;
  }
  return h + `</tbody></table>`;
}

const hasPdf = (sha, status) => sha && status !== 'not_a_pdf' && status !== 'no_document';
function link(href, label){ return href ? `<a class="link" href="${esc(href)}" target="_blank" rel="noopener">${esc(label)}</a>` : ''; }
function showAct(i){
  const a = A[i], subs = (subByWork.get(i) || []);
  let pdfs = [];
  if (hasPdf(a[SHA], a[STATUS])) {
    if (a[SRC] === 'prs' || a[SRC] === 'constitution') pdfs.push(link(gazettePdf(a[SHA]), 'PDF (Hub)'));
    else if (a[SRC] === 'egazette' || a[SRC] === 'state_gazette') pdfs.push(link(a[URL], 'Gazette item (archive.org)'));
    else pdfs.push(link(hfPdf(a[SHA]), 'PDF (Hub backup)'), link(mirrorPdf(a[SHA]), 'PDF (archive.org mirror)'));
  }
  let h = `<h2>${esc(a[TITLE])}</h2><div class="m">${esc(J[a[JI]][1])}${a[REP]?' · <span class="rep">repealed</span>':''}</div><dl>
    <dt>Work ID</dt><dd><code>${esc(a[ID])}</code></dd><dt>Year / number</dt><dd>${a[YEAR] || ''}${a[NUM] ? ' / No. ' + esc(a[NUM]) : ''}</dd>
    <dt>Type</dt><dd>${esc(a[TYPE])}</dd><dt>Date</dt><dd>${esc(a[DATE]) || '—'}</dd>
    <dt>Department</dt><dd>${esc(a[DEPT]) || '—'}</dd><dt>Source</dt><dd>${esc(SOURCE_LABEL[a[SRC]] || a[SRC])}</dd>
    <dt>Text</dt><dd class="st-${a[STATUS]}">${esc(STATUS_LABEL[a[STATUS]] || a[STATUS])}</dd><dt>Sections</dt><dd>${fmt(a[SECS])}</dd>
    <dt>Links</dt><dd>${[link(a[URL], 'Source page'), ...pdfs].filter(Boolean).join(' · ') || '—'}</dd></dl>`;
  const mine = amends.get(i) || [], theirs = amendedBy.get(i) || [];
  if (mine.length) { h += `<h2 class="sec">Amends</h2>`;
    for (const m of mine) h += `<div class="sub"><div class="t">${m[1] >= 0 ? `<a class="link" data-act="${m[1]}">${esc(A[m[1]][TITLE])}</a>` : esc(m[3])}</div><div class="m">${esc(m[2])}${m[1] < 0 ? ' · not in the dataset' : ''}</div></div>`; }
  if (theirs.length) { h += `<h2 class="sec">Amended or repealed by (${fmt(theirs.length)})</h2>`;
    for (const m of theirs.slice().sort((x, y) => A[y[0]][YEAR] - A[x[0]][YEAR])) h += `<div class="sub"><div class="t"><a class="link" data-act="${m[0]}">${esc(A[m[0]][TITLE])}</a></div><div class="m">${esc(m[2])} · ${esc(A[m[0]][DATE]) || A[m[0]][YEAR]}</div></div>`; }
  const cm = commencementsByAct.get(i) || [];
  if (cm.length) { h += `<h2 class="sec">Commencement notifications (${fmt(cm.length)})</h2>`;
    for (const c of cm.slice().sort((x, y) => x[1] < y[1] ? -1 : 1)) h += `<div class="sub"><div class="t">In force from ${esc(c[1])}${c[3] ? ' in ' + esc(c[3]) : ''}</div><div class="m">${esc(c[2])} · ${link(c[4], 'Gazette')}</div></div>`; }
  const hist = historyByAct.get(i) || [];
  if (hist.length) { h += `<h2 class="sec">Section history (${fmt(hist.length)} changes)</h2><p class="summary">Dated changes to sections, from the amending Acts in this dataset. A blank date means the change came into force by a notification not in the dataset; it cannot predate the date shown as "not before".</p>`;
    for (const v of hist.slice().sort((x, y) => (x[3] || x[4]) < (y[3] || y[4]) ? 1 : -1).slice(0, 300)) h += `<div class="sub"><div class="t">Section ${esc(v[1])} · version ${v[2]}</div><div class="m">${v[3] ? 'from ' + esc(v[3]) : 'not before ' + esc(v[4] || '?')} · ${esc(TEXT_LABEL[v[5]] || v[5])} · ${esc(v[6])}</div></div>`;
    if (hist.length > 300) h += `<p class="summary">Latest 300 shown.</p>`; }
  if (a[TYPE] === 'constitution' && K.length) {
    const byN = new Map(); K.forEach(k => { if (!byN.has(k[0])) byN.set(k[0], []); byN.get(k[0]).push(k); });
    h += `<h2 class="sec">Amendment history (${fmt(byN.size)} amendments, ${fmt(K.length)} footnotes)</h2>`;
    for (const [n, ks] of [...byN.entries()].sort((x, y) => y[0] - x[0])) {
      const arts = uniq(ks.map(k => k[2])).join(', ');
      h += `<div class="sub"><div class="t">${n ? 'Amendment ' + n : 'Unnumbered'} (${ks[0][1]})</div><div class="m">${ks.length} change(s) · articles ${esc(arts)}${ks[0][4] ? ' · w.e.f. ' + esc(ks[0][4]) : ''}</div></div>`; }
  }
  h += `<h2 class="sec">Rules, notifications and orders (${fmt(subs.length)})</h2>`;
  if (!subs.length) h += `<p class="summary">None catalogued under this Act.</p>`;
  for (const k of subs.slice().sort((x, y) => (S[y][SD] > S[x][SD]) - (S[y][SD] < S[x][SD])).slice(0, 500)) { const s = S[k];
    h += `<div class="sub"><div class="t">${esc(s[ST])}</div><div class="m">${esc(C[s[SC]])} · ${esc(s[SD]) || 'undated'} · <span class="st-${s[SX]}">${esc(STATUS_LABEL[s[SX]] || s[SX])}</span>
      ${hasPdf(s[SS], s[SX]) ? ' · ' + link(hfPdf(s[SS]), 'PDF') : ''}${s[SU] ? ' · ' + link(s[SU], 'India Code') : ''}</div></div>`; }
  if (subs.length > 500) h += `<p class="summary">First 500 shown; filter in the Rules &amp; notifications tab for the rest.</p>`;
  openDetail(h);
  document.querySelectorAll('#dbody [data-act]').forEach(el => el.onclick = () => showAct(+el.dataset.act));
}
function showSub(k){
  const s = S[k];
  let h = `<h2>${esc(s[ST])}</h2><div class="m">${esc(J[s[SJ]][1])}</div><dl>
    <dt>Category</dt><dd>${esc(C[s[SC]])}</dd><dt>Issued</dt><dd>${esc(s[SD]) || '—'}</dd>
    <dt>Made under</dt><dd>${s[SW] >= 0 ? `<a class="link" id="parent">${esc(A[s[SW]][TITLE])}</a>` : '—'}</dd>
    <dt>Text</dt><dd class="st-${s[SX]}">${esc(STATUS_LABEL[s[SX]] || s[SX])}</dd>
    <dt>Links</dt><dd>${[hasPdf(s[SS], s[SX]) ? link(hfPdf(s[SS]), 'PDF (Hub backup)') : '', hasPdf(s[SS], s[SX]) ? link(mirrorPdf(s[SS]), 'PDF (archive.org mirror)') : '', link(s[SU], 'India Code')].filter(Boolean).join(' · ') || '—'}</dd></dl>`;
  openDetail(h);
  const p = document.getElementById('parent'); if (p) p.onclick = () => showAct(s[SW]);
}
function openDetail(h){ document.getElementById('dbody').innerHTML = h; document.getElementById('detail').classList.add('open'); }
document.getElementById('close').onclick = () => document.getElementById('detail').classList.remove('open');
document.addEventListener('keydown', e => { if (e.key === 'Escape') document.getElementById('detail').classList.remove('open'); });

function renderContent(){
  const c = document.getElementById('content');
  c.innerHTML = st.tab === 'acts' ? renderActs() : st.tab === 'sub' ? renderSubs() : st.tab === 'reg' ? renderRegulators() : renderOverview();
  wire();
}
function render(){
  document.querySelectorAll('#tabs button').forEach(b => b.classList.toggle('on', b.dataset.tab === st.tab));
  sidebar(); renderContent(); writeHash();
}
document.querySelectorAll('#tabs button').forEach(b => b.onclick = () => {
  if (st.tab !== b.dataset.tab) Object.assign(st, {tab: b.dataset.tab, r:-1, q:'', decade:'', type:'', status:'', source:'', cat:'', sort:'year', dir:-1, page:0});
  render(); });
document.getElementById('jfilter').oninput = sidebar;
document.getElementById('meta').textContent = `${D.version} · ${fmt(A.length)} Acts and works · ${fmt(S.length)} rules and notifications · ${fmt(I.length)} regulator instruments · ${fmt(J.length)} jurisdictions`;
window.addEventListener('hashchange', () => { readHash(); render(); });
readHash(); render();
</script>
</body>
</html>
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--output", type=Path, default=ROOT / "viewer" / "index.html")
    args = parser.parse_args(argv)
    data = dataset(args.data_dir)
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(PAGE.replace("__VERSION__", data["version"]).replace("__DATA__", payload), encoding="utf-8")
    print(f"{args.output}: {len(data['acts']):,} Acts and works, {len(data['subordinate']):,} subordinate items, "
          f"{args.output.stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
