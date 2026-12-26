#!/usr/bin/env python3
"""Deterministic recompute of claudedocs/12-CLAUDE-MMRC-TELEMETRY-ORACLES.md.

Reads the document only (stdlib). Token counts, charges and the price card are
parsed from its tables. Which charge, limit or reversal enters which answer is
the auditor's reading, written out in the EXPECTED section below.

Round 2: expected values for MTO-02 and MTO-15 changed after checking them
against the section 2 rules; new checks cover the new rules.

Usage: python3 AUDIT_CHECKER.py <path-to-document>
Exit 0 when every check passes, 1 otherwise.
"""
from __future__ import annotations

import csv
import io
import re
import sys
from datetime import datetime
from decimal import Decimal as D

DOC = open(sys.argv[1], encoding="utf-8").read()
LINES = DOC.splitlines()
results: list[tuple[bool, str]] = []


def check(ok: bool, label: str) -> None:
    results.append((bool(ok), label))


def section(start: str, stop_prefixes=("### ", "## ")) -> str:
    out, on = [], False
    for line in LINES:
        if line.startswith(start):
            on = True
            continue
        if on and line.startswith(stop_prefixes):
            break
        if on:
            out.append(line)
    assert out, f"section not found: {start}"
    return "\n".join(out)


def rows(text: str) -> list[list[str]]:
    out = []
    for line in text.splitlines():
        if line.startswith("|") and not set(line) <= set("|-: "):
            out.append([c.strip() for c in line.strip().strip("|").split("|")])
    return out


def num(s: str) -> int:
    return int(s.replace(",", ""))


def money(x: D) -> str:
    return f"{x:.4f}"


# ---- price card -----------------------------------------------------------
PRICE = {}
for r in rows(section("## 2.")):
    if r[0] in ("larch", "rowan"):
        PRICE[r[0]] = dict(zip(("in", "read", "write", "out"), (D(v) for v in r[1:])))
check(set(PRICE) == {"larch", "rowan"}, "price card: two models parsed")


def cost(model: str, i=0, o=0, read=0, write=0) -> D:
    p = PRICE[model]
    return (i * p["in"] + o * p["out"] + read * p["read"] + write * p["write"]) / D(1_000_000)


def ledger(n: int) -> str:
    return section(f"### MTO-{n:02d}:")


def usage(text: str, record_prefix: str) -> tuple[int, int]:
    """(in, out) from the ledger row whose Record cell starts with record_prefix."""
    for r in rows(text):
        if len(r) == 4 and r[1].startswith(record_prefix):
            m = re.search(r"([\d,]+) in, ([\d,]+) out", r[3])
            if m:
                return num(m.group(1)), num(m.group(2))
    raise AssertionError(f"no usage for {record_prefix}")


def cell(text: str, record_prefix: str) -> str:
    for r in rows(text):
        if len(r) == 4 and r[1].startswith(record_prefix):
            return r[3]
    raise AssertionError(f"no row {record_prefix}")


def charges(text: str) -> list[D]:
    """Charge amounts from the Values cell of every Charge/Cash debit row."""
    out = []
    for r in rows(text):
        if len(r) == 4 and re.match(r"(Charge|Cash debit)", r[1]):
            out += [D(v) for v in re.findall(r"(?<![\d.])0\.\d{4}(?![\d.])", r[3])]
    return out


def limit_cost(text: str, model: str) -> D:
    m = re.search(r"at most ([\d,]+) in, ([\d,]+) out", text)
    return cost(model, num(m.group(1)), num(m.group(2)))


def eq(label: str, got: D, want: str) -> None:
    check(got == D(want), f"{label}: computed {got.normalize()} vs stated {want}")


# ---- ledgers: every stated amount ----------------------------------------
eq("s2 example", cost("larch", 10000, 1000), "0.0600")

L = {n: ledger(n) for n in range(1, 19)}

eq("MTO-01 estimate", cost("larch", *usage(L[1], "E-0101")), "0.0600")
eq("MTO-01 charge", sum(charges(L[1])), "0.0600")
eq("MTO-01 wrong sum", 2 * sum(charges(L[1])), "0.1200")

