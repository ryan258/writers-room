"""Read-only saved-work discovery using synthetic data and no providers."""

import hashlib
import importlib
import json
import os
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from lib.checkpoints import read_checkpoint, write_checkpoint
from lib.story_state import StoryState


def save_synthetic_room(data_dir, session_id, *, prompt="Synthetic saved room", text="A brass key catches the light."):
    state = StoryState(premise=prompt, mode="fantasy")
    state.add_segment(text, "Synthetic Writer", 1)
    path = data_dir / "transcripts" / ".checkpoints" / f"{session_id}.json"
    write_checkpoint(path, {
        "schema": 1,
        "session_id": session_id,
        "config": {"mode": "fantasy", "prompt": prompt, "producer_enabled": False,
                   "voice_enabled": False, "include_custom_agents": False},
        "conversation_history": [
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": text, "name": "Synthetic Writer", "round": 1},
        ],
        "story_state": state.to_dict(),
        "agent_scores": {"Synthetic Writer": []},
        "producer_feedback": [],
    })
    return path


def isolated_web(monkeypatch, data_dir):
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "1")
    monkeypatch.setenv("WRITERS_ROOM_SKIP_API_VALIDATION", "1")
    monkeypatch.setenv("OPENROUTER_API_KEY", "synthetic-test-never-send")
    monkeypatch.setenv("WRITERS_ROOM_DATA_DIR", str(data_dir))

    def forbidden_provider(*args, **kwargs):
        pytest.fail("Reading saved work must not restore clients or run an AI agent")

    sessions = importlib.import_module("lib.session")
    monkeypatch.setattr(sessions, "Agent", forbidden_provider)
    monkeypatch.setattr(sessions.SessionOrchestrator, "from_checkpoint", forbidden_provider)
    web = importlib.import_module("web.app")
    for name, value in {
        "DATA_DIR": data_dir,
        "TRANSCRIPTS_DIR": data_dir / "transcripts",
        "FINAL_DIR": data_dir / "final",
        "PIPELINES_DIR": data_dir / "pipelines",
    }.items():
        monkeypatch.setattr(web, name, value)
    monkeypatch.setattr(web, "session_manager", web.SessionManager(
        checkpoint_dir=data_dir / "transcripts" / ".checkpoints",
    ))
    monkeypatch.setattr(web, "manager", web.ConnectionManager())

    monkeypatch.setattr(web, "run_session_thread", forbidden_provider)
    monkeypatch.setattr(web, "continue_session_thread", forbidden_provider)
    return web


def snapshot_files(root):
    return {
        path.relative_to(root).as_posix(): (path.stat().st_mtime_ns, hashlib.sha256(path.read_bytes()).hexdigest())
        for path in root.rglob("*") if path.is_file()
    }


def test_export_inventory_is_metadata_only_and_skips_unsafe_paths(tmp_path, monkeypatch):
    from lib.saved_work import list_saved_exports

    paths = [
        "transcripts/260101_synthetic_transcript.txt",
        "transcripts/260101_synthetic_brief.html",
        "transcripts/260101_synthetic_run-report.md",
        "final/260101_synthetic_final.md",
        "pipelines/260101_synthetic/index.md",
    ]
    for relative in paths + [
        "transcripts/.private.html", "transcripts/ignored.json",
        "transcripts/nested/not-an-export.html", "final/ignored.txt",
        "pipelines/260101_synthetic/marketing.md", "pipelines/.private/index.md",
    ]:
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("SYNTHETIC CONTENT MUST NOT BE READ", encoding="utf-8")
        os.utime(path, (1_700_000_000, 1_700_000_000))
    external = tmp_path / "outside.html"
    external.write_text("SYNTHETIC EXTERNAL CONTENT", encoding="utf-8")
    (tmp_path / "transcripts" / "linked.html").symlink_to(external)
    (tmp_path / "pipelines" / "linked").symlink_to(tmp_path / "pipelines" / "260101_synthetic", target_is_directory=True)

    def forbidden_read(*args, **kwargs):
        pytest.fail("The export inventory must inspect metadata without reading file contents")

    with monkeypatch.context() as guard:
        guard.setattr(Path, "open", forbidden_read)
        exports = list_saved_exports(tmp_path)

    assert {entry.relative_path for entry in exports} == set(paths)
    assert all(entry.size_bytes > 0 and entry.kind for entry in exports)
    assert all(entry.modified_at == datetime.fromtimestamp(1_700_000_000, timezone.utc) for entry in exports)


def test_export_inventory_does_not_follow_root_symlinks_or_create_missing_folders(tmp_path):
    from lib.saved_work import list_saved_exports

    missing = tmp_path / "missing"
    assert list_saved_exports(missing) == []
    assert not missing.exists()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "synthetic.html").write_text("SYNTHETIC", encoding="utf-8")
    data = tmp_path / "data"
    data.mkdir()
    (data / "transcripts").symlink_to(outside, target_is_directory=True)
    assert list_saved_exports(data) == []


