"""Launch Radar, step 7 (bonus): check a domain's SPF, DKIM and DMARC via public DNS (Google DNS-over-HTTPS).

Usage: python check_email_dns.py example.com [more.com ...]
Why: before sending outreach from a domain, all three should be set up, or mail lands in spam.
DKIM can't be listed from DNS: we try the common selectors (google, selector1, ...). "Not found" there
means "not on a common selector", not "missing".
"""
import json, sys, urllib.parse, urllib.request

SELECTORS = ["google", "selector1", "selector2", "default", "k1", "k2", "s1", "s2", "mail", "dkim", "zoho", "mxvault"]


def txt(name):
    url = "https://dns.google/resolve?" + urllib.parse.urlencode({"name": name, "type": "TXT"})
    with urllib.request.urlopen(url, timeout=15) as r:
        data = json.load(r)
    return ["".join(part.strip('"') for part in a["data"].split('" "')) for a in data.get("Answer", []) if a.get("type") == 16]


def spf_verdict(records):
    spf = [r for r in records if r.lower().startswith("v=spf1")]
    if not spf:
        return "MISSING", "no v=spf1 record"
    if len(spf) > 1:
        return "BROKEN", f"{len(spf)} SPF records (only one allowed)"
    r = spf[0]
    if r.endswith("+all"):
        return "WEAK", "+all lets anyone send as this domain"
    if r.endswith("~all"):
        return "OK", "softfail (~all): " + r
    if r.endswith("-all"):
        return "STRONG", "hardfail (-all): " + r
    return "WEAK", "no all mechanism: " + r


def dmarc_verdict(records):
    d = [r for r in records if r.lower().startswith("v=dmarc1")]
    if not d:
        return "MISSING", "no _dmarc record"
    tags = dict(t.strip().split("=", 1) for t in d[0].split(";") if "=" in t)
    p = tags.get("p", "").lower()
    return {"reject": "STRONG", "quarantine": "OK", "none": "WEAK"}.get(p, "BROKEN"), f"p={p or '?'}: {d[0]}"


def check(domain):
    spf = spf_verdict(txt(domain))
    dmarc = dmarc_verdict(txt("_dmarc." + domain))
    hits = [s for s in SELECTORS if any("p=" in r for r in txt(f"{s}._domainkey.{domain}"))]
    dkim = ("OK", "selector(s): " + ", ".join(hits)) if hits else ("UNKNOWN", "none on common selectors")
    return {"SPF": spf, "DKIM": dkim, "DMARC": dmarc}


def selfcheck():
    assert spf_verdict(["v=spf1 include:_spf.google.com ~all"])[0] == "OK"
    assert spf_verdict(["v=spf1 a -all", "v=spf1 mx -all"])[0] == "BROKEN"
    assert spf_verdict(["google-site-verification=x"])[0] == "MISSING"
    assert spf_verdict(["v=spf1 +all"])[0] == "WEAK"
    assert dmarc_verdict(["v=DMARC1; p=reject; rua=mailto:x@y.z"])[0] == "STRONG"
    assert dmarc_verdict(["v=DMARC1; p=none"])[0] == "WEAK"
    assert dmarc_verdict([])[0] == "MISSING"


if __name__ == "__main__":
    selfcheck()
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for dom in sys.argv[1:]:
        dom = dom.lower().removeprefix("https://").removeprefix("http://").split("/")[0].removeprefix("www.")
        print(f"\n{dom}")
        try:
            for k, (verdict, detail) in check(dom).items():
                print(f"  {k:<6} {verdict:<8} {detail[:110]}")
        except Exception as e:
            print(f"  lookup failed: {e}")
