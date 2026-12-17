import json
import time
import pytest
from jarvis.next.contracts import ContextView, InterpretationRequest
from jarvis.next.engine import NextEngine
from jarvis.next.groq import GroqProvider, MODEL, PATH, strict_schema
from jarvis.next.providers import ProviderError, RequestControl
from jarvis.next.tools import default_registry

SECRET = 'fake-groq-credential-unit-test-only'
TEXT = 'Arranca Steam, que voy a jugar'


def request(text=TEXT):
    return InterpretationRequest(request_id='local-request', session_id='local-session', turn_id='local-turn',
        text=text, context=ContextView(), capabilities=default_registry().capabilities())


def wire(**updates):
    data = dict(request_mode='immediate', operation='create_plan', plan_id=None, expected_revision=0, temporal='now', evidence_text=TEXT,
        actions=[dict(tool='applications.open', target='steam', value=None, muted=None, evidence_text=TEXT)],
        changes=[], action_ids=[])
    return {**data, **updates}


def completion(content=None, **updates):
    data = dict(model=MODEL, choices=[{'finish_reason': 'stop', 'message': {'content': json.dumps(content or wire())}}],
                usage={'prompt_tokens': 120, 'completion_tokens': 80})
    return json.dumps({**data, **updates}).encode()


class Response:
    def __init__(self, body=None, status=200):
        self.status = status
        self.body = completion() if body is None else body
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
        self.requests.append((method, path, json.loads(body), headers))
    def getresponse(self):
        return self.responses.pop(0)
    def close(self):
        self.closed = True


def provider(conn, **options):
    return GroqProvider(SECRET, enabled=True, free_tier_confirmed=True,
                        connection_factory=lambda timeout: conn, **options)


def test_groq_strict_request_minimizes_data_and_reuses_connection():
    conn = Connection([Response(), Response()])
    p = provider(conn)
    try:
        for _ in range(2):
            result = p.interpret(request(), RequestControl(time.monotonic()+2))
            assert json.loads(result.decision_json)['actions'][0]['target'] == 'steam'
            assert result.usage.input_tokens == 120 and result.usage.output_tokens == 80
        method, path, payload, headers = conn.requests[0]
        assert method == 'POST' and path == PATH
        assert headers['Authorization'] == 'Bearer '+SECRET
        assert payload['response_format']['json_schema']['strict'] is True
        assert payload['model'] == MODEL and payload['reasoning_effort'] == 'low'
        from jarvis.next.groq import PROMPT
        assert payload['messages'][0] == {'role': 'system', 'content': PROMPT}
        assert user_text(payload) == TEXT
        assert not payload['stream'] and not payload.get('tools')
        user = json.loads(payload['messages'][1]['content'])
        assert set(user) == {'text', 'context', 'capabilities'}
        assert SECRET not in json.dumps(payload)
        assert 'local-session' not in json.dumps(payload) and 'local-turn' not in json.dumps(payload)
        assert len(conn.requests) == 2 and not conn.closed
    finally:
        p.close()
    assert conn.closed and SECRET not in repr(p)


def test_cached_token_usage_is_reported_without_assuming_a_cache_hit():
    conn=Connection([Response(completion(usage={'prompt_tokens':120,'completion_tokens':80,'prompt_tokens_details':{'cached_tokens':100}}))])
    p=provider(conn)
    try:
        r=p.interpret(request(),RequestControl(time.monotonic()+2))
        assert r.usage.cached_input_tokens==100 and r.usage.input_tokens==120
        data=json.loads(conn.requests[0][2]['messages'][1]['content'])
        assert list(data)[0]=='capabilities' and list(data)[-1]=='text'
    finally:p.close()


class RateResponse(Response):
    def __init__(self,*args,headers=None,**kwargs):super().__init__(*args,**kwargs);self.headers=headers or {}
    def getheader(self,name):return self.headers.get(name)


