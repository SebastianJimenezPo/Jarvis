# Voz híbrida de Jarvis Next — Bloque A

Dirección vigente del **30 de noviembre de 2026**, según la [instrucción oficial del usuario](jarvis_next_direction_2026_11_30.md). El objetivo es voz natural con ejecución local autorizada, no perfeccionar indefinidamente simulaciones ni reconstruir el residente.

## Auditoría y restauración

HEAD inspeccionado: `70be8c385bd99f0b35d7a0bbc35437027c362c68`, rama `phase-3-2-jarvis-next`, árbol limpio y sin commits posteriores. Se publicó el tag anotado `next-voice-pre-cloud-2026-11-30` apuntando a ese commit. `phase-3-1-hardening` y `phase-3-1-restore` siguen en `5337b86`. No se reescribe historial.

La base dispone de protocolos STT/TTS, pero el trabajador construía Piper directamente; el despachador STT trataba cualquier nombre no Moonshine como FasterWhisper. El supervisor exigía un archivo de modelo local a cualquier reconocedor. Además, el descarte de activación aislada ocurría después de transcribir, insuficiente para un motor remoto. El audio del turno se copiaba para recuperación incluso en Next, que no la utiliza.

Los informes previos siguen intactos: [texto y voz](phase_3_2_voice_experimental.md), 599 pruebas locales y CI previo satisfactorio; referencia textual interna 32/32 y primera voz sintética 1/9. No son pruebas con la voz real del usuario ni resultados del nuevo STT.

| Componente | Decisión | Trabajo de A/base B |
|---|---|---|
| Bandeja, captura, Rustpotter y eventos Windows | Conservar | Ningún cambio de micrófono, referencia o umbral personal |
| Silero y segmentador | Conservar | Se mantienen 1200 ms de silencio, evitando cortes no medidos |
| Moonshine/FasterWhisper | Referencias locales opcionales | No duplicar transcripciones ni cargar ambos junto a Groq STT |
| STT | Un único adaptador por trabajador | Groq Whisper Turbo/large seleccionables con permiso explícito de audio |
| Comprensión Next/Groq 120B Medium | Conservar | Sin cambios de prompt, reglas de idioma ni nueva cadena de clasificadores |
| Contexto/revisión/cancelación | Conservar | Una transcripción remota cancelada nunca llega al intérprete |
| Piper | Referencia transitoria, no voz principal definitiva | Fábrica TTS y PCM tipado; sustitución y elección de voz en C |
| E5/Qwen/Ollama | Fuera del perfil Next | Permanecen solo como referencia legacy recuperable |
| Herramientas | Seguir simuladas en A/B | Diseñar frontera física separada; no conectar callbacks del sistema |
| Copia de audio para recuperación | Retirar de Next | Solo se guarda esa copia si el perfil legacy usa recuperación explícita |

## Flujo y fronteras

```mermaid
flowchart LR
  Wake[Rustpotter local] --> Turn[Captura y VAD locales]
  Turn --> STT[Un STT seleccionado]
  STT --> Text[Texto y contexto mínimo]
  Text --> Brain[Directo local o Groq 120B]
  Brain --> Policy[Contexto y autorización local]
  Policy --> Sim[Simulación actual]
  Policy -. Bloque E y aprobación concreta .-> Win[Ejecutor Windows]
  Win -.-> Check[Resultado y observación real]
  Sim --> Reply[Respuesta local ligada al resultado]
  Check -.-> Reply
  Reply --> TTS[TTS seleccionado y reproducción]
```

**STT:** se conserva `load/start_turn/feed_audio/finish_turn/cancel_turn/unload`. Un adaptador remoto acumula exclusivamente el turno permitido y sube WAV mono/16 kHz al finalizar VAD; `load`, `start_turn` y `feed_audio` no consultan red ni credenciales. `SpeechRecognitionError` expone categorías cerradas. Se reciben cancelación compartida y plazo total acotado. No hay fallback, streaming continuo a internet, SDK con reintentos ni transcripción simultánea local/remota fuera del comparador solicitado.

**Consentimiento:** texto (`--allow-remote`) y audio (`--allow-audio-upload`) son independientes. La selección remota requiere el permiso específico y `--free-tier`; el inicio anterior no cambia silenciosamente a STT de nube. Se eliminan preroll y paquetes de captura anteriores a la activación, incluso en activación manual. La activación acústica aislada se descarta antes de `finish_turn`. La frontera acústica sigue siendo una estimación: conviene esperar el tono antes de hablar, y su efecto sobre la orden inmediata necesita prueba física. No se afirma localizar perfectamente cada fonema de «Jarvis».

