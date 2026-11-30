from dataclasses import replace
import subprocess
import sys
import pytest
from jarvis.speech.settings import VoiceConfig
from jarvis.speech.synthesis import make_synthesizer


def test_tts_factory_passes_configuration_without_loading_or_synthesizing(tmp_path):
    calls=[]
    class Synth:
        def __init__(self,*args):calls.append(('construct',args))
        def load(self):raise AssertionError('Factory must not load a model')
        def synthesize(self,text):raise AssertionError('Factory must not synthesize')
    config=replace(VoiceConfig(),voice='es_ES-davefx-medium',cpu_threads=3,volume=.6)
    backend=make_synthesizer(tmp_path,config,piper_factory=Synth)
    assert isinstance(backend,Synth)
    assert calls==[('construct',(tmp_path,'es_ES-davefx-medium',3,.6))]


def test_default_tts_factory_selects_only_the_transitional_piper_backend(monkeypatch,tmp_path):
    from jarvis.speech import piper_adapter
    calls=[];backend=object()
    def construct(*args):calls.append(args);return backend
    monkeypatch.setattr(piper_adapter,'PiperAdapter',construct)
    config=VoiceConfig()
    assert make_synthesizer(tmp_path,config) is backend
    assert calls==[(tmp_path,config.voice,config.cpu_threads,config.volume)]


def test_tts_boundary_import_does_not_load_provider_or_model_packages():
    code='''
import sys
import jarvis.speech.synthesis
assert not any(n in sys.modules for n in ('piper','onnxruntime','torch','moonshine_voice'))
assert 'jarvis.speech.piper_adapter' not in sys.modules
'''
    result=subprocess.run([sys.executable,'-c',code],capture_output=True,text=True,timeout=10)
    assert result.returncode==0,result.stderr


def test_tts_factory_propagates_construction_failure_without_retry_or_other_backend(tmp_path):
    calls=[]
    def fail(*args):
        calls.append(args)
        raise RuntimeError('unavailable')
    with pytest.raises(RuntimeError,match='unavailable'):
        make_synthesizer(tmp_path,VoiceConfig(),piper_factory=fail)
    assert len(calls)==1