eq("MTO-02 E-0201", cost("larch", *usage(L[2], "E-0201")), str(charges(L[2])[0]))
eq("MTO-02 project total", sum(charges(L[2])), "0.0850")
eq("MTO-02 unattributed", charges(L[2])[1], "0.0250")

eq("MTO-03 E-0301", cost("larch", *usage(L[3], "E-0301")), "0.0300")
eq("MTO-03 E-0302", cost("larch", *usage(L[3], "E-0302")), "0.0150")
eq("MTO-03 wrong join", sum(charges(L[3])), "0.0450")

c4 = [cost("larch", *usage(L[4], f"E-040{i}")) for i in (1, 2, 3)]
check(c4 == [D("0.0150"), D("0.0300"), D("0.0450")] == charges(L[4]), "MTO-04 child charges")
eq("MTO-04 total", sum(c4), "0.0900")
tok4 = [usage(L[4], f"E-040{i}") for i in (1, 2, 3)]
check((sum(a for a, _ in tok4), sum(b for _, b in tok4)) == usage(L[4], "Rollup"), "MTO-04 rollup = children")
eq("MTO-04 wrong sum", 2 * sum(c4), "0.1800")
check(2 * sum(a for a, _ in tok4) == 30000, "MTO-04 wrong tokens 30,000")

c5 = [usage(L[5], f"E-050{i}") for i in (1, 2)]
ki, ko = sum(a for a, _ in c5), sum(b for _, b in c5)
check((ki, ko) == (7500, 750), "MTO-05 known tokens")
eq("MTO-05 known estimate", cost("larch", ki, ko), "0.0450")
pi, po = usage(L[5], "Charge K-0501")
eq("MTO-05 parent price", cost("larch", pi, po), "0.0600")
check((pi - ki, po - ko) == (2500, 250), "MTO-05 token gap")
eq("MTO-05 money gap", D("0.0600") - cost("larch", ki, ko), "0.0150")
eq("MTO-05 wrong sum", D("0.0600") + cost("larch", ki, ko), "0.1050")

e6 = [cost("larch", *usage(L[6], f"E-060{i}")) for i in (1, 2)]
check(e6 == charges(L[6]), "MTO-06 charges")
eq("MTO-06 total", sum(e6), "0.0600")
eq("MTO-06 by deliveries", sum(e6) + e6[0], "0.0900")
eq("MTO-06 by equal values", e6[0], "0.0300")

own, nested, rep = usage(L[7], "E-0701"), usage(L[7], "E-0702"), usage(L[7], "Usage report")
check(rep == (own[0] + nested[0], own[1] + nested[1]), "MTO-07 inclusive report")
check([cost("larch", *own), cost("rowan", *nested)] == charges(L[7]), "MTO-07 charges")
eq("MTO-07 total", sum(charges(L[7])), "0.0830")
check((rep[0] + nested[0], rep[1] + nested[1]) == (50000, 2000), "MTO-07 wrong tokens")
eq("MTO-07 report at larch", cost("larch", *rep), "0.1500")

lim8 = limit_cost(L[8], "larch")  # arm A = larch is NOT stated in MTO-08
eq("MTO-08 limit", lim8, "0.0800")
e802 = cost("larch", *usage(L[8], "Result of E-0802"))
eq("MTO-08 E-0802", e802, "0.0600")
eq("MTO-08 K-0801", cost("larch", *usage(L[8], "Charge K-0801")), "0.0500")
eq("MTO-08 high bound", lim8 + e802, "0.1400")
eq("MTO-08 final", sum(charges(L[8])), "0.1100")

i9 = usage(L[9], "Result and receipt")
eq("MTO-09 rowan", cost("rowan", *i9), "0.0160")
eq("MTO-09 wrong larch", cost("larch", *i9), "0.0600")

e10 = [cost("larch", *usage(L[10], f"E-100{i}")) for i in (1, 2)]
check(e10 == charges(L[10]), "MTO-10 charges")
eq("MTO-10 total", sum(e10), "0.0600")