def test_saved_page_exposes_safe_room_links_and_escaped_export_metadata(tmp_path, monkeypatch):
    session_id = "a" * 32
    save_synthetic_room(tmp_path, session_id, prompt='<script>alert("synthetic")</script>')
    export = tmp_path / "transcripts" / "260101_<script>_brief.html"
    export.write_text("SYNTHETIC EXPORT BODY MUST STAY PRIVATE", encoding="utf-8")
    web = isolated_web(monkeypatch, tmp_path)
    before = snapshot_files(tmp_path)

    with TestClient(web.app) as client:
        response = client.get("/saved")
        studio = client.get("/")

    assert response.status_code == 200
    assert f'/?session_id={session_id}' in response.text
    assert "saved work" in response.text.lower()
    assert "&lt;script&gt;" in response.text
    assert "transcripts/260101_&lt;script&gt;_brief.html" in response.text
    assert "transcripts/260101_<script>_brief.html" not in response.text
    assert '<script>alert("synthetic")</script>' not in response.text
    assert "SYNTHETIC EXPORT BODY MUST STAY PRIVATE" not in response.text
    assert "file://" not in response.text
    assert 'href="/saved"' in studio.text
    assert snapshot_files(tmp_path) == before


def test_saved_rooms_can_be_selected_independently_without_resuming_or_changing_files(tmp_path, monkeypatch):
    first, second = "1" * 32, "2" * 32
    save_synthetic_room(tmp_path, first, prompt="First synthetic room", text="The red lantern stays lit.")
    save_synthetic_room(tmp_path, second, prompt="Second synthetic room", text="A blue door opens quietly.")
    web = isolated_web(monkeypatch, tmp_path)
    selected_before = web.session_manager.resolve_session_id()
    before = snapshot_files(tmp_path)

    with TestClient(web.app) as client:
        saved = client.get("/saved")
        statuses = [client.get(f"/api/status?session_id={session_id}").json() for session_id in (first, second)]

    assert saved.status_code == 200
    assert all(f'/?session_id={session_id}' in saved.text for session_id in (first, second))
    assert [status["session_id"] for status in statuses] == [first, second]
    assert [status["story_state"]["story_segments"][0]["content"] for status in statuses] == [
        "The red lantern stays lit.", "A blue door opens quietly.",
    ]
    assert all(status["recovered"] and not status["active"] for status in statuses)
    assert all(web.session_manager.get_session_snapshot(session_id)["orchestrator"] is None for session_id in (first, second))
    assert web.session_manager.resolve_session_id() == selected_before
    assert snapshot_files(tmp_path) == before


def test_unreadable_checkpoint_is_reported_and_preserved(tmp_path, monkeypatch):
    save_synthetic_room(tmp_path, "a" * 32)
    broken = tmp_path / "transcripts" / ".checkpoints" / ("f" * 32 + ".json")
    broken.write_text("{synthetic interrupted JSON", encoding="utf-8")
    web = isolated_web(monkeypatch, tmp_path)
    before = snapshot_files(tmp_path)

    with TestClient(web.app) as client:
        response = client.get("/saved")

    assert response.status_code == 200
    assert web.session_manager.recovery_issue_count == 1
    assert "could not" in response.text.lower()
    assert "preserved" in response.text.lower()
    assert f'/?session_id={"f" * 32}' not in response.text
    assert snapshot_files(tmp_path) == before


def test_live_rooms_are_listed_without_changing_activity(tmp_path, monkeypatch):
    recovered_id = "a" * 32
    save_synthetic_room(tmp_path, recovered_id)
    web = isolated_web(monkeypatch, tmp_path)
    live = web.session_manager.create_session()
    empty = web.session_manager.create_session()
    web.session_manager.mark_active(empty.session_id, False)

    entries = {entry["session_id"]: entry for entry in web.session_manager.list_saved_sessions()}

    assert set(entries) == {recovered_id, live.session_id}
    assert entries[live.session_id]["active"] is True
    assert entries[recovered_id]["active"] is False
    assert web.session_manager.get_session_snapshot(live.session_id)["active"] is True


def test_explicit_missing_room_is_not_silently_replaced_by_latest(tmp_path, monkeypatch):
    actual_id, missing_id = "a" * 32, "f" * 32
    save_synthetic_room(tmp_path, actual_id)
    web = isolated_web(monkeypatch, tmp_path)

    with TestClient(web.app) as client:
        missing = client.get(f"/api/status?session_id={missing_id}")
        latest = client.get("/api/status")

    assert missing.status_code == 404
    assert missing.json()["error"]
    assert latest.status_code == 200
    assert latest.json()["session_id"] == actual_id
    assert web.session_manager.resolve_session_id() == actual_id


