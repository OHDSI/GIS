#!/usr/bin/env python3
"""Eurostat NUTS 2 health indicators -> health_nuts2_year.csv for the NUTS 2 regions in nuts3_lookup.csv, 2018-2023.
  life_expectancy_years   demo_r_mlifexp, both sexes, at birth
  physicians_per_100k     hlth_rs_prsrg (OC221 medical doctors, to 2020) and hlth_rs_physreg (2021 on); the two tables
                          are a series break, and PL is only in the new one. Gaps are left empty, not imputed.
Hospital beds (hlth_rs_bdsrg, hlth_rs_bdsrg2) are not used: the Netherlands reports none at NUTS 2.
Usage: fetch_health_supply.py <raw dir> <nuts3_lookup.csv> <out csv>"""
import csv, json, sys
raw, lookup, out = sys.argv[1:4]
want = sorted({r["nuts2"] for r in csv.DictReader(open(lookup))})

def cells(name, fix):
    d = json.load(open(f"{raw}/{name}.json")); ids, sz = d["id"], d["size"]
    cats = {k: list(d["dimension"][k]["category"]["index"]) for k in ids}
    res = {}
    for k, v in d["value"].items():
        k = int(k); idx = []
        for s in reversed(sz): idx.append(k % s); k //= s
        row = {ids[i]: cats[ids[i]][j] for i, j in enumerate(reversed(idx))}
        if all(row.get(a) == b for a, b in fix.items()): res[(row["geo"], int(row["time"]))] = v
    return res

le = cells("demo_r_mlifexp", {"sex": "T", "age": "Y_LT1"})
ph_old = cells("hlth_rs_prsrg", {"unit": "P_HTHAB", "isco08": "OC221"}); ph_new = cells("hlth_rs_physreg", {"unit": "P_HTHAB"})
ph = {k: v for k, v in ph_old.items() if k[1] <= 2020}; ph.update({k: v for k, v in ph_new.items() if k[1] >= 2021})
n = {"le": 0, "ph": 0}
with open(out, "w") as f:
    f.write("nuts2,year,life_expectancy_years,physicians_per_100k\n")
    for g in want:
        for y in range(2018, 2024):
            a, b = le.get((g, y)), ph.get((g, y))
            n["le"] += a is not None; n["ph"] += b is not None
            f.write(f"{g},{y},{'' if a is None else a},{'' if b is None else b}\n")
tot = len(want) * 6
print(f"life expectancy {n['le']}/{tot} region-years; physicians {n['ph']}/{tot}")