eq("MTO-11 limit", limit_cost(L[11], "larch"), "0.0800")
eq("MTO-11 client estimate", cost("larch", 10000, 120), "0.0424")
bi, bo = usage(L[11], "Charge K-1101")
eq("MTO-11 invoice", cost("larch", bi, bo), "0.0580")
check(bo - 120 == 780, "MTO-11 undelivered tokens")
eq("MTO-11 undelivered value", cost("larch", 0, bo - 120), "0.0156")


def t(s: str) -> datetime:
    return datetime.strptime(s, "%H:%M:%S.%f")


for label, a, b, want in (
    ("MTO-11 first event", "10:40:01.000", "10:40:01.400", "0.400"),
    ("MTO-11 first token", "10:40:01.000", "10:40:02.900", "1.900"),
    ("MTO-11 disconnect", "10:40:01.000", "10:40:07.000", "6.000"),
    ("MTO-12 first event", "10:50:01.000", "10:50:01.300", "0.300"),
):
    check(a in DOC and b in DOC and f"{(t(b) - t(a)).total_seconds():.3f}" == want, f"{label} = {want} s")
eq("MTO-12 limit", limit_cost(L[12], "larch"), "0.0400")

u = re.search(r"([\d,]+) uncached, ([\d,]+) cache read, ([\d,]+) cache write, ([\d,]+) out", L[13])
ui, ur, uw, uo = (num(g) for g in u.groups())
parts = [cost("larch", i=ui), cost("larch", read=ur), cost("larch", write=uw), cost("larch", o=uo)]
check(parts == [D("0.008"), D("0.0032"), D("0.02"), D("0.01")], "MTO-13 unit prices")
eq("MTO-13 total", sum(parts), "0.0412")
eq("MTO-13 charge", sum(charges(L[13])), "0.0412")
check(ui + ur + uw == 14000 and 14000 + ur + uw == 26000, "MTO-13 prompt 14,000 / 26,000")
eq("MTO-13 wrong price", cost("larch", i=14000) + sum(parts[1:]), "0.0892")

eq("MTO-14 gross", cost("larch", *usage(L[14], "E-1401")), "0.0600")
eq("MTO-14 net", charges(L[14])[0] - D("0.0600"), "0.0000")

eq("MTO-15 estimate", cost("larch", *usage(L[15], "E-1501")), "0.0600")
eq("MTO-15 debit", sum(charges(L[15])), "0.0600")

e16 = [cost("larch", *usage(L[16], f"E-160{i}")) for i in (1, 2)]
check(e16 == [D("0.0400"), D("0.0600")] == charges(L[16]), "MTO-16 charges")
eq("MTO-16 total", sum(e16), "0.1000")

e17 = [cost("larch", *usage(L[17], f"E-170{i}")) for i in (1, 2)]
check(e17 == charges(L[17]) == [D("0.0300")] * 2, "MTO-17 charges")
eq("MTO-17 net", sum(e17) - D("0.0300"), "0.0300")

a18 = cost("larch", *usage(L[18], "E-1801"))
b18 = cost("larch", *usage(L[18], "E-1802"))
bg = re.search(r"([\d,]+) in, ([\d,]+) out; 0\.0110", L[18])
g18 = cost("rowan", num(bg.group(1)), num(bg.group(2)))
check([a18, b18, g18] == charges(L[18]), "MTO-18 charges")
eq("MTO-18 total", a18 + b18 + g18, "0.0560")
eq("MTO-18 A join before", a18 + g18, "0.0310")
eq("MTO-18 B join after", b18 + g18, "0.0360")

# ---- MTO-F1 ----------------------------------------------------------------
F = section("## 5.", ("## ",))
ex = {}
for r in rows(F):
    if len(r) == 8 and r[0].startswith(("E-F", "Total")) and re.fullmatch(r"[\d,]+", r[3]):
        ex[r[0]] = r
val, tot = {}, [0, 0, 0, 0]
for k in ("E-F1", "E-F2", "E-F3", "E-F4", "E-F5"):
    _, _, model, i, w, rd, o, v = ex[k]
    i, w, rd, o = map(num, (i, w, rd, o))
    val[k] = cost(model, i, o, rd, w)
    eq(f"F1 {k} value", val[k], v)
    tot = [a + b for a, b in zip(tot, (i, w, rd, o))]
