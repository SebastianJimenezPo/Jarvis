from dataclasses import replace
import subprocess
import sys
import pytest
from jarvis.speech.settings import VoiceConfig


@pytest.mark.parametrize('changes',[{},dict(remote_stt_enabled=True),dict(remote_stt_free_tier=True),
    dict(remote_stt_enabled=True,remote_stt_free_tier=True,dialogue_profile='legacy')])
def test_remote_stt_requires_all_separate_permissions(changes):
    with pytest.raises(ValueError):
        replace(VoiceConfig(),**dict(dict(dialogue_profile='next',engine='groq-whisper-turbo'),**changes)).validate()


def test_remote_available_does_not_require_a_local_whisper_asset_or_credentials(monkeypatch,tmp_path):
    import jarvis.core.voice_session as module
    from jarvis.next import credentials
    calls=[]
    monkeypatch.setattr(module,'resolve',lambda root,name:calls.append(name))
    monkeypatch.setattr(credentials,'read_groq_key',lambda:pytest.fail('No idle credential read'))
    config=replace(VoiceConfig(),enabled=True,engine='groq-whisper-turbo',dialogue_profile='next',
        remote_stt_enabled=True,remote_stt_free_tier=True)
    manager=module.VoiceSessionManager(tmp_path,lambda _:None,config)
    assert manager.available() and calls==['silero',config.voice] and manager.process is None


def test_factory_constructs_remote_without_loading_local_models():
    code='''
import sys
from dataclasses import replace
from jarvis.speech.settings import VoiceConfig
from jarvis.speech.recognition import make_engine
c=replace(VoiceConfig(),engine='groq-whisper-turbo',dialogue_profile='next',remote_stt_enabled=True,remote_stt_free_tier=True)
p=make_engine(None,c);p.load()
assert p.model=='whisper-large-v3-turbo' and p.remote
assert not any(n in sys.modules for n in ('onnxruntime','moonshine_voice','faster_whisper','torch'))
p.unload()
'''
    r=subprocess.run([sys.executable,'-c',code],capture_output=True,text=True,timeout=10)
    assert r.returncode==0,r.stderr


def test_cli_text_permission_does_not_authorize_audio(tmp_path):
    root=tmp_path/'not-created'
    r=subprocess.run([sys.executable,'-m','jarvis','--profile','next','--allow-remote','--free-tier',
        '--next-stt','groq-whisper-turbo','--data-dir',str(root),'--diagnostics'],capture_output=True,text=True,timeout=10)
    assert r.returncode==2 and 'allow-audio-upload' in r.stderr and not root.exists()
