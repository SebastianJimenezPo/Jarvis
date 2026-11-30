"""STT remote boundary tests: fake TLS transport only, never personal recordings."""
from email.parser import BytesParser
from email.policy import default
import io
import json
import threading
import time
import wave

import numpy as np
import pytest

from jarvis.speech.groq_whisper_adapter import GroqWhisperAdapter, SpeechRecognitionError


SECRET = 'fake-groq-stt-key-unit-test-only'
TEXT = 'Abre Spotify y baja el volumen al treinta por ciento.'


class Response:
    def __init__(self, body=None, status=200):
        self.status = status
        self.body = json.dumps({'text': TEXT}, ensure_ascii=False).encode() if body is None else body

    def read1(self, size):
        chunk, self.body = self.body[:size], self.body[size:]
        return chunk


class Connection:
    sock = None

    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []
        self.closed = False

    def request(self, method, path, body, headers):
        self.requests.append((method, path, bytes(body), dict(headers)))

    def getresponse(self):
        return self.responses.pop(0)

    def close(self):
        self.closed = True


def adapter(connection, **options):
    return GroqWhisperAdapter(enabled=True, free_tier_confirmed=True, api_key=SECRET,
                              connection_factory=lambda timeout: connection, **options)


def feed_turn(engine, turn='local-session:private-turn', audio=None):
    engine.start_turn(turn)
    engine.feed_audio(np.zeros(320, dtype=np.float32) if audio is None else audio)


def multipart_parts(body, headers):
    message = BytesParser(policy=default).parsebytes(
        b'Content-Type: ' + headers['Content-Type'].encode() + b'\r\nMIME-Version: 1.0\r\n\r\n' + body)
    assert message.is_multipart()
    return {part.get_param('name', header='content-disposition'): part for part in message.iter_parts()}


@pytest.mark.parametrize('model', ['whisper-large-v3-turbo', 'whisper-large-v3'])
def test_request_contains_only_current_turn_wav_and_fixed_transcription_parameters(model):
    connection = Connection([Response()])
    engine = adapter(connection, model=model)
    audio = np.linspace(-.5, .5, 1600, dtype=np.float32)
    try:
        engine.load()
        feed_turn(engine, audio=audio)
        assert not connection.requests
        assert engine.finish_turn() == TEXT
        assert len(connection.requests) == 1
        method, path, body, headers = connection.requests[0]
        assert (method, path) == ('POST', '/openai/v1/audio/transcriptions')
        assert headers['Authorization'] == 'Bearer ' + SECRET
        parts = multipart_parts(body, headers)
        assert {'file', 'model', 'language', 'response_format', 'temperature'} <= set(parts)
        assert set(parts) <= {'file', 'model', 'language', 'response_format', 'temperature', 'prompt'}
        assert parts['model'].get_payload(decode=True).decode() == model
        assert parts['language'].get_payload(decode=True) == b'es'
        assert parts['response_format'].get_payload(decode=True) == b'json'
        assert float(parts['temperature'].get_payload(decode=True)) == 0
        assert parts['file'].get_filename() == 'command.wav'
        with wave.open(io.BytesIO(parts['file'].get_payload(decode=True)), 'rb') as wav:
            assert (wav.getnchannels(), wav.getframerate(), wav.getsampwidth()) == (1, 16000, 2)
            assert wav.getnframes() == len(audio)
        assert SECRET.encode() not in body
        assert b'local-session' not in body and b'private-turn' not in body
        assert b'context' not in body and b'capabilities' not in body
    finally:
        engine.unload()
    assert connection.closed


def test_constructor_load_and_audio_collection_do_not_read_credentials_or_connect(monkeypatch):
    monkeypatch.setattr('jarvis.next.credentials.read_groq_key', lambda: pytest.fail('Early credential access'))
    engine = GroqWhisperAdapter(enabled=True, free_tier_confirmed=True,
        connection_factory=lambda *_: pytest.fail('Early network access'))
    try:
        engine.load()
        feed_turn(engine)
        engine.cancel_turn()
    finally:
        engine.unload()


