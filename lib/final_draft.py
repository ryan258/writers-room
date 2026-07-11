"""
Final-draft synthesis for Writers Room sessions.

After a non-D&D session finishes, the two-pass Editor runs a structural edit
followed by a line edit over the complete transcript to produce a single
publishable short story in Markdown.

The Editor is an opt-in feature: ``config['produce_final_draft']`` must be
truthy, and the session must not be in D&D mode.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from .agents import Agent
from .config import RuntimeConfig
from .events import EventSeverity, build_error_payload
from .personalities import (
    DEFAULT_MODEL,
    EDITOR_LINE,
    EDITOR_STRUCTURAL,
    build_final_draft_task,
)


def _assemble_transcript(conversation_history: List[Dict[str, Any]]) -> str:
    """Collect assistant contributions into a round-by-round transcript."""
    rounds: Dict[int, List[Dict[str, Any]]] = {}
    flat: List[Dict[str, Any]] = []
    for msg in conversation_history:
        if msg.get("role") != "assistant":
            continue
        if not msg.get("content"):
            continue
        round_num = msg.get("round") or 0
        if round_num:
            rounds.setdefault(round_num, []).append(msg)
        else:
            flat.append(msg)

    lines: List[str] = []
    for round_num in sorted(rounds):
        lines.append(f"=== Round {round_num} ===")
        for msg in rounds[round_num]:
            name = msg.get("name") or "Agent"
            lines.append(f"{name}: {msg['content'].strip()}")
        lines.append("")

    for msg in flat:
        name = msg.get("name") or "Agent"
        lines.append(f"{name}: {msg['content'].strip()}")

    return "\n".join(lines).strip()


def _strip_markdown_fences(text: str) -> str:
    """Remove accidental ```markdown fences if the editor wraps the output."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        first_newline = cleaned.find("\n")
        if first_newline != -1:
            cleaned = cleaned[first_newline + 1 :]
        if cleaned.rstrip().endswith("```"):
            cleaned = cleaned.rstrip()[:-3]
    return cleaned.strip()


EDITOR_META_MARKERS = (
    "we need to",
    "we should",
    "we must",
    "the transcript",
    "the structural draft",
    "the instruction",
    "your job is",
    "i will",
    "here is",
)


def _looks_like_editor_meta(text: str) -> bool:
    """Return True when an editor pass leaked process talk instead of prose."""
    preview = text.strip().lower()[:480]
    if not preview:
        return True
    return any(preview.startswith(marker) or marker in preview for marker in EDITOR_META_MARKERS)


def _extract_editor_markdown(raw: str) -> Optional[str]:
    """Parse and validate the strict editor response payload."""
    data = Agent.parse_json_response(raw)
    if not data:
        return None
    draft = data.get("draft_markdown")
    if not isinstance(draft, str):
        return None
    cleaned = _strip_markdown_fences(draft)
    if not cleaned or _looks_like_editor_meta(cleaned):
        return None
    return cleaned


def _editor_retry_payload(task: str, stage: str) -> str:
    """Append a concise correction for one strict editor retry."""
    return (
        f"{task}\n\n"
        f"Your previous {stage} response did not match the required contract. "
        'Return JSON only with the exact shape {"draft_markdown": "# Title\\n\\nStory body..."}. '
        "The draft_markdown value must be the actual story, not commentary about the task."
    )


