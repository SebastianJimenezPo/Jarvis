"""Provider-reported token window and Retry-After; no sleeps or automatic retries."""
import math
import re
import time
from .providers import ProviderError


def seconds(value):
    if not isinstance(value,str) or len(value)>60:return None
    try:result=float(value)
    except ValueError:
        match=re.fullmatch(r'(?:(\d+(?:\.\d+)?)h)?(?:(\d+(?:\.\d+)?)m)?(?:(\d+(?:\.\d+)?)s)?',value)
        if not match or not any(match.groups()):return None
        result=sum(float(part or 0)*scale for part,scale in zip(match.groups(),(3600,60,1)))
    return result if math.isfinite(result) and 0<=result<=86400 else None


class RateBudget:
    def __init__(self,clock=time.monotonic):
        self.clock=clock;self.limit=self.remaining=self.reset_seconds=None
        self.observed=0;self.until=0;self.scope='unknown'
        self.input_tokens=self.data_bytes=None

    def observe(self,response):
        getter=getattr(response,'getheader',None)
        if not getter:return None
        try:
            limit=getter('x-ratelimit-limit-tokens');remaining=getter('x-ratelimit-remaining-tokens')
            reset=seconds(getter('x-ratelimit-reset-tokens'))
            if (isinstance(limit,str) and limit.isdigit() and isinstance(remaining,str) and remaining.isdigit()
                and 0<=int(remaining)<=int(limit)<=10**9 and int(limit)>0 and reset is not None):
                self.limit=int(limit);self.remaining=int(remaining);self.reset_seconds=reset;self.observed=self.clock()
            return seconds(getter('retry-after'))
        except (ValueError,TypeError,OverflowError):return None

    def throttle(self,delay,scope):
        self.scope=scope
        if delay is not None:self.until=max(self.until,self.clock()+delay)

    def learn(self,input_tokens,data_bytes,output_tokens=0):
        if type(input_tokens)is int and input_tokens>0:self.input_tokens=input_tokens;self.data_bytes=data_bytes
        # Some headers precede final output accounting. Debit completion usage
        # conservatively; preserve the server's implied refill rate.
        if (self.limit is not None and self.reset_seconds and self.remaining<self.limit
            and type(output_tokens)is int and output_tokens>0):
            rate=(self.limit-self.remaining)/self.reset_seconds
            self.remaining=max(0,self.remaining-output_tokens)
            self.reset_seconds=(self.limit-self.remaining)/rate

    def snapshot(self):
        if self.limit is None and self.until<=self.clock():return None
        return dict(version=1,limit=self.limit,remaining=self.remaining,reset_seconds=self.reset_seconds,
            observed=self.observed,until=self.until,scope=self.scope,input_tokens=self.input_tokens,data_bytes=self.data_bytes)

    def restore(self,state):
        if not isinstance(state,dict) or type(state.get('version'))is not int or state['version']!=1:return
        if self.limit is not None or self.until>0:return  # Never replace fresher local state.
        values={k:state.get(k) for k in ('limit','remaining','reset_seconds','observed','until','input_tokens','data_bytes')}
        if any(v is not None and (type(v) not in (int,float) or not 0<=v<=10**10) for v in values.values()):return
        if any(values[k] is not None and type(values[k])is not int for k in ('limit','remaining','input_tokens','data_bytes')):return
        if (values['input_tokens'] is None) != (values['data_bytes'] is None):return
        if state.get('scope') not in ('tokens_minute','tokens_day','requests_minute','requests_day','request_size','unknown'):return
        now=self.clock()
        if values['observed'] is None or values['until'] is None or values['observed']>now+1 or values['until']>now+86400:return
        if values['reset_seconds'] is not None and values['reset_seconds']>86400:return
        if values['limit'] is not None and (values['remaining'] is None or values['remaining']>values['limit']):return
        for name,value in values.items():setattr(self,name,value)
        self.scope=state['scope']

    def check(self,data_bytes,completion_tokens):
        now=self.clock()
        if now<self.until:
            raise ProviderError('quota',retry_after_seconds=self.until-now,quota_scope=self.scope,quota_origin='admission')
        if self.limit is None or self.reset_seconds is None or self.input_tokens is None:return
        elapsed=max(0,now-self.observed)
        if elapsed>=self.reset_seconds or self.remaining==self.limit:return
        rate=(self.limit-self.remaining)/self.reset_seconds
        available=min(self.limit,self.remaining+elapsed*rate)
        # Estimate from actual previous usage, accounting for context growth and
        # output reservation. Not a tokenizer or an account-wide quota guarantee.
        needed=self.input_tokens+math.ceil(max(0,data_bytes-self.data_bytes)/2)+128+completion_tokens
        if needed>self.limit:return  # Avoid rejecting large inputs on an estimate.
        if needed>available and rate>0:
            # The estimate belongs only to this request. A shorter one may fit
            # immediately. Only the server's Retry-After pauses every request.
            wait=(needed-available)/rate+.1
            raise ProviderError('quota',retry_after_seconds=wait,quota_scope='tokens_minute',quota_origin='admission')
