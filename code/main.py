"""Command-line entry point.

  python3 code/main.py preprocess [--only p1,p2,p3]      one-off LLM pre-passes (cached artifacts)
  python3 code/main.py run --run-id R [--cases scored|sample|case_1,case_2] [--on-exhausted wait|fallback]
  python3 code/main.py write --run-id R [--final]        output.csv from a run (fills gaps deterministically)
  python3 code/main.py debug --case case_71 [--run-id R] one case, prints the trace summary
  python3 code/main.py usage --run-id R                  evaluation/usage_report.md for a run
  python3 code/main.py export-traces --run-id R          latest trace per scored case -> code/traces/
  python3 code/main.py models                            list Gemini model IDs available to the key
  python3 code/main.py                                   full pipeline: preprocess, run scored, write
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from agent.runner import Checkpoint, Inputs, complete_with_fallback, run_cases
from config import CODE_DIR, REPO_DIR, Settings, load_settings
from data_access.loader import Dataset, load_dataset
from data_access.writer import write_output
from llm.client import LLMClient, build_client
from llm.usage import UsageLedger, load_entries, usage_report
from preprocess.classify_texts import classify_texts
from preprocess.describe_media import describe_media, load_media_descriptions
from preprocess.describe_windows import describe_windows, load_window_descriptions
from preprocess.extract_contribution import extract_contribution_terms, load_contribution_terms
from preprocess.extract_rules import extract_rules, load_rules
from tools.text_labels import TextLabelStore

log = logging.getLogger("main")


def _client(settings: Settings, run_id: str, cache: bool = True) -> LLMClient | None:
    if not any(settings.has_key.values()):
        log.warning("no API keys found in the environment; running the deterministic core only")
        return None
    return build_client(settings, UsageLedger(settings.runs_dir / run_id / "usage.jsonl"), cache_enabled=cache)


def _inputs(settings: Settings, dataset: Dataset) -> Inputs:
    art = settings.artifacts_dir
    return Inputs(dataset, TextLabelStore.load(art / "text_labels.json"), load_rules(art / "request_rules.json"),
                  load_media_descriptions(art / "media_descriptions.json"),
                  load_window_descriptions(art / "window_descriptions.json"),
                  load_contribution_terms(art / "contribution_terms.json"))


def cmd_preprocess(settings: Settings, dataset: Dataset, only: set[str]) -> None:
    client = _client(settings, "preprocess")
    if client is None:
        raise SystemExit("preprocess needs GEMINI_API_KEY (or GROQ_API_KEY) in .env")
    if "p1" in only:
        labels = classify_texts(dataset, client, settings.artifacts_dir / "text_labels.json")
        log.info("P1 done: %d labels", len(labels))
    if "p1c" in only:
        terms = extract_contribution_terms(dataset, client, settings.artifacts_dir / "contribution_terms.json")
        log.info("P1c done: %d contribution terms", len(terms))
    if "p2" in only:
        rules = extract_rules(dataset, client, settings.artifacts_dir / "request_rules.json")
        log.info("P2 done: %d rule sets", len(rules))
    if "p3" in only:
        paths = sorted({p for ad in dataset.ads.values() for p in ad.media_paths})
        media = describe_media(client, dataset.root, settings.artifacts_dir / "media_descriptions.json", paths)
        log.info("P3 done: %d descriptions", len(media))
    if "p3b" in only:
        windows = describe_windows(client, dataset, settings.artifacts_dir / "window_descriptions.json")
        log.info("P3b done: %d window descriptions", len(windows))


def _case_ids(dataset: Dataset, spec: str) -> list[str]:
    if spec == "scored":
        return dataset.scored_case_ids
    if spec == "sample":
        return dataset.sample_case_ids
    return [c.strip() for c in spec.split(",") if c.strip()]


def cmd_run(settings: Settings, dataset: Dataset, run_id: str, cases: str, on_exhausted: str, cache: bool,
            redo: frozenset[str] = frozenset()) -> None:
    client = _client(settings, run_id, cache)
    run_cases(_inputs(settings, dataset), client, settings, _case_ids(dataset, cases),
              settings.runs_dir / run_id, on_exhausted, redo)


def cmd_write(settings: Settings, dataset: Dataset, run_id: str, out: Path, final: bool) -> None:
    inputs = _inputs(settings, dataset)
    run_dir = settings.runs_dir / run_id
    results = complete_with_fallback(inputs, Checkpoint(run_dir).done(), dataset.scored_case_ids, run_dir, final)
    write_output([results[c]["row"] for c in dataset.scored_case_ids], out, dataset.scored_case_ids)
    fallback = sum(1 for c in dataset.scored_case_ids if results[c]["flags"].get("llm_fallback"))
    print(f"wrote {out} with {len(dataset.scored_case_ids)} rows ({fallback} deterministic fallback rows)")


def cmd_debug(settings: Settings, dataset: Dataset, case_id: str, run_id: str) -> None:
    run_cases(_inputs(settings, dataset), _client(settings, run_id), settings, [case_id], settings.runs_dir / run_id)
    traces = (settings.runs_dir / run_id / "traces.jsonl").read_text(encoding="utf-8").splitlines()
    trace = next(json.loads(t) for t in reversed(traces) if json.loads(t)["case_id"] == case_id)
    print(json.dumps({"flags": trace["flags"], "plan": trace["plan"], "gate": trace["gate"]}, indent=1)[:6000])


def cmd_export_traces(settings: Settings, dataset: Dataset, run_id: str) -> None:
    """Latest trace per scored case (redone cases append newer records) -> code/traces/<run_id>_traces.jsonl."""
    latest: dict[str, str] = {}
    for line in (settings.runs_dir / run_id / "traces.jsonl").read_text(encoding="utf-8").splitlines():
        latest[json.loads(line)["case_id"]] = line
    missing = [c for c in dataset.scored_case_ids if c not in latest]
    out = CODE_DIR / "traces" / f"{run_id}_traces.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(latest[c] + "\n" for c in dataset.scored_case_ids if c in latest), encoding="utf-8")
    print(f"wrote {out}: {len(dataset.scored_case_ids) - len(missing)} unique traces, missing {len(missing)}")


def cmd_usage(settings: Settings, run_id: str, requests: int) -> None:
    """Pre-pass calls (artifacts the run depends on) plus every call of the scored run."""
    ledgers = [settings.runs_dir / "preprocess" / "usage.jsonl", settings.runs_dir / run_id / "usage.jsonl"]
    entries = load_entries(ledgers)
    out = CODE_DIR / "evaluation" / "usage_report.md"
    out.write_text(usage_report(entries, requests, f"run {run_id}"), encoding="utf-8")
    print(f"wrote {out}")


def main(argv: list[str]) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", nargs="?", default="all",
                        choices=["all", "preprocess", "run", "write", "debug", "usage", "models", "export-traces"])
    parser.add_argument("--only", default="p1,p1c,p2,p3,p3b")
    parser.add_argument("--run-id", default="final")
    parser.add_argument("--cases", default="scored")
    parser.add_argument("--case")
    parser.add_argument("--on-exhausted", choices=["wait", "fallback"], default="wait")
    parser.add_argument("--no-cache", action="store_true")
    parser.add_argument("--redo", default="", help="run: comma-separated finished cases to run again")
    parser.add_argument("--final", action="store_true", help="write: record fallback rows in the run checkpoint")
    parser.add_argument("--out", default=str(REPO_DIR / "output.csv"))
    args = parser.parse_args(argv)
    settings = load_settings()
    dataset = load_dataset(settings.dataset_dir)
    if args.command == "preprocess":
        cmd_preprocess(settings, dataset, set(args.only.split(",")))
    elif args.command == "run":
        redo = frozenset(c.strip() for c in args.redo.split(",") if c.strip())
        cmd_run(settings, dataset, args.run_id, args.cases, args.on_exhausted, not args.no_cache, redo)
    elif args.command == "write":
        cmd_write(settings, dataset, args.run_id, Path(args.out), args.final)
    elif args.command == "debug":
        cmd_debug(settings, dataset, args.case, args.run_id)
    elif args.command == "export-traces":
        cmd_export_traces(settings, dataset, args.run_id)
    elif args.command == "usage":
        cmd_usage(settings, args.run_id, len(dataset.scored_case_ids))
    elif args.command == "models":
        from llm.gemini_backend import GeminiBackend

        print("\n".join(GeminiBackend().list_models()))
    else:
        cmd_preprocess(settings, dataset, {"p1", "p1c", "p2", "p3", "p3b"})
        cmd_run(settings, dataset, args.run_id, "scored", "fallback", True)
        cmd_write(settings, dataset, args.run_id, Path(args.out), final=True)
        cmd_usage(settings, args.run_id, len(dataset.scored_case_ids))
        cmd_export_traces(settings, dataset, args.run_id)


if __name__ == "__main__":
    main(sys.argv[1:])
