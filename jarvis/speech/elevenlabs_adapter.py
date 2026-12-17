"""Opt-in Flash v2.5, bounded PCM streaming and cache of fixed local phrases.

No SDK, retries, billing mutations, implicit voice choice or Piper fallback.
"""
from dataclasses import dataclass
import hashlib
import http.client
import json
import math
from pathlib import Path
import re
import ssl
import threading
import time
import uuid
import queue
from jarvis.transport import read_chunk
import numpy as np
from .tts_credentials import read_key

MODEL='eleven_flash_v2_5'
RATE=24000
MAX_PCM=RATE*2*60
COMMON_PHRASES=frozenset({
    '¿Cuál aplicación quieres: Spotify, Steam, Chrome o Discord?',
    '¿A qué porcentaje quieres ajustar el volumen, entre 0 y 100?',
    'Hola. Estoy disponible en simulación.','Con gusto.','Hasta luego.',
    'No hay una propuesta vigente que pueda confirmar.',
    'Necesito un nombre de la lista.','Necesito un número entre 0 y 100.',
    'De acuerdo, no realizaré la acción que has negado.',
    'Todavía no puedo programar acciones futuras. No he iniciado esa acción.',
    'Esa función todavía no está disponible en este perfil.',
    'Descarté el borrador; conservé el plan anterior.',
})


class SynthesisError(Exception):
    CODES=('consent','authentication','quota','free_plan_required','unavailable','timeout','cancelled','invalid_response','connection')
    def __init__(self,code):
        self.code=code if code in self.CODES else 'unavailable'
        super().__init__(self.code)


@dataclass(frozen=True)
class PCMChunk:
    audio_float_array: np.ndarray
    sample_rate: int=RATE
    sample_channels: int=1


