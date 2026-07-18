# Devpost submission draft

## Project name

CareerProof Job Search Agent

## Tagline

Explainable job discovery that prepares applications without ever submitting behind your back.

## Category

Apps for Your Life

## Inspiration

Job-search tools often optimize for application volume, while candidates need confidence: why is this role relevant, have I already acted on it, and exactly which version of my materials would be sent? We built a local-first workflow where discovery can help aggressively but external action remains permissioned.

## What it does

Job Search Agent V3 takes a set of job opportunities and an editable candidate profile, then produces transparent dimension scores, fit reasons, concerns, and hard filters. It remembers feedback, prevents duplicate queue entries, and guides each opportunity through a finite-state preparation workflow. Before any submission can be considered, it binds the exact reviewed artifact to the target and channel with SHA-256 and produces an `awaiting_approval` manifest.

The judge demo is offline, uses fictional data, and performs zero external actions.

## How we built it

The project is a dependency-free Python 3.11 package with an inspectable CLI, JSON Schemas, deterministic hashing, local state, and pytest coverage. The public Build Week edition strips all private resumes, historical applications, runtime outputs, account data, and credentials.

Codex with GPT-5.6 was used to turn the safety policy into the V3 state machine, implement the workflow and CLI routes, add schemas and regression tests, diagnose a ranking issue, and verify the source-only change set. The `/feedback` Session ID is `019f7137-6601-7813-9cff-48c83edf70b0`.

## Challenges

The hardest design problem was keeping helpful automation separate from authorization. A high score must not bypass a hard user constraint, refreshing the job pool must not duplicate in-progress work, and changing one byte of the final material must invalidate the approval identity.

## Accomplishments

- Explainable scoring with user constraints that outrank baseline fit.
- Persistent feedback and deterministic queue identities.
- A strict state machine that rejects unsafe jumps.
- Artifact-hash-bound, idempotent submission preparation.
- A complete local judge path with no accounts or API keys.
- A privacy-safe public snapshot derived from a private real-world workflow.

## What we learned

Trustworthy personal agents need explicit state and provenance more than they need another autonomous “apply” button. Making the safe path easy to inspect also made the system easier to test.

## What's next

- Add opt-in job-source adapters with source-specific tests.
- Add human-reviewed answer cards for platform questions.
- Add a receipt protocol for approved adapters.
- Evaluate explanation quality and recommendation calibration on public benchmark fixtures.

## Built with

Python, pytest, JSON Schema, SHA-256, Codex, GPT-5.6

## Created by

I used Codex with GPT-5.6 to implement and review the V3 ranking, feedback, queue, state-machine, schema, and test changes during the Build Week period. I made the product, permission, privacy, and publication decisions, and reviewed the final public snapshot. GPT-5.6 was used through Codex for development; the local judge demo is deterministic Python and does not claim a runtime model call.

## Three-minute demo outline

1. **0:00–0:20 — Problem:** show why “recommended” must not mean “submitted.”
2. **0:20–0:45 — Setup:** show the generic candidate profile and three fictional jobs; point out that no API key or account is needed.
3. **0:45–1:20 — Explainable ranking:** run the demo and compare the AI workflow role with the deliberately high-baseline sales role that is hard-filtered.
4. **1:20–1:50 — Memory and idempotency:** show the feedback store and that rebuilding the queue preserves an in-progress entry instead of duplicating it.
5. **1:50–2:25 — Safety state machine:** attempt an invalid jump, then follow `selected -> materials_ready`.
6. **2:25–2:45 — Hash-bound manifest:** generate the manifest and show `artifact_hash`, `submission_idempotency_key`, and `status: awaiting_approval`.
7. **2:45–2:58 — Codex evidence:** show `BUILD_WEEK.md`, the `/feedback` Session ID, and the tests.
