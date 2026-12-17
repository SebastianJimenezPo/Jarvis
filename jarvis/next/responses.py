"""Bounded local wording; never claims that simulated state is physical state."""
def provider_failure_message(code,retry_after_seconds=None,quota_scope=None):
    if code == 'sensitive_data':
        return 'He bloqueado datos privados. No he aplicado la solicitud.'
    if code=='invalid_response':
        return 'Groq no devolvió una interpretación válida. No he aplicado esa petición.'
    if code=='quota':
        if quota_scope=='request_size':return 'La petición supera el límite de tamaño de Groq. Necesito una solicitud más breve.'
        if quota_scope in ('tokens_day','requests_day'):return 'Groq alcanzó su límite diario. Las consultas locales siguen disponibles.'
        if retry_after_seconds is not None:
            import math
            return f'Groq necesita recuperar cuota. Puedes intentarlo en unos {max(1,math.ceil(retry_after_seconds))} segundos.'
        return 'Groq alcanzó su límite de uso. Puedo seguir con consultas locales, como la hora.'
    if code=='timeout':return 'Groq tardó demasiado en responder. Inténtalo otra vez.'
    if code=='connection':return 'No pude conectar con Groq. Puedes intentar otra vez.'
    if code=='authentication':return 'No pude autenticarme en Groq. Hay que revisar la credencial configurada.'
    if code=='model_unavailable':return 'El modelo de Groq configurado no está disponible.'
    if code=='busy':return 'La petición anterior todavía está terminando. Espera un momento.'
    if code=='suspended':return 'He pausado las consultas remotas unos segundos tras varios fallos.'
    return 'El intérprete no está disponible. Puedo atender órdenes directas, como abre Steam.'


def describe(call):
    if call.tool == 'applications.open': return 'abrir '+call.target.title()
    if call.tool == 'system_audio.set_volume': return f"ajustar el volumen al {call.parameters.get('value')}%"
    if call.tool == 'system_audio.set_mute': return 'silenciar el audio'
    if call.tool == 'media.pause': return 'pausar la música'
    return 'consultar el volumen (estado real no verificado)'


def response(outcome):
    if outcome.review:
        items=outcome.review.proposed_plan.items
        actions='; '.join(describe(item.call) for item in items) or 'descartar las propuestas indicadas'
        if outcome.review.purpose == 'edit':
            return f'Propongo corregir el borrador: {actions}. Seguirá retenido, sin simular acciones. ¿Confirmas esta revisión?'
        return f'Propongo simular: {actions}. ¿Confirmas esta simulación?'
    if outcome.error:
        if outcome.error == 'policy_rejected': return 'No pude validar la intención de esa propuesta. No he ejecutado acciones.'
        if outcome.disposition == 'stale': return ''
        if outcome.error == 'review_invalid': return 'Esa propuesta ya no está vigente. Pídemela otra vez.'
        return provider_failure_message(outcome.error,outcome.retry_after_seconds,outcome.quota_scope)
    op=outcome.decision.operation if outcome.decision else None
    if op in ('conversation','unsupported','clarify') and outcome.assistant_reply:
        return outcome.assistant_reply
    if op == 'clarify': return '¿Qué aplicación o ajuste quieres? Indica el nombre o el valor que falta.'
    if op == 'negated': return 'De acuerdo, no realizaré la acción que has negado.'
    if op == 'deferred': return 'Todavía no puedo programar acciones futuras. No he iniciado esa acción.'
    if op == 'hypothetical': return 'Lo tomo como un supuesto; no iniciaré acciones.'
    if op == 'conversation': return 'Entendido. No lo tomo como una orden para actuar.'
    if op == 'unsupported': return 'Esa función todavía no está disponible en este perfil.'
    if op == 'preference': return 'No guardaré esa preferencia de forma permanente en esta versión.'
    if outcome.plan.status == 'withheld' and outcome.disposition == 'held':
        return 'La propuesta queda retenida: '+('; '.join(describe(i.call) for i in outcome.plan.items) or 'sin acciones')+'. Corregirla no autoriza su simulación.'
    if outcome.disposition == 'cancelled': return 'Descarté las propuestas pendientes de esta sesión. No he revertido acciones físicas.'
    if outcome.results and op != 'query_state': return 'En simulación: '+'; '.join(describe(i.call) for i in outcome.plan.items)+'.'
    return outcome.message
