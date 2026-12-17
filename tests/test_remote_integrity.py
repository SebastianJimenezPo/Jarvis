"""Exercise the real HTTP framing parser against synthetic, in-memory traffic."""
import http.client
import io
import json
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from jarvis.next.contracts import ContextView, InterpretationRequest
from jarvis.next.groq import GroqProvider, MODEL
from jarvis.next.providers import ProviderError, RequestControl
from jarvis.speech.elevenlabs_adapter import COMMON_PHRASES, ElevenLabsAdapter, SynthesisError
from jarvis.speech.groq_whisper_adapter import GroqWhisperAdapter, SpeechRecognitionError


def response(data, framing, content_type='application/json'):
    if framing == 'chunked':
        header = 'Transfer-Encoding: chunked'
        data = f'{len(data):X}\r\n'.encode() + data + b'\r\n0\r\n\r\n'
    else:
        # The truncated body is deliberately valid JSON / an even number of PCM bytes.
        header = f'Content-Length: {len(data) + (15 if framing == "truncated" else 0)}'
    raw = f'HTTP/1.1 200 OK\r\n{header}\r\nContent-Type: {content_type}\r\n\r\n'.encode() + data
    result = http.client.HTTPResponse(SimpleNamespace(makefile=lambda *args: io.BytesIO(raw)))
    result.begin()
    return result


@pytest.mark.parametrize('framing', ['truncated', 'complete', 'chunked'])
@pytest.mark.parametrize('component', ['interpretation', 'transcription', 'subscription', 'speech'])
def test_remote_response_must_finish_before_use_or_cache(tmp_path, component, framing):
    conn = Mock(sock=None)
    options = dict(api_key='unit-test-only', enabled=True, free_tier_confirmed=True,
                   connection_factory=lambda timeout: conn)
    if component == 'interpretation':
        message = dict(request_mode='informational', operation='conversation', plan_id=None,
                       expected_revision=0, temporal='unspecified', evidence_text=None,
                       actions=[], changes=[], action_ids=[], reply='Hola.')
        body = dict(model=MODEL, choices=[dict(finish_reason='stop', message=dict(content=json.dumps(message)))])
        conn.getresponse.return_value = response(json.dumps(body).encode(), framing)
        client = GroqProvider(**options)
        request = InterpretationRequest(request_id='r', session_id='s', turn_id='t',
                                        text='Hola', context=ContextView(), capabilities=())
        def run():
            return client.interpret(request, RequestControl(time.monotonic() + 2))
        error = ProviderError
    elif component == 'transcription':
        conn.getresponse.return_value = response(b'{"text":"Abre Steam"}', framing)
        client = GroqWhisperAdapter(**options)
        client.start_turn('t')
        client.feed_audio([0.0] * 320)
        run, error = client.finish_turn, SpeechRecognitionError
    else:
        metadata = b'{"tier":"free","character_count":0,"character_limit":10000}'
        conn.getresponse.side_effect = [
            response(metadata, framing if component == 'subscription' else 'complete'),
            response(b'\x01\x00' * 10, framing if component == 'speech' else 'complete', 'audio/pcm'),
        ]
        client = ElevenLabsAdapter('voiceA', cache_dir=tmp_path, **options)
        def run():
            return list(client.synthesize(next(iter(COMMON_PHRASES))))
        error = SynthesisError
    try:
        if framing == 'truncated':
            with pytest.raises(error) as exc:
                run()
            assert exc.value.code == 'connection'
            assert conn.close.called
            assert conn.request.call_count == (2 if component == 'speech' else 1)
            assert not list(tmp_path.iterdir())
        else:
            assert run()
            assert not conn.close.called
            if component in ('subscription', 'speech'):
                assert len(list(tmp_path.glob('*.pcm'))) == 1
    finally:
        client.close() if component == 'interpretation' else client.unload()
