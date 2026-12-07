"""Launch Radar, step 2: rule-based filters on projects_raw.csv.

Rules run in order; a project is dropped by the FIRST rule it fails, so counts add up.
Output: projects_filtered.csv (kept), projects_dropped.csv (with drop_reason), counts printed + filter_log.txt.
"""
import csv, re

MIN_TOWERS, MIN_UNITS = 2, 50
PLOTTED_MIN = 10**9  # plotted layouts sell land, no buildings to render: drop all. Set 100 to keep big ones.
# Only names that clearly mean a public body. Plain "corporation"/"nigam" are left out: private firms use them too.
GOVT = re.compile(r"\b(govt|government|housing board|development authority|urban development|municipal|"
                  r"nagar|panchayat|BDA|KHB|KIADB|BBMP|BMRDA|HIDCO|WBHIDCO|KMDA|NKDA|WBHB)\b", re.I)


def num(v):
    return int(v) if str(v).strip().isdigit() else 0


def drop_reason(p):
    t = p["project_type"].lower()
    plotted = "plot" in t
    if not (plotted or re.search(r"residential|commercial|mixed|group housing", t)):
        return "not_residential_or_commercial"
    if GOVT.search(p["promoter"]):
        return "government_body"
    if plotted and num(p["units"]) < PLOTTED_MIN:
        return "plotted_layout"
    if not p["towers"].strip() and not p["units"].strip():
        return "size_not_listed"  # RERA page gives neither towers nor units: can't apply the size rule
    if num(p["towers"]) < MIN_TOWERS and num(p["units"]) < MIN_UNITS:
        return "too_small"  # needs 2+ towers OR 50+ units
    return ""


RULES = ["not_residential_or_commercial", "government_body", "plotted_layout", "size_not_listed", "too_small"]


def selfcheck():
    p = lambda **k: {"project_type": "Residential", "promoter": "X Pvt Ltd", "towers": "", "units": "", **k}
    assert drop_reason(p(units="80")) == ""
    assert drop_reason(p(towers="2", units="30")) == ""
    assert drop_reason(p(towers="1", units="49")) == "too_small"
    assert drop_reason(p(project_type="Commercial")) == "size_not_listed"
    assert drop_reason(p(project_type="Land", units="900")) == "not_residential_or_commercial"
    assert drop_reason(p(project_type="", units="900")) == "not_residential_or_commercial"
    assert drop_reason(p(project_type="Plotted Development", units="69")) == "plotted_layout"
    assert drop_reason(p(project_type="Plotted Development", units="235")) == "plotted_layout"
    assert drop_reason(p(promoter="Karnataka Housing Board", units="500")) == "government_body"
    assert drop_reason(p(promoter="NIGAM CONSTRUCTION", units="500")) == ""
    assert drop_reason(p(promoter="NEW MAN CORPORATION INC.", units="500")) == ""


if __name__ == "__main__":
    selfcheck()
    rows = list(csv.DictReader(open("projects_raw.csv", encoding="utf-8")))
    kept, dropped = [], []
    for r in rows:
        why = drop_reason(r)
        (dropped if why else kept).append({**r, "drop_reason": why} if why else r)

    lines = [f"Start: {len(rows)} projects"]
    left = len(rows)
    for rule in RULES:
        by_state = {s: sum(d["drop_reason"] == rule and d["state"] == s for d in dropped) for s in ("Karnataka", "West Bengal")}
        n = sum(by_state.values())
        left -= n
        lines.append(f"  - {rule:<30} dropped {n:>3}  (KA {by_state['Karnataka']}, WB {by_state['West Bengal']})  -> {left} left")
    lines.append("Note: West Bengal RERA lists no tower count, so WB projects are judged on 50+ units only.")
    lines.append(f"Kept: {len(kept)}  (KA {sum(r['state'] == 'Karnataka' for r in kept)}, "
                 f"WB {sum(r['state'] == 'West Bengal' for r in kept)})")
    print("\n".join(lines))
    open("filter_log.txt", "w", encoding="utf-8").write("\n".join(lines) + "\n")

    for name, data, cols in (("projects_filtered.csv", kept, list(rows[0])),
                             ("projects_dropped.csv", dropped, list(rows[0]) + ["drop_reason"])):
        with open(name, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, cols)
            w.writeheader()
            w.writerows(data)
