"""One explicit synthetic Groq experiment; numeric diagnostics, no raw response."""
import argparse
import http.client
import json
from pathlib import Path
import ssl
import sys
import time
from pydantic import ValidationError

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from jarvis.next.groq import GroqProvider,WireDecision
from jarvis.next.computer_context import ComputerContextSource
from jarvis.next.engine import NextEngine

CASES={
    'clock':'Qué hora es',
    'broad':'Explícame qué funciones de Windows puedes ayudarme a utilizar y cuáles todavía no puedes ejecutar',
    'compound':'Abre Steam, Spotify, Chrome y Discord; ajusta el volumen al treinta por ciento, silencia el audio y pausa la música.',
    'stress':'Quiero que hagas ahora exactamente esto: abre Steam, Spotify, Chrome y Discord; ajusta el volumen al treinta por ciento, silencia el audio y pausa la música. No cierres nada ni cambies otras opciones; si alguna función no existe, no inventes otra.',
}


class Replay:
    def __init__(self,response,body):self.response=response;self.status=response.status;self.body=body
    def read1(self,n):chunk,self.body=self.body[:n],self.body[n:];return chunk
    def getheader(self,*args):return self.response.getheader(*args)


class ProbeConnection:
    def __init__(self,timeout,metrics):
        self.connection=http.client.HTTPSConnection('api.groq.com',timeout=timeout,context=ssl.create_default_context())
        self.metrics=metrics
    @property
    def sock(self):return self.connection.sock
    @property
    def timeout(self):return self.connection.timeout
    @timeout.setter
    def timeout(self,value):self.connection.timeout=value
    def request(self,*args,**kwargs):
        self.connection.request(*args,**kwargs)
    def close(self):self.connection.close()
    def getresponse(self):
        response=self.connection.getresponse();raw=response.read(65537)
        metrics={'http_status':response.status}
        for key in ('x-ratelimit-limit-tokens','x-ratelimit-remaining-tokens','retry-after'):
            value=response.getheader(key)
            if value and len(value)<30 and all(c in '0123456789.-' for c in value):metrics[key]=value
        try:
            data=json.loads(raw)
            if response.status==200:
                usage=data.get('usage',{})
                for name in ('prompt_tokens','completion_tokens'):
                    if type(usage.get(name)) is int:metrics[name]=usage[name]
                reasoning=(usage.get('completion_tokens_details') or {}).get('reasoning_tokens')
                if type(reasoning) is int:metrics['reasoning_tokens']=reasoning
                finish=data['choices'][0].get('finish_reason')
                metrics['finish_reason']=finish if finish in ('stop','length') else 'other'
            else:
                error=data.get('error',{});metrics['json_validation_failure']=error.get('code')=='json_validate_failed'
                message=str(error.get('message','')).lower()
                metrics['mentions_token_budget']=any(s in message for s in ('max_completion_tokens','max_tokens','maximum tokens'))
                generated=error.get('failed_generation')
                if isinstance(generated,str):
                    metrics['generation_characters']=len(generated)
                    try:
                        parsed=json.loads(generated);metrics['generation_complete_json']=True
                        try:WireDecision.model_validate(parsed);metrics['wire_valid']=True
                        except ValidationError as exc:
                            metrics['wire_valid']=False
                            metrics['validation_categories']=[x['type'] for x in exc.errors(include_input=False,include_url=False)][:10]
                    except ValueError:metrics['generation_complete_json']=False
        except (ValueError,TypeError,KeyError,AttributeError):metrics['unclassified']=True
        self.metrics.append(metrics)
        return Replay(response,raw)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case',choices=(*CASES,'burst'),required=True)
    parser.add_argument('--tokens',type=int,choices=(256,1024,2048),default=1024)
    parser.add_argument('--allow-remote',action='store_true');parser.add_argument('--free-tier',action='store_true')
    parser.add_argument('--output',type=Path)
    parser.add_argument('--check-recovery',action='store_true',help='Explicit independent test after a <=45s admission wait; burst only')
    args=parser.parse_args()
    if not (args.allow_remote and args.free_tier):parser.error('Requires explicit remote permission and Free account.')
    if args.check_recovery and args.case!='burst':parser.error('--check-recovery requires --case burst.')
    metrics=[]
    provider=GroqProvider(enabled=True,free_tier_confirmed=True,model='openai/gpt-oss-120b',reasoning_effort='medium',
        context_source=ComputerContextSource(),completion_tokens=args.tokens,connection_factory=lambda timeout:ProbeConnection(timeout,metrics))
    engine=NextEngine(provider,timeout=8,review_enabled=True);engine.begin_session('synthetic-diagnostic')
    try:
        rows=[]
        def run(case,session):
            engine.begin_session(session)
            result=engine.interpret(CASES[case],session)
            rows.append(dict(case=case,error=result.error,stage=result.provider_error_stage,
                quota_origin=result.quota_origin,quota_scope=result.quota_scope,retry_after_seconds=result.retry_after_seconds,
                seconds=result.seconds,http_requests_so_far=len(metrics),tool_results=len(result.results)))
            return result
        for index,case in enumerate(('clock','broad','compound') if args.case=='burst' else (args.case,)):
            result=run(case,'synthetic-'+str(index))
            if result.error and result.quota_origin!='admission':break
        if (args.check_recovery and result.quota_origin=='admission' and result.retry_after_seconds is not None
            and 0<result.retry_after_seconds<=45):
            time.sleep(result.retry_after_seconds+1)
            result=run('clock','independent-recovery')
        report=dict(case=args.case,completion_budget=args.tokens,deadline_seconds=8,observations=metrics,
            error=result.error,stage=result.provider_error_stage,seconds=result.seconds,
            quota_scope=result.quota_scope,quota_origin=result.quota_origin,retry_after_seconds=result.retry_after_seconds,
            proposed_operation=result.proposed_operation,proposed_actions=len(result.review.proposed_plan.items) if result.review else 0,
            physical_actions=0,tool_results=len(result.results),results=rows,
            method='Finite explicit synthetic experiment; no application retries, microphone, TTS, raw response, reasoning text or machine inventory saved.')
        if args.output:
            args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        print(json.dumps(report,indent=2));return 0
    finally:engine.close()


if __name__=='__main__':raise SystemExit(main())
