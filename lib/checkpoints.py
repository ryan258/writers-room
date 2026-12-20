"""Atomic, credential-free recovery checkpoints. Loading never runs a provider."""
from __future__ import annotations
import json
import os
import re
import tempfile
from pathlib import Path
from .story_state import StoryAct, StorySegment, StoryState

CONFIG_KEYS = frozenset({"prompt", "notes", "mode", "rounds", "temperature", "model", "producer_enabled", "fire_worst", "voice_enabled", "include_custom_agents", "include_marketing_agent", "produce_final_draft"})


def read_checkpoint(path: Path) -> dict:
    """Validate without altering corrupt/unrecognized files or restoring clients."""
    if not re.fullmatch(r"[0-9a-f]{32}", path.stem) or path.is_symlink() or path.stat().st_size > 20_000_000:
        raise ValueError("Invalid recovery checkpoint")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema") != 1 or data.get("session_id") != path.stem:
        raise ValueError("Unsupported recovery checkpoint")
    config = data.get("config")
    if not isinstance(config, dict) or set(config) - CONFIG_KEYS or not isinstance(config.get("mode"), str):
        raise ValueError("Invalid checkpoint configuration")
    history = data.get("conversation_history")
    if not isinstance(history, list) or not history:
        raise ValueError("Invalid checkpoint history")
    for turn in history:
        if not isinstance(turn, dict) or turn.get("role") not in {"user", "assistant"} or not isinstance(turn.get("content"), str):
            raise ValueError("Invalid checkpoint turn")
        if "round" in turn and (type(turn["round"]) is not int or turn["round"] < 1):
            raise ValueError("Invalid checkpoint round")
        if "name" in turn and not isinstance(turn["name"], str):
            raise ValueError("Invalid checkpoint writer")
    # Accepted segments are the source of truth; cached counts may be stale.
    # Normalize only the returned value, preserving the original file bytes.
    data["story_state"] = restore_story_state(data.get("story_state")).to_dict()
    scores = data.get("agent_scores")
    feedback = data.get("producer_feedback")
    if not isinstance(scores, dict) or not isinstance(feedback, list):
        raise ValueError("Invalid checkpoint feedback")
    for name, values in scores.items():
        if not isinstance(name, str) or not isinstance(values, list) or any(type(v) is not int or not 1 <= v <= 10 for v in values):
            raise ValueError("Invalid checkpoint scores")
    for verdict in feedback:
        if not isinstance(verdict, dict) or type(verdict.get("round")) is not int or not isinstance(verdict.get("response"), str) or not isinstance(verdict.get("scores"), dict):
            raise ValueError("Invalid checkpoint verdict")
    return data


def restore_story_state(raw: dict) -> StoryState:
    if not isinstance(raw, dict) or not isinstance(raw.get("premise"), str) or not isinstance(raw.get("mode"), str) or not isinstance(raw.get("pacing"), str):
        raise ValueError("Invalid checkpoint story")
    if type(raw.get("current_act")) is not int or raw["current_act"] not in {1, 2, 3} or type(raw.get("tension_level")) is not int or not 1 <= raw["tension_level"] <= 10:
        raise ValueError("Invalid checkpoint story state")
    segments = raw.get("story_segments")
    if not isinstance(segments, list):
        raise ValueError("Invalid checkpoint segments")
    state = StoryState(premise=raw["premise"], mode=raw["mode"], current_act=StoryAct(raw["current_act"]), tension_level=raw["tension_level"], pacing=raw["pacing"])
    for item in segments:
        if not isinstance(item, dict) or not isinstance(item.get("content"), str) or not isinstance(item.get("author"), str) or type(item.get("round_num")) is not int or item["round_num"] < 1:
            raise ValueError("Invalid checkpoint segment")
        state.add_segment(item["content"], item["author"], item["round_num"])
    return state


def write_checkpoint(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.is_symlink():
        raise OSError("Recovery checkpoint must not be a symlink")
    raw = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    fd, temporary = tempfile.mkstemp(prefix=".checkpoint-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
