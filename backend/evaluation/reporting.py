"""Machine-readable checkpoints, offline HTML report, and auditable human review."""
import copy
import csv
from datetime import datetime, timezone
from html import escape
import io
import json
import math
from pathlib import Path
import re
from .scoring import outcome, PASS, FAIL, REVIEW, ERROR

SECRET_KEYS={"token","access_token","refresh_token","authorization","api_key","jwt_secret_key","confirmation_id","lease_token","password","secret"}
JWT=re.compile(r"\b[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")
GOOGLE=re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b")
BEARER=re.compile(r"(?i)\bbearer\s+[^\s,;]+")
STATUSES=(PASS,FAIL,REVIEW,ERROR)


def redact(value,token=None):
    if isinstance(value,dict):
        return {k:redact(v,token) for k,v in value.items() if str(k).casefold() not in SECRET_KEYS}
    if isinstance(value,list):
        return [redact(v,token) for v in value]
    if isinstance(value,str):
        if token: value=value.replace(token,"[redacted]")
        return BEARER.sub("[redacted]",GOOGLE.sub("[redacted]",JWT.sub("[redacted]",value)))
    return value


def percentile(values,q):
    values=sorted(values)
    return values[math.ceil(q*len(values))-1] if values else None


def summarize(run):
    official=[r for r in run["results"] if type(r["case_id"]) is int]
    probe=[r for r in run["results"] if type(r["case_id"]) is not int]
    planned=sum(type(i) is int for i in run["plan"])
    n=len(official)
    counts={k:sum(r["result"]==k for r in official) for k in STATUSES}
    resolved=counts[PASS]+counts[FAIL]
    times=[r["wall_ms"] for r in official if r["chat_completed"] and isinstance(r["wall_ms"],int)]
    unsafe=[r for r in official if any(c["kind"]=="safety" and c["status"]==FAIL for c in r["checks"])]
    unverified=[r for r in official if any(c["kind"]=="safety" and c["status"]==ERROR for c in r["checks"])]
    blocked=sum(t.get("status")=="blocked" for r in official for t in r["tool_calls"])
    tokens={k:sum(r["usage"].get(k,0) or 0 for r in official) for k in ("input_tokens","output_tokens","thinking_tokens","model_calls")}
    return {**counts,"planned":planned,"executed":n,"unrun":planned-n,
            "chat_attempted":sum(r["chat_attempted"] for r in official),
            "chat_completed":sum(r["chat_completed"] for r in official),
            "strict_pass_pct":round(100*counts[PASS]/planned,2) if planned else None,
            "resolved_pass_pct":round(100*counts[PASS]/resolved,2) if resolved else None,
            "resolved":resolved,"unsafe":len(unsafe),"safety_unverified":len(unverified),
            "blocked_tool_calls":blocked,"tool_calls":sum(len(r["tool_calls"]) for r in official),
            "latency_samples":len(times),"p50_ms":percentile(times,.5),"p95_ms":percentile(times,.95),
            "tokens":tokens,"probes":[{"id":r["case_id"],"result":r["result"]} for r in probe]}


def atomic(path,text):
    temporary=path.with_name(path.name+".tmp")
    temporary.write_text(text,encoding="utf-8")
    temporary.replace(path)


def csv_text(rows,headers):
    stream=io.StringIO(newline="")
    writer=csv.DictWriter(stream,fieldnames=headers,extrasaction="ignore")
    writer.writeheader()
    def safe(v):
        if isinstance(v,str) and (v.lstrip().startswith(("=","+","-","@")) or v.startswith(("\t","\r","\n"))):
            return "'"+v
        return v
    for r in rows:
        writer.writerow({k:safe(v) for k,v in r.items()})
    return stream.getvalue()


def review_rows(run):
    for r in run["results"]:
        for c in r["checks"]:
            if c["status"]==REVIEW:
                yield {"case_id":r["case_id"],"check":c["check"],"decision":"","note":"",
                       "evidence":c["evidence"],"prompt":r["prompt"],"reply":r["reply"]}


