from __future__ import annotations

import json

from job_search_agent.cli import main


def test_demo_is_local_only_and_writes_judge_outputs(tmp_path) -> None:
    assert main(["demo", "--workdir", str(tmp_path)]) == 0

    summary = json.loads((tmp_path / "demo-summary.json").read_text(encoding="utf-8"))
    queue = json.loads((tmp_path / "queue.json").read_text(encoding="utf-8"))

    assert summary["analyzed"] == 3
    assert summary["external_actions"] == 0
    assert summary["hard_blocked"] == 1
    assert queue["mode"] == "approval_required"
    assert "not permission to submit" in queue["guardrail"]
