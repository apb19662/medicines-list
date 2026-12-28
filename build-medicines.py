#!/usr/bin/env python3
"""Cut the NHS dm+d release down to what Doses needs to look a medicine up.

    python3 build-medicines.py <folder of dm+d XML files> <release date> <output.json>

Contains public sector information licensed under the Open Government Licence
v3.0. Source: NHSBSA dictionary of medicines and devices (dm+d).

Output: {"format":1,"release":"YYYY-MM-DD","count":n,"items":"name|unit|generic\n..."}
`generic` is only there for a brand. One string rather than an array of
thousands: it loads faster and stays in memory as a single value.
"""
import glob
import json
import re
import sys
import xml.etree.ElementTree as ET

folder, release, out = sys.argv[1:4]
if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", release):
    sys.exit("Release date must be YYYY-MM-DD")


def rows(prefix, tag):
    """Each <tag> as a dict, without holding the whole file in memory."""
    files = glob.glob(f"{folder}/{prefix}*.xml")
    if len(files) != 1:
        sys.exit(f"Expected one {prefix} file, found {len(files)}")
    for _, el in ET.iterparse(files[0]):
        if el.tag == tag:
            yield {c.tag: (c.text or "").strip() for c in el}
            el.clear()


forms = {}
lookup = ET.parse(glob.glob(f"{folder}/f_lookup2*.xml")[0])
for info in lookup.iterfind(".//FORM/INFO"):
    forms[info.findtext("CD")] = info.findtext("DESC").lower()

form_of = {r["VPID"]: forms.get(r["FORMCD"], "") for r in rows("f_vmp2", "DFORM")}
# Something with an active ingredient. Leaves out dressings, foods and devices.
has_ingredient = {r["VPID"] for r in rows("f_vmp2", "VPI")}


def unit(form, name):
    """How a dose is counted, in the app's own units. Empty: ask."""
    if "drops" in form and "oral" not in form:
        return "drop"
    if "tablet" in form or "caplet" in form:
        return "tablet"
    if "capsule" in form:
        return "capsule"
    if "inhal" in form or "nasal" in form or "spray" in form:
        return "puff"
    if "injection" in form or "infusion" in form:
        return "unit" if re.search(r"unit", name, re.I) else "mg"
    if any(w in form for w in ("oral solution", "oral suspension", "oral drops", "syrup", "mouthwash", "elixir", "oral liquid")):
        return "ml"
    return ""


generic = {}
for r in rows("f_vmp2", "VMP"):
    if r.get("INVALID") == "1" or r["VPID"] not in has_ingredient:
        continue
    generic[r["VPID"]] = r["NM"]

items = {}
sold = set()
for r in rows("f_amp2", "AMP"):
    vpid = r["VPID"]
    if r.get("INVALID") == "1" or vpid not in generic:
        continue
    # 0009: no longer available. Licence 0004 is traditional herbal medicines.
    if r.get("AVAIL_RESTRICTCD") == "0009" or r.get("LIC_AUTHCD") not in ("0001", "0002", "0004"):
        continue
    sold.add(vpid)
    if r["NM"].lower() != generic[vpid].lower():
        items[r["NM"]] = vpid
for vpid in sold:
    items.setdefault(generic[vpid], vpid)

lines = []
for name in sorted(items, key=str.lower):
    vpid = items[name]
    brand_of = generic[vpid] if name != generic[vpid] else ""
    parts = [name, unit(form_of.get(vpid, ""), generic[vpid]), brand_of]
    lines.append("|".join(p.replace("|", "/") for p in parts))

if len(lines) < 5000:
    sys.exit(f"Only {len(lines)} medicines: the release looks wrong, so nothing was written")
with open(out, "w", encoding="utf-8") as f:
    json.dump({"format": 1, "release": release, "count": len(lines), "items": "\n".join(lines)}, f, ensure_ascii=False, separators=(",", ":"))
print(f"{len(lines)} medicines from {release}")
