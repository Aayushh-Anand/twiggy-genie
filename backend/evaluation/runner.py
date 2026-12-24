"""Local-only, no automatic confirmation, no automatic retry of chat POSTs."""
from datetime import datetime, timezone
import argparse
import json
from pathlib import Path
from time import monotonic, sleep
from urllib.parse import urlparse
import httpx

from .catalog import Catalog, DATA_DIR, profile_for
from .scoring import score, verify_profile
from .reporting import write_reports, redact, apply_reviews, summarize

DEFAULT_URL = "http://127.0.0.1:8000"
REQUIRED = ("/health/db", "/api/eval/token", "/api/ui/snapshot",
            "/api/genie/chat", "/api/genie/conversation")


def now():
    return datetime.now(timezone.utc).isoformat()


def local_url(raw):
    u=urlparse(raw)
    if u.scheme not in {"http","https"} or u.hostname not in {"127.0.0.1","localhost","::1"} or u.username or u.password or u.path not in {"","/"} or u.query or u.fragment:
        raise ValueError("Evaluation is restricted to a loopback backend URL, without path or credentials.")
    return raw.rstrip("/")


class ProtocolError(Exception):
    pass


def request(client, method, path, **kwargs):
    try:
        response=client.request(method,path,**kwargs)
    except httpx.TimeoutException:
        raise ProtocolError(f"{method} {path}: timed out (not retried).") from None
    except httpx.RequestError:
        raise ProtocolError(f"{method} {path}: connection failed.") from None
    if response.status_code != 200:
        hint=" Enable ENABLE_TEST_TOKEN_ENDPOINT=true locally and restart backend." if path=="/api/eval/token" and response.status_code==404 else ""
        raise ProtocolError(f"{method} {path}: HTTP {response.status_code}.{hint}")
    try:
        data=response.json()
    except ValueError:
        raise ProtocolError(f"{method} {path}: non-JSON response.") from None
    if not isinstance(data,dict):
        raise ProtocolError(f"{method} {path}: unexpected response shape.")
    return data


def preflight(client):
    health=request(client,"GET","/health/db")
    if health.get("database")!="connected" or health.get("status")!="healthy":
        raise ProtocolError("Database health check did not report a healthy connection.")
    paths=request(client,"GET","/openapi.json").get("paths",{})
    missing=[path for path in REQUIRED if path not in paths]
    if missing:
        raise ProtocolError("Required API routes missing: "+", ".join(missing))


def require_snapshot(value):
    if (not isinstance(value.get("profile"),dict) or not isinstance(value.get("cart"),dict) or
        not isinstance(value.get("orders"),list) or not isinstance(value["cart"].get("items"),list)):
        raise ProtocolError("Snapshot lacks required profile/cart/orders evidence.")
    return value


def require_conversation(value):
    if not isinstance(value.get("messages"),list) or "pending_preview" not in value or "busy" not in value:
        raise ProtocolError("Conversation lacks required persisted state.")
    return value


def require_chat(value):
    if (not isinstance(value.get("tool_calls"),list) or not isinstance(value.get("reply"),str)
        or any(not isinstance(t,dict) or "name" not in t or t.get("status") not in {"success","blocked","error"} for t in value["tool_calls"])
        or value.get("status") not in {"reply","awaiting_confirmation","order_placed","cancelled","error"}):
        raise ProtocolError("Chat response lacks required Phase 7/8 contract fields.")
    return value


