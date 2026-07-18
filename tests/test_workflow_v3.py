from __future__ import annotations

import datetime as dt
import json

import pytest

from job_search_agent.io import write_json
from job_search_agent.workflow_v3 import (
    build_application_queue,
    build_daily_digest,
    enrich_ranked_jobs,
    load_candidate_profile,
    prepare_submission_manifest,
    read_feedback,
    record_feedback,
    update_queue_entry,
)


def _profile() -> dict:
    return {
        "schema_version": "2026-07-18",
        "interaction": {"language": "zh-CN", "daily_digest_limit": 5},
        "search": {
            "minimum_score": 55,
            "freshness_days": 30,
            "target_role_groups": [
                {"name": "AI Agent", "priority": 1, "terms": ["ai agent", "llm"]},
                {"name": "PMO", "priority": 3, "terms": ["pmo"]},
            ],
            "preferred_locations": ["remote", "远程"],
            "blocked_locations": [],
            "hard_exclude_title_terms": ["sales", "销售"],
            "soft_exclude_terms": ["unpaid"],
        },
        "application": {
            "mode": "approval_required",
            "daily_prepare_limit": 3,
            "daily_submit_limit": 2,
            "auto_prepare_tiers": ["A", "B"],
        },
    }


def _ranked(title: str, description: str, *, score: float = 72, fingerprint: str = "abc123") -> dict:
    return {
        "fit_score": score,
        "matched_terms": ["llm", "agent"],
        "missing_terms": ["kubernetes"],
        "best_resume_path": "resume.md",
        "job": {
            "fingerprint": fingerprint,
            "title": title,
            "company": "Example",
            "description": description,
            "published_at": "2026-07-17T00:00:00Z",
            "original_url": f"https://example.com/jobs/{fingerprint}",
            "location": "Remote",
            "remote": "Remote",
            "salary": "20k-35k",
            "source": "fixture",
            "tags": ["AI"],
            "categories": ["Engineering"],
        },
    }


def test_default_candidate_profile_is_loadable() -> None:
    profile = load_candidate_profile()

    assert profile["search"]["target_role_groups"]
    assert profile["application"]["mode"] == "approval_required"


def test_enriched_ranking_explains_good_fit_and_blocks_sales() -> None:
    now = dt.datetime(2026, 7, 18, tzinfo=dt.timezone.utc)
    good = _ranked("AI Agent Engineer", "Build LLM agent workflow systems.", fingerprint="good")
    bad = _ranked("Enterprise Sales", "Sell AI products to customers.", fingerprint="bad")

    enriched = enrich_ranked_jobs([bad, good], _profile(), now=now)
    by_id = {item["job"]["fingerprint"]: item for item in enriched}

    assert by_id["good"]["fit_score"] > by_id["bad"]["fit_score"]
    assert by_id["good"]["role_family"] == "AI Agent"
    assert by_id["good"]["recommendation_reasons"]
    assert by_id["bad"]["hard_blocked"] is True
    assert by_id["bad"]["recommended_action"] == "skip"


def test_feedback_is_persistent_and_prevents_repeat_recommendation(tmp_path) -> None:
    feedback_path = tmp_path / "feedback.jsonl"
    record_feedback(
        feedback_path,
        job_fingerprint="skip-me",
        decision="not_interested",
        reason="方向不合适",
    )

    feedback = read_feedback(feedback_path)
    enriched = enrich_ranked_jobs(
        [_ranked("AI Agent Engineer", "LLM workflow", fingerprint="skip-me")],
        _profile(),
        feedback=feedback,
        now=dt.datetime(2026, 7, 18, tzinfo=dt.timezone.utc),
    )

    assert feedback["skip-me"]["reason"] == "方向不合适"
    assert enriched[0]["hard_blocked"] is True
    assert enriched[0]["recommended_action"] == "skip"


def test_queue_is_idempotent_and_preserves_in_progress_status() -> None:
    enriched = enrich_ranked_jobs(
        [_ranked("AI Agent Engineer", "Build LLM agent workflow systems.", fingerprint="queue-job")],
        _profile(),
        now=dt.datetime(2026, 7, 18, tzinfo=dt.timezone.utc),
    )
    first = build_application_queue(enriched, _profile())
    first["entries"][0]["status"] = "selected"
    second = build_application_queue(enriched, _profile(), existing=first)

    assert second["entry_count"] == 1
    assert second["entries"][0]["status"] == "selected"
    assert second["entries"][0]["idempotency_key"] == first["entries"][0]["idempotency_key"]


def test_queue_transition_and_submission_manifest(tmp_path) -> None:
    enriched = enrich_ranked_jobs(
        [_ranked("AI Agent Engineer", "Build LLM agent workflow systems.", fingerprint="submit-job")],
        _profile(),
        now=dt.datetime(2026, 7, 18, tzinfo=dt.timezone.utc),
    )
    queue = build_application_queue(enriched, _profile())
    queue_path = tmp_path / "queue.json"
    write_json(queue_path, queue)
    entry_id = queue["entries"][0]["entry_id"]

    update_queue_entry(queue_path, entry_id=entry_id, status="selected", note="值得投")
    update_queue_entry(queue_path, entry_id=entry_id, status="materials_ready")

    app_path = tmp_path / "application.json"
    artifact_path = tmp_path / "resume.md"
    write_json(app_path, {"schema_version": "2026-07-18", "status": "reviewed"})
    artifact_path.write_text("reviewed resume", encoding="utf-8")
    manifest = prepare_submission_manifest(
        queue_path=queue_path,
        entry_id=entry_id,
        application_path=app_path,
        artifact_path=artifact_path,
        channel="browser_assisted",
        target="https://example.com/apply",
    )

    assert manifest["action"] == "platform_apply"
    assert manifest["status"] == "awaiting_approval"
    assert len(manifest["artifact_hash"]) == 64
    assert len(manifest["submission_idempotency_key"]) == 64


def test_invalid_queue_transition_is_rejected(tmp_path) -> None:
    queue_path = tmp_path / "queue.json"
    write_json(
        queue_path,
        {
            "schema_version": "2026-07-18",
            "entries": [{"entry_id": "JOB-1", "status": "shortlisted"}],
        },
    )

    with pytest.raises(ValueError, match="Invalid queue transition"):
        update_queue_entry(queue_path, entry_id="JOB-1", status="submitted")


def test_digest_is_human_readable() -> None:
    enriched = enrich_ranked_jobs(
        [_ranked("AI Agent Engineer", "Build LLM agent workflow systems.", fingerprint="digest")],
        _profile(),
        now=dt.datetime(2026, 7, 18, tzinfo=dt.timezone.utc),
    )

    digest = build_daily_digest(enriched, _profile(), generated_at="2026-07-18T00:00:00Z")

    assert "今天值得优先看" in digest
    assert "为什么适合" in digest
    assert "投递前注意" in digest
    assert json.dumps(enriched, ensure_ascii=False)