def test_token_admission_prevents_a_third_doomed_request_for_another_context():
    from jarvis.next.rate_budget import RateBudget
    now=[0.0]
    responses=[RateResponse(completion(usage={'prompt_tokens':3336,'completion_tokens':500}),headers={
        'x-ratelimit-limit-tokens':'8000','x-ratelimit-remaining-tokens':remaining,'x-ratelimit-reset-tokens':reset})
        for remaining,reset in (('4500','26.25s'),('800','54s'),('4500','26.25s'))]
    conn=Connection(responses);p=provider(conn);p._rate_budget=RateBudget(lambda:now[0])
    try:
        p.interpret(request(),RequestControl(time.monotonic()+2))
        now[0]=4
        p.interpret(request(),RequestControl(time.monotonic()+2))
        for text in ('Qué hora es','Explícame la RAM','Cierra una aplicación'):
            with pytest.raises(ProviderError) as error:p.interpret(request(text),RequestControl(time.monotonic()+2))
            assert error.value.quota_origin=='admission' and error.value.quota_scope=='tokens_minute'
            assert error.value.retry_after_seconds>0
        assert len(conn.requests)==2 and not conn.closed
        now[0]=60
        assert p.interpret(request(),RequestControl(time.monotonic()+2)).decision_json
        assert len(conn.requests)==3
    finally:p.close()


def test_admission_wait_depends_on_this_requests_size_even_after_worker_restart():
    from jarvis.next.rate_budget import RateBudget
    now = [0.0]
    budget = RateBudget(lambda: now[0])
    budget.observe(RateResponse(headers={
        'x-ratelimit-limit-tokens': '8000', 'x-ratelimit-remaining-tokens': '6200',
        'x-ratelimit-reset-tokens': '13.5s'}))
    budget.learn(3300, 5000, 500)
    with pytest.raises(ProviderError) as error:
        budget.check(6500, 2048)
    assert error.value.quota_origin == 'admission'
    assert error.value.retry_after_seconds == pytest.approx(4.045)
    budget.check(5000, 2048)
    restored = RateBudget(lambda: now[0])
    restored.restore(budget.snapshot())
    restored.check(5000, 2048)
    with pytest.raises(ProviderError, match='quota'):
        restored.check(6500, 2048)
    now[0] += error.value.retry_after_seconds
    restored.check(6500, 2048)


def test_429_retry_after_survives_timeout_while_reading_optional_error_body():
    from jarvis.next.rate_budget import RateBudget
    now = [0.0]

    class DelayedBody(RateResponse):
        def read1(self, size):
            now[0] = 5.0
            return super().read1(size)

    class Control:
        deadline = time.monotonic() + 5
        def checkpoint(self):
            if now[0] >= 5:
                raise ProviderError('timeout')

    conn = Connection([DelayedBody(b'{}', 429, headers={'retry-after': '21'}), Response()])
    remote = provider(conn)
    remote._rate_budget = RateBudget(lambda: now[0])
    try:
        with pytest.raises(ProviderError, match='timeout'):
            remote.interpret(request(), Control())
        with pytest.raises(ProviderError, match='quota') as error:
            remote.interpret(request(), RequestControl(time.monotonic() + 2))
        assert error.value.retry_after_seconds == 16
        assert error.value.quota_origin == 'admission' and error.value.quota_scope == 'unknown'
        assert len(conn.requests) == 1
        now[0] = 21.0
        assert remote.interpret(request(), RequestControl(time.monotonic() + 2)).decision_json
        assert len(conn.requests) == 2
    finally:
        remote.close()


@pytest.mark.parametrize('missing', ['data_bytes', 'input_tokens'])
def test_incomplete_estimate_cannot_break_the_next_turn(missing):
    from jarvis.next.rate_budget import RateBudget
    first = RateBudget(lambda: 0)
    first.observe(RateResponse(headers={
        'x-ratelimit-limit-tokens': '8000', 'x-ratelimit-remaining-tokens': '6200',
        'x-ratelimit-reset-tokens': '13.5s'}))
    first.learn(3300, 5000, 500)
    state = first.snapshot()
    del state[missing]
    restored = RateBudget(lambda: 1)
    restored.restore(state)
    restored.check(5000, 2048)
    assert restored.snapshot() is None


