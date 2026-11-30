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


def make_synthesizer(root, config, *, piper_factory: Callable[..., SpeechSynthesisEngine] | None = None) -> SpeechSynthesisEngine:
    """Construct the configured transitional Piper backend, without loading it.

    Remote voice selection belongs to a later block. This factory performs no
    requests, credential reads, caching, implicit fallback or model loading.
    The optional factory preserves the worker's existing dependency-injection
    point while keeping third-party imports out of this interface module.
    """
    if piper_factory is None:
        from .piper_adapter import PiperAdapter
        piper_factory = PiperAdapter
    return piper_factory(root, config.voice, config.cpu_threads, config.volume)