def test_empty_studio_status_stays_available_without_explicit_room(tmp_path, monkeypatch):
    web = isolated_web(monkeypatch, tmp_path)
    with TestClient(web.app) as client:
        response = client.get("/api/status")
        saved = client.get("/saved")
    assert response.status_code == 200
    assert response.json()["session_id"] is None
    assert saved.status_code == 200


def test_checkpoint_recalculates_derived_counts_without_rewriting_saved_bytes(tmp_path):
    text = "A brass key catches the light."
    path = save_synthetic_room(tmp_path, "a" * 32, text=text)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["story_state"]["word_count"] = 999
    payload["story_state"]["round_count"] = 9
    payload["story_state"]["story_segments"][0]["word_count"] = 888
    path.write_text(json.dumps(payload), encoding="utf-8")
    before = snapshot_files(tmp_path)

    recovered = read_checkpoint(path)

    assert recovered["story_state"]["word_count"] == len(text.split())
    assert recovered["story_state"]["round_count"] == 1
    assert recovered["story_state"]["story_segments"][0]["word_count"] == len(text.split())
    assert snapshot_files(tmp_path) == before


@pytest.mark.parametrize("linked_level", ["checkpoints", "transcripts"])
def test_recovery_discovery_does_not_read_linked_checkpoint_roots(tmp_path, monkeypatch, linked_level):
    outside = tmp_path / "synthetic-external"
    save_synthetic_room(outside, "a" * 32)
    data = tmp_path / "data"
    data.mkdir()
    if linked_level == "checkpoints":
        (data / "transcripts").mkdir()
        (data / "transcripts" / ".checkpoints").symlink_to(
            outside / "transcripts" / ".checkpoints", target_is_directory=True,
        )
    else:
        (data / "transcripts").symlink_to(outside / "transcripts", target_is_directory=True)
    web = isolated_web(monkeypatch, tmp_path / "empty-app-data")
    before = snapshot_files(tmp_path)

    def forbidden_checkpoint_read(*args, **kwargs):
        pytest.fail("Discovery must not open a checkpoint through a linked data folder")

    monkeypatch.setattr(web, "read_checkpoint", forbidden_checkpoint_read)
    manager = web.SessionManager(checkpoint_dir=data / "transcripts" / ".checkpoints")

    assert manager.list_saved_sessions() == []
    assert manager.resolve_session_id() is None
    assert manager.recovery_issue_count == 1
    assert snapshot_files(tmp_path) == before


def test_page_asset_urls_change_after_stylesheet_update(tmp_path, monkeypatch):
    """A normal document reload must point browsers at the changed asset version."""
    web = isolated_web(monkeypatch, tmp_path / "data")
    temporary_web = tmp_path / "web"
    stylesheet = temporary_web / "static" / "css" / "style.css"
    javascript = temporary_web / "static" / "js" / "app.js"
    for path in (stylesheet, javascript):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("/* synthetic static asset */", encoding="utf-8")
    original_version = 1_700_000_000_000_000_000
    changed_version = original_version + 1_000_000_000
    os.utime(stylesheet, ns=(original_version, original_version))
    os.utime(javascript, ns=(original_version - 1_000_000_000, original_version - 1_000_000_000))
    monkeypatch.setattr(web, "WEB_DIR", temporary_web)

    class AssetReferences(HTMLParser):
        def __init__(self, document):
            super().__init__()
            self.urls = {}
            self.feed(document)

        def handle_starttag(self, tag, attrs):
            attributes = dict(attrs)
            reference = attributes.get("href") if tag == "link" else attributes.get("src") if tag == "script" else None
            if reference and urlsplit(reference).path.startswith("/static/"):
                self.urls[urlsplit(reference).path] = reference

    pages = ("/", "/saved", "/agents")
    with TestClient(web.app) as client:
        before = {}
        for page in pages:
            response = client.get(page)
            assert response.status_code == 200
            before[page] = AssetReferences(response.text).urls
        os.utime(stylesheet, ns=(changed_version, changed_version))
        after = {}
        for page in pages:
            response = client.get(page)
            assert response.status_code == 200
            after[page] = AssetReferences(response.text).urls

    for page in pages:
        assets = ["/static/css/style.css"]
        if page == "/":
            assets.append("/static/js/app.js")
        for asset in assets:
            assert parse_qs(urlsplit(before[page][asset]).query)["v"] == [str(original_version)]
            assert parse_qs(urlsplit(after[page][asset]).query)["v"] == [str(changed_version)]
            assert after[page][asset] != before[page][asset]

