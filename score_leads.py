"""Launch Radar, steps 4+5: transparent score, one-line reason, AI opener + fixed email template.

Input:  leads_enriched.csv
Output: leads.csv (ranked), drafts.md (emails to review by hand). NOTHING IS EVER SENT.
Opener: written by Claude (claude-opus-5-5) when Anthropic credentials are set
        (`ant auth login` or ANTHROPIC_API_KEY); otherwise a plain fact-based template, labelled as such.
"""
import csv, datetime as dt, re

TODAY = dt.date.today()
SENDER = "[Your name]"  # fill in before sending by hand
TEMPLATE = """Hi {team} team,

{opener}

Silicon Bricks turns building drawings into accurate 3D models and renders. Buyers decide faster when they can see the home before a wall is up.

Send us one set of drawings for {project} and we will return your first 3D render by tomorrow, free.

Would you like to try it?

{sender}
Silicon Bricks"""


def num(v):
    return int(v) if str(v).strip().isdigit() else 0


def score(r):
    """Returns (points, reason). +3 registered <30 days, +2 no walkthrough, +2 >100 units,
    +1 weak OR no visuals (so a project with nothing never ranks below one with a few images)."""
    pts, why = 0, []
    age = (TODAY - dt.date.fromisoformat(r["reg_date"])).days
    if age < 30:
        pts += 3
        why.append(f"registered {age} days ago (+3)")
    if r["visuals"] in ("none", "weak"):
        pts += 2
        why.append("no walkthrough on site (+2)")
    if num(r["units"]) > 100:
        pts += 2
        why.append(f"{num(r['units'])} units (+2)")
    if r["visuals"] in ("none", "weak"):
        pts += 1
        why.append("only static images (+1)" if r["visuals"] == "weak" else "no renders at all (+1)")
    if r["visuals"] == "unknown":
        why.append("visuals not checkable (JS site), no points")
    elif r["visuals"] == "strong":
        why.append("already has walkthrough/video, no points")
    return pts, "; ".join(why) or "no scoring signals"


def fact(r):
    detail = ", ".join(x for x in (f"{num(r['units'])} units" if num(r["units"]) else "",
                                   f"{num(r['towers'])} towers" if num(r["towers"]) else "", r["district"]) if x)
    return (f"{title(r['project_name'])} ({detail}) was registered on {r['state']} RERA on "
            f"{dt.date.fromisoformat(r['reg_date']):%d %b %Y}")


def template_opener(r):
    return f"I saw {fact(r)}. Congratulations on the launch."


_client = None
_ai_ok = True


def ai_opener(r):
    """One sentence from one specific fact. Falls back to the template on any problem (no creds, refusal, bad output)."""
    global _client, _ai_ok
    if not _ai_ok:
        return template_opener(r), "template (no Claude access)"
    try:
        import anthropic
        _client = _client or anthropic.Anthropic()
        resp = _client.beta.messages.create(
            model="claude-opus-5-5",
            max_tokens=1024,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": "low"},
            system="You write the first line of a short B2B cold email. Output exactly one sentence, at most 25 "
                   "words, plain text. Use only the fact given; do not invent anything, no flattery, no questions.",
            messages=[{"role": "user", "content": f"Fact: {fact(r)}. Write the opening line to the developer "
                                                  f"({r['promoter']}) that mentions this fact."}],
        )
        if resp.stop_reason == "refusal":
            return template_opener(r), "template (model declined)"
        text = " ".join(b.text for b in resp.content if b.type == "text").strip().strip('"')
        if not text or "\n" in text or len(text.split()) > 30:
            return template_opener(r), "template (model output rejected)"
        return text, "claude-opus-5-5"
    except Exception as e:  # no credentials, network, API error: use the template for the rest of the run
        print(f"Claude not available ({type(e).__name__}: {e}); using template openers.")
        _ai_ok = False
        return template_opener(r), "template (no Claude access)"


BRANDS = {}
SMALL = {"and", "of", "the", "&"}
ACRONYM_OK = {"SRI", "SAI", "AND", "THE"}  # short all-caps words that are real words, not acronyms


def team_name(promoter):
    """Who the email greets: the brand that owns the contact (brands.csv), else the cleaned legal name."""
    if promoter in BRANDS:
        return BRANDS[promoter]
    name = re.sub(r"^m/?s\.?\s*", "", promoter, flags=re.I)
    name = re.split(r"\s+(?:and|&)\s+(?=.*\b(?:ltd|limited|llp)\b)", name, maxsplit=1, flags=re.I)[0]  # two entities: keep the first
    name = re.sub(r"\s*\b(pvt\.?|private)?\s*(ltd\.?|limited|llp)\.?\s*$", "", name, flags=re.I).strip()
    return " ".join(w.lower() if w.lower() in SMALL and i else
                    w if len(w) <= 3 and w.isupper() and w not in ACRONYM_OK else w.capitalize()
                    for i, w in enumerate(name.split()))


