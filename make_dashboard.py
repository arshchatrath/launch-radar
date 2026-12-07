"""Launch Radar, step 6: one-page HTML funnel dashboard, rebuilt from the CSVs every run.

Input:  projects_raw.csv, projects_dropped.csv, leads_enriched.csv, leads.csv
Output: dashboard.html (self-contained, no scripts, opens offline)
"""
import collections, csv, datetime as dt, html


def load(name):
    return list(csv.DictReader(open(name, encoding="utf-8")))


def by_state(rows):
    c = collections.Counter(r["state"] for r in rows)
    return f"KA {c['Karnataka']} · WB {c['West Bengal']}"


def esc(v):
    return html.escape(str(v))


def rera_link(r):
    """KA RERA has no per-project URL (detail pages are POST-only), so a tiny form re-runs its public search."""
    if r["state"] != "Karnataka":
        return f'<a href="{esc(r["source_url"])}" target="_blank" rel="noopener">RERA</a>'
    hidden = "".join(f'<input type="hidden" name="{k}" value="{esc(v)}">' for k, v in
                     {"project": "", "firm": "", "appNo": "", "regNo": r["reg_no"], "district": "0", "subdistrict": "0"}.items())
    return (f'<form method="post" action="https://rera.karnataka.gov.in/projectViewDetails" target="_blank">'
            f'{hidden}<button type="submit">RERA</button></form>')


raw, dropped, enriched, leads = load("projects_raw.csv"), load("projects_dropped.csv"), load("leads_enriched.csv"), load("leads.csv")
stages = [
    ("Registered on RERA, last 60 days", raw),
    ("Passed the filters", enriched),
    ("Developer website found", [r for r in enriched if r["website"]]),
    ("Website readable", [r for r in enriched if r["site_status"] == "ok"]),
    ("Public business contact found", [r for r in enriched if r["contact"]]),
    ("Email draft written (one per inbox)", leads),
]
top = len(raw)
funnel = []
for i, (label, rows) in enumerate(stages):
    pct_prev = "" if i == 0 else f"{len(rows) / max(1, len(stages[i - 1][1])):.0%} of previous"
    funnel.append(f"""<li><div class="lbl"><span>{esc(label)}</span><span class="sub">{by_state(rows)}{' · ' + pct_prev if pct_prev else ''}</span></div>
<div class="bar"><i style="width:{max(1.5, 100 * len(rows) / top):.1f}%"></i><b>{len(rows)}</b></div></li>""")

drops = collections.Counter(r["drop_reason"] for r in dropped)
drop_rows = [(k.replace("_", " "), v, "filter") for k, v in drops.most_common()]
drop_rows += [("no developer website found", sum(not r["website"] for r in enriched), "enrichment"),
              ("website not readable (down, blocked, bad certificate)",
               sum(bool(r["website"]) and r["site_status"] != "ok" for r in enriched), "enrichment"),
              ("no public business contact on site",
               sum(r["site_status"] == "ok" and not r["contact"] for r in enriched), "enrichment")]
drop_html = "".join(f"<tr><td>{esc(a)}</td><td class=n>{b}</td><td>{c}</td></tr>" for a, b, c in drop_rows)

scores = collections.Counter(int(r["score"]) for r in leads)
smax = max(scores.values() or [1])
score_html = "".join(f'<li><span>{s}</span><div class="bar small"><i style="width:{100 * n / smax:.0f}%"></i><b>{n}</b></div></li>'
                     for s, n in sorted(scores.items(), reverse=True))
vis = collections.Counter(r["visuals"] for r in enriched if r["site_status"] == "ok")
vis_html = " · ".join(f"{k} {vis[k]}" for k in ("none", "weak", "strong", "unknown"))

lead_html = "".join(
    f"<tr><td class=n>{esc(r['rank'])}</td><td class=n><strong>{esc(r['score'])}</strong></td>"
    f"<td>{esc(r['project_name'].strip())}{' + ' + esc(r['also_projects']) if r['also_projects'] else ''}"
    f"<div class=sub>{esc(r['promoter'])}</div></td>"
    f"<td>{esc(r['district'])}, {'KA' if r['state'] == 'Karnataka' else 'WB'}</td>"
    f"<td class=n>{esc(r['units'])}</td><td>{esc(r['visuals'])}</td><td>{esc(r['contact_type'])}</td>"
    f"<td class=sub>{esc(r['reason'])}</td><td>{rera_link(r)}</td></tr>" for r in leads[:15])

