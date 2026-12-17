"""Heavy CPU voice work, isolated so idle model memory can really be released."""
import queue
import time
from dataclasses import asdict
from pathlib import Path


def voice_worker(inbox,outbox,cancel,root,config):
    import multiprocessing as mp
    if mp.parent_process() is not None:
        from jarvis.system.voice_resources import configure_voice_process
        configure_voice_process(config.cpu_threads)
    import numpy as np
    from .recognition import make_engine,TranscriptManager,SpeechRecognitionError
    from .piper_adapter import PiperAdapter
    from .synthesis import make_synthesizer
    from .elevenlabs_adapter import SynthesisError
    from jarvis.audio.vad import SpeechActivityDetector
    from jarvis.audio.turn_segmenter import SpeechTurnSegmenter
    from jarvis.audio.playback import SpeechPlaybackManager
    from jarvis.dialogue.bridge import DialogueBridge,UserUtterance,strip_wake_prefix,activation_only_candidate
    root=Path(root)
    stt=vad=tts=None
    session_id=None
    turn_id=''
    provider=None
    voice_end=None
    latencies={}
    played=[False]
    def emit(kind,**fields):
        if kind=='session_end' and provider is not None and hasattr(provider,'snapshot'):
            outbox.put({'kind':'context_snapshot','session_id':session_id,'snapshot':provider.snapshot()},timeout=2)
        outbox.put({'kind':kind,'session_id':session_id,'turn_id':turn_id,'monotonic':time.monotonic(),**fields},timeout=2)
        if kind=='playback_started' and voice_end is not None:
            played[0]=True
            outbox.put({'kind':'voice_latency','session_id':session_id,'turn_id':turn_id,
                'monotonic':time.monotonic(),**latencies,'end_to_playback_seconds':time.monotonic()-voice_end,
                'method':'Estimated capture-callback end of last voiced frame, including queue delay; excludes hardware input latency.'},timeout=2)
        if kind=='session_end' and provider is not None and hasattr(provider,'end_session'):
            provider.end_session()
    def state(value):
        emit('voice_state',state=value)

    def end_if_cancelled():
        # In Next the tray button closes this activation, including follow-up
        # listening. The supervisor clears the event only on the next activation.
        if config.dialogue_profile != 'next' or not cancel.is_set():
            return False
        if stt:
            stt.cancel_turn()
        emit('cancelled')
        emit('session_end', reason='cancelled')
        return True

    try:
        while True:
            command=inbox.get()
            if command[0]=='stop':
                return
            if command[0] not in ('session','test_tts'):
                continue
            session_id,preroll=command[1],command[2]
            acoustic_activation=bool(command[3]) if len(command)>3 else False
            turn_id=''
            voice_end=None;latencies={}
            try:
                if provider is None:
                    from jarvis.dialogue.factory import make_provider
                    provider=make_provider(root,config,cancel)
                if len(command)>6 and hasattr(provider,'restore_budget'):provider.restore_budget(command[6])
                if hasattr(provider,'begin_session'):
                    provider.begin_session(session_id,command[4] if len(command)>4 else None)
                load_start=time.monotonic()
                if command[0]=='test_tts':
                    if tts is None:
                        tts=make_synthesizer(root,config,piper_factory=PiperAdapter,cancelled=cancel.is_set)
                        tts.load()
                    state('SPEAKING')
                    SpeechPlaybackManager(config.output_device).play(tts.synthesize('Hola. El motor de voz de Jarvis está funcionando.'),cancel,emit)
                    if end_if_cancelled():
                        continue
                    time.sleep(config.echo_guard_seconds)
                    emit('session_end',reason='tts_test')
                    continue
                if stt is None:
                    # A Next turn may still be discarded at its duration limit.
                    def partial(text):
                        if turn_id and config.dialogue_profile!='next':
                            transcripts.publish(turn_id,text,False)
                    stt=(make_engine(root,config,partial,cancelled=cancel.is_set) if config.engine.startswith('groq-') else make_engine(root,config,partial))
                    stt.load()
                    vad=SpeechActivityDetector(root)
                emit('stt_ready',load_seconds=time.monotonic()-load_start,engine=config.engine)
                transcripts=TranscriptManager(session_id,config.engine,lambda event:emit('transcript',**{
                    'text':event.text,'final':event.final,'engine':event.engine}))
                segmenter=SpeechTurnSegmenter(config)
                vad.reset()
                state('WAITING_FOR_SPEECH')
                deadline=time.monotonic()+config.first_wait_seconds
                session_deadline=time.monotonic()+config.max_session_seconds
                accept_after=0
                pending=np.frombuffer(preroll,dtype='<i2').astype(np.float32)/32768
                activation_clock=command[5] if len(command)>5 else time.monotonic()
                pending_start=activation_clock-len(pending)/16000
                last_voiced_clock=None
                activation_sample=len(pending)
                processed_samples=0
                last_voiced_sample=0
                turn_start_sample=0
                turn=0
                end=False
                turn_started=None
                voice_end=None
                turn_audio=[]
                turn_voiced_ms=0
                while not end:
                    if time.monotonic()>=session_deadline:
                        emit('session_end',reason='session_cap')
                        break
                    if cancel.is_set():
                        if end_if_cancelled():
                            break
                        stt.cancel_turn()
                        emit('cancelled')
                        cancel.clear()
                        segmenter.reset();vad.reset();pending=np.zeros(0,dtype=np.float32)
                        accept_after=time.monotonic()+config.echo_guard_seconds
                        deadline=accept_after+config.followup_seconds
                        state('WAITING_FOR_FOLLOWUP')
                    if len(pending)<512:
                        try:
                            message=inbox.get(timeout=0.05)
                        except queue.Empty:
                            if not segmenter.active and time.monotonic()>=deadline:
                                emit('session_end',reason='inactivity')
                                break
                            continue
                        if message[0]=='stop':
                            return
                        if message[0]!='audio' or message[1]!=session_id or message[2]<accept_after:
                            continue
                        incoming=np.frombuffer(message[3],dtype='<i2').astype(np.float32)/32768
                        if getattr(stt,'remote',False):
                            before_activation=max(0,int(round((activation_clock-(message[2]-len(incoming)/16000))*16000)))
                            incoming=incoming[before_activation:]
                        if not len(pending):pending_start=message[2]-len(incoming)/16000
                        pending=np.concatenate([pending,incoming])
                    if len(pending)<512:
                        continue
                    frame,pending=pending[:512],pending[512:]
                    frame_end=pending_start+512/16000
                    pending_start=frame_end
                    processed_samples+=len(frame)
                    probability=vad.probability(frame)
                    if probability>=config.vad_threshold:
                        last_voiced_sample=processed_samples
                        last_voiced_clock=frame_end
                    audio,reason,started=segmenter.feed(frame,probability)
                    if started:
                        turn_audio=[]
                        turn_voiced_ms=config.speech_start_ms
                        turn_start_sample=processed_samples-len(audio)
                        turn+=1
                        turn_id=f'{session_id}:{turn}'
                        turn_started=time.monotonic()
                        emit('speech_started',vad_probability=probability)
                        state('LISTENING')
                        stt.start_turn(turn_id)
                    if audio is not None:
                        stt_audio=audio
                        if getattr(stt,'remote',False) and turn==1:
                            # Initial preroll predates activation; it is never uploaded.
                            stt_audio=audio[max(0,activation_sample-(processed_samples-len(audio))):]
                        if len(stt_audio):stt.feed_audio(stt_audio)
                        if config.stt_recovery_enabled and config.dialogue_profile!='next':turn_audio.append(audio.copy())
                        if probability>=config.vad_threshold:turn_voiced_ms+=32
                    if reason:
                        voice_end=last_voiced_clock if last_voiced_clock is not None else time.monotonic()-segmenter.silent_ms/1000
                        latencies={'end_detection_seconds':max(0,time.monotonic()-voice_end)}
                        emit('speech_ended',reason=reason,estimated_voice_end_monotonic=voice_end)
                        if reason=='max_duration' and config.dialogue_profile=='next':
                            # A cut-off command may be missing a correction or negation.
                            # Remote STT uploads only on finish_turn. End the session
                            # to disarm any previous review and discard the tail.
                            stt.cancel_turn()
                            emit('transcription_error',code='turn_too_long')
                            emit('session_end',reason='stt_turn_too_long')
                            break
                        state('FINALIZING_TRANSCRIPT')
                        t0=time.monotonic()
                        wake_audio_only=(acoustic_activation and turn==1 and
                            turn_start_sample<activation_sample and
                            last_voiced_sample<=activation_sample+config.activation_tail_ms*16)
                        try:
                            if getattr(stt,'remote',False) and wake_audio_only:
                                stt.cancel_turn();text=''
                            else:text=strip_wake_prefix(stt.finish_turn())
                        except SpeechRecognitionError as exc:
                            if end_if_cancelled():
                                break
                            stt.cancel_turn()
                            emit('transcription_error',code=exc.code)
                            emit('session_end',reason='stt_'+exc.code)
                            end=True
                            break
                        latencies['stt_finalize_seconds']=time.monotonic()-t0
                        if end_if_cancelled():
                            break
                        transcripts.publish(turn_id,text,True)
                        emit('transcription_timing',finalize_seconds=time.monotonic()-t0,
                             voice_end_to_final_seconds=time.monotonic()-voice_end)
                        emit('turn_audio_boundary',acoustic_activation=acoustic_activation,
                             activation_sample=activation_sample,turn_start_sample=turn_start_sample,
                             last_voiced_sample=last_voiced_sample,wake_audio_only=wake_audio_only)
                        if not config.diagnostic_echo and (wake_audio_only or activation_only_candidate(text,first_turn=turn==1)):
                            emit('activation_only_or_ambiguous',reason='wake_audio_boundary' if wake_audio_only else 'first_turn_isolated_token')
                            text=''
                        if text:
                            state('PROCESSING_RESPONSE')
                            t0=time.monotonic()
                            utterance=UserUtterance(session_id,turn_id,text,'es',time.monotonic())
                            try:
                                if hasattr(provider,'respond_audio') and not config.diagnostic_echo:
                                    alternative=None
                                    if config.stt_recovery_enabled and turn_voiced_ms>=320:
                                        from .recovery import transcribe_alternative
                                        alternative=lambda:transcribe_alternative(root,np.concatenate(turn_audio),config,cancel)
                                    reply=provider.respond_audio(utterance,alternative)
                                else:reply=DialogueBridge(provider).respond(utterance,config.diagnostic_echo)
                            except Exception as exc:
                                if config.dialogue_profile=='next':raise
                                from jarvis.intelligence.ollama_client import RequestCancelled
                                if not isinstance(exc,RequestCancelled):raise
                                emit('cancelled');cancel.clear();emit('session_end',reason='cancelled_or_stale');end=True
                                break
                            finally:turn_audio=[]
                            if hasattr(provider,'diagnostic'):
                                if hasattr(provider,'snapshot_budget'):
                                    budget=provider.snapshot_budget()
                                    if budget is not None:emit('provider_budget',snapshot=budget)
                                details=provider.diagnostic()
                                if details:
                                    emit('intelligence_decision',decision=details,stt_engine=config.engine)
                                    if config.dialogue_profile=='next':
                                        latencies.update({k:details[k] for k in ('interpretation_seconds','validation_context_seconds') if k in details})
                            emit('dialogue_timing',seconds=time.monotonic()-t0)
                            def publishable():
                                return not cancel.is_set() and (not hasattr(provider,'can_publish') or provider.can_publish(reply))
                            if config.tts_enabled and reply.text and publishable():
                                played[0]=False
                                # Gate the mic before synthesis, including cold TTS load.
                                state('SPEAKING')
                                t0=time.monotonic()
                                if tts is None:
                                    tts=make_synthesizer(root,config,piper_factory=PiperAdapter,cancelled=cancel.is_set)
                                    tts.load()
                                latencies['tts_preparation_seconds']=time.monotonic()-t0
                                if config.tts_backend=='piper':latencies['piper_preparation_seconds']=latencies['tts_preparation_seconds']
                                synthesis_start=time.monotonic()
                                emit('synthesis_started')
                                first=[True]
                                def chunks():
                                    if not publishable():return
                                    for chunk in tts.synthesize(reply.text):
                                        if not publishable():return
                                        if first[0]:
                                            latencies['tts_first_chunk_seconds']=time.monotonic()-synthesis_start
                                            if config.tts_backend=='piper':latencies['piper_first_chunk_seconds']=latencies['tts_first_chunk_seconds']
                                            latencies['tts_cache_hit']=bool(getattr(tts,'last_metrics',{}).get('cache_hit',False))
                                            emit('synthesis_first_chunk',seconds=time.monotonic()-t0)
                                            first[0]=False
                                        yield chunk
                                SpeechPlaybackManager(config.output_device).play(chunks(),cancel,emit)
                                if played[0] and publishable() and hasattr(provider,'mark_presented'):
                                    provider.mark_presented(reply)
                                emit('playback_ended',cancelled=cancel.is_set())
                                if config.dialogue_profile!='next':cancel.clear()
                            if end_if_cancelled():
                                break
                            if reply.end_session:
                                time.sleep(config.echo_guard_seconds)
                                emit('session_end',reason='farewell')
                                end=True
                            emit('turn_completed',seconds=time.monotonic()-turn_started)
                        else:
                            emit('empty_transcript')
                        # Discard all audio captured during finalization and output, plus echo tail.
                        accept_after=time.monotonic()+config.echo_guard_seconds
                        pending=np.zeros(0,dtype=np.float32)
                        segmenter.reset();vad.reset()
                        if not end:
                            deadline=accept_after+(config.followup_seconds if text else config.first_wait_seconds)
                            state('WAITING_FOR_FOLLOWUP' if text else 'WAITING_FOR_SPEECH')
                    if not segmenter.active and time.monotonic()>=deadline and not end:
                        emit('session_end',reason='inactivity')
                        break
                if stt:
                    stt.cancel_turn()
            except Exception as exc:
                if isinstance(exc,SynthesisError) and end_if_cancelled():
                    continue
                emit('voice_error',error=('TTS: '+exc.code if isinstance(exc,SynthesisError) else f'{type(exc).__name__}: fallo del perfil Next' if config.dialogue_profile=='next' else f'{type(exc).__name__}: {exc}'))
                if stt:
                    stt.unload()
                if tts:tts.unload()
                if provider is not None and hasattr(provider,'end_session'):provider.end_session()
                stt=vad=tts=None
    finally:
        if stt:
            stt.unload()
        if tts:
            tts.unload()
        if provider is not None and hasattr(provider,'close'):
            provider.close()