class ElevenLabsAdapter:
    def __init__(self,voice_id,*,enabled=False,free_tier_confirmed=False,cache_dir=None,
                 api_key=None,connection_factory=None,timeout=12.0,cancelled=None,volume=.75):
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',voice_id):raise ValueError('Explicit voice ID required')
        if not math.isfinite(timeout) or not .01<=timeout<=30:raise ValueError('Invalid TTS timeout')
        if not math.isfinite(volume) or not 0<=volume<=1:raise ValueError('Invalid volume')
        self.voice_id,self.timeout,self.volume=voice_id,timeout,volume
        self.enabled=enabled is True and free_tier_confirmed is True
        self.cache_dir=Path(cache_dir) if cache_dir else None
        self._key=api_key;self._cancelled=cancelled or (lambda:False)
        self._factory=connection_factory or (lambda timeout:http.client.HTTPSConnection('api.elevenlabs.io',timeout=timeout,context=ssl.create_default_context()))
        self._lock=threading.RLock();self._slot=threading.Lock();self._conn=None;self._closed=False;self._generation=0
        self.last_metrics={}

    def load(self):
        if self._closed:raise SynthesisError('unavailable')

    def _drop(self):
        with self._lock:c,self._conn=self._conn,None
        if c:
            try:
                if getattr(c,'sock',None):
                    import socket
                    c.sock.shutdown(socket.SHUT_RDWR)
                c.close()
            except Exception:pass

    def cancel(self):
        with self._lock:self._generation+=1
        self._drop()

    def unload(self):
        with self._lock:self._closed=True;self._generation+=1;self._key=None
        self._drop()

    def _check(self,generation,deadline):
        if self._closed or self._cancelled() or generation!=self._generation:raise SynthesisError('cancelled')
        if time.monotonic()>=deadline:raise SynthesisError('timeout')

    def _request(self,method,path,body=None):
        if not self.enabled:raise SynthesisError('consent')
        generation=self._generation;deadline=time.monotonic()+self.timeout
        self._check(generation,deadline)
        if self._key is None:
            value=read_key() or ''
            with self._lock:
                self._check(generation,deadline);self._key=value
        key=self._key
        if not key or any(c.isspace() for c in key):raise SynthesisError('authentication')
        if not self._slot.acquire(False):raise SynthesisError('unavailable')
        done=threading.Event()
        def watch():
            while not done.wait(.02):
                if self._cancelled() or self._closed or self._generation!=generation or time.monotonic()>=deadline:
                    self._drop();return
        watcher=threading.Thread(target=watch,name='jarvis-tts-deadline',daemon=True);watcher.start()
        try:
            with self._lock:c=self._conn
            if c is None:
                fresh=self._factory(max(.001,deadline-time.monotonic()))
                try:
                    with self._lock:self._check(generation,deadline);self._conn=c=fresh
                except Exception:
                    fresh.close();raise
            c.timeout=max(.001,deadline-time.monotonic())
            if getattr(c,'sock',None):c.sock.settimeout(c.timeout)
            self._check(generation,deadline)
            c.request(method,path,body=body,headers={'xi-api-key':key,'Content-Type':'application/json'})
            r=c.getresponse();self._check(generation,deadline)
            if r.status!=200:
                raise SynthesisError({401:'authentication',403:'authentication',402:'quota',429:'quota',404:'unavailable'}.get(r.status,'connection'))
            if method=='POST' and r.getheader('Content-Type','').split(';')[0].strip().lower() not in ('audio/pcm','audio/raw','application/octet-stream'):
                raise SynthesisError('invalid_response')
            total=0
            while True:
                self._check(generation,deadline)
                if getattr(c,'sock',None):c.sock.settimeout(max(.001,deadline-time.monotonic()))
                part=read_chunk(r, 4096)
                if not part:break
                total+=len(part)
                if total>(MAX_PCM if method=='POST' else 262144):raise SynthesisError('invalid_response')
                self._check(generation,deadline);yield part
            self._check(generation,deadline)
        except SynthesisError:
            self._drop();raise
        except TimeoutError:
            self._drop();self._check(generation,deadline)
            raise SynthesisError('timeout') from None
        except Exception:
            self._drop();self._check(generation,deadline)
            raise SynthesisError('connection') from None
        finally:
            done.set();watcher.join(.1);self._slot.release()
            # If the consumer stops streaming, never reuse an unread response.
            if locals().get('part')!=b'':self._drop()

    def _json(self,path):
        try:
            raw=b''.join(self._request('GET',path))
            data=json.loads(raw)
            if not isinstance(data,dict) or (self._key and self._key in raw.decode('utf-8')):raise ValueError()
            return data
        except SynthesisError:raise
        except Exception:raise SynthesisError('invalid_response') from None

    def _pcm_stream(self,path,body):
        """Download independently of speaker pacing; at most MAX_PCM buffered.

        The transport keeps its deadline. Playing or pausing between yielded
        chunks cannot consume that network budget after download completed.
        """
        chunks=queue.Queue(maxsize=MAX_PCM//4096+4)
        done=threading.Event();error=[];generation=self._generation
        def download():
            pending=bytearray();first=True
            try:
                for part in self._request('POST',path,body):
                    self._check(generation,float('inf'))
                    if first:
                        chunks.put_nowait(part);first=False
                    else:
                        pending.extend(part)
                        while len(pending)>=4096:
                            chunks.put_nowait(bytes(pending[:4096]));del pending[:4096]
                if pending:chunks.put_nowait(bytes(pending))
            except SynthesisError as exc:error.append(exc.code)
            except Exception:error.append('connection')
            finally:done.set()
        worker=threading.Thread(target=download,name='jarvis-tts-download',daemon=True);worker.start()
        completed=False
        try:
            while not done.is_set() or not chunks.empty():
                self._check(generation,float('inf'))
                if error:raise SynthesisError(error[0])
                try:part=chunks.get(timeout=.02)
                except queue.Empty:continue
                yield part
            if error:raise SynthesisError(error[0])
            completed=True
        finally:
            if not completed:self.cancel()
            worker.join(.3)

    def subscription(self):
        data=self._json('/v1/user/subscription')
        used,limit=data.get('character_count'),data.get('character_limit')
        if type(used)is not int or type(limit)is not int or not 0<=used<=limit:raise SynthesisError('invalid_response')
        if data.get('tier')!='free':raise SynthesisError('free_plan_required')
        return dict(tier='free',remaining=limit-used)

    def voices(self):
        # No preview downloads or URL fetching; at most three inventory pages.
        from urllib.parse import urlencode
        result=[];token=None
        for _ in range(3):
            path='/v2/voices?'+urlencode(dict(page_size=20,**({'next_page_token':token} if token else {})))
            data=self._json(path)
            if not isinstance(data.get('voices'),list):raise SynthesisError('invalid_response')
            for row in data['voices']:
                if not isinstance(row,dict):raise SynthesisError('invalid_response')
                vid=row.get('voice_id');name=row.get('name')
                if isinstance(vid,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,64}',vid) and isinstance(name,str):
                    result.append(dict(voice_id=vid,name=name[:100],category=row.get('category'),labels=row.get('labels'),available_for_tiers=row.get('available_for_tiers')))
            if not data.get('has_more'):return result
            token=data.get('next_page_token')
            if not isinstance(token,str) or len(token)>1024:raise SynthesisError('invalid_response')
        return result  # Bounded inventory, not a claim that every voice was listed.

    def _cache_path(self,text):
        if text not in COMMON_PHRASES or self.cache_dir is None:return None
        identity=json.dumps(['v1','elevenlabs',MODEL,self.voice_id,'es','pcm_24000',text],ensure_ascii=False)
        return self.cache_dir/(hashlib.sha256(identity.encode()).hexdigest()+'.pcm')

    def _cached(self,path):
        if path is None or not path.exists():return None
        if path.stat().st_size>MAX_PCM+40:return None
        with path.open('rb') as handle:data=handle.read(MAX_PCM+41)
        if len(data)>MAX_PCM+40:return None
        pcm=data[40:]
        if data[:8]!=b'JVTTS001' or not pcm or len(pcm)%2 or hashlib.sha256(pcm).digest()!=data[8:40]:return None
        return pcm

    def synthesize(self,text):
        if not isinstance(text,str) or not 1<=len(text)<=800:raise ValueError('Expected 1..800 text characters')
        if not self.enabled:raise SynthesisError('consent')
        generation=self._generation;start=time.perf_counter();deadline=time.monotonic()+self.timeout
        self._check(generation,deadline);path=self._cache_path(text);cached=self._cached(path)
        if cached is not None:
            self.last_metrics=dict(cache_hit=True,first_chunk_seconds=time.perf_counter()-start)
            for offset in range(0,len(cached),4096):
                self._check(generation,float('inf'))
                yield PCMChunk(np.frombuffer(cached[offset:offset+4096],dtype='<i2').astype(np.float32)/32768*self.volume)
            return
        # Recheck real Free tier/remaining allowance before every uncached POST.
        if self.subscription()['remaining']<len(text):raise SynthesisError('quota')
        if self._key and self._key in text:raise SynthesisError('invalid_response')
        body=json.dumps(dict(text=text,model_id=MODEL,language_code='es'),ensure_ascii=False).encode()
        pcm=bytearray();tail=b'';first=True
        for part in self._pcm_stream(f'/v1/text-to-speech/{self.voice_id}/stream?output_format=pcm_24000',body):
            self._check(generation,time.monotonic()+self.timeout)
            tail+=part;size=len(tail)//2*2
            if not size:continue
            block,tail=tail[:size],tail[size:];pcm.extend(block)
            if first:
                self.last_metrics=dict(cache_hit=False,first_chunk_seconds=time.perf_counter()-start);first=False
            yield PCMChunk(np.frombuffer(block,dtype='<i2').astype(np.float32)/32768*self.volume)
        if tail or not pcm:raise SynthesisError('invalid_response')
        self._check(generation,time.monotonic()+self.timeout)
        if path:
            path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
            try:
                tmp.write_bytes(b'JVTTS001'+hashlib.sha256(pcm).digest()+pcm);tmp.replace(path)
            finally:
                if tmp.exists():tmp.unlink()
