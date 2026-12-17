"""Remote synthesis cannot arm a spoken review after partial audio or failure."""
from dataclasses import replace
import queue
import threading
import time
import numpy as np
import pytest
from jarvis.dialogue.bridge import DialogueReply
from jarvis.speech.settings import VoiceConfig
from jarvis.speech.elevenlabs_adapter import SynthesisError, PCMChunk


@pytest.mark.parametrize('failure',[None,'quota','cancelled','invalid_response','tray_cancel'])
def test_worker_arms_only_complete_speech_and_unloads_failed_remote_tts(monkeypatch,tmp_path,failure):
    from jarvis.speech.worker import voice_worker
    from jarvis.speech import recognition, elevenlabs_adapter, piper_adapter
    from jarvis.audio import vad,playback
    from jarvis.dialogue import factory
    inbox=queue.Queue();outbox=queue.Queue();cancel=threading.Event()
    class STT:
        def load(self):pass
        def start_turn(self,*_):pass
        def feed_audio(self,*_):pass
        def finish_turn(self):return 'Abre una aplicación'
        def cancel_turn(self):pass
        def unload(self):pass
    class VAD:
        def __init__(self,*_):pass
        def reset(self):pass
        def probability(self,a):return float(np.mean(abs(a))>.1)
    class Dialogue:
        presented=0
        ended=0
        def begin_session(self,*_):pass
        def respond(self,*_):return DialogueReply('Pregunta de prueba',True)
        def can_publish(self,*_):return True
        def mark_presented(self,*_):self.presented+=1
        def diagnostic(self):return dict(interpretation_seconds=0,validation_context_seconds=0,retry_after_seconds=999,provider_timeout_seconds=8)
        def end_session(self):self.ended+=1
        def close(self):pass
    class TTS:
        unloaded=False
        last_metrics={'cache_hit':False}
        def load(self):pass
        def synthesize(self,text):
            yield PCMChunk(np.zeros(4,dtype=np.float32))
            if failure == 'tray_cancel':
                cancel.set()
                raise SynthesisError('cancelled')
            if failure:raise SynthesisError(failure)
        def unload(self):self.unloaded=True
    class Playback:
        def __init__(self,*_):pass
        def play(self,chunks,cancel,emit):
            for chunk in chunks:emit('playback_started')
    tts=TTS();provider=Dialogue()
    monkeypatch.setattr(recognition,'make_engine',lambda *a,**kw:STT())
    monkeypatch.setattr(vad,'SpeechActivityDetector',VAD)
    monkeypatch.setattr(elevenlabs_adapter,'ElevenLabsAdapter',lambda *a,**kw:tts)
    monkeypatch.setattr(piper_adapter,'PiperAdapter',lambda *a:pytest.fail('No fallback'))
    monkeypatch.setattr(factory,'make_provider',lambda *a:provider)
    monkeypatch.setattr(playback,'SpeechPlaybackManager',Playback)
    config=replace(VoiceConfig(),dialogue_profile='next',tts_backend='elevenlabs',elevenlabs_voice_id='voiceA',
        remote_tts_enabled=True,remote_tts_free_tier=True,end_silence_ms=650,echo_guard_seconds=.1)
    speech=(np.ones(512*12)*12000).astype('<i2').tobytes()+bytes(512*25*2)
    inbox.put(('session','s',speech,False))
    thread=threading.Thread(target=voice_worker,args=(inbox,outbox,cancel,str(tmp_path),config));thread.start()
    events=[]
    try:
        while True:
            item=outbox.get(timeout=4);events.append(item)
            if item['kind'] in ('session_end','voice_error'):break
        assert provider.presented==(0 if failure else 1)
        if failure == 'tray_cancel':
            assert events[-1]['kind'] == 'session_end' and events[-1]['reason'] == 'cancelled'
            assert provider.ended and not any(e['kind']=='voice_error' for e in events)
            assert sum(e['kind']=='cancelled' for e in events) == 1
        elif failure:
            assert events[-1]['error']=='TTS: '+failure and tts.unloaded and provider.ended
        else:
            assert not any(e['kind']=='voice_error' for e in events)
            latency=next(e for e in events if e['kind']=='voice_latency')
            assert 'tts_first_chunk_seconds' in latency and 'piper_first_chunk_seconds' not in latency
            assert 'retry_after_seconds' not in latency and 'provider_timeout_seconds' not in latency
    finally:
        inbox.put(('stop',));thread.join(3)
    assert not thread.is_alive() and tts.unloaded