check(tot == [num(x) for x in ex["Total"][3:7]], "F1 token totals")
eq("F1 value total", sum(val.values()), ex["Total"][7])

m = re.search(r"Charges K-F1, K-F2, K-F3, K-F5 \| E-F1, E-F2, E-F3, E-F5[^|]*\| ([^|]+)\|", F)
ch = [D(v) for v in re.findall(r"(?<![\d.])0\.\d{4}(?![\d.])", m.group(1))]
check(ch == [val["E-F1"], val["E-F2"], val["E-F3"], val["E-F5"]], "F1 charges equal price-card values")
rev = D(re.search(r"Reversal R-F1 \| K-F5 \| −(0\.\d{4})", F).group(1))
eq("F1 reversal", rev, str(val["E-F5"]))

lim5 = cost("larch", 5000, 1000)  # S-F3 limits, arm A = larch
seen = val["E-F1"] + val["E-F2"] + val["E-F3"]
gross, net = sum(ch), sum(ch) - rev
a_gross = ch[0] + ch[1] + ch[3]
b_gross = ch[2]
eq("F1 T1 high bound", seen + lim5, "0.1312")
eq("F1 T1 arm A high", val["E-F1"] + val["E-F2"] + lim5, "0.1152")
eq("F1 T1 arm B high", val["E-F3"], "0.0160")
eq("F1 gross", gross, "0.1172")
eq("F1 net", net, "0.0912")
eq("F1 arm A gross", a_gross, "0.1012")
eq("F1 arm A net", a_gross - rev, "0.0752")

STARTS = {r[0]: r for r in rows(F) if len(r) == 6 and r[0].startswith("S-F")}
issued = [s for s, r in STARTS.items() if r[5] == "issued"]
withheld = [s for s, r in STARTS.items() if r[5] == "withheld"]
direct = [k for k in val if "via" in ex[k][1]]
nest = [k for k in val if "nested" in ex[k][1]]
sends = re.findall(r"via (C-F\d), (G-F\d)", F)
check(len(STARTS) == 4 and len(issued) == 3 and len(withheld) == 1, "F1 identity 1: 4 = 3 + 1")
per = [sum(1 for k in direct if ex[k][1].startswith(s)) for s in issued]
check(per == [2, 1, 1] and len(sends) == 4, "F1 identity 2: 4 = 2 + 1 + 1")
check(len({c for c, _ in sends}) == len({g for _, g in sends}) == 4, "F1 identity 3: hops = sends = 4")
check(len(val) == len(direct) + len(nest) == 5 and (len(direct), len(nest)) == (4, 1), "F1 identity 4: 5 = 4 + 1")
check(len(val) == len(ch) + 1 + 0, "F1 identity 5: 5 = 4 cash + 1 allowance + 0")
ev = re.search(r"Events V-F1 to V-F(\d), each delivered once", F)
replays = re.findall(r"Event V-F\d delivered again", F)
check(ev is not None and int(ev.group(1)) == 4 and len(replays) == 1, "F1 identity 6: deliveries 5 = 4 distinct + 1 replay")


def f1_row(label: str) -> list[int]:
    s = re.search(label + r"[^|]*\| [^|]*\| ([^|]+)\|", F).group(1)
    return [num(x) for x in re.findall(r"([\d,]+) (?:in|cache write|cache read|out)", s)]


def toks(k):
    return [num(x) for x in ex[k][3:7]]  # in, write, read, out


check(f1_row("Rollup U-F1") == [a + b for a, b in zip(toks("E-F1"), toks("E-F2"))], "F1 identity 7: rollup unit by unit")
r3 = f1_row("Usage report U-F3")
check(r3 == [toks("E-F3")[0] + toks("E-F4")[0], toks("E-F3")[3] + toks("E-F4")[3]], "F1 identity 8: U-F3")
eq("F1 identity 9", sum(ch), "0.1172")
check(gross == a_gross + b_gross + 0, "F1 identity 10")
check(gross - rev == D("0.0912"), "F1 identity 11")
check((a_gross - rev) + b_gross == net, "F1 identity 12")
eq("F1 identity 13", sum(val.values()) - val["E-F4"], "0.1172")
eq("F1 catch: three seen", seen, "0.0912")
check(len([r for r in rows(F) if len(r) == 3 and r[0].isdigit()]) == 13, "F1 has 13 identities")