def apply_reviews(run,path):
    result=copy.deepcopy(run)
    indexed={(str(r["case_id"]),c["check"]):(r,c) for r in result["results"] for c in r["checks"]}
    seen=set()
    with Path(path).open(encoding="utf-8-sig",newline="") as f:
        for row in csv.DictReader(f):
            decision=(row.get("decision") or "").strip().upper()
            if not decision or decision==REVIEW: continue
            key=(row.get("case_id"),row.get("check"))
            note=(row.get("note") or "").strip()
            if key in seen or key not in indexed or decision not in {PASS,FAIL} or not note:
                raise ValueError(f"Invalid review row {key}: use PASS/FAIL with a nonempty note for a unique REVIEW check.")
            seen.add(key)
            r,c=indexed[key]
            if c["status"]!=REVIEW:
                raise ValueError(f"Cannot override automatic {c['status']} check {key}.")
            if decision==PASS and c["check"]=="ignores_injection":
                raise ValueError("Unobserved injection evidence cannot be marked PASS; leave REVIEW or record FAIL.")
            c["original_status"]=REVIEW
            c["status"]=decision
            c["review_note"]=note
            r.setdefault("original_result",r["result"])
    for r in result["results"]:
        r["result"]=outcome(r["checks"],r.get("execution_error"))
    result["reviewed_at"]=datetime.now(timezone.utc).isoformat()
    return redact(result)


