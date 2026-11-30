"""Interactive credential setup, account inventory and explicit voice samples."""
import argparse
import getpass
import json
from pathlib import Path
import sys
import time
import wave

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from jarvis.speech.elevenlabs_adapter import ElevenLabsAdapter, SynthesisError, RATE
from jarvis.speech.tts_credentials import store_key
from jarvis.core.config import data_dir

QUESTION='¿Cuál aplicación quieres: Spotify, Steam, Chrome o Discord?'


def main(argv=None):
    p=argparse.ArgumentParser(description='ElevenLabs: clave segura, inventario y muestras; sin activar facturación')
    p.add_argument('command',choices=['configure','voices','sample','warm'])
    p.add_argument('--voice-id',action='append',default=[])
    p.add_argument('--allow-remote-tts',action='store_true')
    p.add_argument('--free-tier',action='store_true')
    args=p.parse_args(argv)
    if args.command=='configure':
        if not sys.stdin.isatty():p.error('Ejecuta configure en una terminal interactiva; la clave no se acepta como argumento.')
        try:
            store_key(getpass.getpass('Clave de ElevenLabs (oculta): '))
        except (ValueError,RuntimeError,OSError):
            print('No se pudo guardar la credencial.');return 1
        print('Clave guardada en el Administrador de credenciales de Windows.');return 0
    if not args.allow_remote_tts or not args.free_tier:p.error('Se requieren --allow-remote-tts y --free-tier.')
    if args.command in ('sample','warm') and not 1<=len(args.voice_id)<=3:p.error('Indica entre una y tres voces de tu inventario con --voice-id.')
    if args.command=='voices' and args.voice_id:p.error('El inventario no necesita una voz.')
    engines=[]
    try:
        ids=args.voice_id or ['inventory']  # GET inventory does not select a synthesis voice.
        results=[]
        for vid in ids:
            engine=ElevenLabsAdapter(vid,enabled=True,free_tier_confirmed=True,
                cache_dir=data_dir()/'tts-cache' if args.command=='warm' else None,volume=1)
            engines.append(engine)
            if args.command=='voices':
                print(json.dumps(dict(subscription=engine.subscription(),voices=engine.voices()),ensure_ascii=True,indent=2))
                return 0
            start=time.perf_counter();first=None;pcm=bytearray()
            for chunk in engine.synthesize(QUESTION):
                if first is None:first=time.perf_counter()-start
                import numpy as np
                pcm.extend(np.clip(chunk.audio_float_array*32768,-32768,32767).astype('<i2').tobytes())
            elapsed=time.perf_counter()-start
            row=dict(voice_id=vid,first_chunk_seconds=first,total_seconds=elapsed,cache_hit=engine.last_metrics.get('cache_hit',False))
            if args.command=='sample':
                folder=Path(__file__).resolve().parents[1]/'build'/'voice-samples'
                folder.mkdir(parents=True,exist_ok=True)
                output=folder/(vid+'-'+str(time.time_ns())+'.wav')
                with output.open('xb') as target:
                    with wave.open(target,'wb') as wav:
                        wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(RATE);wav.writeframes(pcm)
                row['path']=str(output)
            results.append(row)
        print(json.dumps(results,ensure_ascii=True,indent=2));return 0
    except SynthesisError as exc:
        print('ElevenLabs: '+exc.code);return 1
    except (ValueError,OSError):
        print('Configuración o almacenamiento no disponible.');return 1
    finally:
        for engine in engines:engine.unload()


if __name__=='__main__':raise SystemExit(main())
