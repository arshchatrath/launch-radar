"""Launch Radar, step 3: enrich each filtered project with developer site, project page, visuals, one business contact.

Input:  projects_filtered.csv + websites_found.csv (sites found by web search for developers RERA had none for)
Output: leads_enriched.csv + enrich_log.txt
Reads only public pages, respects robots.txt, never submits forms.
"""
import csv, difflib, functools, json, logging, re, urllib.parse, urllib.request, urllib.robotparser
from fetch_projects import fetch, flat

log = logging.getLogger()
STOP = {"phase", "the", "by", "at", "and", "of", "tower", "towers", "apartment", "apartments", "block", "project",
        "i", "ii", "iii", "iv", "1", "2", "3", "residency", "homes", "phasei", "ph"}
STRONG = re.compile(r"walk-?\s?through|virtual tour|360\s?°?\s?(view|tour)|matterport|3d tour|fly-?\s?through|"
                    r"youtube\.com/embed|youtube-nocookie|player\.vimeo|youtu\.be/", re.I)
WEAK = re.compile(r"\brenders?\b|elevation|artist'?s? impression|3d view|gallery", re.I)
ROLE = re.compile(r"^(info|sales|enquir\w*|inquir\w*|contact\w*|marketing|hello|crm|care|support|booking\w*|"
                  r"connect|mail|office|admin|reach|business|homes|customercare)[\w.-]*@", re.I)
_robots = {}


def allowed(url):
    host = urllib.parse.urlsplit(url).netloc
    if host not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            rp.parse(fetch(f"https://{host}/robots.txt", stop_on_captcha=False, timeout=20).splitlines())
        except Exception:
            rp.parse([])  # no robots.txt = no stated rules
        _robots[host] = rp
    return _robots[host].can_fetch("*", url)


def get(url):
    if not allowed(url):
        raise PermissionError("robots.txt disallows " + url)
    return fetch(url, stop_on_captcha=False, timeout=25)


def links(page, base):
    out = []
    for href, text in re.findall(r'<a[^>]+href=["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', page, re.S | re.I):
        u = urllib.parse.urljoin(base, href.strip())
        if urllib.parse.urlsplit(u).netloc.split(":")[0].removeprefix("www.") == \
                urllib.parse.urlsplit(base).netloc.removeprefix("www."):
            out.append((u, re.sub(r"<[^>]+>|\s+", " ", text).strip().lower()))
    return out


def project_link(page, base, project, promoter):
    """Best same-site link whose URL/text mentions the project's distinctive words."""
    noise = STOP | set(re.findall(r"[a-z0-9]+", promoter.lower()))
    words = [w for w in re.findall(r"[a-z0-9]+", project.lower()) if w not in noise and len(w) >= 3]
    best, score = "", 0
    for u, text in links(page, base):
        hay = u.lower() + " " + text
        s = sum(w in hay for w in words)
        if s > score:
            best, score = u, s
    return best


def visuals(page):
    """(none|weak|strong|unknown, evidence). 'unknown' = page is mostly JavaScript, so we can't judge."""
    text = flat(page)
    m = STRONG.search(page)
    if m:
        return "strong", m.group(0)
    if len(text) < 600:
        return "unknown", "page text too short (JS-rendered site?)"
    m = WEAK.search(text)
    imgs = len(re.findall(r"<img[^>]+\.(?:jpe?g|png|webp)", page, re.I))
    if m or imgs >= 6:
        return "weak", (m.group(0) if m else f"{imgs} images, no walkthrough")
    return "none", "no renders/walkthrough found"


def same_org(email, site):
    """Email domain must look like the developer's own domain (rejects agency/test domains)."""
    a = email.split("@")[1].split(".")[0]
    b = urllib.parse.urlsplit(site if "//" in site else "//" + site).netloc.removeprefix("www.").split(".")[0]
    return difflib.SequenceMatcher(None, a, b).find_longest_match().size >= 6 or a == b


def fake_phone(digits):
    d = digits[-10:]
    return d in ("9876543210", "1234567890", "0123456789") or len(set(d)) <= 2


def norm_phone(raw):
    """Indian numbers to +91 form; toll-free 1800 numbers stay as dialled."""
    d = re.sub(r"\D", "", raw)
    if d.startswith("1800"):
        return d
    if len(d) == 12 and d.startswith("91"):
        return "+" + d
    if len(d) == 11 and d.startswith("0"):
        return "+91" + d[1:]
    if len(d) == 10:
        return "+91" + d
    return ("+" if raw.strip().startswith("+") else "") + d


@functools.lru_cache(maxsize=None)
def has_mail(domain):
    """True if the domain has an MX record (public DNS), i.e. an email to it can be delivered."""
    try:
        url = "https://dns.google/resolve?" + urllib.parse.urlencode({"name": domain, "type": "MX"})
        with urllib.request.urlopen(url, timeout=15) as r:
            return any(a.get("type") == 15 for a in json.load(r).get("Answer", []))
    except Exception:
        return False  # can't confirm: don't use the address