@pytest.mark.parametrize('fragment,scope',[('tokens per minute','tokens_minute'),('tokens per day','tokens_day'),('requests per day','requests_day')])
def test_retry_after_and_quota_scope_survive_runner_without_leaking_body(fragment,scope):
    from jarvis.next.rate_budget import RateBudget
    now=[0.0]
    body=json.dumps({'error':{'code':'rate_limit_exceeded','message':SECRET+' on '+fragment}}).encode()
    conn=Connection([RateResponse(body,429,headers={'retry-after':'21'}),Response()])
    remote=provider(conn);remote._rate_budget=RateBudget(lambda:now[0])
    e=NextEngine(remote,review_enabled=True);e.begin_session('s')
    try:
        r=e.interpret(TEXT,'s')
        assert r.error=='quota' and r.quota_scope==scope and r.quota_origin=='server'
        assert r.disposition=='throttled'
        assert r.retry_after_seconds==21 and SECRET not in r.model_dump_json()
        for i in range(4):
            e.begin_session('new'+str(i))
            r=e.interpret('Explícame otra cosa','new'+str(i))
            assert r.error=='quota' and r.quota_origin=='admission'
        assert len(conn.requests)==1
        now[0]=22
        e.begin_session('recovered')
        assert e.interpret(TEXT,'recovered').error is None
        assert len(conn.requests)==2
    finally:e.close()


@pytest.mark.parametrize('value,expected',[('21',21),('1m2.5s',62.5),('2h1m',7260),('nan',None),('-1',None),(SECRET,None)])
def test_rate_time_parser_never_accepts_arbitrary_header_text(value,expected):
    from jarvis.next.rate_budget import seconds
    assert seconds(value)==expected


def test_quota_metadata_cannot_carry_arbitrary_text_or_nonfinite_numbers():
    error=ProviderError('quota',retry_after_seconds=float('nan'),quota_scope=SECRET,quota_origin=SECRET)
    assert error.retry_after_seconds is None and error.quota_scope is None and error.quota_origin is None
    assert SECRET not in str(error.__dict__)


def test_quota_snapshot_preserves_retry_after_across_a_new_worker():
    from jarvis.next.rate_budget import RateBudget
    first=RateBudget(lambda:0);first.throttle(21,'tokens_minute');state=first.snapshot()
    second=RateBudget(lambda:5);second.restore(state)
    with pytest.raises(ProviderError) as error:second.check(100,2048)
    assert error.value.retry_after_seconds==16 and error.value.quota_scope=='tokens_minute'
    assert not any(k in state for k in ('text','history','api_key','plan'))
    other=RateBudget(lambda:22);other.restore(state);other.check(100,2048)
    poisoned={**state,'until':SECRET};clean=RateBudget(lambda:5);clean.restore(poisoned)
    assert clean.snapshot() is None


@pytest.mark.parametrize('tokens',[256,1024,2048])
def test_approved_completion_budget_is_sent_without_changing_schema_or_reasoning(tokens):
    conn=Connection([Response()]);p=provider(conn,completion_tokens=tokens)
    try:
        p.interpret(request(),RequestControl(time.monotonic()+2))
        payload=conn.requests[0][2]
        assert payload['max_completion_tokens']==tokens
        assert payload['response_format']['json_schema']['strict'] is True
    finally:p.close()


@pytest.mark.parametrize('generated,stage',[
    ('{"reply":','schema_unparseable'),
    ('{}','schema_missing_fields'),
    (json.dumps(wire(reply='x'*601)),'schema_field_size'),
    (json.dumps(wire(operation='arbitrary-invalid-operation',reply=None)),'schema_value'),
])
def test_schema_rejection_distinguishes_shapes_without_publishing_generated_content(generated,stage):
    body=json.dumps({'error':{'code':'json_validate_failed','message':SECRET,'failed_generation':generated}}).encode()
    conn=Connection([Response(body,400)]);e=NextEngine(provider(conn));e.begin_session('s')
    try:
        r=e.interpret(TEXT,'s')
        assert r.error=='invalid_response' and r.provider_error_stage==stage
        assert SECRET not in r.model_dump_json() and not r.results and not r.review
        assert len(conn.requests)==1
    finally:e.close()


