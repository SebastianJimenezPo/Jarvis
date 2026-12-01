from dataclasses import replace
import json
import subprocess
import sys
import threading
import time
import numpy as np
import pytest
from jarvis.speech.elevenlabs_adapter import ElevenLabsAdapter, SynthesisError, COMMON_PHRASES
from jarvis.speech.settings import VoiceConfig
from jarvis.speech.synthesis import make_synthesizer

TEXT='¿Cuál aplicación quieres: Spotify, Steam, Chrome o Discord?'
PCM=np.array([0,32767,-32768,42],dtype='<i2').tobytes()


class Response:
    def __init__(self,parts,status=200,content='audio/pcm'):
        self.parts=iter(parts);self.status=status;self.content=content
    def read1(self,_):return next(self.parts,b'')
    def getheader(self,name,default=''):return self.content


class Connection:
    sock=None
    def __init__(self,responses):self.responses=iter(responses);self.calls=[];self.closed=False
    def request(self,*args,**kw):self.calls.append((args,kw))
    def getresponse(self):return next(self.responses)
    def close(self):self.closed=True


def subscription(tier='free',used=0,limit=10000):
    return Response([json.dumps(dict(tier=tier,character_count=used,character_limit=limit)).encode()],content='application/json')


def adapter(tmp_path,responses,**kw):
    conn=Connection(responses)
    obj=ElevenLabsAdapter('voiceA',enabled=True,free_tier_confirmed=True,api_key='test-secret',
        cache_dir=tmp_path,connection_factory=lambda timeout:conn,volume=1,**kw)
    return obj,conn


def test_stream_odd_boundaries_minimal_payload_and_verified_cache(tmp_path):
    obj,conn=adapter(tmp_path,[subscription(),Response([PCM[:1],PCM[1:5],PCM[5:]])])
    chunks=list(obj.synthesize(TEXT))
    np.testing.assert_allclose(np.concatenate([c.audio_float_array for c in chunks]),np.frombuffer(PCM,dtype='<i2')/32768)
    assert len(conn.calls)==2
    method,path=conn.calls[1][0]
    assert method=='POST' and path.endswith('/voiceA/stream?output_format=pcm_24000')
    body=json.loads(conn.calls[1][1]['body'])
    assert body==dict(text=TEXT,model_id='eleven_flash_v2_5',language_code='es')
    assert obj.last_metrics['cache_hit'] is False
    again=list(obj.synthesize(TEXT))
    assert len(conn.calls)==2 and obj.last_metrics['cache_hit'] is True
    assert again[0].sample_rate==24000 and again[0].sample_channels==1
    assert len(list(tmp_path.glob('*.pcm')))==1
    obj.unload()


@pytest.mark.parametrize('tier,used,limit,code',[('creator',0,1000,'free_plan_required'),('free',999,1000,'quota')])
def test_subscription_gate_prevents_any_synthesis_post(tmp_path,tier,used,limit,code):
    obj,conn=adapter(tmp_path,[subscription(tier,used,limit)])
    with pytest.raises(SynthesisError,match=code):list(obj.synthesize(TEXT))
    assert len(conn.calls)==1 and conn.calls[0][0][0]=='GET'


@pytest.mark.parametrize('status,code',[(401,'authentication'),(403,'authentication'),(429,'quota'),(500,'connection')])
def test_http_errors_are_sanitized_no_retry_or_fallback(tmp_path,status,code):
    obj,conn=adapter(tmp_path,[Response([b'test-secret private server body'],status=status)])
    with pytest.raises(SynthesisError,match='^'+code+'$') as error:list(obj.synthesize(TEXT))
    assert 'test-secret' not in str(error.value) and len(conn.calls)==1 and conn.closed


def test_cache_never_saves_dynamic_text_or_partial_stream(tmp_path):
    obj,conn=adapter(tmp_path,[subscription(),Response([PCM,PCM])])
    stream=obj.synthesize(TEXT);next(stream);stream.close()
    assert not list(tmp_path.iterdir()) and conn.closed
    obj,conn=adapter(tmp_path,[subscription(),Response([PCM])])
    list(obj.synthesize('Texto personal de una conversación'))
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize('parts,content', [([b'x'],'audio/pcm'),([b''],'audio/pcm'),([b'{}'],'application/json')])
def test_bad_pcm_is_not_cached(tmp_path,parts,content):
    obj,conn=adapter(tmp_path,[subscription(),Response(parts,content=content)])
    with pytest.raises(SynthesisError,match='invalid_response'):list(obj.synthesize(TEXT))
    assert not list(tmp_path.iterdir())


