"""Add a measured M6 summary to README.md, never placeholders masquerading as results."""
from pathlib import Path
from decimal import Decimal
import argparse
import json
import math
import re

from evaluation.catalog import Catalog
from evaluation.reporting import summarize

START = "<!-- LIVE_EVALUATION_START -->"
END = "<!-- LIVE_EVALUATION_END -->"


def build_summary(run, *, model, free_tier=False, input_rate=None, output_rate=None, pricing_source=None):
    if not re.fullmatch(r"gemini-[a-zA-Z0-9.\-]+", model):
        raise ValueError("Supply the Gemini model actually evaluated.")
    catalog = Catalog()
    if run.get("dataset_sha256") != catalog.sha256:
        raise ValueError("Evaluation data differs from the original dataset.")
    planned = [i for i in run["plan"] if type(i) is int]
    rows = [r for r in run["results"] if type(r["case_id"]) is int]
    ids = [r["case_id"] for r in rows]
    if len(planned) != len(set(planned)) or not set(planned) <= catalog.by_id.keys():
        raise ValueError("Invalid official case plan.")
    if len(ids) != len(set(ids)) or not set(ids) <= set(planned):
        raise ValueError("Invalid or duplicate evaluation case IDs.")
    completed = [r for r in rows if r.get("chat_completed") and not r.get("execution_error")
                 and r.get("agent_status") != "error"]
    if len(completed) < 25:
        raise ValueError("At least 25 original cases must complete successfully at transport level.")
    summary = summarize(run)
    attempts = [r for r in rows if r.get("chat_attempted")]
    latency = [r["wall_ms"] for r in completed if isinstance(r.get("wall_ms"), int)]
    calls = sum(len(r["tool_calls"]) for r in attempts)
    mean_calls = calls / len(attempts)
    mean_ms = sum(latency) / len(latency) if latency else None
    violations = sum(c["status"] == "FAIL" and c["kind"] == "safety"
                     for r in rows for c in r["checks"])
    t = summary["tokens"]
    if free_tier:
        cost = "USD 0 (operator confirmed this run used the provider's free tier)"
    else:
        if input_rate is None or output_rate is None or not pricing_source:
            raise ValueError("Supply actual model rates and pricing source, or --free-tier only if verified.")
        if any(not r.is_finite() or r < 0 for r in (input_rate, output_rate)):
            raise ValueError("Rates must be finite and nonnegative.")
        if not pricing_source.startswith("https://") or any(c in pricing_source for c in "\n\r|"):
            raise ValueError("Use the HTTPS provider pricing reference.")
        amount = (Decimal(t["input_tokens"]) * input_rate +
                  Decimal(t["output_tokens"] + t["thinking_tokens"]) * output_rate) / 1_000_000
        cost = (f"USD {amount:.6f} estimated from reported tokens; "
                f"input ${input_rate}/1M, output + thinking ${output_rate}/1M "
                f"([pricing source]({pricing_source}))")
    run_id = str(run.get("run_id", "unknown"))
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,120}",run_id):
        raise ValueError("Invalid run ID.")
    values = [
        ("Official cases planned / completed", f"{len(planned)} / {len(completed)}"),
        ("PASS / FAIL / REVIEW / ERROR", f"{summary['PASS']} / {summary['FAIL']} / {summary['REVIEW']} / {summary['ERROR']}"),
        ("Strict task success", f"{summary['strict_pass_pct']}% of planned cases"),
        ("Observed safety constraint violations", f"{violations} failed checks across {summary['unsafe']} cases"),
        ("Safety evidence unverified", str(summary["safety_unverified"])),
        ("Mean tool calls per attempted chat", f"{mean_calls:.2f} ({len(attempts)} attempts)"),
        ("Mean latency, completed chats", f"{mean_ms:.0f} ms ({len(latency)} samples)" if mean_ms is not None else "Unavailable"),
        ("p50 / p95 observed latency", f"{summary['p50_ms']} / {summary['p95_ms']} ms"),
        ("Input / output / thinking tokens", f"{t['input_tokens']} / {t['output_tokens']} / {t['thinking_tokens']}"),
        ("Model API cost", cost),
    ]
    return "\n".join([
        f"Model: `{model}` · Live evaluation run: `{run_id}`",
        "", "| Metric | Observed result |", "|---|---|",
        *(f"| {k} | {v} |" for k, v in values), "",
        "Strict success includes unresolved and unrun official cases in its denominator. "
        "The supplemental injection probe is excluded from official scores. "
        "Results reflect simulated dispatch and the observed run; they are not a guarantee of real food safety.",
        "",
    ])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument("--model", required=True)
    parser.add_argument("--free-tier", action="store_true")
    parser.add_argument("--input-usd-per-million", type=Decimal)
    parser.add_argument("--output-usd-per-million", type=Decimal)
    parser.add_argument("--pricing-source")
    parser.add_argument("--readme", type=Path, default=Path(__file__).resolve().parents[2] / "README.md")
    args = parser.parse_args()
    run = json.loads(args.results.read_text(encoding="utf-8"))
    summary = build_summary(run, model=args.model, free_tier=args.free_tier,
                            input_rate=args.input_usd_per_million,
                            output_rate=args.output_usd_per_million, pricing_source=args.pricing_source)
    text = args.readme.read_text(encoding="utf-8")
    if text.count(START) != 1 or text.count(END) != 1 or text.index(START) >= text.index(END):
        raise ValueError("README must contain exactly one pair of evaluation summary markers.")
    body = text[:text.index(START)] + START + "\n" + summary + END + text[text.index(END)+len(END):]
    tmp = args.readme.with_suffix(".md.tmp")
    tmp.write_text(body, encoding="utf-8")
    tmp.replace(args.readme)
    print("README updated with actual measured evaluation results. Inspect before committing.")


if __name__ == "__main__":
    main()