@pytest.mark.parametrize('enabled,free', [(False, False), (True, False), (False, True)])
def test_audio_upload_requires_both_explicit_opt_ins_before_reading_key(monkeypatch, enabled, free):
    monkeypatch.setattr('jarvis.next.credentials.read_groq_key', lambda: pytest.fail('Credential accessed without consent'))
    engine = GroqWhisperAdapter(enabled=enabled, free_tier_confirmed=free,
        connection_factory=lambda *_: pytest.fail('Network accessed without consent'))
    try:
        engine.load()
        feed_turn(engine)
        with pytest.raises(SpeechRecognitionError) as caught:
            engine.finish_turn()
        assert caught.value.code == 'consent'
        assert str(caught.value) == 'consent'
    finally:
        engine.unload()


def test_missing_key_does_not_create_connection(monkeypatch):
    monkeypatch.setattr('jarvis.next.credentials.read_groq_key', lambda: None)
    engine = GroqWhisperAdapter(enabled=True, free_tier_confirmed=True,
        connection_factory=lambda *_: pytest.fail('Missing key must not connect'))
    try:
        engine.load()
        feed_turn(engine)
        with pytest.raises(SpeechRecognitionError) as caught:
            engine.finish_turn()
        assert caught.value.code == 'authentication'
    finally:
        engine.unload()


@pytest.mark.parametrize('options', [dict(model='unapproved-model'), dict(timeout=0),
    dict(timeout=float('nan')), dict(timeout=float('inf'))])
def test_unapproved_model_or_unbounded_deadline_is_rejected_before_network(options):
    with pytest.raises(ValueError):
        GroqWhisperAdapter(connection_factory=lambda *_: pytest.fail('Constructor must not connect'), **options)


def test_empty_or_cancelled_buffers_do_not_spend_requests_or_read_credentials(monkeypatch):
    monkeypatch.setattr('jarvis.next.credentials.read_groq_key', lambda: pytest.fail('No audio must not read credentials'))
    engine = GroqWhisperAdapter(enabled=True, free_tier_confirmed=True,
        connection_factory=lambda *_: pytest.fail('No audio must not connect'))
    try:
        engine.load()
        engine.start_turn('empty')
        assert engine.finish_turn() == ''
        feed_turn(engine)
        engine.cancel_turn()
        try:
            assert engine.finish_turn() == ''
        except SpeechRecognitionError as exc:
            assert exc.code == 'cancelled'
    finally:
        engine.unload()


def test_successful_connection_is_reused_and_audio_is_not_reused_between_turns():
    connection = Connection([Response(), Response()])
    constructions = []
    engine = GroqWhisperAdapter(enabled=True, free_tier_confirmed=True, api_key=SECRET,
        connection_factory=lambda timeout: constructions.append(timeout) or connection)
    try:
        engine.load()
        for count in (320, 640):
            feed_turn(engine, audio=np.zeros(count, dtype=np.float32))
            assert engine.finish_turn() == TEXT
        assert len(constructions) == 1 and len(connection.requests) == 2
        for request, count in zip(connection.requests, (320, 640)):
            parts = multipart_parts(request[2], request[3])
            with wave.open(io.BytesIO(parts['file'].get_payload(decode=True)), 'rb') as wav:
                assert wav.getnframes() == count
    finally:
        engine.unload()
    assert connection.closed


@pytest.mark.parametrize('status,code', [(400, 'invalid_response'), (401, 'authentication'),
    (403, 'authentication'), (404, 'unavailable'), (408, 'timeout'), (429, 'quota'), (503, 'connection')])
