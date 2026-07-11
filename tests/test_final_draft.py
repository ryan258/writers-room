from lib.agents import AgentResult
import lib.final_draft as final_draft_module


def test_final_draft_retries_meta_structural_output(monkeypatch):
    diagnostics = []
    events = []

    class DummyAgent:
        def __init__(self, name, **kwargs):
            self.name = name
            self.calls = 0

        @staticmethod
        def parse_json_response(raw):
            import json

            data = json.loads(raw)
            return data if isinstance(data, dict) else None

        def generate_response(self, context, story_context=None, **kwargs):
            self.calls += 1
            if self.name == "Structural Editor" and self.calls == 1:
                return AgentResult.success(
                    '{"draft_markdown": "We need to produce a cohesive short story from the transcript."}'
                )
            if self.name == "Structural Editor":
                return AgentResult.success(
                    '{"draft_markdown": "# Ballroom\\n\\nThe janitor watched the muddy footprints stop beside the burned piano."}'
                )
            return AgentResult.success(
                '{"draft_markdown": "# Ballroom\\n\\nThe janitor watched the muddy footprints stop beside the burned piano."}'
            )

    monkeypatch.setattr(final_draft_module, "Agent", DummyAgent)

    draft = final_draft_module.generate_final_draft(
        config={
            "prompt": "A locked ballroom remembers the fire.",
            "mode": "horror",
        },
        conversation_history=[
            {"role": "assistant", "name": "Rod Serling", "round": 1, "content": "A line."}
        ],
        story_state=None,
        emit=lambda event, payload: events.append((event, payload)),
        record_diagnostic=lambda code, message: diagnostics.append((code, message)),
    )

    assert draft == "# Ballroom\n\nThe janitor watched the muddy footprints stop beside the burned piano."
    assert diagnostics == [
        ("editor_retry", "Structural editor returned malformed or meta output; retrying once.")
    ]
    assert [event for event, _ in events if event == "error"] == []


def test_final_draft_rejects_meta_line_output_after_retry(monkeypatch):
    diagnostics = []
    events = []

    class DummyAgent:
        def __init__(self, name, **kwargs):
            self.name = name

        @staticmethod
        def parse_json_response(raw):
            import json

            data = json.loads(raw)
            return data if isinstance(data, dict) else None

        def generate_response(self, context, story_context=None, **kwargs):
            if self.name == "Structural Editor":
                return AgentResult.success(
                    '{"draft_markdown": "# Ballroom\\n\\nA good structural draft."}'
                )
            return AgentResult.success(
                '{"draft_markdown": "We should polish the structural draft line by line."}'
            )

    monkeypatch.setattr(final_draft_module, "Agent", DummyAgent)

    draft = final_draft_module.generate_final_draft(
        config={
            "prompt": "A locked ballroom remembers the fire.",
            "mode": "horror",
        },
        conversation_history=[
            {"role": "assistant", "name": "Rod Serling", "round": 1, "content": "A line."}
        ],
        story_state=None,
        emit=lambda event, payload: events.append((event, payload)),
        record_diagnostic=lambda code, message: diagnostics.append((code, message)),
    )

    assert draft is None
    assert diagnostics == [
        ("editor_retry", "Line editor returned malformed or meta output; retrying once."),
        ("editor_rejection", "Line editor failed strict draft validation after one retry."),
    ]
    assert any(
        event == "error"
        and "Line editor returned malformed or meta draft content" in payload["message"]
        for event, payload in events
    )