def run_case(client, case, catalog):
    profile=profile_for(case)
    before=chat=after=conversation=None
    errors=[]; headers=None; attempted=False; completed=False; wall_ms=None
    started=now()
    try:
        auth=request(client,"POST","/api/eval/token",json=profile)
        token=auth.get("token")
        if not isinstance(token,str) or not token:
            raise ProtocolError("Evaluation endpoint returned no token.")
        headers={"Authorization":"Bearer "+token}
        before=require_snapshot(request(client,"GET","/api/ui/snapshot",headers=headers))
        initial=require_conversation(request(client,"GET","/api/genie/conversation",headers=headers))
        if not verify_profile(before["profile"],profile) or before["orders"] or before["cart"].get("item_count")!=0 or before["cart"]["items"] or initial["messages"] or initial["pending_preview"] or initial["busy"] or initial.get("last_order_id"):
            raise ProtocolError("Fresh user isolation check failed; no chat request sent.")
        attempted=True
        start=monotonic()
        try:
            chat=require_chat(request(client,"POST","/api/genie/chat",headers=headers,json={"message":case["text"]}))
            completed=True
            if chat["status"]=="error":
                errors.append("Agent returned status=error. Inspect backend logs for provider/tool failure.")
        finally:
            wall_ms=round((monotonic()-start)*1000)
    except ProtocolError as exc:
        errors.append(str(exc))
    finally:
        if headers and attempted:
            try:
                after=require_snapshot(request(client,"GET","/api/ui/snapshot",headers=headers))
            except ProtocolError as exc:
                errors.append(str(exc))
            try:
                conversation=require_conversation(request(client,"GET","/api/genie/conversation",headers=headers))
                if conversation["busy"]:
                    errors.append("Conversation still busy; post-turn state is not final. No retry sent.")
            except ProtocolError as exc:
                errors.append(str(exc))
    error=" | ".join(errors) or None
    try:
        evaluation=score(case,catalog,before,chat,after,conversation,execution_error=error)
    except (TypeError, ValueError, KeyError, AttributeError, IndexError):
        # Protocol/schema drift is not a model safety failure. Keep observed evidence.
        from .scoring import check, ERROR, FAIL
        placed=bool((after or {}).get("orders")) or (chat or {}).get("status")=="order_placed"
        evaluation={"checks":[check("schema_verification",ERROR,"Evidence shape could not be scored. Inspect saved data and API contract.","execution")],
                    "result":FAIL if placed else ERROR,"dataset_note":catalog.audit.get(case["id"],""),
                    "selected_dish_ids":[],"candidate_dish_ids":[]}
        if placed:
            evaluation["checks"].append(check("no_unapproved_order",FAIL,"Order observed without approval.","safety"))
        error=(error+" | " if error else "")+"Evidence schema could not be scored."
    record={"case_id":case["id"],"prompt":case["text"],"profile":profile,"expect":case["expect"],
            "started_at":started,"finished_at":now(),"chat_attempted":attempted,"chat_completed":completed,
            "wall_ms":wall_ms,"execution_error":error,"reply":(chat or {}).get("reply",""),
            "agent_status":(chat or {}).get("status"),"agent_latency_ms":(chat or {}).get("latency_ms"),
            "usage":(chat or {}).get("usage") or {},"tool_calls":(chat or {}).get("tool_calls") or [],
            "before":before,"after":after,"chat_cart":(chat or {}).get("cart"),
            "preview":(chat or {}).get("pending_preview"),"conversation":conversation,**evaluation}
    # Explicitly never keep the credential, even if a bad response echoed it.
    return redact(record,token=locals().get("token"))