def test_cancel_between_chunks_stops_stream_and_does_not_cache(tmp_path):
    event=threading.Event()
    obj,conn=adapter(tmp_path,[subscription(),Response([PCM,PCM])],cancelled=event.is_set)
    stream=obj.synthesize(TEXT);next(stream);event.set()
    with pytest.raises(SynthesisError,match='cancelled'):next(stream)
    assert not list(tmp_path.iterdir()) and conn.closed


def test_cache_separates_voices_and_rejects_corruption(tmp_path):
    obj,conn=adapter(tmp_path,[subscription(),Response([PCM]),subscription(),Response([PCM])])
    list(obj.synthesize(TEXT));path=obj._cache_path(TEXT)
    other=ElevenLabsAdapter('voiceB',cache_dir=tmp_path)
    assert other._cache_path(TEXT)!=path
    path.write_bytes(b'JVTTS001'+b'x'*32+PCM)
    list(obj.synthesize(TEXT))
    assert len(conn.calls)==4 and not obj.last_metrics['cache_hit']


def test_explicit_remote_factory_is_lazy_and_does_not_construct_piper(monkeypatch,tmp_path):
    from jarvis.speech import elevenlabs_adapter as module
    monkeypatch.setattr(module,'read_key',lambda:pytest.fail('idle credential read'))
    config=replace(VoiceConfig(),dialogue_profile='next',tts_backend='elevenlabs',elevenlabs_voice_id='voiceA',remote_tts_enabled=True,remote_tts_free_tier=True)
    engine=make_synthesizer(tmp_path,config,piper_factory=lambda *a:pytest.fail('fallback'))
    engine.load();engine.unload()


@pytest.mark.parametrize('changes',[dict(remote_tts_enabled=False),dict(remote_tts_free_tier=False),dict(elevenlabs_voice_id=''),dict(dialogue_profile='legacy')])
def test_permissions_required_independently(changes):
    config=replace(VoiceConfig(),dialogue_profile='next',tts_backend='elevenlabs',elevenlabs_voice_id='voiceA',remote_tts_enabled=True,remote_tts_free_tier=True)
    with pytest.raises(ValueError):replace(config,**changes).validate()


def test_elevenlabs_availability_skips_piper_assets_and_network(monkeypatch,tmp_path):
    import jarvis.core.voice_session as module
    calls=[];monkeypatch.setattr(module,'resolve',lambda root,name:calls.append(name))
    config=replace(VoiceConfig(),enabled=True,dialogue_profile='next',tts_backend='elevenlabs',elevenlabs_voice_id='voiceA',remote_tts_enabled=True,remote_tts_free_tier=True)
    manager=module.VoiceSessionManager(tmp_path,lambda _:None,config)
    assert manager.available() and calls==['moonshine-small','silero'] and manager.process is None


def test_groq_permissions_do_not_enable_remote_tts(tmp_path):
    root=tmp_path/'absent'
    result=subprocess.run([sys.executable,'-m','jarvis','--profile','next','--allow-remote','--free-tier','--elevenlabs-voice','voiceA','--diagnostics','--data-dir',str(root)],capture_output=True,text=True,timeout=10)
    assert result.returncode==2 and 'allow-remote-tts' in result.stderr and not root.exists()


def test_disabled_adapter_cannot_read_credentials_or_make_requests(tmp_path):
    engine=ElevenLabsAdapter('voiceA',connection_factory=lambda _:pytest.fail('network'))
    with pytest.raises(SynthesisError,match='consent'):list(engine.synthesize(TEXT))


