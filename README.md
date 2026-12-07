# Launch Radar

Finds real-estate projects that registered with Karnataka and West Bengal RERA in the last 60 days,
keeps the ones big enough to need 3D visuals, and drafts a one-ask email offering Silicon Bricks'
free first 3D render. Python 3.10+ standard library only (the `anthropic` package is optional, for openers).
**It never sends email.**

```powershell
python fetch_projects.py 60     # 1. RERA -> projects_raw.csv        (fetch_log.txt)
python filter_projects.py       # 2. rules -> projects_filtered.csv  (filter_log.txt, projects_dropped.csv)
python enrich_leads.py          # 3. site, visuals, contact -> leads_enriched.csv (enrich_log.txt)
python score_leads.py           # 4+5. score, reason, opener -> leads.csv, drafts.md
python make_dashboard.py        # 6. dashboard.html
python check_email_dns.py yourdomain.com   # 7. SPF / DKIM / DMARC check
```

- Pages are cached in `cache/`; re-runs only fetch what is new or failed.
- No CAPTCHA is ever bypassed: the RERA fetch stops and logs if one appears. Developer sites: robots.txt respected.
- `websites_found.csv`: developer sites found by web search where RERA listed none (with how each was found).
- Openers come from Claude (`claude-opus-5-5`) when Anthropic credentials are set (`ant auth login` or
  `ANTHROPIC_API_KEY`); otherwise a plain fact-based line, labelled `template` in leads.csv.
- `brands.csv`: promoter -> the brand that owns the website and contact (e.g. M.S. Ramaiah -> Godrej Properties),
  so the greeting matches the inbox. Projects sharing one contact get one combined draft.
- Contacts: role emails only on the developer's own domain, and only if that domain has a mail server (MX check);
  phones normalised to +91. Visuals are only called "strong" from a project page, not a homepage video.
- Filters: projects whose RERA page lists neither towers nor units are dropped as `size_not_listed`.
  West Bengal RERA lists no tower count, so WB projects are judged on 50+ units only.
- Dashboard "RERA" buttons: WB links straight to the project page; Karnataka has no per-project URL,
  so the button re-runs RERA's public search for that registration number.
- Every script runs a small built-in self-check before doing anything.