def test_http_errors_are_sanitized_and_never_retried(status, code, capsys, caplog):
    connection = Connection([Response(SECRET.encode(), status)])
    engine = adapter(connection)
    try:
        engine.load()
        feed_turn(engine)
        with pytest.raises(SpeechRecognitionError) as caught:
            engine.finish_turn()
        assert caught.value.code == code and str(caught.value) == code
        assert SECRET not in repr(caught.value) + str(capsys.readouterr()) + caplog.text
        assert len(connection.requests) == 1 and connection.closed
    finally:
        engine.unload()


@pytest.mark.parametrize('status', [301, 302, 307, 308])
def test_redirects_are_not_followed(status):
    connection = Connection([Response(b'', status)])
    engine = adapter(connection)
    try:
        engine.load()
        feed_turn(engine)
        with pytest.raises(SpeechRecognitionError) as caught:
            engine.finish_turn()
        assert caught.value.code in ('connection', 'invalid_response')
        assert len(connection.requests) == 1 and connection.closed
    finally:
        engine.unload()


@pytest.mark.parametrize('body', [b'not JSON', b'x' * 65537, b'[]', b'{}',
    b'{"text":null}', b'{"text":true}', b'{"text":42}', json.dumps({'text':'x' * 1601}).encode()],
    ids=['not-json','oversized-body','array','missing-text','null-text','boolean-text','numeric-text','oversized-text'])
def test_invalid_or_oversized_transcripts_are_rejected(body):
    connection = Connection([Response(body)])
    engine = adapter(connection)
    try:
        engine.load()
        feed_turn(engine)
        with pytest.raises(SpeechRecognitionError) as caught:
            engine.finish_turn()
        assert caught.value.code == 'invalid_response'
        assert len(connection.requests) == 1 and connection.closed
    finally:
        engine.unload()


@pytest.mark.parametrize('audio,rate', [(np.array([np.nan], dtype=np.float32),16000),
    (np.array([np.inf], dtype=np.float32),16000), (np.zeros((2,2), dtype=np.float32),16000),
    (np.zeros(320, dtype=np.float32),48000)])
def test_invalid_audio_clears_the_whole_turn_instead_of_uploading_a_partial_command(audio, rate):
    connection = Connection([])
    engine = adapter(connection)
    try:
        engine.load()
        feed_turn(engine)
        with pytest.raises(SpeechRecognitionError) as caught:
            engine.feed_audio(audio, rate)
        assert caught.value.code == 'invalid_audio'
        try:
            assert engine.finish_turn() == ''
        except SpeechRecognitionError as exc:
            assert exc.code == 'cancelled'
        assert not connection.requests
    finally:
        engine.unload()


def test_turn_duration_limit_clears_buffer_and_does_not_upload():
    connection = Connection([])
    engine = adapter(connection)
    try:
        engine.load()
        feed_turn(engine)
        with pytest.raises(SpeechRecognitionError) as caught:
            engine.feed_audio(np.zeros(16000 * 65 + 1, dtype=np.float32))
        assert caught.value.code == 'capacity'
        try:
            assert engine.finish_turn() == ''
        except SpeechRecognitionError as exc:
            assert exc.code == 'cancelled'
        assert not connection.requests
    finally:
        engine.unload()


def test_callback_cancellation_prevents_upload():
    cancelled = threading.Event()
    connection = Connection([])
    engine = adapter(connection, cancelled=cancelled.is_set)
    try:
        engine.load()
        feed_turn(engine)
        cancelled.set()
        with pytest.raises(SpeechRecognitionError) as caught:
            engine.finish_turn()
        assert caught.value.code == 'cancelled' and not connection.requests
    finally:
        engine.unload()