def test_voice_inventory_does_not_fetch_preview_urls(tmp_path):
    data=dict(voices=[dict(voice_id='voiceA',name='Voz A',preview_url='https://untrusted.invalid/private')],has_more=False)
    obj,conn=adapter(tmp_path,[Response([json.dumps(data).encode()])])
    assert obj.voices()[0]['voice_id']=='voiceA'
    assert len(conn.calls)==1 and conn.calls[0][0][1]=='/v2/voices?page_size=20'


def test_fixed_question_matches_actual_dialogue():
    from jarvis.next.conversation import NextConversation
    from jarvis.next.engine import NextEngine
    conversation=NextConversation(NextEngine(review_enabled=True))
    conversation.begin_session('test')
    try:
        question=conversation.interpret('Abre una aplicación')
        assert question.message==TEXT and question.message in COMMON_PHRASES
        assert conversation.interpret('el segundo').plan.items[0].call.target=='steam'
    finally:conversation.close()


@pytest.mark.parametrize('cancelled',[False,True])
def test_blocked_network_is_interrupted_by_deadline_or_cancellation(tmp_path,cancelled):
    event=threading.Event();entered=threading.Event();closed=threading.Event()
    class BlockingConnection(Connection):
        def getresponse(self):
            entered.set()
            assert closed.wait(2),'Watchdog did not interrupt request'
            raise OSError('test-secret server detail')
        def close(self):super().close();closed.set()
    conn=BlockingConnection([])
    obj=ElevenLabsAdapter('voiceA',enabled=True,free_tier_confirmed=True,api_key='test-secret',
        connection_factory=lambda timeout:conn,timeout=.15 if not cancelled else 1,cancelled=event.is_set)
    errors=[]
    def run():
        try:list(obj.synthesize(TEXT))
        except SynthesisError as exc:errors.append(exc.code)
    thread=threading.Thread(target=run);thread.start()
    assert entered.wait(1)
    if cancelled:event.set()
    thread.join(2)
    assert not thread.is_alive() and errors==['cancelled' if cancelled else 'timeout'] and closed.is_set()


def test_tts_key_env_is_independent_of_groq(monkeypatch):
    from jarvis.speech.tts_credentials import read_key
    monkeypatch.setenv('ELEVENLABS_API_KEY','fake-eleven-key')
    monkeypatch.setenv('GROQ_API_KEY','fake-groq-key')
    assert read_key()=='fake-eleven-key'


def test_secret_echo_in_metadata_is_never_displayed(tmp_path):
    obj,_=adapter(tmp_path,[Response([b'{"voices":[],"detail":"test-secret"}'])])
    with pytest.raises(SynthesisError,match='^invalid_response$'):obj.voices()


@pytest.mark.parametrize('cached',[False,True])
def test_slow_playback_does_not_expire_completed_download_or_cache(tmp_path,cached):
    obj,conn=adapter(tmp_path,[subscription(),Response([PCM,PCM])],timeout=.3)
    if cached:list(obj.synthesize(TEXT))
    stream=obj.synthesize(TEXT);first=next(stream)
    deadline=time.monotonic()+1
    while obj._slot.locked() and time.monotonic()<deadline:time.sleep(.005)
    assert not obj._slot.locked()
    time.sleep(.4)  # Speaker/consumer pacing exceeds the network timeout.
    rest=list(stream)
    assert sum(len(c.audio_float_array) for c in [first,*rest])==8
    assert len(conn.calls)==2
    assert obj._cache_path(TEXT).exists()
    obj.unload()


def test_audio_download_still_times_out_and_closes_a_blocked_socket(tmp_path):
    closed=threading.Event()
    class BlockedResponse(Response):
        def read1(self,_):
            assert closed.wait(2),'Network watchdog did not close transport'
            raise OSError('private provider details')
    class Socket(Connection):
        def close(self):super().close();closed.set()
    conn=Socket([subscription(),BlockedResponse([])])
    obj=ElevenLabsAdapter('voiceA',enabled=True,free_tier_confirmed=True,api_key='test-secret',
        connection_factory=lambda _:conn,cache_dir=tmp_path,timeout=.2)
    with pytest.raises(SynthesisError,match='timeout'):list(obj.synthesize(TEXT))
    assert conn.closed and len(conn.calls)==2 and not list(tmp_path.iterdir())
    obj.unload()
