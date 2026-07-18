from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .io import read_json, write_json, write_text
from .workflow_v3 import (
    DEFAULT_PROFILE_PATH,
    build_application_queue,
    build_daily_digest,
    enrich_ranked_jobs,
    load_candidate_profile,
    prepare_submission_manifest,
    read_feedback,
    record_feedback,
    update_queue_entry,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SAMPLE_JOBS = PROJECT_ROOT / "examples" / "ranked_jobs.sample.json"


def _path(value: str) -> Path:
    return Path(value).expanduser().resolve()


def _write_or_print(payload: Any, output: str | None) -> None:
    if output:
        write_json(_path(output), payload)
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))


def command_rank(args: argparse.Namespace) -> int:
    profile = load_candidate_profile(_path(args.profile))
    feedback = read_feedback(_path(args.feedback)) if args.feedback else {}
    ranked = read_json(_path(args.input))
    enriched = enrich_ranked_jobs(ranked, profile, feedback=feedback)
    _write_or_print(enriched, args.output)
    return 0


def command_digest(args: argparse.Namespace) -> int:
    profile = load_candidate_profile(_path(args.profile))
    ranked = read_json(_path(args.ranked))
    digest = build_daily_digest(ranked, profile)
    if args.output:
        write_text(_path(args.output), digest)
    else:
        print(digest)
    return 0


def command_queue(args: argparse.Namespace) -> int:
    profile = load_candidate_profile(_path(args.profile))
    ranked = read_json(_path(args.ranked))
    existing = read_json(_path(args.existing)) if args.existing else None
    queue = build_application_queue(ranked, profile, existing=existing)
    _write_or_print(queue, args.output)
    return 0


def command_feedback(args: argparse.Namespace) -> int:
    item = record_feedback(
        _path(args.store),
        job_fingerprint=args.fingerprint,
        decision=args.decision,
        reason=args.reason,
    )
    print(json.dumps(item, ensure_ascii=False, indent=2))
    return 0


def command_transition(args: argparse.Namespace) -> int:
    entry = update_queue_entry(
        _path(args.queue),
        entry_id=args.entry_id,
        status=args.status,
        note=args.note,
    )
    print(json.dumps(entry, ensure_ascii=False, indent=2))
    return 0


def command_prepare_submission(args: argparse.Namespace) -> int:
    manifest = prepare_submission_manifest(
        queue_path=_path(args.queue),
        entry_id=args.entry_id,
        application_path=_path(args.application),
        artifact_path=_path(args.artifact),
        channel=args.channel,
        target=args.target,
    )
    _write_or_print(manifest, args.output)
    return 0


def command_demo(args: argparse.Namespace) -> int:
    workdir = _path(args.workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    profile = load_candidate_profile(_path(args.profile))
    source = read_json(_path(args.input))
    ranked = enrich_ranked_jobs(source, profile)
    queue = build_application_queue(ranked, profile)
    write_json(workdir / "ranked.json", ranked)
    write_text(workdir / "digest.md", build_daily_digest(ranked, profile))
    write_json(workdir / "queue.json", queue)
    summary = {
        "analyzed": len(ranked),
        "queued": queue["entry_count"],
        "hard_blocked": sum(bool(item.get("hard_blocked")) for item in ranked),
        "outputs": ["ranked.json", "digest.md", "queue.json"],
        "external_actions": 0,
        "guardrail": queue["guardrail"],
    }
    write_json(workdir / "demo-summary.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="job-search-agent",
        description="Explainable job ranking and approval-gated application preparation.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    rank = sub.add_parser("rank", help="enrich pre-ranked jobs with explanations and safety signals")
    rank.add_argument("--input", required=True)
    rank.add_argument("--profile", default=str(DEFAULT_PROFILE_PATH))
    rank.add_argument("--feedback")
    rank.add_argument("--output")
    rank.set_defaults(func=command_rank)

    digest = sub.add_parser("digest", help="render a human-readable daily review")
    digest.add_argument("--ranked", required=True)
    digest.add_argument("--profile", default=str(DEFAULT_PROFILE_PATH))
    digest.add_argument("--output")
    digest.set_defaults(func=command_digest)

    queue = sub.add_parser("queue", help="build or refresh an idempotent preparation queue")
    queue.add_argument("--ranked", required=True)
    queue.add_argument("--profile", default=str(DEFAULT_PROFILE_PATH))
    queue.add_argument("--existing")
    queue.add_argument("--output")
    queue.set_defaults(func=command_queue)

    feedback = sub.add_parser("feedback", help="record a local preference for a job fingerprint")
    feedback.add_argument("--store", default="state/feedback.jsonl")
    feedback.add_argument("--fingerprint", required=True)
    feedback.add_argument(
        "--decision",
        required=True,
        choices=["interested", "not_interested", "applied", "pause", "clear"],
    )
    feedback.add_argument("--reason", default="")
    feedback.set_defaults(func=command_feedback)

    transition = sub.add_parser("transition", help="apply one valid queue state transition")
    transition.add_argument("--queue", required=True)
    transition.add_argument("--entry-id", required=True)
    transition.add_argument("--status", required=True)
    transition.add_argument("--note", default="")
    transition.set_defaults(func=command_transition)

    prepare = sub.add_parser(
        "prepare-submission",
        help="bind a reviewed artifact hash to an awaiting-approval manifest; never submits",
    )
    prepare.add_argument("--queue", required=True)
    prepare.add_argument("--entry-id", required=True)
    prepare.add_argument("--application", required=True)
    prepare.add_argument("--artifact", required=True)
    prepare.add_argument(
        "--channel",
        required=True,
        choices=["browser_assisted", "email", "platform_api"],
    )
    prepare.add_argument("--target", required=True)
    prepare.add_argument("--output")
    prepare.set_defaults(func=command_prepare_submission)

    demo = sub.add_parser("demo", help="run the complete local-only judge demo")
    demo.add_argument("--input", default=str(DEFAULT_SAMPLE_JOBS))
    demo.add_argument("--profile", default=str(DEFAULT_PROFILE_PATH))
    demo.add_argument("--workdir", default="demo-output")
    demo.set_defaults(func=command_demo)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))