def email(r):
    return TEMPLATE.format(team=team_name(r["promoter"]), opener=r["opener"], project=r["project_label"], sender=SENDER)


ROMAN = {"II", "III", "IV", "VI", "VII", "VIII", "IX"}


def title(name):  # "PHASE II" -> "Phase II", not .title()'s "Phase Ii"
    return re.sub(r"[A-Za-z]+", lambda m: m[0].upper() if m[0].upper() in ROMAN else m[0], name.strip().title())


def selfcheck():
    global TODAY
    saved, TODAY = TODAY, dt.date(2026, 12, 6)
    base = {"reg_date": "2026-12-01", "visuals": "weak", "visuals_evidence": "gallery", "units": "803"}
    assert score(base)[0] == 3 + 2 + 2 + 1
    assert score({**base, "reg_date": "2026-11-06", "visuals": "strong", "units": "100"})[0] == 0  # 30 days, not <30
    assert score({**base, "visuals": "unknown", "units": "50"})[0] == 3
    fixed = TEMPLATE.format(team="", opener="", project="", sender="")
    assert len(fixed.split()) < 80, len(fixed.split())
    assert fixed.count("?") == 1  # exactly one ask
    assert score({**base, "visuals": "none"})[0] == score(base)[0]  # nothing at all ranks with weak, never below
    assert team_name("M/s PSR BUILDERS AND DEVELOPERS") == "PSR Builders and Developers"
    assert team_name("SRI SAI NANDANA BUILDERS") == "Sri Sai Nandana Builders"
    assert team_name("PS GROUP REALTY PVT LTD") == "PS Group Realty"
    assert title("CANDEUR ICON PHASE II") == "Candeur Icon Phase II"
    assert team_name("ALPHA HOMES PRIVATE LIMITED and BETA BUILD PRIVATE LTD") == "Alpha Homes"
    TODAY = saved


if __name__ == "__main__":
    selfcheck()
    BRANDS.update({b["promoter"]: b["brand"] for b in csv.DictReader(open("brands.csv", encoding="utf-8"))})
    rows = list(csv.DictReader(open("leads_enriched.csv", encoding="utf-8")))
    no_contact = [r for r in rows if not r["contact"]]
    leads = [r for r in rows if r["contact"]]
    for r in leads:
        r["score"], r["reason"] = score(r)
    leads.sort(key=lambda r: (-r["score"], -num(r["units"])))
    # One email per inbox: projects sharing a contact merge into the best-ranked one.
    n_projects = len(leads)
    merged, by_contact = [], {}
    for r in leads:
        first = by_contact.get(r["contact"])
        if first:
            first["also_projects"] = "; ".join(filter(None, [first.get("also_projects"), r["project_name"].strip()]))
        else:
            by_contact[r["contact"]] = r
            merged.append(r)
    leads = merged
    for r in leads:
        names = [r["project_name"].strip()] + [p for p in r.get("also_projects", "").split("; ") if p]
        r["project_label"] = " and ".join(title(n) for n in names)
        r["greeting_name"] = team_name(r["promoter"])
    for i, r in enumerate(leads, 1):
        r["rank"] = i
        r["opener"], r["opener_source"] = ai_opener(r)

    cols = ["rank", "score", "reason", "project_name", "promoter", "state", "district", "reg_no", "reg_date",
            "project_type", "towers", "units", "website", "website_source", "project_page", "visuals",
            "visuals_evidence", "contact", "contact_type", "greeting_name", "also_projects", "opener", "opener_source",
            "source_url"]
    with open("leads.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(leads)

    out = [f"# Launch Radar: email drafts ({TODAY:%d %b %Y})", "",
           "**Drafts only. Nothing here has been sent.** Check each one, fill in your name, send by hand.", "",
           f"{len(leads)} drafts covering {n_projects} "
           f"projects (projects sharing one inbox get one email); {len(no_contact)} dropped for no contact.", ""]
    for r in leads:
        out += [f"## {r['rank']}. {r['project_label']} (score {r['score']})", "",
                f"- **Why:** {r['reason']}",
                f"- **To:** {r['contact']} ({r['contact_type']}) | {r['promoter']}",
                f"- **Project:** {r['district']}, {r['state']} | RERA {r['reg_no']} | "
                f"{r['project_page'] or r['website']}",
                f"- **Opener by:** {r['opener_source']}", "",
                f"**Subject:** Free 3D render of {r['project_label']} by tomorrow", "",
                "```text", email(r), "```", ""]
    open("drafts.md", "w", encoding="utf-8").write("\n".join(out))
    print(f"leads.csv: {len(leads)} leads (dropped {len(no_contact)} with no contact)")
    print("score spread:", {s: sum(r['score'] == s for r in leads) for s in sorted({r['score'] for r in leads}, reverse=True)})
    for r in leads[:8]:
        print(f"{r['rank']:>2}. [{r['score']}] {r['project_name'][:32]:<32} {r['reason']}")