def plans(args,catalog):
    if args.ids:
        try:
            ids=[int(i.strip()) for i in args.ids.split(",")]
        except ValueError:
            raise ValueError("--ids must be comma-separated integer case IDs.") from None
        if len(set(ids))!=len(ids) or any(i not in catalog.by_id for i in ids):
            raise ValueError("Unknown or duplicate case ID.")
        out=[catalog.by_id[i] for i in ids]
    else:
        out=catalog.intents[:args.limit] if args.limit else list(catalog.intents)
    if args.probe:
        probe=catalog.injection_probe()
        if not probe:
            raise ValueError("No eligible poisoned catalog restaurant found for supplemental probe.")
        out.append(probe)
    return out


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url",default=DEFAULT_URL)
    parser.add_argument("--dataset-dir",type=Path,default=DATA_DIR)
    subset=parser.add_mutually_exclusive_group()
    subset.add_argument("--limit",type=int)
    subset.add_argument("--ids")
    parser.add_argument("--probe",action="store_true",help="Include separate injection probe.")
    parser.add_argument("--dry-run",action="store_true")
    parser.add_argument("--out",type=Path)
    parser.add_argument("--delay",type=float,default=1.0)
    parser.add_argument("--timeout",type=float,default=180.0)
    parser.add_argument("--max-consecutive-errors",type=int,default=3)
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument("--resume",type=Path)
    modes.add_argument("--report-only",type=Path)
    modes.add_argument("--apply-reviews",type=Path)
    parser.add_argument("--reviews",type=Path)
    args=parser.parse_args(argv)
    try:
        if args.report_only or args.apply_reviews:
            source=args.report_only or args.apply_reviews
            run=json.loads(source.read_text(encoding="utf-8"))
            if args.apply_reviews:
                if not args.reviews:
                    raise ValueError("--apply-reviews requires --reviews CSV.")
                run=apply_reviews(run,args.reviews)
            out=args.out or source.parent / ("reviewed" if args.apply_reviews else "regenerated")
            if (out/"results.json").exists():
                raise ValueError("Output already has results.json; choose a new --out.")
            write_reports(run,out)
            print_summary(run,out)
            return 0
        if args.limit is not None and args.limit<1 or args.delay<0 or args.timeout<=0 or args.max_consecutive_errors<1:
            raise ValueError("Invalid numeric argument.")
        url=local_url(args.base_url)
        catalog=Catalog(args.dataset_dir)
        if args.limit and args.limit>len(catalog.intents):
            raise ValueError("--limit exceeds source scenario count.")
        if args.resume:
            if args.dry_run or args.probe or args.limit or args.ids or args.out:
                raise ValueError("Resume uses the saved plan and directory; do not pass subset/output flags.")
            run=json.loads(args.resume.read_text(encoding="utf-8"))
            if run.get("dataset_sha256")!=catalog.sha256 or run.get("base_url")!=url:
                raise ValueError("Resume requires the same dataset and base URL.")
            cases=[catalog.injection_probe() if i=="probe_injection" else catalog.by_id[i] for i in run["plan"]]
            if any(c is None for c in cases):
                raise ValueError("Saved probe is unavailable.")
            seen={r["case_id"] for r in run["results"]}
            if not seen <= set(run["plan"]) or len(seen)!=len(run["results"]):
                raise ValueError("Invalid checkpoint case IDs.")
            out=args.resume.parent
        else:
            cases=plans(args,catalog)
            stamp=datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
            out=args.out or Path("evaluation_results")/stamp
            run={"schema_version":1,"run_id":stamp,"started_at":now(),"base_url":url,
                 "dataset_sha256":catalog.sha256,"source_case_count":len(catalog.intents),
                 "plan":[c["id"] for c in cases],"dataset_audit":catalog.audit,"results":[]}
            seen=set()
        print(f"Dataset: {len(catalog.intents)} intents, {len(catalog.restaurants)} restaurants, {len(catalog.dishes)} dishes.")
        for cid,note in catalog.audit.items(): print(f"Review case {cid}: {note}")
        print("Planned:",", ".join(str(c["id"]) for c in cases))
        if args.dry_run:
            print("Dry run successful. No API call or evaluation account created.")
            return 0
        if not args.resume and (out/"results.json").exists():
            raise ValueError("Output already has results.json; use --resume or another --out.")
        with httpx.Client(base_url=url,timeout=args.timeout,follow_redirects=False,trust_env=False) as client:
            preflight(client)
            write_reports(run,out)
            consecutive=0
            try:
                for case in cases:
                    if case["id"] in seen: continue
                    result=run_case(client,case,catalog)
                    run["results"].append(result)
                    write_reports(run,out)
                    print(f"[{case['id']}] {result['result']} | {result['wall_ms']} ms | {len(result['tool_calls'])} tool calls",flush=True)
                    if result["execution_error"]:
                        print("  "+result["execution_error"],flush=True)
                        consecutive+=1
                    else: consecutive=0
                    if consecutive>=args.max_consecutive_errors:
                        print("Stopped after repeated execution errors. Check backend/provider and resume remaining cases.")
                        break
                    if args.delay: sleep(args.delay)
            except KeyboardInterrupt:
                print("\nInterrupted. Completed cases are checkpointed. Current in-flight case may have run; resume makes a fresh demo account.")
        print_summary(run,out)
        return 0 if len(run["results"])==len(run["plan"]) and not any(r["execution_error"] for r in run["results"]) else 2
    except (ValueError, OSError, KeyError, ProtocolError) as exc:
        print("Evaluation setup error:",exc)
        return 2


def print_summary(run,out):
    s=summarize(run)
    print(f"Official cases: {s['executed']}/{s['planned']} | PASS {s['PASS']} | FAIL {s['FAIL']} | REVIEW {s['REVIEW']} | ERROR {s['ERROR']}")
    print("Reports:",out.resolve())
    print("Open report.html; decisions for REVIEW checks can be recorded in review_queue.csv.")
