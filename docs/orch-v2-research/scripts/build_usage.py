"""Join roster.json with paseo agent records and transcripts; emit usage.json + usage.tsv.

Per agent: transcript path, API calls, peak context (input+cacheRead+cacheWrite of one call),
token totals, compaction count, Paseo's own cost metric, pi-reported cost, first/last timestamps.
"""
import glob, json, os, sys

R = os.path.expanduser("~/orch-v2-research")
HOME = os.path.expanduser("~")
roster = json.load(open(f"{R}/roster.json"))


def record(aid):
    hits = glob.glob(f"{HOME}/.paseo/agents/*/{aid}.json")
    return json.load(open(hits[0])) if hits else {}


def claude_stats(path):
    s = dict(calls=0, peakCtx=0, input=0, cacheRead=0, cacheWrite=0, output=0, compactions=0, first=None, last=None)
    seen = set()
    for line in open(path):
        try:
            e = json.loads(line)
        except Exception:
            continue
        if e.get("subtype") == "compact_boundary":
            s["compactions"] += 1
        ts = e.get("timestamp")
        if ts:
            s["first"] = s["first"] or ts
            s["last"] = ts
        m = e.get("message")
        u = m.get("usage") if isinstance(m, dict) else None
        if not u or m.get("id") in seen:
            continue
        seen.add(m.get("id"))
        i, cr, cw, o = (u.get(k, 0) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens"))
        s["calls"] += 1
        s["input"] += i; s["cacheRead"] += cr; s["cacheWrite"] += cw; s["output"] += o
        s["peakCtx"] = max(s["peakCtx"], i + cr + cw)
    return s


def pi_stats(path):
    s = dict(calls=0, peakCtx=0, input=0, cacheRead=0, cacheWrite=0, output=0, compactions=0, piCostUsd=0.0, first=None, last=None)
    for line in open(path):
        try:
            e = json.loads(line)
        except Exception:
            continue
        if e.get("type") == "compaction":
            s["compactions"] += 1
        ts = e.get("timestamp")
        if ts:
            s["first"] = s["first"] or ts
            s["last"] = ts
        m = e.get("message")
        u = m.get("usage") if isinstance(m, dict) else None
        if not u:
            continue
        i, cr, cw, o = (u.get(k, 0) or 0 for k in ("input", "cacheRead", "cacheWrite", "output"))
        s["calls"] += 1
        s["input"] += i; s["cacheRead"] += cr; s["cacheWrite"] += cw; s["output"] += o
        s["peakCtx"] = max(s["peakCtx"], i + cr + cw)
        s["piCostUsd"] += (u.get("cost") or {}).get("total", 0) or 0
    return s


out = []
for a in roster:
    rec = record(a["id"])
    p = rec.get("persistence") or {}
    path = None
    if p.get("provider") == "claude" and p.get("sessionId"):
        hits = glob.glob(f"{HOME}/.claude/projects/*/{p['sessionId']}.jsonl")
        path = hits[0] if hits else None
    elif p.get("provider") == "pi":
        path = p.get("nativeHandle") if p.get("nativeHandle") and os.path.exists(p["nativeHandle"]) else None
    stats = {}
    if path:
        stats = claude_stats(path) if p.get("provider") == "claude" else pi_stats(path)
    paseo_cost = next((m.get("value") for m in rec.get("sessionMetrics") or [] if m.get("label") == "Cost"), None)
    out.append(dict(
        id=a["id"], title=a.get("name"), provider=a.get("provider"), thinking=a.get("thinking"),
        role=(a.get("labels") or {}).get("role"), issue=(a.get("labels") or {}).get("issue"),
        parent=(a.get("labels") or {}).get("paseo.parent-agent-id"), workspaceId=a.get("workspaceId"),
        cwd=a.get("cwd"), createdAt=a.get("createdAt"), transcript=path, paseoCost=paseo_cost, **stats,
    ))

json.dump(out, open(f"{R}/usage.json", "w"), indent=1)
cols = ["id", "title", "role", "issue", "provider", "thinking", "parent", "createdAt", "calls", "peakCtx", "compactions",
        "input", "cacheRead", "cacheWrite", "output", "paseoCost", "piCostUsd", "first", "last", "transcript"]
with open(f"{R}/usage.tsv", "w") as f:
    f.write("\t".join(cols) + "\n")
    for r in out:
        f.write("\t".join("" if r.get(c) is None else str(r.get(c)) for c in cols) + "\n")
missing = [r["id"][:8] for r in out if not r["transcript"]]
print(f"{len(out)} agents, {len(missing)} without transcript: {missing}")