page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Launch Radar: funnel, {dt.date.today():%d %b %Y}</title>
<style>
:root{{--bg:#f6f7f5;--card:#fff;--ink:#16201c;--mute:#5b6660;--line:#dfe3df;--acc:#0f766e;--acc2:#99d5cc}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}}
main{{max-width:1080px;margin:0 auto;padding:32px 20px 48px}}
h1{{font-size:26px;margin:0 0 4px}}h2{{font-size:17px;margin:0 0 14px}}
.lede{{color:var(--mute);margin:0 0 24px}}
.kpis{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:16px}}
.kpi,.card{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px 18px}}
.kpi b{{display:block;font-size:28px;font-variant-numeric:tabular-nums}}.kpi span{{color:var(--mute);font-size:13px}}
.card{{margin-bottom:16px}}.grid2{{display:grid;grid-template-columns:3fr 2fr;gap:16px}}
ol.funnel,ul.scores{{list-style:none;margin:0;padding:0}}
ol.funnel li{{display:grid;grid-template-columns:260px 1fr;gap:14px;align-items:center;padding:7px 0;border-top:1px solid var(--line)}}
ol.funnel li:first-child{{border-top:0}}.lbl{{display:flex;flex-direction:column}}
.sub{{color:var(--mute);font-size:12.5px}}
.bar{{position:relative;height:26px;background:#eef1ee;border-radius:5px}}.bar i{{position:absolute;inset:0 auto 0 0;background:var(--acc);border-radius:5px}}
.bar b{{position:absolute;left:8px;top:3px;color:#fff;font-variant-numeric:tabular-nums;mix-blend-mode:normal;text-shadow:0 0 3px rgba(0,0,0,.35)}}
.bar.small{{height:18px}}.bar.small i{{background:var(--acc2)}}.bar.small b{{top:0;color:var(--ink);text-shadow:none;font-size:13px}}
ul.scores li{{display:grid;grid-template-columns:28px 1fr;gap:8px;align-items:center;margin:5px 0}}
table{{width:100%;border-collapse:collapse;font-size:14px}}th,td{{text-align:left;padding:8px 8px;border-top:1px solid var(--line);vertical-align:top}}
th{{color:var(--mute);font-weight:600;font-size:12.5px;border-top:0}}td.n,th.n{{text-align:right;font-variant-numeric:tabular-nums}}
.wide{{overflow-x:auto}}form{{margin:0}}button,td a{{font:inherit;font-size:12.5px;color:var(--acc);background:none;border:1px solid var(--acc2);border-radius:5px;padding:2px 8px;cursor:pointer;text-decoration:none}}footer{{color:var(--mute);font-size:12.5px;margin-top:8px}}
@media (max-width:760px){{.kpis{{grid-template-columns:1fr 1fr}}.grid2{{grid-template-columns:1fr}}ol.funnel li{{grid-template-columns:1fr}}}}
</style></head><body><main>
<h1>Launch Radar: new RERA projects to Silicon Bricks leads</h1>
<p class="lede">Karnataka and West Bengal RERA, projects registered in the last 60 days. Run on {dt.date.today():%d %b %Y}. Drafts only: no email has been sent.</p>
<section class="kpis" aria-label="Headline numbers">
<div class="kpi"><b>{len(raw)}</b><span>new registrations read</span></div>
<div class="kpi"><b>{len(enriched)}</b><span>passed the filters</span></div>
<div class="kpi"><b>{len(leads)}</b><span>email drafts (one per inbox)</span></div>
<div class="kpi"><b>{sum(int(r['score']) >= 8 for r in leads)}</b><span>top score (8 of 8)</span></div>
</section>
<section class="card"><h2>Funnel</h2><ol class="funnel">{''.join(funnel)}</ol></section>
<div class="grid2">
<section class="card"><h2>Where projects dropped out</h2><table><thead><tr><th>Reason</th><th class=n>Projects</th><th>Stage</th></tr></thead><tbody>{drop_html}</tbody></table></section>
<section class="card"><h2>Lead scores</h2><ul class="scores">{score_html}</ul>
<p class="sub">+3 registered under 30 days ago · +2 no walkthrough · +2 over 100 units · +1 only static images. Visuals on readable sites: {vis_html}.</p></section>
</div>
<section class="card"><h2>Top {min(15, len(leads))} leads</h2><div class="wide"><table>
<thead><tr><th class=n>#</th><th class=n>Score</th><th>Project and developer</th><th>District</th><th class=n>Units</th><th>Visuals</th><th>Contact</th><th>Why</th><th>Source</th></tr></thead>
<tbody>{lead_html}</tbody></table></div></section>
<footer>Sources: rera.karnataka.gov.in, rera.wb.gov.in, developers' own websites (robots.txt respected). Full data: <a href="leads.csv">leads.csv</a>, <a href="drafts.md">drafts.md</a>, <a href="https://github.com/arshchatrath/launch-radar">code on GitHub</a>.</footer>
</main></body></html>"""
open("dashboard.html", "w", encoding="utf-8").write(page)
print(f"dashboard.html written: {len(raw)} -> {len(enriched)} -> {len(leads)} leads")
