"""Launch Radar, step 1: pull recently registered projects from Karnataka RERA and West Bengal RERA.

Usage:  python fetch_projects.py [days]      (default 60)
Output: projects_raw.csv + fetch_log.txt. Pages are cached in cache/ so re-runs don't hit the portals again.
Rules: plain public pages only, a pause between requests, stop on any CAPTCHA. Stdlib only.
"""
import csv, datetime as dt, hashlib, html, http.cookiejar, logging, pathlib, re, ssl, sys, time, urllib.parse, urllib.request

DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 60
TODAY = dt.date.today()
PAUSE = 2  # seconds between live requests: these are slow government servers
CACHE = pathlib.Path("cache")
KA = "https://rera.karnataka.gov.in/"
WB = "https://rera.wb.gov.in/"
COLS = ["state", "reg_no", "reg_date", "project_name", "promoter", "district", "project_type",
        "towers", "units", "website", "source_url"]

log = logging.getLogger()
tls = ssl.create_default_context()  # certificates are still fully checked
tls.options |= 0x4  # OP_LEGACY_SERVER_CONNECT: rera.wb.gov.in only speaks an old TLS handshake
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
                                     urllib.request.HTTPSHandler(context=tls))
opener.addheaders = [("User-Agent", "Mozilla/5.0"), ("Accept", "text/html,*/*;q=0.8")]


class Blocked(Exception):
    pass


def fetch(url, data=None, daily=False, stop_on_captcha=True, timeout=180):
    """GET (or POST if data), cached on disk. daily=True for list pages that change every day."""
    body = urllib.parse.urlencode(data).encode() if data else None
    folder = CACHE / (TODAY.isoformat() if daily else "pages")
    path = folder / (hashlib.sha1(url.encode() + (body or b"")).hexdigest() + ".txt")
    if path.exists():
        return path.read_text("utf-8")
    time.sleep(PAUSE)
    with opener.open(url, body, timeout=timeout) as r:
        page = r.read().decode("utf-8", "ignore")
    if stop_on_captcha and "captcha" in page.lower():
        raise Blocked(url)  # never try to get past a CAPTCHA
    folder.mkdir(parents=True, exist_ok=True)
    path.write_text(page, "utf-8")
    return page


def flat(page):
    """Page -> 'label|:|value|...' text, easy to regex."""
    page = re.sub(r"<(style|script).*?</\1>", "", page, flags=re.S | re.I)
    text = html.unescape(re.sub(r"<[^>]+>", "|", page))
    return re.sub(r"\s*\|[\s|]*", "|", re.sub(r"[ \t]+", " ", text))


def field(text, label):
    m = re.search(re.escape(label) + r"\s*\|?:?\|?\s*:?\s*([^|]+)", text)
    v = m.group(1).strip() if m else ""
    return "" if v.lower() in ("", "not mentioned", "na", "n/a") else v


def site(v):
    """Keep only things that look like a web address (empty fields can swallow the next label)."""
    return v if re.fullmatch(r"(https?://)?[\w.-]+\.[a-z]{2,}(/\S*)?", v.strip(), re.I) else ""


def cells(row):
    return [html.unescape(re.sub(r"<[^>]+>|\s+", " ", c)).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]


# ---------- Karnataka ----------

def ka_recent(regs):
    """regs: [(reg_no, name, promoter)] -> those registered in the last DAYS days, with date.
    The date sits in the reg no (.../PR/ddmmyy/serial). Old numbers wrote it yymmdd, so e.g. 2018-11-26
    reads as 18-11-2026. Serials only go up, so we also require a serial near the newest one."""
    # ponytail: 2000-serial margin ~= 2 years of KA registrations; widen if DAYS ever goes past ~700
    parsed = []
    for reg, name, prom in regs:
        m = re.search(r"/PR/(\d{6})/(\d+)$", reg)
        if not m:
            continue
        try:
            d = dt.datetime.strptime(m.group(1), "%d%m%y").date()
        except ValueError:
            continue
        parsed.append((d, int(m.group(2)), reg, name, prom))
    top = max(p[1] for p in parsed)
    return [(d, reg, name, prom) for d, serial, reg, name, prom in parsed
            if serial > top - 2000 and 0 <= (TODAY - d).days <= DAYS]


