from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path
from typing import Any

from .hashing import sha256_file
from .io import read_json, utc_now, write_json, write_text
from .paths import AGENT_ROOT, DEFAULT_STATE_DIR


SCHEMA_VERSION = "2026-07-18"
DEFAULT_PROFILE_PATH = AGENT_ROOT / "config" / "candidate_profile.sample.json"
DEFAULT_FEEDBACK_PATH = DEFAULT_STATE_DIR / "job_sources" / "feedback.jsonl"
DEFAULT_QUEUE_PATH = DEFAULT_STATE_DIR / "job_sources" / "application_queue.json"

TERMINAL_QUEUE_STATUSES = {"submitted", "skipped", "withdrawn", "expired"}
QUEUE_TRANSITIONS: dict[str, set[str]] = {
    "shortlisted": {"selected", "skipped"},
    "selected": {"materials_ready", "skipped"},
    "materials_ready": {"awaiting_approval", "skipped"},
    "awaiting_approval": {"approved", "skipped"},
    "approved": {"submitting", "skipped"},
    "submitting": {"submitted", "failed"},
    "failed": {"approved", "skipped"},
    "submitted": {"withdrawn"},
    "skipped": set(),
    "withdrawn": set(),
    "expired": set(),
}


def load_candidate_profile(path: Path | None = None) -> dict[str, Any]:
    profile_path = path or DEFAULT_PROFILE_PATH
    profile = read_json(profile_path)
    required = {"schema_version", "search", "application", "interaction"}
    missing = sorted(required - set(profile))
    if missing:
        raise ValueError(f"Candidate profile is missing required keys: {', '.join(missing)}")
    if not isinstance(profile.get("search", {}).get("target_role_groups"), list):
        raise ValueError("Candidate profile search.target_role_groups must be a list")
    return profile


def read_feedback(path: Path = DEFAULT_FEEDBACK_PATH) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    latest: dict[str, dict[str, Any]] = {}
    for line in path.read_text(encoding="utf-8-sig", errors="ignore").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        fingerprint = str(item.get("job_fingerprint") or "")
        if fingerprint:
            latest[fingerprint] = item
    return latest