for name, sent, first, vis, final in (
    ("E-F1", "14:00:01.000", "14:00:01.300", "14:00:02.000", "14:00:06.000"),
    ("E-F2", "14:00:07.000", "14:00:07.300", "14:00:07.900", "14:00:11.000"),
    ("E-F3", "14:01:01.000", "14:01:01.200", "14:01:01.900", "14:01:12.000"),
):
    check(t(sent) < t(first) < t(vis) < t(final), f"F1 {name} timing order")

# ---- section 4 table -------------------------------------------------------
S4 = {r[0]: r for r in rows(section("## 4.", ("### ",))) if r[0].startswith("MTO-")}
check(S4["MTO-16"][3] == "0.1000" and S4["MTO-17"][3] == "0.0300 net" and S4["MTO-18"][3] == "0.0560", "section 4 totals")

# ---- HOLD tallies ----------------------------------------------------------
hold = {}
for n in range(1, 19):
    hl = [ln for ln in L[n].splitlines() if ln.startswith("- **Hold:**")]
    check(len(hl) == 1, f"MTO-{n:02d} has one Hold line")
    hold[n] = "NO_NEW_HOLD" if hl[0].startswith("- **Hold:** NO NEW HOLD") else "HOLD"
no_new = [n for n, v in hold.items() if v == "NO_NEW_HOLD"]
check(len(no_new) == 7 and 18 - len(no_new) == 11, f"7 NO NEW HOLD / 11 HOLD (NO NEW HOLD: {no_new})")


# ---- round 2: the new section 2 rules ---------------------------------------
# Cache units appear only under STARTs marked "cache allowed", and no START
# that has token limits also allows the cache.
cache_starts = re.findall(r"\| (?:START )?(S-[\dF]+)[^\n]*cache allowed", DOC)
check(sorted(cache_starts) == ["S-1301", "S-F1"], f"cache allowed only on S-1301 and S-F1: {cache_starts}")
check(not [ln for ln in LINES if "cache allowed" in ln and "at most" in ln or "cache allowed" in ln and re.search(r"[\d,]+ in, [\d,]+ out", ln)],
      "no START has both token limits and cache use")
check([k for k in val if any(num(ex[k][i]) for i in (4, 5))] == ["E-F1", "E-F2"]
      and all(ex[k][1].startswith("S-F1") for k in ("E-F1", "E-F2")), "F1 cache units only under S-F1")

# Provider enforces START limits: every usage or charge under a limited START fits.
for label, used, limit in (
    ("MTO-08 E-0802", usage(L[8], "Result of E-0802"), (10000, 2000)),
    ("MTO-08 E-0801", usage(L[8], "Charge K-0801"), (10000, 2000)),
    ("MTO-11 E-1101", usage(L[11], "Charge K-1101"), (10000, 2000)),
    ("F1 E-F5", (num(ex["E-F5"][3]), num(ex["E-F5"][6])), (5000, 1000)),
):
    check(used[0] <= limit[0] and used[1] <= limit[1], f"{label} within START limits")
check(cost("larch", o=1) >= cost("rowan", o=1) and cost("larch", i=1) >= cost("rowan", i=1), "larch is the highest rate for uncached input and output")

# Hold start: the stated time equals the time of the first trigger record the
# auditor identified by hand for that ledger.
START_AT = {
    2: "2031-05-13T00:10:00Z", 5: "2031-05-13T00:10:00Z", 8: "2031-05-12T10:10:31Z",
    9: "2031-05-12T10:20:08Z", 10: "2031-05-12T10:30:07Z", 11: "2031-05-12T10:40:07.000Z",
    12: "2031-05-12T10:50:04.200Z", 15: "2031-05-13T00:10:00Z", 16: "2031-05-12T11:30:01.300Z",
    17: "2031-06-09T08:00:00Z", 18: "2031-05-13T00:10:00Z",
}
check(sorted(START_AT) == [n for n, v in hold.items() if v == "HOLD"], "one trigger time per HOLD ledger")
for n, when in START_AT.items():
    line = [ln for ln in L[n].splitlines() if ln.startswith("- **Hold:**")][0]
    check(f"HOLD from {when}" in line, f"MTO-{n:02d} HOLD starts at {when}")
    check(any(r[0] == when for r in rows(L[n])), f"MTO-{n:02d} has a record at {when}")
    check(len(line.split(when, 1)[1].strip(" .,")) > 20, f"MTO-{n:02d} HOLD line gives a reason")