@pytest.mark.parametrize('cancel_method', ['cancel_turn', 'unload'])
def test_cancel_turn_discards_a_reply_that_arrives_after_cancellation(cancel_method):
    entered = threading.Event()
    release = threading.Event()
    cancelled = threading.Event()
    class BlockedResponse(Response):
        def read1(self, size):
            entered.set()
            release.wait(2)
            return super().read1(size)
    connection = Connection([BlockedResponse()])
    engine = adapter(connection)
    results = []
    def finish():
        try:
            results.append(engine.finish_turn())
        except SpeechRecognitionError as exc:
            results.append(exc.code)
    def cancel():
        getattr(engine, cancel_method)()
        cancelled.set()
    worker = threading.Thread(target=finish)
    canceller = threading.Thread(target=cancel)
    try:
        engine.load()
        feed_turn(engine)
        worker.start()
        assert entered.wait(1)
        canceller.start()
        assert cancelled.wait(.5), 'cancel_turn must not wait for the remote response'
        release.set()
        worker.join(1)
        assert not worker.is_alive() and results in (['cancelled'], ['unavailable'])
        assert len(connection.requests) == 1 and connection.closed
    finally:
        release.set()
        worker.join(3)
        if canceller.ident is not None: canceller.join(3)
        engine.unload()


def test_deadline_covers_response_reading_not_only_socket_construction(monkeypatch):
    from types import SimpleNamespace
    from jarvis.speech import groq_whisper_adapter as module
    now=[0.0]
    # Expire exactly during reading, independently of OS thread scheduling.
    # A real 10 ms deadline could expire before sending and miss this case.
    monkeypatch.setattr(module,'time',SimpleNamespace(monotonic=lambda:now[0]))
    class SlowResponse(Response):
        def read1(self, size):
            now[0]=2.0
            return super().read1(size)
    connection = Connection([SlowResponse()])
    engine = adapter(connection, timeout=1)
    try:
        engine.load()
        feed_turn(engine)
        with pytest.raises(SpeechRecognitionError) as caught:
            engine.finish_turn()
        assert caught.value.code == 'timeout'
        assert len(connection.requests) == 1 and connection.closed
    finally:
        engine.unload()


def test_transport_exception_does_not_expose_headers_or_key(capsys, caplog):
    class BrokenConnection(Connection):
        def getresponse(self):
            raise OSError(SECRET)
    connection = BrokenConnection([])
    engine = adapter(connection)
    try:
        engine.load()
        feed_turn(engine)
        with pytest.raises(SpeechRecognitionError) as caught:
            engine.finish_turn()
        assert caught.value.code == 'connection'
        assert SECRET not in repr(caught.value) + str(capsys.readouterr()) + caplog.text
        assert len(connection.requests) == 1 and connection.closed
    finally:
        engine.unload()


@pytest.mark.parametrize('cancel_method', ['cancel_turn', 'unload'])
def test_cancel_during_multipart_build_cannot_create_a_retained_late_connection(cancel_method):
    entered = threading.Event()
    release = threading.Event()
    constructed = []
    results = []
    def factory(timeout):
        connection = Connection([])
        constructed.append(connection)
        return connection
    engine = GroqWhisperAdapter(enabled=True, free_tier_confirmed=True, api_key=SECRET,
                               connection_factory=factory)
    original_body = engine._body
    def delayed_body(pcm):
        entered.set()
        if not release.wait(3):
            raise TimeoutError('unit-test synchronization deadline')
        return original_body(pcm)
    engine._body = delayed_body
    def finish():
        try:
            results.append(engine.finish_turn())
        except SpeechRecognitionError as exc:
            results.append(exc.code)
    worker = threading.Thread(target=finish)
    try:
        engine.load()
        feed_turn(engine)
        worker.start()
        assert entered.wait(1)
        started = time.monotonic()
        getattr(engine, cancel_method)()
        assert time.monotonic() - started < .5, 'Cancellation must not wait for multipart construction'
        worker.join(1)
        assert not worker.is_alive() and results == ['cancelled']
        release.set()
        until = time.monotonic() + 1
        while engine._slot.locked() and time.monotonic() < until:
            time.sleep(.001)
        assert not engine._slot.locked()
        assert not constructed or all(connection.closed for connection in constructed)
        assert all(not connection.requests for connection in constructed)
    finally:
        release.set()
        worker.join(3)
        engine.unload()
