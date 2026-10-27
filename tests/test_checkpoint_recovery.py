"""Synthetic process-stop recovery; no providers or real session folders."""
import asyncio
import json
from pathlib import Path
import pytest
from lib.agents import AgentResult
from lib.config import RuntimeConfig
from lib.checkpoints import read_checkpoint
import lib.session as sessions

class DummyAgent:
    calls=[]
    parse_json_response=staticmethod(json.loads)
    def __init__(self,name,**kwargs): self.name=name
    def generate_response(self,*args,**kwargs):
        self.calls.append(self.name)
        return AgentResult.success(json.dumps({'line':'A synthetic turn raises the stakes.'}))


def make_room(monkeypatch,tmp_path):
    DummyAgent.calls=[]
    monkeypatch.setattr(sessions,'Agent',DummyAgent)
    room=sessions.SessionOrchestrator(lambda *args:None,runtime_config=RuntimeConfig('synthetic-never-persist'))
    room.initialize('Synthetic recovery premise',{'mode':'fantasy','prompt':'Synthetic recovery premise','producer_enabled':False,'include_custom_agents':False,'voice_enabled':False,'transcript_dir':str(tmp_path/'transcripts'),'api_key':'synthetic-config-key'})
    return room


def test_accepted_turn_survives_hard_stop_without_provider_replay(monkeypatch,tmp_path):
    room=make_room(monkeypatch,tmp_path)
    def crash(event,payload):
        if event==sessions.SessionEvent.AGENT_RESPONSE:raise SystemExit('synthetic hard stop; finally not called')
    room.emit=crash
    with pytest.raises(SystemExit):room._run_round(1,1)
    assert len(DummyAgent.calls)==1
    checkpoint=read_checkpoint(room.checkpoint_path)
    assert len(checkpoint['conversation_history'])==2
    assert 'synthetic-never-persist' not in room.checkpoint_path.read_text()
    assert 'synthetic-config-key' not in room.checkpoint_path.read_text()
    before_calls=list(DummyAgent.calls)
    recovered=sessions.SessionOrchestrator.from_checkpoint(room.checkpoint_path,lambda *args:None)
    assert not recovered.active
    assert recovered.conversation_history==room.conversation_history
    assert recovered.story_manager.get_state().to_dict()==room.story_manager.get_state().to_dict()
    assert DummyAgent.calls==before_calls
    rounds=[]
    monkeypatch.setattr(recovered,'_run_round',lambda round_num,total:rounds.append(round_num))
    monkeypatch.setattr(recovered,'_finalize_session',lambda:None)
    monkeypatch.setattr(recovered,'_persist_session_artifacts',lambda:None)
    recovered.resume(1)
    assert rounds==[2] # the interrupted round is kept, never replayed


def test_corrupt_checkpoint_is_preserved_and_never_replayed(tmp_path):
    path=tmp_path/('f'*32+'.json');path.write_text('{incomplete')
    with pytest.raises(ValueError):read_checkpoint(path)
    assert path.read_text()=='{incomplete'


def test_checkpoint_failure_stops_before_another_provider(monkeypatch,tmp_path):
    room=make_room(monkeypatch,tmp_path)
    monkeypatch.setattr(room,'_save_checkpoint',lambda:(_ for _ in ()).throw(OSError('synthetic full disk')))
    with pytest.raises(OSError):room._run_round(1,1)
    assert len(DummyAgent.calls)==1
    assert len(room.conversation_history)==2


def test_web_restart_discovers_inactive_checkpoint_and_continue_is_explicit(monkeypatch,tmp_path):
    room=make_room(monkeypatch,tmp_path)
    room._run_round(1,1)
    import web.app as web
    manager=web.SessionManager(checkpoint_dir=room.checkpoint_path.parent)
    monkeypatch.setattr(web,'session_manager',manager)
    monkeypatch.setattr(web,'get_runtime_config',lambda:RuntimeConfig('synthetic-current-key'))
    snap=manager.get_session_snapshot(room.checkpoint_path.stem)
    assert snap['orchestrator'] is None and not snap['active']
    calls_before=list(DummyAgent.calls)
    from starlette.requests import Request
    status=asyncio.run(web.get_status(Request({'type':'http','query_string':b'','headers':[]})))
    assert status['recovered'] is True and status['story_state']['word_count']>0
    assert DummyAgent.calls==calls_before
    started=[]
    class FakeThread:
        def __init__(self,**kwargs):self.kwargs=kwargs
        def start(self):started.append(self.kwargs)
        def is_alive(self):return True
    monkeypatch.setattr(web.threading,'Thread',FakeThread)
    result=asyncio.run(web.continue_session(web.ContinueRequest(session_id=room.checkpoint_path.stem,rounds=1)))
    assert result['status']=='resumed'
    assert manager.get_orchestrator(room.checkpoint_path.stem) is not None
    assert DummyAgent.calls==calls_before # thread stub; discovery/open do not generate
    second=asyncio.run(web.continue_session(web.ContinueRequest(session_id=room.checkpoint_path.stem,rounds=1)))
    assert second.status_code in (400,409)
    assert sum(x['target'] is web.continue_session_thread for x in started)==1


def test_producer_verdict_is_saved_before_its_ui_event(monkeypatch,tmp_path):
    from types import SimpleNamespace
    room=make_room(monkeypatch,tmp_path)
    room.producer=SimpleNamespace(generate_response=lambda *a,**k:AgentResult.success(json.dumps({'assessment':'Synthetic verdict','scores':{a['name']:7 for a in room.agents}})))
    def crash(event,payload):
        if event==sessions.SessionEvent.PRODUCER_VERDICT:raise SystemExit('synthetic stop after provider verdict')
    room.emit=crash
    with pytest.raises(SystemExit):room._run_round(1,1)
    data=read_checkpoint(room.checkpoint_path)
    assert len(data['producer_feedback'])==1
    assert all(scores==[7] for scores in data['agent_scores'].values())
    assert room.checkpoint_path.stat().st_mode&0o777==0o600
    assert room.checkpoint_path.parent.stat().st_mode&0o777==0o700


def test_discovery_uses_modified_time_and_keeps_corrupt_files(monkeypatch,tmp_path):
    import os
    import web.app as web
    first=make_room(monkeypatch,tmp_path);second=make_room(monkeypatch,tmp_path)
    os.utime(first.checkpoint_path,ns=(10_000_000_000,10_000_000_000))
    os.utime(second.checkpoint_path,ns=(20_000_000_000,20_000_000_000))
    broken=first.checkpoint_path.parent/('f'*32+'.json');broken.write_text('[]')
    manager=web.SessionManager(checkpoint_dir=first.checkpoint_path.parent)
    assert manager.resolve_session_id()==second.checkpoint_path.stem
    assert broken.read_text()=='[]'
    assert not manager.get_session_snapshot(second.checkpoint_path.stem)['active']
