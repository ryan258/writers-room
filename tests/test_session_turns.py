from lib.agents import AgentResult
from lib.session_turns import generate_dnd_turn, generate_story_turn


def test_generate_story_turn_retries_meta_json_and_returns_clean_line():
    diagnostics = []

    class DummyAgent:
        def __init__(self):
            self.calls = 0

        def generate_response(self, context, story_context=None, **kwargs):
            self.calls += 1
            if self.calls == 1:
                return AgentResult.success(
                    '{"line": "The user asked for 1-2 sentences, so we should write carefully."}'
                )
            return AgentResult.success(
                '{"line": "The janitor followed the wet prints until they stopped beneath the chained chandelier."}'
            )

    result = generate_story_turn(
        DummyAgent(),
        [{"role": "user", "content": "Write a horror beat."}],
        "CENTER TABLE",
        "Rod Serling",
        record_diagnostic=lambda code, message: diagnostics.append((code, message)),
    )

    assert result.ok is True
    assert "janitor followed the wet prints" in result.content
    assert diagnostics == [
        ("writer_retry", "Rod Serling returned malformed or meta fiction output; retrying once.")
    ]


def test_generate_story_turn_rejects_bad_structured_output_after_retry():
    diagnostics = []

    class DummyAgent:
        def generate_response(self, context, story_context=None, **kwargs):
            return AgentResult.success('{"wrong": "shape"}')

    result = generate_story_turn(
        DummyAgent(),
        [{"role": "user", "content": "Write a horror beat."}],
        "CENTER TABLE",
        "Stephen King",
        record_diagnostic=lambda code, message: diagnostics.append((code, message)),
    )

    assert result.ok is False
    assert "structured output twice" in (result.error or "")
    assert diagnostics == [
        ("writer_retry", "Stephen King returned malformed or meta fiction output; retrying once."),
        ("writer_rejection", "Stephen King failed strict fiction turn validation after one retry."),
    ]


def test_generate_dnd_turn_rejects_prompt_talk_after_retry():
    diagnostics = []

    class DummyAgent:
        def generate_response(self, context, story_context=None, **kwargs):
            return AgentResult.success('{"line": "Okay, I am the DM and I need to frame the scene."}')

    result = generate_dnd_turn(
        DummyAgent(),
        [{"role": "user", "content": "Run a table."}],
        "D&D TABLE STATE",
        "Dungeon Master",
        record_diagnostic=lambda code, message: diagnostics.append((code, message)),
    )

    assert result.ok is False
    assert "out-of-character structured output twice" in (result.error or "")
    assert diagnostics == [
        ("writer_retry", "Dungeon Master returned malformed or meta D&D output; retrying once."),
        ("writer_rejection", "Dungeon Master failed strict D&D turn validation after one retry."),
    ]
