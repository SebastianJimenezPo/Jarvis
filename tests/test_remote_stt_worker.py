"""Worker privacy/error regressions with fake STT, VAD and dialogue; no network."""
from dataclasses import replace
import queue
import threading
import time
import numpy as np
import pytest
from jarvis.dialogue.bridge import DialogueReply
from jarvis.speech.settings import VoiceConfig
from jarvis.speech.recognition import SpeechRecognitionError


def pcm(value, frames=12, silence=25):
    return (np.ones(512*frames)*value).astype('<i2').tobytes()+bytes(512*silence*2)


def run_worker(monkeypatch,tmp_path,preroll,packets=(),error=None,acoustic=False,*,
               engine='groq-whisper-turbo',profile='next',dialogue=None):
    from jarvis.speech.worker import voice_worker
    from jarvis.speech import recognition
    from jarvis.audio import vad
    from jarvis.dialogue import factory
    inbox=queue.Queue();outbox=queue.Queue();cancel=threading.Event()
    activation_clock=time.monotonic()-10
    class STT:
        remote=engine.startswith('groq-')
        finishes=0
        cancels=0
        uploaded=[]
        buffered=[]
        def load(self):pass
        def start_turn(self,*_):pass
        def feed_audio(self,audio,*_):
            if not self.remote and not self.buffered:self.partial('texto parcial')
            self.buffered.append(audio.copy())
        def finish_turn(self):
            self.finishes+=1
            self.uploaded.extend(self.buffered);self.buffered.clear()
            if error == 'tray_cancel':
                cancel.set()
                raise SpeechRecognitionError('cancelled')
            if error:raise SpeechRecognitionError(error)
            return 'Abre Steam'
        def cancel_turn(self):self.cancels+=1;self.buffered.clear()
        def unload(self):pass
    class VAD:
        def __init__(self,*_):pass
        def reset(self):pass
        def probability(self,frame):return float(np.mean(abs(frame))>.1)
    class Dialogue:
        responses=0
        endings=0
        def begin_session(self,*_):pass
        def respond(self,*_):
            self.responses+=1
            return DialogueReply('',True)
        def cancel(self):pass
        def end_session(self):self.endings+=1
        def close(self):pass
    stt=STT();provider=dialogue or Dialogue()
    def make_engine(root,config,partial,**kwargs):
        stt.partial=partial
        return stt
    monkeypatch.setattr(recognition,'make_engine',make_engine)
    monkeypatch.setattr(vad,'SpeechActivityDetector',VAD)
    monkeypatch.setattr(factory,'make_provider',lambda *_:provider)
    config=replace(VoiceConfig(),dialogue_profile=profile,engine=engine,
        tts_enabled=False,first_wait_seconds=1,followup_seconds=1,end_silence_ms=650,echo_guard_seconds=.1)
    inbox.put(('session','s',preroll,acoustic,None,activation_clock))
    for offset,audio in packets:
        inbox.put(('audio','s',activation_clock+offset,audio))
    worker=threading.Thread(target=voice_worker,args=(inbox,outbox,cancel,str(tmp_path),config));worker.start()
    events=[];deadline=time.monotonic()+4
    try:
        while time.monotonic()<deadline:
            event=outbox.get(timeout=2);events.append(event)
            if event['kind']=='session_end':break
        assert any(e['kind']=='session_end' for e in events),events
        assert not any(e['kind']=='voice_error' for e in events),events
    finally:
        inbox.put(('stop',));worker.join(3)
    assert not worker.is_alive()
    return stt,provider,events


def test_remote_wake_only_is_discarded_before_finish_or_any_upload(monkeypatch,tmp_path):
    stt,provider,events=run_worker(monkeypatch,tmp_path,pcm(20000),acoustic=True)
    assert stt.finishes==0 and not stt.uploaded and stt.cancels
    assert provider.responses==0
    assert any(e['kind']=='activation_only_or_ambiguous' for e in events)


@pytest.mark.parametrize('acoustic',[False,True])
def test_first_remote_command_never_receives_preroll(monkeypatch,tmp_path,acoustic):
    stt,provider,_=run_worker(monkeypatch,tmp_path,pcm(20000,silence=0),
        packets=[(2,pcm(12000))],acoustic=acoustic)
    uploaded=np.concatenate(stt.uploaded)
    assert stt.finishes==1 and provider.responses==1
    assert np.any(np.isclose(uploaded,12000/32768))
    assert not np.any(np.isclose(uploaded,20000/32768))


def test_old_queued_audio_is_removed_by_capture_timestamp_before_upload(monkeypatch,tmp_path):
    stt,provider,_=run_worker(monkeypatch,tmp_path,bytes(512*10*2),
        packets=[(-1,pcm(22000)),(2,pcm(12000))])
    uploaded=np.concatenate(stt.uploaded)
    assert stt.finishes==1 and provider.responses==1
    assert np.any(np.isclose(uploaded,12000/32768))
    assert not np.any(np.isclose(uploaded,22000/32768))