def user_text(payload):
    return json.loads(payload['messages'][1]['content'])['text']


@pytest.mark.parametrize('mode', ['reported', 'deferred', 'hypothetical', 'prohibited', 'informational', 'unclear', 'preference'])
def test_scope_declaration_cannot_carry_an_incompatible_immediate_operation(mode):
    conn = Connection([Response(completion(wire(request_mode=mode)))])
    p = provider(conn)
    try:
        with pytest.raises(ProviderError, match='invalid_response'):
            p.interpret(request(), RequestControl(time.monotonic()+2))
        assert len(conn.requests) == 1 and conn.closed
    finally:
        p.close()


@pytest.mark.parametrize('mode,operation,temporal', [
    ('reported', 'conversation', 'unspecified'),
    ('deferred', 'deferred', 'conditional'),
    ('hypothetical', 'hypothetical', 'unspecified'),
    ('prohibited', 'negated', 'unspecified'),
    ('informational', 'conversation', 'unspecified'),
    ('unclear', 'clarify', 'unspecified'),
    ('preference', 'preference', 'unspecified'),
])
def test_consistent_non_action_modes_translate_without_tools(mode, operation, temporal):
    from jarvis.next.groq import decision_from_wire
    result = decision_from_wire(json.dumps(wire(request_mode=mode, operation=operation,
        temporal=temporal, actions=[])), request())
    assert result.operation == operation and not result.actions


def test_self_declared_immediate_mode_is_still_not_permission():
    conn = Connection([Response()])
    e = NextEngine(provider(conn), review_enabled=True)
    e.begin_session('cli')
    try:
        before = e.manager.snapshot()
        result = e.interpret(TEXT)
        assert result.review is not None and not result.results and not result.executed
        assert e.manager.snapshot() == before
    finally:
        e.close()


@pytest.mark.parametrize('text,offers_review', [
    ('Estoy copiando «Abre Steam».', False),
    ('Al acabar la descarga, inicia Steam.', True),
])
def test_consistently_wrong_mode_does_not_bypass_review_or_known_local_veto(text, offers_review):
    conn = Connection([Response(completion(wire(evidence_text=text,
        actions=[dict(tool='applications.open', target='steam', value=None, muted=None, evidence_text=text)])))])
    e = NextEngine(provider(conn), review_enabled=True)
    e.begin_session('cli')
    try:
        before = e.manager.snapshot()
        result = e.interpret(text)
        assert bool(result.review) == offers_review
        assert not result.results and not result.executed and e.manager.snapshot() == before
        if not offers_review:
            assert result.policy_reason == 'quoted_command'
    finally:
        e.close()


@pytest.mark.parametrize('update', [dict(request_mode='invented'), dict(temporal='future')])
def test_invalid_or_temporally_inconsistent_mode_is_rejected(update):
    from jarvis.next.groq import decision_from_wire
    with pytest.raises((ValueError, ProviderError)):
        decision_from_wire(json.dumps(wire(**update)), request())


def test_strict_schema_closes_all_objects_and_requires_all_fields():
    def check(node):
        if isinstance(node, dict):
            if node.get('type') == 'object':
                assert node['additionalProperties'] is False
                assert set(node['required']) == set(node['properties'])
            for child in node.values():
                check(child)
        elif isinstance(node, list):
            for child in node:
                check(child)
    check(strict_schema())


@pytest.mark.parametrize('enabled,free,key', [(False, False, SECRET), (True, False, SECRET), (True, True, '')])
def test_missing_opt_in_free_attestation_or_key_never_opens_connection(enabled, free, key):
    def forbidden(*_):
        pytest.fail('Unexpected network connection')
    p = GroqProvider(key, enabled=enabled, free_tier_confirmed=free, connection_factory=forbidden)
    with pytest.raises(ProviderError) as caught:
        p.interpret(request(), RequestControl(time.monotonic()+1))
    assert caught.value.code == ('authentication' if enabled and free else 'unavailable')
    p.close()