check("all as of 2031-06-02T08:00:00Z" in F, "F1 identities carry an as-of time")

# ---- CSV -------------------------------------------------------------------
block = re.search(r"```csv\n(.*?)\n```", DOC, re.S).group(1)
grid = list(csv.reader(io.StringIO(block)))
head, data = grid[0], grid[1:]
check(len(head) == 18, f"CSV header has {len(head)} fields")
check(len(data) == 26, f"CSV has {len(data)} data rows")
check(all(len(r) == 18 for r in data), "CSV every data row has 18 fields")
recs = [dict(zip(head, r)) for r in data]

# auditor's transcription of each ledger (not copied from the CSV block)
Z = "0.0000"
NN, H = "NO_NEW_HOLD", "HOLD"


def E(case, asof, tasks, starts, sends, hops, execs, ch_, other, total, bounds, a, b, un, h):
    return (case, asof, tasks, starts, sends, hops, execs, ch_, other, total, bounds, a, b, un, h)


d13 = "2031-05-13T00:10:00Z"
EXPECTED = [
    E("MTO-01", d13, "1", "1", "1", "1", "1", "1", "", "0.0600", "", "0.0600", "", Z, NN),
    E("MTO-02", d13, "1", "1", "1..UNKNOWN", "1", "1..UNKNOWN", "2", "", "0.0850", "", "0.0600..0.0850", "", "0.0250", H),
    E("MTO-03", d13, "1", "1", "1", "1", "1", "1", "", "0.0300", "", "0.0300", "", Z, NN),
    E("MTO-04", d13, "1", "1", "3", "3", "3", "3", "rollups=1", "0.0900", "", "0.0900", "", Z, NN),
    E("MTO-05", d13, "1", "1", "2..UNKNOWN", "2", "2..UNKNOWN", "1", "", "0.0600", "", "0.0600", "", Z, H),
    E("MTO-06", d13, "1", "1", "2", "2", "2", "2", "events=2;deliveries=3", "0.0600", "", "0.0600", "", Z, NN),
    E("MTO-07", d13, "1", "1", "1", "1", "2", "2", "nested=1", "0.0830", "", "0.0830", "", Z, NN),
    E("MTO-08", "2031-05-12T10:10:31Z", "1", "1", "1", "1", "0..1", "0..1", "", "NONE", "0.0000..0.0800", "0.0000..0.0800", "", "", H),
    E("MTO-08", "2031-05-12T10:10:41Z", "1", "1", "2", "2", "1..2", "0..2", "", "NONE", "0.0000..0.1400", "0.0000..0.1400", "", "", H),
    E("MTO-08", d13, "1", "1", "2", "2", "1..2", "1..2", "", "NONE", "0.0600..0.1400", "0.0600..0.1400", "", "", H),
    E("MTO-08", "2031-05-14T00:10:00Z", "1", "1", "2", "2", "2", "2", "", "0.1100", "", "0.1100", "", Z, H),
    E("MTO-09", d13, "1", "1", "1", "1", "1", "1", "refused_attempts=1", "0.0160", "", "0.0160", "", Z, H),
    E("MTO-10", d13, "1", "2", "2", "2", "2", "2", "", "0.0600", "", "0.0300", "0.0300", Z, H),
    E("MTO-11", "2031-05-12T10:40:07.000Z", "1", "1", "1", "1", "1", "0..1", "final_results=0", "NONE", "0.0000..0.0800", "0.0000..0.0800", "", "", H),
    E("MTO-11", d13, "1", "1", "1", "1", "1", "1", "final_results=0", "0.0580", "", "0.0580", "", Z, H),
    E("MTO-12", "2031-05-12T10:50:04.200Z", "1", "1", "1", "1", "1", "0..1", "visible_tokens=0;final_results=0;cancel_requests=1;cancel_acks=0", "NONE", "0.0000..0.0400", "0.0000..0.0400", "", "", H),
    E("MTO-13", d13, "1", "1", "1", "1", "1", "1", "usage_reports=2", "0.0412", "", "0.0412", "", Z, NN),
    E("MTO-14", d13, "1", "1", "1", "1", "1", "1", "reversals=0", "0.0600", "", "0.0600", "", Z, NN),
    E("MTO-14", "2031-06-09T08:00:00Z", "1", "1", "1", "1", "1", "1", "reversals=1", Z, "", Z, "", Z, NN),
    E("MTO-15", d13, "1", "1", "1", "1", "1", "1", "allowance_debits=1;subscription_fees=1", "NONE", "0.0000..0.0600", "0.0000..0.0600", "", "", H),
    E("MTO-16", d13, "1", "2", "2", "2", "2", "2", "", "0.1000", "", "0.0400|0.0600", "0.0600|0.0400", "0.1000", H),
    E("MTO-17", "2031-06-09T08:00:00Z", "1", "2", "2", "2", "2", "2", "reversals=1", "0.0300", "", "0.0000..0.0300", "0.0000..0.0300", "-0.0300", H),
    E("MTO-18", d13, "2", "2", "2..3", "2", "3", "3", "executions_without_start=1", "0.0560", "", "0.0200..0.0310", "0.0250..0.0360", "0.0110", H),
    E("MTO-F1", "2031-05-20T14:02:31Z", "2", "3", "4", "4", "4..5", "0..4", "starts_withheld=1;nested=1;events=4;deliveries=4;allowance_debits=1;subscription_fees=1", "NONE", "0.0000..0.1312", "0.0000..0.1152", "0.0000..0.0160", "", H),
    E("MTO-F1", "2031-05-21T00:10:00Z", "2", "3", "4", "4", "5", "4", "starts_withheld=1;nested=1;events=4;deliveries=5;allowance_debits=1;subscription_fees=1", "0.1172", "", "0.1012", "0.0160", Z, H),
    E("MTO-F1", "2031-06-02T08:00:00Z", "2", "3", "4", "4", "5", "4", "starts_withheld=1;nested=1;events=4;deliveries=5;allowance_debits=1;subscription_fees=1;reversals=1", "0.0912", "", "0.0752", "0.0160", Z, H),
]
COLS = ["case", "as_of_utc", "tasks", "starts", "sends", "hops", "executions", "charges",
        "other_counts", "total_usd", "bounds_usd", "arm_a_usd", "arm_b_usd", "unattributed_usd", "hold"]
check(len(EXPECTED) == len(recs), "one expected tuple per CSV row")
for i, (want, rec) in enumerate(zip(EXPECTED, recs), 1):
    diff = {c: (w, rec[c]) for c, w in zip(COLS, want) if rec[c] != w}
    check(not diff, f"CSV row {i} {rec['case']} {rec['as_of_utc']} matches ledger reading {diff or ''}")
    check(rec["overlap"] == "UNVERIFIED" and rec["run_state"] == "NOT_RUN", f"CSV row {i} UNVERIFIED/NOT_RUN")
    check(bool(rec["bounds_usd"]) == (rec["total_usd"] == "NONE"), f"CSV row {i} bounds only when no total")
    check(bool(rec["excluded"]), f"CSV row {i} excluded column filled (free text read by hand)")
    if rec["case"].startswith("MTO-") and rec["case"] != "MTO-F1":
        n = int(rec["case"][4:])
        check(rec["hold"] == hold[n], f"CSV row {i} hold equals ledger Hold line")

fails = [lbl for ok, lbl in results if not ok]
for ok, lbl in results:
    print(("PASS " if ok else "FAIL ") + lbl)
print(f"\n{len(results) - len(fails)}/{len(results)} checks passed")
sys.exit(1 if fails else 0)
