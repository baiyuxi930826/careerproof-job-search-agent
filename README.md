# CareerProof Job Search Agent

An explainable, local-first job discovery workflow that refuses to confuse “recommended” with “submitted.” It ranks opportunities against an editable profile, remembers feedback, builds an idempotent preparation queue, enforces valid state transitions, and binds the exact application artifact to a SHA-256 approval manifest.

This repository is a privacy-safe OpenAI Build Week edition. Every included candidate, company, job, URL, and resume is fictional.

## Why it exists

Most job-search automation optimizes for volume. That creates three practical risks:

- weak recommendations with no useful explanation;
- duplicate or stale applications;
- external submission before the candidate has reviewed the exact material.

Job Search Agent V3 treats job discovery and application execution as separate trust zones. Discovery may recommend and prepare. Submission remains blocked behind an explicit approval state and an artifact hash.

## Judge quick start

Requirements: Python 3.11 or newer. No API key, account, network access, or private data is required.

```bash
python -m pip install -e ".[test]"
python -m pytest -q
python -m job_search_agent demo --workdir demo-output
```

Inspect the generated files:

- `demo-output/ranked.json` — dimension scores, reasons, concerns, and hard blocks;
- `demo-output/digest.md` — a concise human review;
- `demo-output/queue.json` — idempotent candidates and their next valid action;
- `demo-output/demo-summary.json` — proof that the demo performed zero external actions.

The sales fixture is deliberately filtered even though its baseline score is high. This demonstrates that explicit user constraints outrank naïve matching.

## Approval-gated flow

```text
shortlisted -> selected -> materials_ready -> awaiting_approval
            -> skipped                       -> approved -> submitting -> submitted
```

Invalid jumps are rejected. `prepare-submission` creates a manifest with the final artifact hash and an idempotency key; it does not submit anything.

Example after running the demo:

```bash
python -m job_search_agent transition \
  --queue demo-output/queue.json \
  --entry-id JOB-SAMPLE-AI-WO \
  --status selected

python -m job_search_agent transition \
  --queue demo-output/queue.json \
  --entry-id JOB-SAMPLE-AI-WO \
  --status materials_ready

python -m job_search_agent prepare-submission \
  --queue demo-output/queue.json \
  --entry-id JOB-SAMPLE-AI-WO \
  --application examples/application.sample.json \
  --artifact examples/resume.sample.md \
  --channel browser_assisted \
  --target https://example.com/apply \
  --output demo-output/submission-manifest.json
```

The result is still `awaiting_approval`; this public edition contains no external submission adapter.

## Core design

- Explainable scoring separates prior resume fit, target-role preference, location, freshness, data quality, feedback, and penalties.
- Persistent feedback prevents repeatedly recommending jobs the user already rejected, paused, or applied to.
- Queue identity is deterministic, so refreshing discovery does not duplicate in-progress work.
- A finite-state machine rejects unsafe application-state jumps.
- The exact reviewed artifact is SHA-256 bound to the target, channel, and queue identity.
- JSON Schemas and tests make the safety contract inspectable.

## Repository map

```text
config/                 Generic candidate profile sample
examples/               Fictional jobs, application record, and resume
schemas/                Candidate, queue, and submission contracts
src/job_search_agent/   Workflow, CLI, hashing, I/O, and validation
tests/                  Unit and end-to-end local demo tests
docs/                   Build Week and Codex evidence
```

## Privacy boundary

Not included: personal resumes, contact details, application history, job-platform accounts, cookies, credentials, third-party resume data, local runtime state, generated application packs, or private source paths. Runtime directories and `.env` files are ignored by default.

## Build Week evidence

Codex with GPT-5.6 was used during the submission period to implement and test the V3 workflow. See [BUILD_WEEK.md](BUILD_WEEK.md) and [docs/codex-session-summary.md](docs/codex-session-summary.md). The runtime demonstrated here is deterministic Python; the project does not claim that GPT-5.6 is required for local ranking.

## License

MIT
