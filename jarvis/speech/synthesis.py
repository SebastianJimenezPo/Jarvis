"""Small TTS boundary; the current Piper backend is a transition, not a fallback chain."""
from typing import Any, Callable, Iterable, Protocol


class AudioChunk(Protocol):
    """PCM chunk consumed by playback without importing a provider's SDK."""
    sample_rate: int
    sample_channels: int
    audio_float_array: Any


class SpeechSynthesisEngine(Protocol):
    def load(self) -> None: ...
    def synthesize(self,text: str) -> Iterable[AudioChunk]: ...
    def cancel(self) -> None: ...
    def unload(self) -> None: ...


def make_synthesizer(root, config, *, piper_factory: Callable[..., SpeechSynthesisEngine] | None = None, cancelled=None) -> SpeechSynthesisEngine:
    """Construct one explicit backend; no network, model loading or fallback."""
    config.validate()
    if config.tts_backend == 'elevenlabs':
        from .elevenlabs_adapter import ElevenLabsAdapter
        return ElevenLabsAdapter(config.elevenlabs_voice_id,
            enabled=config.remote_tts_enabled, free_tier_confirmed=config.remote_tts_free_tier,
            cache_dir=root/'tts-cache', timeout=config.remote_tts_timeout_seconds,
            cancelled=cancelled, volume=config.volume)
    if piper_factory is None:
        from .piper_adapter import PiperAdapter
        piper_factory = PiperAdapter
    return piper_factory(root, config.voice, config.cpu_threads, config.volume)