def karnataka():
    page = fetch(KA + "viewAllProjects", daily=True)
    regs = re.findall(r"applicationNameList2\s*\.push\('([^']*)'\);\s*applicationNameList3\s*\.push\('([^']*)'\);"
                      r"\s*applicationNameList4\s*\.push\('([^']*)'\)", page)
    recent = ka_recent(regs)
    log.info("KA: %d projects listed, %d registered in last %d days", len(regs), len(recent), DAYS)
    rows = []
    for i, (d, reg, name, prom) in enumerate(recent, 1):
        row = {"state": "Karnataka", "reg_no": reg, "reg_date": d.isoformat(),
               "project_name": html.unescape(name).strip(), "promoter": html.unescape(prom).strip(),
               "source_url": KA + "viewAllProjects"}
        try:
            # No bulk search exists: look up by reg no (same as the site's own search form).
            res = fetch(KA + "projectViewDetails", {"project": "", "firm": "", "appNo": "", "regNo": reg,
                                                    "district": "0", "subdistrict": "0"})
            m = re.search(r'<a id="(\d+)"[^>]*showFileApplicationPreview', res)
            if m:
                tr = res[res.rfind("<tr", 0, m.start()):res.find("</tr>", m.start())]
                c = cells(tr)  # [sl, ack, reg, _, promoter, name, status, district, taluk, type, approved, ...]
                if len(c) > 9:
                    row["district"], row["project_type"] = c[7], c[9]
                t = flat(fetch(KA + "projectDetails", {"action": m.group(1)}))
                row["project_type"] = field(t, "Project Type") or row.get("project_type", "")
                row["towers"] = field(t, "Number of Towers")
                # apartments use the first label, plotted layouts the second
                row["units"] = field(t, "Total Number of Inventories/Flats/Villas") or field(t, "Number of Sites/Plots")
                row["website"] = site(field(t, "Website"))
            else:
                log.warning("KA: no search result for %s", reg)
        except Blocked:
            raise
        except Exception as e:
            log.warning("KA: %s failed: %s", reg, e)
        rows.append(row)
        if i % 20 == 0:
            log.info("KA: %d/%d done", i, len(recent))
    return rows


# ---------- West Bengal ----------

def west_bengal():
    url = WB + "district_project.php?dcode=0"
    page = fetch(url, daily=True)
    found = re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S)
    rows = []
    listed = 0
    for tr in found:
        c, link = cells(tr), re.search(r'href="(project_details\.php\?procode=\d+)"', tr)
        if len(c) < 6 or not link:
            continue
        listed += 1
        try:
            d = dt.datetime.strptime(c[5], "%d-%m-%Y").date()  # [sl, project id, name, completion, reg no, reg date]
        except ValueError:
            continue
        if 0 <= (TODAY - d).days <= DAYS:
            rows.append({"state": "West Bengal", "reg_no": c[4], "reg_date": d.isoformat(),
                         "project_name": c[2].strip("\"' "), "source_url": WB + link.group(1)})
    log.info("WB: %d projects listed, %d registered in last %d days", listed, len(rows), DAYS)
    for i, row in enumerate(rows, 1):
        try:
            t = flat(fetch(row["source_url"]))
            promo = t[t.find("Promoter Details"):]
            row["promoter"] = field(promo, "Personal Information")
            row["district"] = field(t, "District|:")
            row["project_type"] = field(t, "Project Type")
            row["units"] = field(t, "No. of Apartments:")
            row["website"] = site(field(promo, "Website:")) or site(field(t, "Website"))
        except Blocked:
            raise
        except Exception as e:
            log.warning("WB: %s failed: %s", row["reg_no"], e)
        if i % 20 == 0:
            log.info("WB: %d/%d done", i, len(rows))
    return rows


def selfcheck():
    global TODAY, DAYS
    saved, TODAY, DAYS = (TODAY, DAYS), dt.date(2026, 12, 6), 60
    regs = [("PRM/KA/RERA/1250/303/PR/041226/009147", "new", "p"),     # 04-Dec-2026, new serial -> keep
            ("PRM/KA/RERA/1251/446/PR/181126/002243", "old", "p"),     # really 2018-11-26 -> drop
            ("PRM/KA/RERA/1249/447/PR/071026/009000", "60d", "p"),     # 07-Oct-2026 = 60 days -> keep
            ("PRM/KA/RERA/1249/447/PR/061026/008999", "61d", "p")]     # 61 days -> drop
    assert [r[2] for r in ka_recent(regs)] == ["new", "60d"], ka_recent(regs)
    assert field("a|Number of Towers|:|13|b", "Number of Towers") == "13"
    assert field("Website|Not mentioned|x", "Website") == ""
    assert site("Promoter Address") == "" and site("www.psgroup.in") == "www.psgroup.in"
    TODAY, DAYS = saved


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler("fetch_log.txt", "w", "utf-8"), logging.StreamHandler()])
    selfcheck()
    rows = []
    for name, fn in (("Karnataka", karnataka), ("West Bengal", west_bengal)):
        try:
            rows += fn()
        except Blocked as b:
            # ponytail: no fallback scraper yet; add a public listing site here if a portal ever blocks us
            log.error("%s BLOCKED (CAPTCHA at %s) - skipped, fallback needed", name, b)
        except Exception as e:
            log.error("%s portal failed: %s", name, e)
    with open("projects_raw.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLS)
        w.writeheader()
        w.writerows(rows)
    for st in ("Karnataka", "West Bengal"):
        sub = [r for r in rows if r["state"] == st]
        log.info("%s: %d rows, %d with units, %d with towers, %d with website", st, len(sub),
                 sum(bool(r.get("units")) for r in sub), sum(bool(r.get("towers")) for r in sub),
                 sum(bool(r.get("website")) for r in sub))
    log.info("wrote projects_raw.csv (%d rows)", len(rows))
