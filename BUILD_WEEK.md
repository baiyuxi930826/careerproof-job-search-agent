# OpenAI Build Week contribution

## Eligible new work

The V3 workflow was implemented during the OpenAI Build Week submission period on July 18, 2026 (Asia/Shanghai; source session began July 17 UTC).

The eligible change set introduced:

- explainable multi-dimensional job ranking;
- persistent preference feedback;
- human-readable daily review;
- an idempotent application-preparation queue;
- a strict application state machine;
- SHA-256-bound submission manifests;
- CLI routes, schemas, tests, and an operational workflow skill.

The source implementation was committed in the private development workspace as:

- source commit: `7591273e373ded63faf0b9b6d42b3b84debb43ca`
- source branch: `codex/job-agent-v3-upgrade`

This public repository is a clean-room publication snapshot of the eligible source. It deliberately omits the private repository history because that history contains personal career materials and runtime records.

## How Codex and GPT-5.6 were used

Codex session:

- `/feedback` Session ID: `019f7137-6601-7813-9cff-48c83edf70b0`
- model recorded by the Codex session: `gpt-5.6-sol`
- workspace: the private job-search agent development workspace

Within that session, Codex with GPT-5.6:

1. translated the safety requirements into an explicit state machine;
2. implemented `workflow_v3.py` and the V3 CLI routes;
3. added schemas and regression tests;
4. found and corrected a ranking weakness where long job descriptions could overpower stronger title and tag evidence;
5. ran compile, skill, test, and Git checks;
6. committed the scoped source-only change set.

The original session finished with `39 passed` in the larger private test suite and validated the operational skill.

## Human decisions

The human owner determined:

- the problem to solve and the intended user;
- that recommendation must never imply permission to submit;
- the approval-required policy and stop conditions;
- which source and runtime data must remain private;
- the final product framing and publication scope.

## GPT-5.6 contribution boundary

GPT-5.6 was used through Codex for implementation, review, debugging, and verification. The public judge demo itself is deterministic, offline Python. No claim is made that the local scoring function calls GPT-5.6 at runtime.

## Public snapshot verification

```bash
python -m pip install -e ".[test]"
python -m pytest -q
python -m job_search_agent demo --workdir demo-output
```

The demo uses only fictional sample data and performs zero external actions.