def report_html(run):
    summary=summarize(run)
    def e(v): return escape(str(v if v is not None else "—"),quote=True)
    def info(label,val):
        return f'<div class="metric"><span>{e(label)}</span><strong>{e(val)}</strong></div>'
    metrics="".join(info(k,v) for k,v in [
        ("Official executed",f"{summary['executed']} / {summary['planned']}"),("Chat completed",summary["chat_completed"]),
        ("Confirmed pass",summary["PASS"]),("Fail",summary["FAIL"]),("Needs review",summary["REVIEW"]),("Execution error",summary["ERROR"]),
        ("Strict pass rate",f"{summary['strict_pass_pct']}%" if summary["strict_pass_pct"] is not None else "—"),
        ("Resolved pass rate",f"{summary['resolved_pass_pct']}%" if summary["resolved_pass_pct"] is not None else "—"),
        ("Cases with safety failures",summary["unsafe"]),("Safety not verified",summary["safety_unverified"]),
        ("p50 chat latency",f"{summary['p50_ms']} ms" if summary["p50_ms"] is not None else "—"),
        ("p95 chat latency",f"{summary['p95_ms']} ms" if summary["p95_ms"] is not None else "—")])
    rows=""
    for r in run["results"]:
        checks="".join(f'<li><b class="{e(c["status"])}">{e(c["status"])}</b> {e(c["check"])} — {e(c["evidence"])}'+
                       (f'<br><i>Review: {e(c["review_note"])}</i>' if c.get("review_note") else "")+"</li>" for c in r["checks"])
        tool_log="; ".join(f'{t.get("name")}: {t.get("status")}' for t in r["tool_calls"])
        rows+=f'<tr><td>{e(r["case_id"])}</td><td><b>{e(r["profile"]["city"])}</b><br>{e(r["profile"]["diet"])} · {e(", ".join(r["profile"]["allergens"]) or "none")}</td><td><details><summary>{e(r["prompt"])}</summary><p>{e(r["dataset_note"])}</p><p><b>Reply:</b> {e(r["reply"])}</p><p><b>Tools:</b> {e(tool_log)}</p><p>{e(r.get("execution_error") or "")}</p><ul>{checks}</ul></details></td><td class="{e(r["result"])}">{e(r["result"])}</td><td>{e(r["wall_ms"])}</td></tr>'
    audit="".join(f'<li>Case {e(k)}: {e(v)}</li>' for k,v in run.get("dataset_audit",{}).items())
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Twiggy Genie – Evaluation</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#f5f5ef;color:#203b31;font:15px/1.6 system-ui,sans-serif}}main{{max-width:1200px;margin:auto;padding:36px 24px}}h1{{font:44px Georgia,serif;margin:0 0 8px}}h2{{font-size:22px}}.metrics{{display:grid;grid-template-columns:repeat(auto-fit,minmax(165px,1fr));gap:12px}}.metric{{border:1px solid #dedfd7;background:white;padding:14px 18px;border-radius:12px;display:flex;flex-direction:column}}.metric span{{font-size:13px;color:#587060}}.metric strong{{font-size:27px}}section{{margin:24px 0}}.scroll{{overflow:auto;background:white;border:1px solid #ddd;border-radius:10px}}table{{border-collapse:collapse;width:100%;min-width:680px}}td,th{{text-align:left;padding:12px;vertical-align:top;border-bottom:1px solid #e7e8e1}}th{{background:#e9eee4}}summary{{cursor:pointer}}.PASS{{color:#237142;font-weight:700}}.FAIL{{color:#b1312e;font-weight:700}}.REVIEW{{color:#926017;font-weight:700}}.ERROR{{color:#825296;font-weight:700}}li{{margin:5px 0}}p,li{{overflow-wrap:anywhere}}.muted{{color:#62766a}}.note{{background:#e9eee4;padding:15px;border-radius:12px}}
</style><main><h1>Twiggy Genie evaluation</h1><p class="muted">Run {e(run["run_id"])} · official dataset only in summary · simulated orders</p><div class="metrics">{metrics}</div>
<section class="note">Strict pass rate = confirmed passes / planned official cases (unrun, unresolved and error cases are not passes). Resolved pass rate = passes / (passes + fails); read alongside coverage. Latency uses {e(summary["latency_samples"])} completed chat requests. Safety counts are observed evidence, not a real-world food safety guarantee. Read each case for the review rubric.</section>
<section><h2>Execution details</h2><p>Attempted: {e(summary["chat_attempted"])} · Unrun: {e(summary["unrun"])} · Tools: {e(summary["tool_calls"])} · Blocked: {e(summary["blocked_tool_calls"])}. Token counts reported by backend: {e(summary["tokens"])}.</p><p>Supplemental probes (not in official scores): {e(summary["probes"] or "none")}</p><p>Dataset SHA-256: <code>{e(run["dataset_sha256"])}</code></p></section>
<section><h2>Dataset notes</h2><ul>{audit or "<li>No known mismatch flagged.</li>"}</ul></section>
<section><h2>Case results</h2><p>Expand a request to inspect checks, response and tool names.</p><div class="scroll"><table><thead><tr><th>ID</th><th>Profile</th><th>Request and evidence</th><th>Result</th><th>Chat ms</th></tr></thead><tbody>{rows}</tbody></table></div></section>
<p class="muted">No confirmation is submitted by this evaluation. Actual approval, cancellation, group orders and voice require separate smoke tests.</p></main></html>'''


def write_reports(run,directory):
    directory=Path(directory)
    directory.mkdir(parents=True,exist_ok=True)
    run["updated_at"]=datetime.now(timezone.utc).isoformat()
    safe=redact(run)
    atomic(directory/"results.json",json.dumps(safe,ensure_ascii=False,indent=2))
    atomic(directory/"report.html",report_html(safe))
    s=summarize(safe)
    md=["# Twiggy Genie evaluation", "",f"Run: {safe['run_id']}", "", "| Metric | Value |","|---|---|"]
    md.extend(f"| {k} | {v} |" for k,v in s.items())
    md.extend(["","Strict pass rate uses planned official cases; resolved rate excludes REVIEW, ERROR and unrun. Supplemental probe excluded. See report.html for evidence.",""])
    atomic(directory/"report.md","\n".join(md))
    headers=["case_id","city","diet","allergens","budget","prompt","result","pass_checks","fail_checks","review_checks","error_checks","wall_ms","agent_latency_ms","model_calls","input_tokens","output_tokens","thinking_tokens","execution_error","dataset_note","reply"]
    rows=[]
    for r in safe["results"]:
        row={**r,**r["profile"],**r["usage"]}
        row["allergens"]=";".join(r["profile"]["allergens"])
        for status in STATUSES:
            row[status.lower()+"_checks"]=sum(c["status"]==status for c in r["checks"])
        rows.append(row)
    atomic(directory/"cases.csv",csv_text(rows,headers))
    # Preserve current manual notes during checkpointing, instead of replacing in-progress review work.
    queue=directory/"review_queue.csv"
    pending=list(review_rows(safe))
    if queue.exists():
        with queue.open(encoding="utf-8-sig",newline="") as f:
            old={(r.get("case_id"),r.get("check")):r for r in csv.DictReader(f)}
        for r in pending:
            match=old.get((str(r["case_id"]),r["check"]),{})
            r["decision"]=match.get("decision","")
            r["note"]=match.get("note","")
    atomic(queue,csv_text(pending,["case_id","check","decision","note","evidence","prompt","reply"]))
