"""Next startup is explicit, does not use legacy models and remains reversible."""
import json
from pathlib import Path
import runpy
import subprocess
import sys

from jarvis.core.config import Config
from jarvis.core.lifecycle import LifecycleManager
from jarvis.interface.tray import session_notice, voice_name
from jarvis.speech.settings import VoiceConfig, save_voice


LAUNCHER = Path(__file__).resolve().parents[1] / 'scripts' / 'start_next_george.pyw'


def test_george_launcher_only_selects_consented_services_for_this_instance(tmp_path, monkeypatch):
    import jarvis.__main__
    def forbidden():
        raise AssertionError('A worker must not launch a second resident')
    monkeypatch.setattr(jarvis.__main__, 'main', forbidden)
    runpy.run_path(str(LAUNCHER), run_name='__mp_main__')
    save_voice(tmp_path, VoiceConfig(end_silence_ms=1200))
    original = (tmp_path / 'voice.json').read_bytes()
    result = subprocess.run([sys.executable, str(LAUNCHER), '--data-dir', str(tmp_path), '--diagnostics'],
                            cwd=tmp_path, capture_output=True, check=True, timeout=20)
    diagnostics = json.loads(result.stdout)
    voice = VoiceConfig(**diagnostics['voice']).validate()
    assert diagnostics['profile'] == voice.dialogue_profile == 'next'
    assert diagnostics['intelligence'] is None
    assert voice.engine == 'groq-whisper-turbo' and voice.next_remote and voice.remote_stt_enabled
    assert voice.tts_backend == 'elevenlabs' and voice_name(voice) == 'George (ElevenLabs)'
    assert voice.end_silence_ms == 1200 and voice.next_timeout_seconds == 8
    assert (tmp_path / 'voice.json').read_bytes() == original


def test_tray_can_return_to_allowed_stt_without_persisting_remote_permission(tmp_path):
    original = VoiceConfig(engine='moonshine-small')
    save_voice(tmp_path, original)
    before = (tmp_path / 'voice.json').read_bytes()
    manager = LifecycleManager(Config(), tmp_path, voice_config=VoiceConfig(
        dialogue_profile='next', engine='groq-whisper-turbo',
        remote_stt_enabled=True, remote_stt_free_tier=True))
    manager._handle('stt:moonshine-tiny')
    assert manager.voice.config.engine == 'moonshine-tiny'
    manager._handle('stt:groq-whisper-turbo')
    assert manager.voice.config.engine == 'groq-whisper-turbo'
    assert (tmp_path / 'voice.json').read_bytes() == before
    legacy = LifecycleManager(Config(), tmp_path)
    legacy._handle('stt:groq-whisper-turbo')
    assert legacy.voice.config == original and voice_name(original) == 'Piper'


def test_session_notices_are_local_and_do_not_expose_errors():
    assert 'descarté' in session_notice('stt_turn_too_long')
    assert 'transcripción' in session_notice('stt_quota')
    assert 'privado' not in session_notice('stt_privado')
    assert 'ElevenLabs' in session_notice('voice_error', 'TTS: quota')
    assert 'privado' not in session_notice('voice_error', 'TTS: privado')
    assert not session_notice('voice_error', 'TTS: cancelled')
    for reason in ('inactivity', 'stt_cancelled', 'farewell', 'pause', 'voice_error'):
        assert not session_notice(reason)