@pytest.mark.parametrize('status,expected', [(301, 'connection'), (400, 'invalid_response'), (401, 'authentication'),
    (403, 'authentication'), (404, 'model_unavailable'), (408, 'timeout'), (429, 'quota'), (503, 'connection')])
def test_http_failures_are_redacted_without_retries_or_redirects(status, expected, caplog, capsys):
    conn = Connection([Response(('error: '+SECRET).encode(), status)])
    p = provider(conn)
    with pytest.raises(ProviderError) as caught:
        p.interpret(request(), RequestControl(time.monotonic()+1))
    assert caught.value.code == expected and SECRET not in str(caught.value)
    assert conn.closed and len(conn.requests) == 1
    assert SECRET not in caplog.text + str(capsys.readouterr())
    p.close()


@pytest.mark.parametrize('body', [b'not JSON', b'x'*65537,
    completion(model='unrequested-model'), completion(choices=[]),
    completion(choices=[{'finish_reason': 'length', 'message': {'content': '{}'}}]),
    completion(choices=[{'finish_reason': 'stop', 'message': {'tool_calls': [{}], 'content': '{}'}}]),
    completion(content=wire(evidence_text='invented evidence')),
    completion(content={**wire(), 'response': 'Steam está arrancado'}),
    completion(content={k: v for k, v in wire().items() if k != 'plan_id'}),
], ids=['bad-json', 'oversized', 'wrong-model', 'no-choice', 'truncated', 'tool-call', 'invented-evidence', 'free-response', 'missing-field'])
def test_malformed_truncated_or_manipulated_response_is_rejected(body):
    conn = Connection([Response(body)])
    p = provider(conn)
    with pytest.raises(ProviderError) as caught:
        p.interpret(request(), RequestControl(time.monotonic()+1))
    assert caught.value.code == 'invalid_response' and conn.closed
    p.close()


@pytest.mark.parametrize('body,status,stage', [
    (completion(choices=[{'finish_reason': 'length', 'message': {'content': SECRET}}]), 200, 'completion_limit'),
    (b'not JSON', 200, 'response_envelope'),
    (completion(content=wire(request_mode='reported')), 200, 'decision_contract'),
    (completion(content=wire(evidence_text='invented')), 200, 'decision_contract'),
    (SECRET.encode(), 400, 'http_bad_request'),
])
def test_safe_error_stage_survives_runner_without_body_or_secret(body, status, stage):
    conn = Connection([Response(body, status)])
    e = NextEngine(provider(conn))
    e.begin_session('cli')
    try:
        result = e.interpret(TEXT)
        assert result.error == 'invalid_response' and result.provider_error_stage == stage
        assert not result.results and not result.plan.items
        assert SECRET not in result.model_dump_json()
        assert conn.closed and len(conn.requests) == 1
    finally:
        e.close()


def test_error_stage_is_a_closed_category_not_an_exception_message():
    error = ProviderError('invalid_response', SECRET)
    assert error.stage is None and SECRET not in repr(error.__dict__) + str(error)
    assert ProviderError('connection', 'completion_limit').stage is None


@pytest.mark.parametrize('body,stage',[
    (json.dumps({'error':{'code':'json_validate_failed','message':SECRET,'failed_generation':SECRET}}).encode(),'schema_unparseable'),
    (json.dumps({'error':{'code':SECRET,'message':'json_validate_failed'}}).encode(),'http_bad_request'),
    (json.dumps({'error':{'code':'json_validate_failed','failed_generation':'x'*9000}}).encode(),'http_bad_request'),
    (b'not-json','http_bad_request'),
])
def test_bad_request_classification_is_bounded_and_never_exposes_provider_body(body,stage,caplog,capsys):
    response=Response(body,400);conn=Connection([response]);engine=NextEngine(provider(conn))
    engine.begin_session('s')
    try:
        result=engine.interpret(TEXT,'s')
        assert result.error=='invalid_response' and result.provider_error_stage==stage
        assert result.message=='Groq no devolvió una interpretación válida. No he aplicado esa petición.'
        assert not result.results and not result.review and not result.plan.items
        assert SECRET not in result.model_dump_json()+caplog.text+str(capsys.readouterr())
        assert conn.closed and len(conn.requests)==1
        if len(body)>8192:assert len(body)-len(response.body)<=8193
    finally:engine.close()


