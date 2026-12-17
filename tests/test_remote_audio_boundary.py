"""Exercise the real resampler and session queue using synthetic microphone blocks."""
import queue
import threading
from types import SimpleNamespace

import numpy as np
import pytest

from jarvis.audio import capture
from jarvis.audio.buffers import AudioQueue
from jarvis.audio.converter import Converter
from jarvis.core.config import Config
from jarvis.core.lifecycle import LifecycleManager
from jarvis.core.state_machine import State
from jarvis.speech.settings import VoiceConfig


def activate(root, rate, remote, manual):
    config = VoiceConfig(enabled=True, dialogue_profile='next',
                         engine='groq-whisper-turbo' if remote else 'moonshine-small',
                         remote_stt_enabled=remote, remote_stt_free_tier=remote)
    manager = LifecycleManager(Config(confirmation=False), root, voice_config=config)
    manager.capture = SimpleNamespace(rate=rate, blocks=AudioQueue(8))
    manager.converter = Converter(rate)
    manager.machine.transition(State.DORMANT, 'test')
    # Exercise VoiceSessionManager.start/feed without spawning a real worker.
    manager.voice.available = lambda: True
    manager.voice._ensure_worker = lambda: None
    manager.voice.inbox = queue.Queue()
    manager.voice.cancel_event = threading.Event()

    before = np.full((rate // 50, 1), .7, dtype=np.float32)
    for _ in range(12):
        manager.ring.append(manager.converter.convert(before))
    manager._wake(score=1, manual=manual)
    start = manager.voice.inbox.get_nowait()
    assert start[0] == 'session' and start[2] == manager.ring.snapshot() and start[2]
    return manager, start[5], before


@pytest.mark.parametrize('rate', [16000, 44100, 48000])
@pytest.mark.parametrize('manual', [False, True])
def test_remote_boundary_discards_filter_history_and_queued_input(tmp_path, rate, manual):
    manager, activation, before = activate(tmp_path, rate, remote=True, manual=manual)

    def capture(block, end):
        manager.capture.blocks.put((activation + end, block))
        manager._audio_step()

    # A backlog may outlive activation. None of these blocks may enter SOXR.
    capture(before, -.02)
    capture(before, 0)
    assert manager.voice.inbox.empty()

    # A callback spans activation. Keep only its post-activation half.
    # An extra quarter sample avoids round-off at the exact frame boundary.
    after = np.full_like(before, -.2)
    half = len(after) // 2
    offset = (half + .25) / rate
    capture(np.concatenate([before[:half], after[half:]]), offset)
    for i in range(1, 12):
        capture(after, offset + i * .02)

    reference = Converter(rate)
    expected = reference.convert(after[half:]) + b''.join(reference.convert(after) for _ in range(11))
    result = bytearray()
    while not manager.voice.inbox.empty():
        kind, session_id, end, pcm = manager.voice.inbox.get_nowait()
        assert kind == 'audio' and session_id == manager.voice.session_id
        result.extend(pcm)
        assert end - activation == pytest.approx(len(result) / 32000, abs=1 / rate)
    assert result == expected and result


def test_local_recognition_keeps_continuous_resampling_and_preroll(tmp_path):
    rate = 48000
    manager, activation, before = activate(tmp_path, rate, remote=False, manual=False)
    reference = Converter(rate)
    for _ in range(12):
        reference.convert(before)
    timestamp = activation - .01
    manager.capture.blocks.put((timestamp, before))
    manager._audio_step()
    assert manager.voice.inbox.get_nowait() == (
        'audio', manager.voice.session_id, timestamp, reference.convert(before))


def test_adc_time_excludes_old_input_delivered_by_late_callbacks(tmp_path, monkeypatch):
    manager, activation, before = activate(tmp_path, 16000, remote=True, manual=False)
    device = manager.capture
    clock = SimpleNamespace(monotonic=lambda: activation + .02)
    monkeypatch.setattr(capture, 'time', clock)
    # The callback arrived 20 ms after activation, but its 20 ms buffer ended
    # 30 ms before activation. The watchdog must still see a fresh callback.
    timing = SimpleNamespace(inputBufferAdcTime=1., currentTime=1.07)
    capture.Capture._callback(device, before, len(before), timing, False)
    manager._audio_step()
    assert device.last_audio == activation + .02 and manager.voice.inbox.empty()

    # The next ADC block straddles activation. Only its second half is valid.
    clock.monotonic = lambda: activation + .060001
    mixed = before.copy()
    mixed[len(mixed) // 2:] = -.2
    capture.Capture._callback(device, mixed, len(mixed), timing, False)
    manager._audio_step()
    _, _, end, pcm = manager.voice.inbox.get_nowait()
    assert end - activation == pytest.approx(.010001, abs=.000001)
    assert len(pcm) == 320 and np.all(np.frombuffer(pcm, dtype='<i2') < 0)


@pytest.mark.parametrize('adc,now', [(None, None), (0, 42), (4, 3), (1, float('inf')), (float('nan'), 3)])
def test_missing_or_invalid_driver_times_keep_callback_boundary(monkeypatch, adc, now):
    monkeypatch.setattr(capture, 'select_device', lambda _: {'rate': 16000})
    device = capture.Capture('auto', 4)
    data = np.zeros((320, 1), dtype=np.float32)
    timing = SimpleNamespace(inputBufferAdcTime=adc, currentTime=now)
    device.track_input_time = True
    device._callback(data, len(data), timing, False)
    timestamp, _ = device.blocks.get()
    assert timestamp == device.last_audio
    device.track_input_time = False
    device._callback(data, len(data), SimpleNamespace(inputBufferAdcTime=1, currentTime=2), False)
    timestamp, _ = device.blocks.get()
    assert timestamp == device.last_audio


@pytest.mark.parametrize('kind', ['session_end', 'voice_error'])
def test_session_exit_discards_filter_history_before_wake_detection(tmp_path, kind):
    manager, activation, before = activate(tmp_path, 48000, remote=True, manual=True)
    for i in range(1, 13):
        manager.capture.blocks.put((activation + i * .02, before))
        manager._audio_step()
    assert manager.converter.resampler.delay() > 0
    manager.voice.active = False
    manager._voice_event({'kind': kind})
    assert not manager.capture.track_input_time
    assert not manager.ring.snapshot() and not manager.pending
    assert manager.converter.resampler.delay() == 0
    for _ in range(4):
        assert not any(manager.converter.convert(np.zeros_like(before)))
