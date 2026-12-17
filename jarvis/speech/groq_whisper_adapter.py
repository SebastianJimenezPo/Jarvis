"""One completed, opted-in speech turn to Groq. No files, SDK, retry or fallback."""
import http.client
import io
import json
import math
import socket
import ssl
import threading
import time
import uuid
import wave
import numpy as np
from .recognition import SpeechRecognitionError
from jarvis.transport import read_chunk

HOST='api.groq.com'
PATH='/openai/v1/audio/transcriptions'
MODELS=('whisper-large-v3-turbo','whisper-large-v3')


class GroqWhisperAdapter:
    remote=True

    def __init__(self,model=MODELS[0],*,enabled=False,free_tier_confirmed=False,api_key=None,
                 connection_factory=None,timeout=8.0,cancelled=None):
        if model not in MODELS:raise ValueError('Unknown STT model')
        if not math.isfinite(timeout) or not .01<=timeout<=30:raise ValueError('Invalid STT timeout')
        self.model,self.timeout=model,timeout
        self._enabled=enabled is True and free_tier_confirmed is True
        self._key=api_key
        self._factory=connection_factory or (lambda timeout:http.client.HTTPSConnection(HOST,timeout=timeout,context=ssl.create_default_context()))
        self._cancelled=cancelled or (lambda:False)
        self._lock=threading.RLock();self._slot=threading.Lock()
        self._connection=None;self._generation=0;self._active=False;self._closed=False
        self._chunks=[];self._samples=0
        self.requests_started=0

    def load(self):
        # No model, connection or credential read while preparing/idle.
        if self._closed:raise SpeechRecognitionError('unavailable')

    def start_turn(self,turn_id):
        self.cancel_turn()
        with self._lock:
            if self._closed:raise SpeechRecognitionError('unavailable')
            self._active=True

    def feed_audio(self,samples,sample_rate=16000):
        with self._lock:
            try:
                audio=np.asarray(samples,dtype=np.float32)
                if sample_rate!=16000 or audio.ndim!=1 or not np.isfinite(audio).all() or (np.abs(audio)>1).any():
                    raise SpeechRecognitionError('invalid_audio')
                if not self._active or self._closed:raise SpeechRecognitionError('cancelled')
                if self._samples+len(audio)>16000*65:raise SpeechRecognitionError('capacity')
                self._chunks.append((audio*32767).astype('<i2').tobytes());self._samples+=len(audio)
            except Exception as exc:
                self._chunks.clear();self._samples=0;self._active=False;self._generation+=1
                raise SpeechRecognitionError(exc.code if isinstance(exc,SpeechRecognitionError) else 'invalid_audio') from None

    def _drop(self):
        with self._lock:conn,self._connection=self._connection,None
        if conn:
            try:
                if getattr(conn,'sock',None):conn.sock.shutdown(socket.SHUT_RDWR)
                conn.close()
            except Exception:pass

    def cancel_turn(self):
        with self._lock:
            self._generation+=1;self._chunks.clear();self._samples=0;self._active=False
        # A retained idle HTTP connection can be reused. An in-flight one is aborted.
        if self._slot.locked():self._drop()

    def _checkpoint(self,generation,deadline):
        if self._cancelled() or self._closed or self._generation!=generation:
            raise SpeechRecognitionError('cancelled')
        if time.monotonic()>=deadline:raise SpeechRecognitionError('timeout')

    def _body(self,pcm):
        wav=io.BytesIO()
        with wave.open(wav,'wb') as stream:
            stream.setnchannels(1);stream.setsampwidth(2);stream.setframerate(16000);stream.writeframes(pcm)
        boundary='jarvis-'+uuid.uuid4().hex
        parts=[]
        for name,value in [('model',self.model),('language','es'),('response_format','json'),('temperature','0')]:
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
        parts += [f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="command.wav"\r\nContent-Type: audio/wav\r\n\r\n'.encode(),wav.getvalue(),f'\r\n--{boundary}--\r\n'.encode()]
        return b''.join(parts),'multipart/form-data; boundary='+boundary

    def _transcribe(self,pcm,generation,deadline,key):
        self._checkpoint(generation,deadline)
        body,content_type=self._body(pcm)
        with self._lock:
            self._checkpoint(generation,deadline)
            conn=self._connection
        if conn is None:
            fresh=self._factory(max(.001,deadline-time.monotonic()))
            try:
                with self._lock:
                    self._checkpoint(generation,deadline)
                    self._connection=conn=fresh
            except Exception:
                try:fresh.close()
                except Exception:pass
                raise
        conn.timeout=max(.001,deadline-time.monotonic())
        if getattr(conn,'sock',None):conn.sock.settimeout(conn.timeout)
        self._checkpoint(generation,deadline)
        self.requests_started+=1
        conn.request('POST',PATH,body=body,headers={'Authorization':'Bearer '+key,'Content-Type':content_type})
        self._checkpoint(generation,deadline)
        response=conn.getresponse()
        if response.status!=200:
            code={400:'invalid_response',401:'authentication',403:'authentication',404:'unavailable',408:'timeout',429:'quota'}.get(response.status,'connection')
            raise SpeechRecognitionError(code)
        data=bytearray()
        while True:
            self._checkpoint(generation,deadline)
            if getattr(conn,'sock',None):conn.sock.settimeout(max(.001,deadline-time.monotonic()))
            chunk=read_chunk(response, min(4096,65537-len(data)))
            if not chunk:break
            data.extend(chunk)
            if len(data)>65536:raise SpeechRecognitionError('invalid_response')
        parsed=json.loads(data)
        text=parsed.get('text') if isinstance(parsed,dict) else None
        if not isinstance(text,str) or len(text)>1600 or key in text:raise SpeechRecognitionError('invalid_response')
        self._checkpoint(generation,deadline)
        return text.strip()

    def finish_turn(self):
        with self._lock:
            if not self._enabled:
                self.cancel_turn();raise SpeechRecognitionError('consent')
            if not self._active or not self._samples:return ''
            generation=self._generation
            pcm=b''.join(self._chunks);self._chunks.clear();self._samples=0;self._active=False
        deadline=time.monotonic()+self.timeout
        self._checkpoint(generation,deadline)
        if self._key is None:
            from jarvis.next.credentials import read_groq_key
            value=read_groq_key() or ''
            with self._lock:
                self._checkpoint(generation,deadline)
                self._key=value
        key=self._key
        if not key or any(c.isspace() for c in key):raise SpeechRecognitionError('authentication')
        if not self._slot.acquire(blocking=False):raise SpeechRecognitionError('unavailable')
        done=threading.Event();result=[]
        def work():
            try:result.append(self._transcribe(pcm,generation,deadline,key))
            except SpeechRecognitionError as exc:result.append(SpeechRecognitionError(exc.code))
            except (TimeoutError,socket.timeout):result.append(SpeechRecognitionError('timeout'))
            except (OSError,http.client.HTTPException):result.append(SpeechRecognitionError('connection'))
            except Exception:result.append(SpeechRecognitionError('invalid_response'))
            finally:
                if result and isinstance(result[0],SpeechRecognitionError):self._drop()
                self._slot.release();done.set()
        threading.Thread(target=work,name='jarvis-stt-request',daemon=True).start()
        try:
            while not done.wait(min(.02,max(0,deadline-time.monotonic()))):self._checkpoint(generation,deadline)
            self._checkpoint(generation,deadline)
            if isinstance(result[0],SpeechRecognitionError):raise result[0]
            return result[0]
        except SpeechRecognitionError:
            self._drop();raise

    def unload(self):
        with self._lock:
            self._closed=True;self._generation+=1
            self._chunks.clear();self._samples=0;self._active=False;self._key=None
        self._drop()