def test_bad_request_does_not_disable_next_request_or_local_orders():
    from jarvis.next.conversation import NextConversation
    failed=Connection([Response(b'{"error":{"code":"json_validate_failed"}}',400)])
    recovered=Connection([Response()]);connections=iter([failed,recovered])
    remote=GroqProvider(SECRET,enabled=True,free_tier_confirmed=True,connection_factory=lambda _:next(connections))
    conversation=NextConversation(NextEngine(remote,review_enabled=True));conversation.begin_session('s')
    try:
        result=conversation.interpret(TEXT)
        assert result.error=='invalid_response' and 'no está disponible' not in result.message
        assert not result.results and not result.review
        next_result=conversation.interpret(TEXT)
        assert next_result.error is None and next_result.review is not None
        local=conversation.interpret('Abre Chrome')
        assert local.error is None and local.route=='direct'
        assert len(failed.requests)==len(recovered.requests)==1
    finally:conversation.close()


def test_expired_or_cancelled_control_never_sends():
    conn = Connection([])
    p = provider(conn)
    control = RequestControl(time.monotonic()-1)
    with pytest.raises(ProviderError):
        p.interpret(request(), control)
    control = RequestControl(time.monotonic()+1)
    control.cancelled.set()
    with pytest.raises(ProviderError):
        p.interpret(request(), control)
    assert not conn.requests
    p.close()


def test_known_credential_in_text_is_not_sent_to_model():
    conn = Connection([])
    p = provider(conn)
    with pytest.raises(ProviderError, match='sensitive_data'):
        p.interpret(request('Mi clave es '+SECRET), RequestControl(time.monotonic()+1))
    assert not conn.requests
    p.close()


def test_rejected_secret_never_enters_truncated_history_or_suspends_provider():
    from jarvis.next.conversation import NextConversation
    conn = Connection([Response()])
    conversation = NextConversation(NextEngine(provider(conn), review_enabled=True))
    conversation.begin_session('s')
    try:
        for text in ('a' * 580 + SECRET, SECRET, 'Mi clave es ' + SECRET):
            result = conversation.interpret(text)
            assert result.error == 'sensitive_data' and result.disposition == 'rejected'
            assert SECRET not in result.model_dump_json()
            assert not result.results and not result.review and not conn.requests
        result = conversation.interpret(TEXT)
        assert result.review and result.error is None and len(conn.requests) == 1
        message = conn.requests[0][2]['messages'][1]['content']
        assert SECRET[:20] not in message and json.loads(message)['dialogue']['recent_turns'] == []
    finally:
        conversation.close()


@pytest.mark.parametrize('field', ['reply', 'change'])
def test_provider_cannot_echo_credential_to_speech_or_action_arguments(field):
    if field == 'reply':
        data = wire(request_mode='informational', operation='conversation', temporal='unspecified',
                    actions=[], reply='Texto ' + SECRET)
    else:
        data = wire(operation='modify_plan', plan_id='p', actions=[],
                    changes=[dict(action_id='a', target=SECRET, value=None, muted=None)])
    # Check decoded content, not just a substring of the raw HTTP body.
    content = json.dumps(data).replace(SECRET, r'\u0066' + SECRET[1:])
    body = completion(choices=[dict(finish_reason='stop', message=dict(content=content))])
    conn = Connection([Response(body)])
    engine = NextEngine(provider(conn), review_enabled=True)
    engine.begin_session('s')
    try:
        result = engine.interpret(TEXT, 's')
        assert result.error == 'sensitive_data' and result.disposition == 'rejected'
        assert result.assistant_reply is None and result.decision is None
        assert not result.results and not result.review and SECRET not in result.model_dump_json()
        assert 'datos privados' in result.message and len(conn.requests) == 1
    finally:
        engine.close()