def contact(site, *pages, mail_ok=has_mail):
    """One public business contact: role email (info@, sales@...) on the developer's own, mail-receiving
    domain; else a published phone link."""
    for p in pages:
        for e in re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", p):
            e = e.lower().rstrip(".")
            if ROLE.match(e) and same_org(e, site) and not e.endswith((".png", ".jpg", ".webp")):
                if mail_ok(e.split("@")[1]):
                    return e, "email"
                log.info("   skipped %s: domain has no mail server", e)
    for p in pages:
        for m in re.finditer(r"""href=["']tel:([+\d\s()-]{8,})["']""", p, re.I):
            phone = norm_phone(m.group(1))
            if not fake_phone(phone):
                return phone, "phone"
    return "", ""


def selfcheck():
    ok = lambda d: d != "typo-builder.com"  # offline stand-in for the DNS lookup
    assert contact("acme.in", '<a href="mailto:ravi.k@acme.in">', 'write to sales@acme.in today', mail_ok=ok) == ("sales@acme.in", "email")
    assert contact("https://www.therajwadagroup.in", "businesshead@rajwadagroup.in", mail_ok=ok) == ("businesshead@rajwadagroup.in", "email")
    assert contact("hmconstructions.com", "enquiry@hmtest.linkshowcase.com", mail_ok=ok) == ("", "")
    assert contact("typo-builders.com", "info@typo-builder.com", mail_ok=ok) == ("", "")  # domain can't receive mail
    assert contact("x.com", '<a href="tel:+91 98765 43210">', mail_ok=ok) == ("", "")
    assert contact("x.com", '<a href="tel:+91 80 1234 5678">call</a>', mail_ok=ok) == ("+918012345678", "phone")
    assert contact("x.com", "nothing here", mail_ok=ok) == ("", "")
    assert norm_phone("918100208200") == "+918100208200" and norm_phone("18001029977") == "18001029977"
    assert norm_phone("080 4328 4111") == "+918043284111" and norm_phone("98450 12345") == "+919845012345"
    assert visuals("<iframe src='https://www.youtube.com/embed/x'>")[0] == "strong"
    assert visuals("<p>" + "word " * 200 + "Elevation render</p>")[0] == "weak"
    assert visuals("<p>" + "word " * 200 + "</p>")[0] == "none"
    assert visuals("<div id=root></div>")[0] == "unknown"
    page = '<a href="/projects/candeur-icon">Icon</a><a href="/about">About</a>'
    assert project_link(page, "https://candeur.in", "CANDEUR ICON PHASE I", "M/s CANDEUR CONSTRUCTIONS") \
        == "https://candeur.in/projects/candeur-icon"


if __name__ == "__main__":
    selfcheck()  # before logging is set up, so its test lines stay out of enrich_log.txt
    logging.basicConfig(level=logging.INFO, format="%(message)s",
                        handlers=[logging.FileHandler("enrich_log.txt", "w", "utf-8"), logging.StreamHandler()])
    rows = list(csv.DictReader(open("projects_filtered.csv", encoding="utf-8")))
    found = {r["promoter"]: r for r in csv.DictReader(open("websites_found.csv", encoding="utf-8"))}
    for r in rows:
        site, how = r["website"], "RERA"
        if not site and r["promoter"] in found:
            site, how = found[r["promoter"]]["website"], found[r["promoter"]]["how_found"]
        r.update(website=site, website_source=how if site else "not found", site_status="", project_page="",
                 visuals="unknown", visuals_evidence="", contact="", contact_type="")
        if not site:
            r["site_status"] = "no website"
            log.info("%-35s no website", r["project_name"][:35])
            continue
        base = "https://" + re.sub(r"^https?://", "", site).rstrip("/")  # try https first
        try:
            home = get(base)
            r["site_status"] = "ok"
        except Exception as e:
            r["site_status"] = f"unreachable ({type(e).__name__})"
            log.info("%-35s %s: %s", r["project_name"][:35], base, e)
            continue
        pages, proj = [home], ""
        link = project_link(home, base, r["project_name"], r["promoter"])
        if link:
            try:
                proj = get(link)
                pages.insert(0, proj)
                r["project_page"] = link
            except Exception as e:
                log.info("   project page failed %s: %s", link, e)
        r["visuals"], r["visuals_evidence"] = visuals(proj or home)
        if not proj:
            if r["visuals"] == "strong":  # a brand video on the homepage says nothing about this project
                r["visuals"] = "unknown"
                r["visuals_evidence"] = f"homepage has a video ({r['visuals_evidence']}); project page not found"
            else:
                r["visuals_evidence"] = "(judged on homepage) " + r["visuals_evidence"]
        r["contact"], r["contact_type"] = contact(base, *pages)
        if not r["contact"]:
            cl = next((u for u, t in links(home, base) if "contact" in u.lower() or "contact" in t), "")
            if cl:
                try:
                    r["contact"], r["contact_type"] = contact(base, get(cl))
                except Exception as e:
                    log.info("   contact page failed %s: %s", cl, e)
        log.info("%-35s %-8s page=%s contact=%s", r["project_name"][:35], r["visuals"],
                 "yes" if r["project_page"] else "no", r["contact"] or "-")

    with open("leads_enriched.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    n = len(rows)
    log.info("\n%d leads | website %d | site reachable %d | project page %d | contact %d",
             n, sum(bool(r["website"]) for r in rows), sum(r["site_status"] == "ok" for r in rows),
             sum(bool(r["project_page"]) for r in rows), sum(bool(r["contact"]) for r in rows))
    log.info("visuals: " + ", ".join(f"{v} {sum(r['visuals'] == v for r in rows)}"
                                     for v in ("none", "weak", "strong", "unknown")))