**TTS:** `SpeechSynthesisEngine` consume texto y produce `Iterable[AudioChunk]`, con frecuencia, canales y PCM float. La fábrica es perezosa y no carga modelos hasta la sesión. Mantiene las barreras de vigencia y presentación antes de confirmar. C añadirá un backend remoto seleccionado y, si procede, caché por proveedor/modelo/voz/texto/formato; una confirmación de éxito almacenada solo podrá reproducirse después del resultado real correspondiente. No se hará otra llamada al LLM para redactar «Listo».

## Frontera de ejecución Windows prevista para E

No sustituir `registry.simulate()` por una función física. El gestor actual calcula resultados simulados antes de una última comprobación de vigencia; esa ordenación no es una transacción física. Los contratos actuales `ToolResult.executed/verified = False` deben seguir expresando simulación.

El futuro ejecutor recibirá una herramienta registrada y argumentos validados, identificadores de acción/sesión/revisión, plazo y cancelación. Un permiso local separado deberá ligar capacidad concreta, contenido exacto, sesión, revisión y vencimiento. Habrá una última comprobación antes de cada efecto; cancelar después de un efecto no implica deshacerlo. No recibirá comandos de shell ni rutas sugeridas por el modelo.

Su resultado será independiente del plan: identificación de ejecución, estado solicitado/intentado/ejecutado/fallido/cancelado, error normalizado, observación real con instante y verificación explícita. «Ejecutado» no equivaldrá a «verificado». El estado observado del dispositivo no se deducirá de un plan simulado. Lectura/volumen/silencio serán la primera capacidad; multimedia y aplicaciones vendrán después. **No existe todavía un modo físico habilitado ni se solicita su aprobación en este bloque.**

## Servicios y condiciones verificadas

Groq documenta transcripciones `whisper-large-v3-turbo` y `whisper-large-v3`, entrada WAV de 16 kHz mono, 25 MB en Free y mínimo de cómputo facturable de diez segundos. Precios de referencia publicados: Turbo USD 0,04/h y large USD 0,111/h, no una factura ni un cambio de plan del usuario. El cliente limita cada turno a 65 s y no habilita pagos. [Documentación STT](https://console.groq.com/docs/speech-to-text).

La tabla Free consultada muestra para ambos 20 solicitudes/minuto, 2000/día y 7200/28800 segundos de audio por hora/día. Son límites públicos por organización, sujetos a excepciones y cambios; los efectivos de esta cuenta no se han consultado. El cliente termina ante cuota, sin comprar ni reintentar. [Límites oficiales](https://console.groq.com/docs/rate-limits).

El cliente usa audio solo en RAM y no conserva archivos, pero eso no garantiza retención cero del proveedor: Groq documenta excepciones por fiabilidad/abuso de hasta 30 días y controles ZDR. No se han modificado esos ajustes de cuenta. [Tratamiento de datos](https://console.groq.com/docs/your-data).

Para C, Flash v2.5 (`eleven_flash_v2_5`) sigue soportando español; su latencia publicada excluye la aplicación/red y no es una medición Jarvis. [Modelos ElevenLabs](https://elevenlabs.io/docs/overview/models). Free publica 10000 créditos/mes; créditos/caracteres dependen del modelo y cuenta. No se han consultado saldo ni voces de una cuenta, añadido pagos o generado muestras. [Precio API](https://elevenlabs.io/pricing/api).

**La Voice Library no está disponible mediante API en Free**, por lo que no se promete elegir cualquier voz gratuitamente. Las Default voices solo existen para determinadas cuentas anteriores a marzo de 2026 y caducan el 31 de diciembre de 2026: no fijar IDs clásicos como solución estable. [Disponibilidad de voces](https://elevenlabs.io/docs/overview/capabilities/voices), [aviso de voces predeterminadas](https://elevenlabs.io/docs/help-center/product/voices/my-voices/how-do-i-access-eleven-labs-default-voices). Antes de C hay que listar las voces accesibles con credencial propia y preparar muestras limitadas según permisos reales. Piper no queda seleccionado como principal definitivo por falta de esa integración.

## Alcance restante

Esta intervención implementa A y la base B. No completa C, D, E o F, ni cambia el inicio automático. Los siguientes pasos se deciden con pruebas de reconocimiento y voz humana, no solo por el número de tests. Los informes fallidos y las limitaciones históricas se conservan.