def generate_final_draft(
    *,
    config: Dict[str, Any],
    conversation_history: List[Dict[str, Any]],
    story_state: Any,
    emit: Callable[[str, Dict[str, Any]], None],
    runtime_config: Optional[RuntimeConfig] = None,
    record_diagnostic: Optional[Callable[[str, str], None]] = None,
) -> Optional[str]:
    """Run two Editor passes over the session transcript and return Markdown.

    Returns ``None`` if the transcript is empty or either pass fails. Failure
    modes are surfaced to the caller as ``error`` events via ``emit``.
    """
    transcript = _assemble_transcript(conversation_history)
    if not transcript:
        return None

    premise = config.get("prompt") or ""
    notes = config.get("notes") or ""
    mode = config.get("mode") or "horror"
    model = config.get("model") or DEFAULT_MODEL

    # ------------------------------------------------------------------
    # Pass 1 — Structural Editor
    # ------------------------------------------------------------------
    emit("editor_thinking", {"stage": "structural"})
    try:
        structural_agent = Agent(
            name="Structural Editor",
            model=model,
            system_prompt=EDITOR_STRUCTURAL,
            temperature=0.6,
            max_tokens=6000,
            window_size=1,
            response_format={"type": "json_object"},
            runtime_config=runtime_config,
        )
        structural_task = build_final_draft_task(
            mode=mode,
            premise=premise,
            notes=notes,
            transcript=transcript,
            stage="structural",
        )
        structural_result = structural_agent.generate_response(
            [{"role": "user", "content": structural_task}]
        )
    except Exception as exc:  # pragma: no cover - defensive
        emit(
            "error",
            build_error_payload(
                f"Structural editor failed: {exc}",
                severity=EventSeverity.RECOVERABLE_ERROR,
            ),
        )
        return None

    if not structural_result.ok:
        emit(
            "error",
            build_error_payload(
                f"Structural editor failed: {structural_result.error}",
                severity=EventSeverity.RECOVERABLE_ERROR,
            ),
        )
        return None

    structural_raw = structural_result.content.strip()
    structural_draft = _extract_editor_markdown(structural_raw)
    if structural_draft is None:
        if record_diagnostic:
            record_diagnostic(
                "editor_retry",
                "Structural editor returned malformed or meta output; retrying once.",
            )
        structural_retry = structural_agent.generate_response(
            [{"role": "user", "content": _editor_retry_payload(structural_task, "structural")}]
        )
        if structural_retry.ok:
            structural_draft = _extract_editor_markdown(structural_retry.content.strip())

    if structural_draft is None:
        if record_diagnostic:
            record_diagnostic(
                "editor_rejection",
                "Structural editor failed strict draft validation after one retry.",
            )
        emit(
            "error",
            build_error_payload(
                "Structural editor returned malformed or meta draft content after one retry.",
                severity=EventSeverity.RECOVERABLE_ERROR,
            ),
        )
        return None

    emit(
        "editor_response",
        {
            "stage": "structural",
            "preview": structural_draft[:240],
            "length": len(structural_draft),
        },
    )

    # ------------------------------------------------------------------
    # Pass 2 — Line Editor
    # ------------------------------------------------------------------
    emit("editor_thinking", {"stage": "line"})
    try:
        line_agent = Agent(
            name="Line Editor",
            model=model,
            system_prompt=EDITOR_LINE,
            temperature=0.5,
            max_tokens=6000,
            window_size=1,
            response_format={"type": "json_object"},
            runtime_config=runtime_config,
        )
        line_task = build_final_draft_task(
            mode=mode,
            premise=premise,
            notes=notes,
            transcript=transcript,
            stage="line",
            previous=structural_draft,
        )
        line_result = line_agent.generate_response(
            [{"role": "user", "content": line_task}]
        )
    except Exception as exc:  # pragma: no cover - defensive
        emit(
            "error",
            build_error_payload(
                f"Line editor failed: {exc}",
                severity=EventSeverity.RECOVERABLE_ERROR,
            ),
        )
        return None

    if not line_result.ok:
        emit(
            "error",
            build_error_payload(
                f"Line editor failed: {line_result.error}",
                severity=EventSeverity.RECOVERABLE_ERROR,
            ),
        )
        return None

    line_raw = line_result.content.strip()
    final_draft = _extract_editor_markdown(line_raw)
    if final_draft is None:
        if record_diagnostic:
            record_diagnostic(
                "editor_retry",
                "Line editor returned malformed or meta output; retrying once.",
            )
        line_retry = line_agent.generate_response(
            [{"role": "user", "content": _editor_retry_payload(line_task, "line")}]
        )
        if line_retry.ok:
            final_draft = _extract_editor_markdown(line_retry.content.strip())

    if final_draft is None:
        if record_diagnostic:
            record_diagnostic(
                "editor_rejection",
                "Line editor failed strict draft validation after one retry.",
            )
        emit(
            "error",
            build_error_payload(
                "Line editor returned malformed or meta draft content after one retry.",
                severity=EventSeverity.RECOVERABLE_ERROR,
            ),
        )
        return None

    emit(
        "editor_response",
        {
            "stage": "line",
            "preview": final_draft[:240],
            "length": len(final_draft),
        },
    )

    return final_draft
