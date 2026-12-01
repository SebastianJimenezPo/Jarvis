"""Explicit chosen voice; no PowerShell script policy changes or stored keys."""
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

LAUNCH_ARGUMENTS=(
    '--profile','next','--allow-remote','--free-tier',
    '--next-stt','groq-whisper-turbo','--allow-audio-upload',
    '--next-timeout','8',
    '--elevenlabs-voice','JBFqnCBsd6RMkjVDRZzb',
    '--allow-remote-tts','--elevenlabs-free-tier',
)

if __name__=='__main__':
    from jarvis.__main__ import main
    sys.argv=[__file__,*LAUNCH_ARGUMENTS,*sys.argv[1:]]
    raise SystemExit(main())