def record_feedback(
    path: Path,
    *,
    job_fingerprint: str,
    decision: str,
    reason: str = "",
    source: str = "user",
) -> dict[str, Any]:
    allowed = {"interested", "not_interested", "applied", "pause", "clear"}
    if decision not in allowed:
        raise ValueError(f"Unsupported decision {decision!r}; choose from {', '.join(sorted(allowed))}")
    payload = {
        "schema_version": SCHEMA_VERSION,
        "recorded_at": utc_now(),
        "job_fingerprint": job_fingerprint,
        "decision": decision,
        "reason": reason,
        "source": source,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")
    return payload


def enrich_ranked_jobs(
    ranked: list[dict[str, Any]],
    profile: dict[str, Any],
    *,
    feedback: dict[str, dict[str, Any]] | None = None,
    now: dt.datetime | None = None,
) -> list[dict[str, Any]]:
    feedback = feedback or {}
    now = now or dt.datetime.now(dt.timezone.utc)
    search = profile.get("search", {})
    minimum_score = float(search.get("minimum_score", 60))
    enriched: list[dict[str, Any]] = []

    for original in ranked:
        item = dict(original)
        job = dict(item.get("job") or {})
        title = str(job.get("title") or "")
        text = _job_text(job)
        fingerprint = str(job.get("fingerprint") or "")
        latest_feedback = feedback.get(fingerprint, {})

        legacy_fit = float(item.get("fit_score") or 0)
        role_text = " ".join(
            [
                title,
                str(job.get("job_type") or ""),
                " ".join(job.get("tags") or []),
                " ".join(job.get("categories") or []),
            ]
        ).lower()
        role_score, role_family, role_reasons = _role_score(
            role_text,
            text,
            search.get("target_role_groups", []),
        )
        location_score, location_reason = _location_score(text, search)
        freshness_score, freshness_reason = _freshness_score(str(job.get("published_at") or ""), now)
        quality_score = _data_quality_score(job)
        hard_blocks = _hard_blocks(title, search)
        soft_penalty, soft_concerns = _soft_penalty(text, search)

        feedback_boost = 0.0
        feedback_decision = str(latest_feedback.get("decision") or "")
        if feedback_decision == "interested":
            feedback_boost = 6.0
        elif feedback_decision in {"not_interested", "applied", "pause"}:
            hard_blocks.append(f"历史反馈：{feedback_decision}")

        score = (
            legacy_fit * 0.45
            + role_score * 0.25
            + location_score * 0.10
            + freshness_score * 0.10
            + quality_score * 0.10
            + soft_penalty
            + feedback_boost
        )
        score = round(max(0.0, min(100.0, score)), 2)
        if hard_blocks:
            score = min(score, minimum_score - 0.01)

        tier = _score_tier(score, minimum_score)
        concerns = list(soft_concerns)
        missing_terms = [str(value) for value in item.get("missing_terms", [])[:5] if value]
        if missing_terms:
            concerns.append("待核对能力缺口：" + "、".join(missing_terms))
        if not str(job.get("salary") or "").strip():
            concerns.append("薪资未披露")
        if not str(job.get("company") or "").strip():
            concerns.append("公司信息不完整")
        if hard_blocks:
            concerns.extend(hard_blocks)

        reasons = role_reasons
        if location_reason:
            reasons.append(location_reason)
        if freshness_reason:
            reasons.append(freshness_reason)
        if legacy_fit >= 60:
            reasons.append(f"现有简历证据匹配度较高（{legacy_fit:.0f}）")
        elif legacy_fit >= 40:
            reasons.append(f"现有简历有部分可迁移证据（{legacy_fit:.0f}）")

        item.update(
            {
                "schema_version": SCHEMA_VERSION,
                "fit_score": score,
                "fit_tier": tier,
                "recommended_action": _recommended_action(score, minimum_score, hard_blocks),
                "role_family": role_family,
                "score_dimensions": {
                    "legacy_resume_fit": round(legacy_fit, 2),
                    "role_preference": round(role_score, 2),
                    "location": round(location_score, 2),
                    "freshness": round(freshness_score, 2),
                    "data_quality": round(quality_score, 2),
                    "soft_penalty": round(soft_penalty, 2),
                    "feedback_boost": round(feedback_boost, 2),
                },
                "recommendation_reasons": _dedupe(reasons)[:6],
                "concerns": _dedupe(concerns)[:8],
                "hard_blocked": bool(hard_blocks),
                "feedback": latest_feedback or None,
                "job": job,
            }
        )
        enriched.append(item)

    return sorted(enriched, key=lambda value: float(value.get("fit_score") or 0), reverse=True)


def build_daily_digest(
    ranked: list[dict[str, Any]],
    profile: dict[str, Any],
    *,
    generated_at: str | None = None,
) -> str:
    generated_at = generated_at or utc_now()
    display_limit = int(profile.get("interaction", {}).get("daily_digest_limit", 10))
    recommended = [item for item in ranked if item.get("recommended_action") in {"prepare_now", "review"}]
    blocked = [item for item in ranked if item.get("hard_blocked")]
    lines = [
        "# 今日岗位简报",
        "",
        f"- 生成时间：{generated_at}",
        f"- 已分析：{len(ranked)} 个岗位",
        f"- 建议进入候选：{len(recommended)} 个",
        f"- 已过滤：{len(blocked)} 个",
        "",
        "## 今天值得优先看",
        "",
    ]
    if not recommended:
        lines.append("今天没有达到门槛的岗位。Agent 不会为了凑数建议投递。")
    for index, item in enumerate(recommended[:display_limit], start=1):
        job = item.get("job") or {}
        lines.extend(
            [
                f"### {index}. {job.get('title') or '未命名岗位'}｜{job.get('company') or '公司待确认'}",
                "",
                f"- 推荐等级：{item.get('fit_tier')}（{item.get('fit_score')} 分）",
                f"- 岗位方向：{item.get('role_family') or '待判断'}",
                f"- 为什么适合：{'；'.join(item.get('recommendation_reasons') or ['暂无充分理由'])}",
                f"- 投递前注意：{'；'.join(item.get('concerns') or ['暂无明显风险'])}",
                f"- 建议动作：{_action_label(str(item.get('recommended_action') or 'review'))}",
                f"- 链接：{job.get('original_url') or job.get('url') or '缺失'}",
                "",
            ]
        )

    lines.extend(["## 本轮不建议投", ""])
    if not blocked:
        lines.append("没有命中硬过滤条件的岗位。")
    for item in blocked[:5]:
        job = item.get("job") or {}
        lines.append(
            f"- {job.get('title') or '未命名岗位'}｜{job.get('company') or '公司待确认'}："
            + "；".join(item.get("concerns") or ["命中过滤条件"])
        )

    lines.extend(
        [
            "",
            "## 下一步",
            "",
            "1. 对 A 级岗位先生成定制简历、回答卡和投递材料。",
            "2. 对 B 级岗位只补关键证据，不做大幅重写。",
            "3. 任何真实投递都必须绑定最终材料哈希并经过逐岗位审批。",
            "",
        ]
    )
    return "\n".join(lines)


def build_application_queue(
    ranked: list[dict[str, Any]],
    profile: dict[str, Any],
    *,
    existing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    existing = existing or {}
    previous_by_key = {
        str(entry.get("idempotency_key") or ""): entry
        for entry in existing.get("entries", [])
        if entry.get("idempotency_key")
    }
    application = profile.get("application", {})
    queue_limit = int(application.get("daily_prepare_limit", 5))
    allowed_tiers = set(application.get("auto_prepare_tiers", ["A"]))
    candidates = [
        item
        for item in ranked
        if item.get("fit_tier") in allowed_tiers and not item.get("hard_blocked")
    ][:queue_limit]

    entries: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for item in candidates:
        job = item.get("job") or {}
        fingerprint = str(job.get("fingerprint") or "")
        key = _idempotency_key(fingerprint, str(job.get("original_url") or job.get("url") or ""))
        previous = previous_by_key.get(key, {})
        now = utc_now()
        entry = {
            "entry_id": str(previous.get("entry_id") or f"JOB-{fingerprint[:12].upper()}"),
            "idempotency_key": key,
            "job_fingerprint": fingerprint,
            "status": str(previous.get("status") or "shortlisted"),
            "first_seen_at": str(previous.get("first_seen_at") or now),
            "last_seen_at": now,
            "fit_score": item.get("fit_score"),
            "fit_tier": item.get("fit_tier"),
            "role_family": item.get("role_family"),
            "company": job.get("company"),
            "role": job.get("title"),
            "job_url": job.get("original_url") or job.get("url"),
            "source": job.get("source"),
            "best_resume_path": item.get("best_resume_path"),
            "recommended_channel": _recommended_channel(job),
            "recommendation_reasons": item.get("recommendation_reasons", []),
            "concerns": item.get("concerns", []),
            "next_action": _queue_next_action(str(previous.get("status") or "shortlisted")),
            "notes": previous.get("notes", []),
        }
        entries.append(entry)
        seen_keys.add(key)

    for previous in existing.get("entries", []):
        key = str(previous.get("idempotency_key") or "")
        status = str(previous.get("status") or "")
        if key and key not in seen_keys and status not in TERMINAL_QUEUE_STATUSES:
            entries.append(previous)

    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": utc_now(),
        "mode": str(application.get("mode") or "approval_required"),
        "entry_count": len(entries),
        "entries": entries,
        "guardrail": "A queue entry is not permission to submit. The exact submission manifest must pass platform_apply approval.",
    }


def write_application_queue_markdown(path: Path, queue: dict[str, Any]) -> None:
    lines = [
        "# 投递候选队列",
        "",
        f"- 生成时间：{queue.get('generated_at')}",
        f"- 候选数：{queue.get('entry_count')}",
        f"- 模式：{queue.get('mode')}",
        "",
    ]
    for index, entry in enumerate(queue.get("entries", []), start=1):
        lines.extend(
            [
                f"## {index}. {entry.get('role')}｜{entry.get('company')}",
                "",
                f"- ID：{entry.get('entry_id')}",
                f"- 状态：{entry.get('status')}",
                f"- 推荐：{entry.get('fit_tier')} / {entry.get('fit_score')} 分",
                f"- 渠道：{entry.get('recommended_channel')}",
                f"- 下一步：{entry.get('next_action')}",
                f"- 链接：{entry.get('job_url')}",
                "",
            ]
        )
    write_text(path, "\n".join(lines).rstrip() + "\n")


def update_queue_entry(
    queue_path: Path,
    *,
    entry_id: str,
    status: str,
    note: str = "",
) -> dict[str, Any]:
    queue = read_json(queue_path)
    target = next((item for item in queue.get("entries", []) if item.get("entry_id") == entry_id), None)
    if target is None:
        raise KeyError(f"Queue entry not found: {entry_id}")
    current = str(target.get("status") or "shortlisted")
    if status not in QUEUE_TRANSITIONS.get(current, set()):
        allowed = ", ".join(sorted(QUEUE_TRANSITIONS.get(current, set()))) or "none"
        raise ValueError(f"Invalid queue transition {current!r} -> {status!r}; allowed: {allowed}")
    target["status"] = status
    target["updated_at"] = utc_now()
    target["next_action"] = _queue_next_action(status)
    if note:
        target.setdefault("notes", []).append({"at": utc_now(), "status": status, "note": note})
    queue["generated_at"] = utc_now()
    write_json(queue_path, queue)
    return target


def prepare_submission_manifest(
    *,
    queue_path: Path,
    entry_id: str,
    application_path: Path,
    artifact_path: Path,
    channel: str,
    target: str,
) -> dict[str, Any]:
    allowed_channels = {"browser_assisted", "email", "platform_api"}
    if channel not in allowed_channels:
        raise ValueError(f"Unsupported channel {channel!r}; choose from {', '.join(sorted(allowed_channels))}")
    queue = read_json(queue_path)
    entry = next((item for item in queue.get("entries", []) if item.get("entry_id") == entry_id), None)
    if entry is None:
        raise KeyError(f"Queue entry not found: {entry_id}")
    if str(entry.get("status")) not in {"materials_ready", "awaiting_approval", "approved"}:
        raise ValueError("Submission manifest requires a queue entry in materials_ready, awaiting_approval, or approved state")
    if not application_path.exists():
        raise FileNotFoundError(application_path)
    if not artifact_path.exists():
        raise FileNotFoundError(artifact_path)

    artifact_hash = sha256_file(artifact_path)
    key_material = "|".join(
        [
            str(entry.get("idempotency_key") or ""),
            channel,
            target,
            artifact_hash,
        ]
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "created_at": utc_now(),
        "action": "platform_apply",
        "status": "awaiting_approval",
        "entry_id": entry_id,
        "queue_path": str(queue_path),
        "application_path": str(application_path),
        "artifact_path": str(artifact_path),
        "artifact_hash": artifact_hash,
        "channel": channel,
        "target": target,
        "job_url": entry.get("job_url"),
        "company": entry.get("company"),
        "role": entry.get("role"),
        "submission_idempotency_key": hashlib.sha256(key_material.encode("utf-8")).hexdigest(),
        "execution_policy": {
            "requires_exact_artifact_approval": True,
            "requires_receipt": True,
            "max_attempts": 2,
            "stop_on_captcha_or_new_questions": True,
        },
    }


def _job_text(job: dict[str, Any]) -> str:
    values = [
        job.get("title"),
        job.get("company"),
        job.get("description"),
        job.get("location"),
        job.get("remote"),
        job.get("job_type"),
        job.get("salary"),
        " ".join(job.get("tags") or []),
        " ".join(job.get("categories") or []),
    ]
    return " ".join(str(value or "") for value in values).lower()


def _role_score(role_text: str, full_text: str, groups: list[dict[str, Any]]) -> tuple[float, str, list[str]]:
    best_score = 35.0
    best_name = "其他相邻岗位"
    best_hits: list[str] = []
    for index, group in enumerate(groups):
        terms = [str(term).lower() for term in group.get("terms", []) if str(term).strip()]
        direct_hits = [term for term in terms if term in role_text]
        context_hits = [term for term in terms if term in full_text and term not in direct_hits]
        hits = direct_hits or context_hits
        if not hits:
            continue
        priority = int(group.get("priority", index + 1))
        if direct_hits:
            score = max(55.0, 100.0 - (priority - 1) * 12.0) + min(8.0, (len(hits) - 1) * 2.0)
        else:
            score = max(45.0, 68.0 - (priority - 1) * 6.0)
        if score > best_score:
            best_score = min(100.0, score)
            best_name = str(group.get("name") or "目标岗位")
            best_hits = hits
    reasons = []
    if best_hits:
        location = "岗位标题/标签" if any(term in role_text for term in best_hits) else "岗位描述"
        reasons.append(f"{location}命中目标方向“{best_name}”：{', '.join(best_hits[:4])}")
    return best_score, best_name, reasons


def _location_score(text: str, search: dict[str, Any]) -> tuple[float, str]:
    preferred = [str(value).lower() for value in search.get("preferred_locations", [])]
    blocked = [str(value).lower() for value in search.get("blocked_locations", [])]
    if any(value and value in text for value in blocked):
        return 5.0, "地点命中排除项"
    hits = [value for value in preferred if value and value in text]
    if hits:
        return 95.0, f"工作地点符合偏好：{', '.join(hits[:3])}"
    if not any(token in text for token in ("remote", "hybrid", "onsite", "on-site", "远程", "现场")):
        return 55.0, "工作地点待确认"
    return 45.0, "工作地点未命中首选范围"


def _freshness_score(value: str, now: dt.datetime) -> tuple[float, str]:
    published = _parse_datetime(value)
    if published is None:
        return 45.0, "发布时间未知"
    age_days = max(0, (now - published).days)
    if age_days <= 3:
        return 100.0, f"发布仅 {age_days} 天"
    if age_days <= 7:
        return 90.0, f"发布 {age_days} 天"
    if age_days <= 14:
        return 75.0, f"发布 {age_days} 天"
    if age_days <= 30:
        return 60.0, f"发布 {age_days} 天"
    return 30.0, f"岗位已发布 {age_days} 天"


def _data_quality_score(job: dict[str, Any]) -> float:
    score = 20.0
    if job.get("title"):
        score += 15
    if job.get("company"):
        score += 15
    description_length = len(str(job.get("description") or ""))
    score += 35 if description_length >= 500 else 25 if description_length >= 180 else 10
    if job.get("original_url") or job.get("url"):
        score += 10
    if job.get("salary"):
        score += 5
    return min(100.0, score)


def _hard_blocks(title: str, search: dict[str, Any]) -> list[str]:
    lowered = title.lower()
    hits = [str(term) for term in search.get("hard_exclude_title_terms", []) if str(term).lower() in lowered]
    return [f"岗位标题命中排除项：{term}" for term in hits]


def _soft_penalty(text: str, search: dict[str, Any]) -> tuple[float, list[str]]:
    terms = [str(term) for term in search.get("soft_exclude_terms", [])]
    hits = [term for term in terms if term.lower() in text]
    penalty = max(-25.0, -5.0 * len(hits))
    concerns = ["岗位描述含低偏好信号：" + "、".join(hits[:5])] if hits else []
    return penalty, concerns


def _score_tier(score: float, minimum_score: float) -> str:
    if score >= 78:
        return "A"
    if score >= max(65, minimum_score):
        return "B"
    if score >= minimum_score:
        return "C"
    return "D"


def _recommended_action(score: float, minimum_score: float, hard_blocks: list[str]) -> str:
    if hard_blocks or score < minimum_score:
        return "skip"
    if score >= 78:
        return "prepare_now"
    return "review"


def _recommended_channel(job: dict[str, Any]) -> str:
    url = str(job.get("original_url") or job.get("url") or "").lower()
    if url.startswith("mailto:"):
        return "email"
    return "browser_assisted"


def _queue_next_action(status: str) -> str:
    return {
        "shortlisted": "确认是否值得投递",
        "selected": "生成岗位定制材料",
        "materials_ready": "完成事实、隐私和问题答案检查",
        "awaiting_approval": "审批精确投递清单",
        "approved": "调用对应渠道适配器",
        "submitting": "等待提交结果",
        "submitted": "保存回执并安排跟进",
        "failed": "检查失败原因后决定是否重试",
        "skipped": "无需操作",
        "withdrawn": "无需操作",
        "expired": "无需操作",
    }.get(status, "检查队列状态")


def _action_label(action: str) -> str:
    return {
        "prepare_now": "立即生成定制材料",
        "review": "人工快速确认后再准备",
        "skip": "跳过",
    }.get(action, action)


def _idempotency_key(fingerprint: str, url: str) -> str:
    return hashlib.sha256(f"{fingerprint}|{url}".encode("utf-8")).hexdigest()


def _parse_datetime(value: str) -> dt.datetime | None:
    if not value:
        return None
    normalized = value.strip().replace("Z", "+00:00")
    try:
        parsed = dt.datetime.fromisoformat(normalized)
    except ValueError:
        try:
            parsed = dt.datetime.strptime(normalized[:10], "%Y-%m-%d")
        except ValueError:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def _dedupe(values: list[str]) -> list[str]:
    output: list[str] = []
    seen: set[str] = set()
    for value in values:
        cleaned = str(value).strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            output.append(cleaned)
    return output
