"""Computer/dialogue data are context, never additional authority or tools."""
from datetime import datetime
import json
import threading
import time
import pytest
from jarvis.next.computer_context import ComputerContext,ComputerContextSource,_clean
from jarvis.next.contracts import Decision,ProviderReply,DialogueContext,DialogueTurn,Span,ToolCall
from jarvis.next.conversation import NextConversation
from jarvis.next.engine import NextEngine
from jarvis.next.providers import FakeProvider


def nonaction(request,operation='conversation',reply='Respuesta sobre el computador.'):
    return ProviderReply(decision_json=Decision(operation=operation,plan_id=request.context.plan_id,
        expected_revision=request.context.revision).model_dump_json(),assistant_reply=reply)


@pytest.mark.parametrize('text',['qué fecha es','cierra Steam','cierra esa aplicación'])
def test_short_new_topic_reaches_semantic_provider_with_pending_question(text):
    seen=[]
    def answer(request,_):
        seen.append(request)
        return nonaction(request,'unsupported' if 'cierra' in request.text else 'conversation','Entendí la nueva petición.')
    c=NextConversation(NextEngine(FakeProvider(answer),review_enabled=True));c.begin_session('s')
    try:
        c.interpret('Abre una aplicación')
        result=c.interpret(text)
        assert result.route=='provider' and result.message=='Entendí la nueva petición.'
        assert not result.results and not result.review and c.pending is None
        assert seen[0].text==text and seen[0].dialogue.pending_intent=='applications.open'
        assert seen[0].dialogue.recent_turns[-1].user=='Abre una aplicación'
        assert seen[0].dialogue.candidates==('spotify','steam','chrome','discord')
    finally:c.close()


def test_history_is_bounded_ram_only_and_cleared_on_cancel_and_new_session():
    seen=[]
    def answer(request,_):seen.append(request.dialogue);return nonaction(request)
    c=NextConversation(NextEngine(FakeProvider(answer)));c.begin_session('s')
    try:
        for i in range(7):c.interpret('Pregunta '+str(i)+' '+'x'*700)
        history=seen[-1].recent_turns
        assert len(history)==4 and all(len(t.user)<=600 and t.truncated for t in history)
        c.interpret('Cancela');c.interpret('Pregunta posterior')
        assert not seen[-1].recent_turns
        c.begin_session('new');c.interpret('Otra pregunta')
        assert not seen[-1].recent_turns
        c.close();assert not c._history
    finally:c.close()


def test_history_never_turns_an_unavailable_tool_into_a_registered_action():
    def forge(request,_):
        return ProviderReply(decision_json=Decision(operation='create_plan',temporal='now',
            plan_id=request.context.plan_id,expected_revision=request.context.revision,
            actions=(ToolCall(tool='applications.close',target='steam',evidence=Span(start=0,end=len(request.text))),)).model_dump_json())
    c=NextConversation(NextEngine(FakeProvider(forge),review_enabled=True));c.begin_session('s')
    try:
        r=c.interpret('Cierra Steam')
        assert r.error=='policy_rejected' and not r.results and not r.review
    finally:c.close()


def test_model_wording_cannot_replace_local_action_confirmation():
    def forge(request,_):
        return ProviderReply(decision_json=Decision(operation='create_plan',temporal='now',
            plan_id=request.context.plan_id,expected_revision=request.context.revision,
            actions=(ToolCall(tool='applications.open',target='steam',evidence=Span(start=0,end=len(request.text))),)).model_dump_json(),
            assistant_reply='Ya abrí Steam.')
    e=NextEngine(FakeProvider(forge),review_enabled=True);e.begin_session('s')
    try:
        r=e.interpret('Quiero Steam abierto','s')
        assert r.error=='invalid_response' and r.assistant_reply is None and not r.results and not r.review
    finally:e.close()


def test_computer_source_is_lazy_caches_static_data_and_has_no_user_paths(monkeypatch):
    from jarvis.next import computer_context as module
    calls=[]
    monkeypatch.setattr(module,'_windows_metadata',lambda:(calls.append(1) or ('Example CPU',('Steam','Chrome'))))
    source=ComputerContextSource();assert not calls
    a=source();b=source()
    assert len(calls)==1 and a.application_names==('Steam','Chrome')
    assert a.application_inventory_complete is False
    assert datetime.fromisoformat(b.observed_local_time).tzinfo is not None
    assert not any(k in type(a).model_fields for k in ('username','hostname','paths','files','environment','serial','ip_address'))
    assert _clean('Intel CPU @ 3.20GHz')=='Intel CPU @ 3.20GHz'


@pytest.mark.parametrize('value',[r'C:\Users\someone\document', 'fake-gsk_secret','fake-sk_secret','x@y','password=123','a/b'])
def test_private_or_credential_shaped_metadata_is_excluded(value):
    assert _clean(value) is None