def test_packet_spanning_activation_keeps_only_post_activation_samples(monkeypatch,tmp_path):
    old=pcm(22000,frames=4,silence=0)
    post=pcm(12000)
    # Capture callback marks the end of the packet. Its old prefix precedes the
    # activation boundary, while all of `post` follows it.
    end_offset=len(post)/2/16000
    stt,provider,_=run_worker(monkeypatch,tmp_path,bytes(512*10*2),
        packets=[(end_offset,old+post)])
    uploaded=np.concatenate(stt.uploaded)
    assert stt.finishes==1 and provider.responses==1
    assert np.any(np.isclose(uploaded,12000/32768))
    assert not np.any(np.isclose(uploaded,22000/32768))


@pytest.mark.parametrize('error',['quota','cancelled'])
def test_remote_transcription_error_ends_session_without_interpretation(monkeypatch,tmp_path,error):
    stt,provider,events=run_worker(monkeypatch,tmp_path,b'',packets=[(2,pcm(12000))],error=error)
    assert stt.finishes==1 and provider.responses==0 and provider.endings==1
    assert any(e['kind']=='transcription_error' and e['code']==error for e in events)
    assert any(e['kind']=='session_end' and e['reason']=='stt_'+error for e in events)


def test_tray_cancel_during_transcription_is_not_an_outage(monkeypatch,tmp_path):
    _,provider,events=run_worker(monkeypatch,tmp_path,b'',packets=[(2,pcm(12000))],error='tray_cancel')
    assert provider.responses == 0 and provider.endings == 1
    assert events[-1]['reason'] == 'cancelled'
    assert not any(e['kind'] in ('transcription_error','voice_error','transcript') for e in events)


@pytest.mark.parametrize('engine', ['groq-whisper-turbo', 'moonshine-small'])
def test_next_turn_at_cap_discards_audio_and_text_without_upload_or_interpretation(monkeypatch,tmp_path,engine):
    # Even a complete continuation already queued behind the cut must be ignored.
    packets=[(25,pcm(13000,frames=660,silence=0)),(27,pcm(12000))]
    stt,provider,events=run_worker(monkeypatch,tmp_path,b'',packets=packets,engine=engine)
    assert stt.cancels and not stt.buffered and not stt.uploaded and stt.finishes==0
    assert provider.responses==0 and provider.endings==1
    assert any(e['kind']=='speech_ended' and e['reason']=='max_duration' for e in events)
    assert [e['code'] for e in events if e['kind']=='transcription_error']==['turn_too_long']
    assert events[-1]['reason']=='stt_turn_too_long'
    assert not any(e['kind'] in ('transcript','dialogue_timing','synthesis_started','turn_completed') for e in events)


def test_next_cutoff_disarms_an_already_presented_review(monkeypatch,tmp_path):
    from jarvis.dialogue.bridge import UserUtterance
    from jarvis.dialogue.next_bridge import NextVoiceBridge
    from jarvis.next.contracts import Decision,ProviderReply,ToolCall,Span
    from jarvis.next.conversation import NextConversation
    from jarvis.next.engine import NextEngine
    from jarvis.next.providers import FakeProvider

    def proposal(req,_):
        call=ToolCall(tool='applications.open',target='steam',evidence=Span(start=0,end=len(req.text)))
        return ProviderReply(decision_json=Decision(operation='create_plan',temporal='now',actions=(call,)).model_dump_json())

    class Bridge(NextVoiceBridge):
        def begin_session(self,session_id,snapshot=None):
            super().begin_session(session_id,snapshot)
            reply=self.respond(UserUtterance(session_id,'prior','Por favor inicia Steam','es',time.monotonic()))
            self.mark_presented(reply)
            self.armed=self._presented and self.diagnostic()['review_pending']
        def end_session(self):
            super().end_session()
            self.disarmed=not self._presented and self.conversation._review is None
            self.history=self.conversation._dialogue().recent_turns

    engine=NextEngine(FakeProvider(proposal),review_enabled=True)
    bridge=Bridge(VoiceConfig(),threading.Event(),conversation=NextConversation(engine))
    _,_,events=run_worker(monkeypatch,tmp_path,b'',packets=[(25,pcm(13000,frames=660,silence=0))],dialogue=bridge)
    assert events[-1]['reason']=='stt_turn_too_long'
    assert bridge.armed and bridge.disarmed and not bridge.history


def test_legacy_local_turn_keeps_partial_and_final_transcripts_at_cap(monkeypatch,tmp_path):
    stt,provider,events=run_worker(monkeypatch,tmp_path,b'',packets=[(25,pcm(13000,frames=660,silence=0))],
                                   engine='moonshine-small',profile='legacy')
    assert stt.finishes==1 and provider.responses==1
    assert [e['final'] for e in events if e['kind']=='transcript']==[False,True]
