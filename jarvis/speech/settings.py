import json
from dataclasses import dataclass, asdict
from pathlib import Path


@dataclass(frozen=True)
class VoiceConfig:
    version: int = 1
    enabled: bool = False
    engine: str = "moonshine-small"
    voice: str = "es_MX-ald-medium"
    tts_enabled: bool = True
    log_transcripts: bool = False
    diagnostic_echo: bool = False
    first_wait_seconds: float = 6.0
    followup_seconds: float = 25.0
    max_turn_seconds: float = 20.0
    preparation_timeout_seconds: float = 60.0
    processing_timeout_seconds: float = 60.0
    retain_seconds: float = 20.0
    speech_start_ms: int = 200
    activation_tail_ms: int = 250
    end_silence_ms: int = 1200
    vad_threshold: float = 0.5
    echo_guard_seconds: float = 0.4
    volume: float = 0.75
    output_device: str = "auto"
    cpu_threads: int = 2
    pending_audio_seconds: float = 40.0
    max_session_seconds: float = 600.0
    stt_recovery_enabled: bool = False
    stt_recovery_timeout_seconds: float = 8.0
    dialogue_profile: str = 'legacy'
    next_remote: bool = False
    next_reasoning: str = 'medium'
    next_timeout_seconds: float = 8.0
    remote_stt_enabled: bool = False
    remote_stt_free_tier: bool = False
    remote_stt_timeout_seconds: float = 8.0
    tts_backend: str = 'piper'
    elevenlabs_voice_id: str = ''
    remote_tts_enabled: bool = False
    remote_tts_free_tier: bool = False
    remote_tts_timeout_seconds: float = 12.0

    def validate(self):
        for name, value in asdict(self).items():
            expected = type(getattr(VoiceConfig(), name))
            if (expected is float and type(value) not in (float, int)) or (expected is not float and type(value) is not expected):
                raise ValueError(f"voice.{name}: tipo incorrecto")
        if self.version != 1 or self.engine not in ("moonshine-small", "moonshine-tiny", "whisper-base", "whisper-small",'groq-whisper-turbo','groq-whisper-large'):
            raise ValueError("Versión o motor de voz inválido")
        if self.dialogue_profile not in ('legacy','next') or self.next_reasoning not in ('low','medium'):
            raise ValueError('Perfil de diálogo inválido')
        if self.tts_backend not in ('piper','elevenlabs'):
            raise ValueError('Proveedor TTS inválido')
        if self.tts_backend == 'elevenlabs':
            import re
            if (self.dialogue_profile != 'next' or not self.remote_tts_enabled or not self.remote_tts_free_tier
                or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',self.elevenlabs_voice_id)):
                raise ValueError('ElevenLabs requiere Next, voz explícita y permiso TTS con cuenta Free')
        if not .01 <= self.remote_tts_timeout_seconds <= 30:
            raise ValueError('Tiempo TTS fuera de rango')
        if self.engine.startswith('groq-') and (self.dialogue_profile!='next' or not self.remote_stt_enabled or not self.remote_stt_free_tier):
            raise ValueError('STT remoto requiere perfil Next y permiso explícito de audio y cuenta Free')
        for field, low, high in [("first_wait_seconds",1,60),("followup_seconds",1,120),
            ("max_turn_seconds",1,60),("preparation_timeout_seconds",5,180),
            ("processing_timeout_seconds",5,180),("retain_seconds",0,600),
            ("speech_start_ms",32,1000),("end_silence_ms",200,2000),
            ("activation_tail_ms",0,500),
            ("vad_threshold",0.01,0.99),("echo_guard_seconds",0.1,2),
            ("volume",0,1),("cpu_threads",1,8),("pending_audio_seconds",5,90),
            ("max_session_seconds",30,1800),("stt_recovery_timeout_seconds",1,20),('next_timeout_seconds',0.01,30),('remote_stt_timeout_seconds',0.01,30)]:
            if not low <= getattr(self,field) <= high:
                raise ValueError(f"voice.{field}: fuera de rango {low}..{high}")
        if not self.voice or not self.output_device:
            raise ValueError("Voz o salida vacía")
        return self


def load_voice(root: Path):
    path = root / "voice.json"
    if not path.exists():
        return VoiceConfig()
    return VoiceConfig(**json.loads(path.read_text(encoding="utf-8"))).validate()


def save_voice(root, config):
    config.validate()
    root.mkdir(parents=True,exist_ok=True)
    path=root/"voice.tmp"
    path.write_text(json.dumps(asdict(config),indent=2),encoding="utf-8")
    path.replace(root/"voice.json")