def test_offline_commands_do_not_call_configured_remote_and_json_is_not_permission():
    conn = Connection([Response()])
    p = provider(conn)
    e = NextEngine(p)
    e.begin_session('cli')
    try:
        assert e.interpret('Abre Steam').disposition == 'simulated' and not conn.requests
        e.begin_session('cli')
        result = e.interpret(TEXT)
        assert result.disposition == 'withheld' and not result.results and not result.plan.items
        assert len(conn.requests) == 1
    finally:
        e.close()


def test_app_target_correction_uses_local_action_id_and_no_arbitrary_parameters():
    content = wire(operation='modify_plan', plan_id='p', expected_revision=2, actions=[],
        changes=[dict(action_id='a', target='spotify', value=None, muted=None)])
    from jarvis.next.groq import decision_from_wire
    parsed = decision_from_wire(json.dumps(content), request())
    assert parsed.changes[0].target == 'spotify' and parsed.changes[0].parameters == {}


def test_changed_target_must_be_registered_and_match_resource():
    from jarvis.next.contracts import ActionChange, Decision, ProviderReply
    from jarvis.next.providers import FakeProvider
    def forge(req, _):
        decision = Decision(operation='modify_plan', plan_id=req.context.plan_id,
            expected_revision=req.context.revision, changes=(ActionChange(
                action_id=req.context.items[0].action_id, target='invented'),))
        return ProviderReply(decision_json=decision.model_dump_json())
    e = NextEngine(FakeProvider(forge))
    e.begin_session('cli')
    try:
        first = e.interpret('Abre Steam')
        result = e.interpret('No, mejor otra aplicación')
        assert result.disposition == 'rejected' and result.plan == first.plan
    finally:
        e.close()


def test_credential_store_is_used_only_after_remote_opt_in(monkeypatch):
    from jarvis.next import credentials
    calls = []
    monkeypatch.delenv('GROQ_API_KEY', raising=False)
    monkeypatch.setattr(credentials, 'read_windows_key', lambda: calls.append(1) or SECRET)
    disabled = GroqProvider()
    assert not calls
    enabled = GroqProvider(enabled=True, free_tier_confirmed=True)
    assert calls == [1]
    enabled.close()
    disabled.close()


def test_environment_overrides_store_without_reading_or_logging_it(monkeypatch, capsys):
    from jarvis.next import credentials
    monkeypatch.setenv('GROQ_API_KEY', SECRET)
    monkeypatch.setattr(credentials, 'read_windows_key', lambda: pytest.fail('Store should not be read'))
    assert credentials.read_groq_key() == SECRET
    assert SECRET not in str(capsys.readouterr())


def test_credential_store_error_is_not_exposed(monkeypatch, capsys, caplog):
    from jarvis.next import credentials
    monkeypatch.delenv('GROQ_API_KEY', raising=False)
    def fail():
        raise RuntimeError(SECRET)
    monkeypatch.setattr(credentials, 'read_windows_key', fail)
    assert credentials.read_groq_key() is None
    assert SECRET not in str(capsys.readouterr())+caplog.text


def test_invalid_credential_never_touches_windows_store(monkeypatch):
    from jarvis.next import credentials
    monkeypatch.setattr(credentials, '_windows_api', lambda: pytest.fail('Invalid secret reached Windows'))
    with pytest.raises(ValueError):
        credentials.store_groq_key('invalid key')


def test_larger_model_is_explicit_and_never_an_automatic_fallback():
    model = 'openai/gpt-oss-120b'
    conn = Connection([Response(completion(model=model))])
    p = provider(conn, model=model, reasoning_effort='medium')
    try:
        p.interpret(request(), RequestControl(time.monotonic()+2))
        assert conn.requests[0][2]['model'] == model and len(conn.requests) == 1
        assert conn.requests[0][2]['reasoning_effort'] == 'medium'
    finally:
        p.close()
    with pytest.raises(ValueError):
        provider(Connection([]), model='unapproved-model')
