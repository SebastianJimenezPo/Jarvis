"""Explicit, bounded STT comparison. No mic capture, downloads or interpretation API.

--synthetic uploads only new generated stimuli. --dataset explicitly selects up
to 8 local WAV clips {audio,text}; personal audio and its report stay outside Git.
No retry/fallback. Identical arrays across recognizers; gold text is never sent.
"""
import argparse
from dataclasses import replace
import hashlib
import json
import multiprocessing as mp
from pathlib import Path
import statistics
import subprocess
import sys
import time
import wave
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

ENGINES=('moonshine-small','groq-whisper-turbo','groq-whisper-large')


def run_profile(engine,clips,sender):
    import psutil
    from jarvis.core.config import data_dir
    from jarvis.speech.settings import VoiceConfig
    from jarvis.speech.recognition import make_engine,SpeechRecognitionError
    from jarvis.speech.evaluation import error_counts,normalize
    from jarvis.system.voice_resources import configure_voice_process
    configure_voice_process(2)
    remote=engine.startswith('groq-')
    config=replace(VoiceConfig(),engine=engine,dialogue_profile='next',remote_stt_enabled=remote,remote_stt_free_tier=remote)
    model=make_engine(data_dir(),config);process=psutil.Process();rows=[];last=None
    start=time.perf_counter()
    try:
        model.load();loaded=time.perf_counter()-start
        for index,(text,audio) in enumerate(clips):
            if remote and last is not None:time.sleep(max(0,4-(time.monotonic()-last)))
            model.start_turn(str(index));cpu=process.cpu_times();cpu_before=cpu.user+cpu.system
            start=time.perf_counter()
            for offset in range(0,len(audio),512):
                model.feed_audio(audio[offset:offset+512])
                if not remote:time.sleep(.032)
            fed=time.perf_counter();last=time.monotonic()
            try:actual=model.finish_turn();error=None
            except SpeechRecognitionError as exc:actual='';error=exc.code
            ended=time.perf_counter();cpu=process.cpu_times()
            rows.append(dict(clip=index,expected=text,actual=actual,error=error,
                normalized_exact=not error and normalize(text)==normalize(actual),
                errors=error_counts(text,actual) if not error else None,
                feed_wall_seconds=fed-start,finalize_seconds=ended-fed,
                cpu_seconds=cpu.user+cpu.system-cpu_before,rss_bytes=process.memory_info().rss))
            if error:break
        values=sorted(row['finalize_seconds'] for row in rows if not row['error'])
        sender.send(dict(engine=engine,load_seconds=loaded,rows=rows,complete=len(rows)==len(clips),
            http_attempts=getattr(model,'requests_started',0),
            loaded_model_modules=[n for n in ('onnxruntime','moonshine_voice','torch') if n in sys.modules],
            summary=dict(turns=len(rows),exact=sum(row['normalized_exact'] for row in rows),
                median_finalize_seconds=statistics.median(values) if values else None,
                p95_finalize_seconds=values[-1] if values else None),
            limits='At most 8 clips: nearest-rank p95 is the maximum. Local feed is paced, remote buffers; compare finalize delay after final audio separately from capture/feed. RSS is an isolated profile process, sampled at turn boundaries, not peak.'))
    except Exception:
        sender.send(dict(engine=engine,complete=False,rows=rows,error='local_profile_unavailable',http_attempts=getattr(model,'requests_started',0)))
    finally:model.unload();sender.close()


def main():
    import numpy as np
    from jarvis.audio.converter import Converter
    from jarvis.core.config import data_dir
    from jarvis.speech.piper_adapter import PiperAdapter
    parser=argparse.ArgumentParser(description=__doc__)
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--synthetic',action='store_true');source.add_argument('--dataset',type=Path)
    parser.add_argument('--engines',nargs='+',choices=ENGINES,default=['moonshine-small','groq-whisper-turbo'])
    parser.add_argument('--allow-audio-upload',action='store_true');parser.add_argument('--free-tier',action='store_true')
    parser.add_argument('--output',type=Path,default=Path('build/stt-cloud-comparison.json'))
    args=parser.parse_args()
    if len(set(args.engines))!=len(args.engines):parser.error('Do not repeat profiles')
    if any(e.startswith('groq-') for e in args.engines) and not (args.allow_audio_upload and args.free_tier):
        parser.error('Remote comparison requires --allow-audio-upload --free-tier')
    if args.output.exists():parser.error('Preserve prior results')
    clips=[]
    if args.dataset:
        records=json.loads(args.dataset.read_text(encoding='utf-8'))
        if not isinstance(records,list) or not 1<=len(records)<=8:parser.error('Expected 1..8 clips')
        for row in records:
            path=Path(row['audio']);path=path if path.is_absolute() else args.dataset.parent/path
            if not isinstance(row.get('text'),str) or not 1<=len(row['text'])<=1600:parser.error('Invalid reference')
            with wave.open(str(path),'rb') as wav:
                if wav.getnchannels()!=1 or wav.getsampwidth()!=2 or not .01<=wav.getnframes()/wav.getframerate()<=20:
                    parser.error('Expected mono16-bit PCM WAV, .01..20 seconds')
                audio=np.frombuffer(wav.readframes(wav.getnframes()),dtype='<i2').astype(np.float32)/32768
                audio=np.frombuffer(Converter(wav.getframerate()).convert(audio),dtype='<i2').astype(np.float32)/32768
            clips.append((row['text'],audio))
    else:
        voice=PiperAdapter(data_dir(),'es_MX-ald-medium');voice.load()
        try:
            for text in ['Steam','Spotify','Discord','Chrome','Sí','No','Cancela','No abras Steam; baja el volumen al treinta y cinco por ciento']:
                chunks=list(voice.synthesize(text));rate=chunks[0].sample_rate
                audio=np.concatenate([np.zeros(rate//5,dtype=np.float32),*[c.audio_float_array for c in chunks],np.zeros(rate//2,dtype=np.float32)])
                clips.append((text,np.frombuffer(Converter(rate).convert(audio),dtype='<i2').astype(np.float32)/32768))
        finally:voice.unload()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    report=dict(method=__doc__,commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
        origin='synthetic' if args.synthetic else 'explicitly selected local recordings',
        clips=[dict(text=t,seconds=len(a)/16000,sha256_float32=hashlib.sha256(a.tobytes()).hexdigest()) for t,a in clips],profiles=[],
        limits='No user hardware acceptance or production engine selection from synthetic results. At most 8 remote calls per requested remote profile, minimum 4s start interval, no retries. No billing/account changes.')
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    for engine in args.engines:
        receiver,sender=mp.get_context('spawn').Pipe(False)
        process=mp.get_context('spawn').Process(target=run_profile,args=(engine,clips,sender));process.start();sender.close()
        try:
            if not receiver.poll(240):raise TimeoutError('Comparison deadline exceeded')
            profile=receiver.recv();report['profiles'].append(profile)
            print(json.dumps(dict(engine=engine,summary=profile.get('summary'),error=profile.get('error'))),flush=True)
            args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        finally:
            receiver.close();process.join(2)
            if process.is_alive():process.terminate();process.join(2)
            process.close()


if __name__=='__main__':main()