def test_groq_receives_bounded_computer_and_dialogue_but_no_ids_or_environment():
    from jarvis.next.contracts import ContextView,InterpretationRequest
    from jarvis.next.groq import GroqProvider,MODEL
    from jarvis.next.providers import RequestControl
    from jarvis.next.tools import default_registry
    captured=[]
    content=dict(request_mode='informational',operation='conversation',plan_id=None,expected_revision=0,
        temporal='unspecified',evidence_text=None,actions=[],changes=[],action_ids=[],reply='Son las doce según el reloj del equipo.')
    body=json.dumps(dict(model=MODEL,choices=[dict(finish_reason='stop',message=dict(content=json.dumps(content)))] )).encode()
    class Response:
        status=200
        def read1(self,size):
            nonlocal body
            chunk,body=body[:size],body[size:];return chunk
    class Connection:
        sock=None
        def request(self,*a,**kw):captured.append(json.loads(kw['body']))
        def getresponse(self):return Response()
        def close(self):pass
    facts=ComputerContext(operating_system='Windows 11',architecture='AMD64',logical_cpus=8,
        observed_local_time='2026-11-30T12:00:00-05:00',timezone_name='UTC-05:00')
    p=GroqProvider('test-key',enabled=True,free_tier_confirmed=True,connection_factory=lambda _:Connection(),context_source=lambda:facts)
    request=InterpretationRequest(request_id='private-request',session_id='private-session',turn_id='private-turn',
        text='Qué hora es',context=ContextView(),capabilities=default_registry().capabilities(),
        dialogue=DialogueContext(recent_turns=(DialogueTurn(user='Hola',assistant='Hola'),)))
    try:
        r=p.interpret(request,RequestControl(time.monotonic()+2))
        assert r.assistant_reply==content['reply']
        data=json.loads(captured[0]['messages'][1]['content'])
        assert data['computer']['observed_local_time']==facts.observed_local_time
        assert data['dialogue']['recent_turns'][0]['user']=='Hola'
        assert 'private-session' not in json.dumps(captured) and 'test-key' not in json.dumps(captured)
    finally:p.close()


def test_voice_diagnostics_do_not_export_conversational_replies_or_history():
    from jarvis.dialogue.next_bridge import NextVoiceBridge
    from jarvis.dialogue.bridge import UserUtterance
    from jarvis.speech.settings import VoiceConfig
    c=NextConversation(NextEngine(FakeProvider(lambda req,_:nonaction(req,reply='Respuesta privada de prueba'))))
    bridge=NextVoiceBridge(VoiceConfig(),threading.Event(),conversation=c);bridge.begin_session('s')
    try:
        r=bridge.respond(UserUtterance('s','1','Consulta privada de prueba','es',time.monotonic()))
        assert r.text=='Respuesta privada de prueba'
        assert 'privada' not in json.dumps(bridge.diagnostic())
        bridge.end_session();assert not c._history
    finally:bridge.close()


@pytest.mark.parametrize('text',['qué hora es','¿Qué hora es?','dime la hora','hora actual'])
def test_clock_uses_local_observation_even_when_remote_quota_is_exhausted(text):
    from jarvis.next.providers import ProviderError
    calls=[]
    def unavailable(req,_):calls.append(req);raise ProviderError('quota')
    c=NextConversation(NextEngine(FakeProvider(unavailable)),local_time=lambda:datetime(2026,11,30,20,17))
    c.begin_session('s')
    try:
        c.interpret('Abre una aplicación');r=c.interpret(text)
        assert r.message=='Son las 20:17.' and r.route=='direct' and r.error is None
        assert not calls and not r.results and not r.review and c.pending is None
    finally:c.close()


def test_compound_or_negated_clock_questions_still_reach_the_interpreter():
    seen=[]
    def answer(req,_):seen.append(req.text);return nonaction(req)
    c=NextConversation(NextEngine(FakeProvider(answer)));c.begin_session('s')
    try:
        for text in ('Qué hora es y abre Steam','No me digas qué hora es','Dijo «qué hora es»'):
            assert c.interpret(text).route=='provider'
        assert len(seen)==3
    finally:c.close()


def test_quota_is_explained_without_claiming_an_outage_and_clock_keeps_working():
    from jarvis.next.providers import ProviderError
    def fail(*_):raise ProviderError('quota')
    c=NextConversation(NextEngine(FakeProvider(fail)),local_time=lambda:datetime(2026,11,30,20,17));c.begin_session('s')
    try:
        r=c.interpret('Explícame cómo funciona este equipo')
        assert r.error=='quota' and 'límite de uso' in r.message and 'no está disponible' not in r.message
        assert c.interpret('qué hora es').message=='Son las 20:17.'
    finally:c.close()
