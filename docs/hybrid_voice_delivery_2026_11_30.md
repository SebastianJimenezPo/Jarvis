# Entrega: Bloque A y base del Bloque B

Fecha: **30 de noviembre de 2026**. Rama `phase-3-2-jarvis-next`. La [nueva dirección oficial](jarvis_next_direction_2026_11_30.md) sustituye la estrategia anterior de perfeccionar indefinidamente simulaciones: el destino es voz híbrida y ejecución local real autorizada. Esta entrega no declara completado ese objetivo.

## Qué se implementó y conservó

- **A:** auditoría, restauración publicada en `next-voice-pre-cloud-2026-11-30` → `70be8c3`, interfaz TTS tipada/fábrica perezosa y diseño de frontera física separado. La [arquitectura](hybrid_voice_architecture.md) contiene decisiones por componente y condiciones vigentes de servicios.
- **Base B:** adaptador `GroqWhisperAdapter` con `whisper-large-v3-turbo` y `whisper-large-v3`, compatible con el ciclo STT existente. WAV 16 kHz mono en RAM, una petición por turno finalizado, conexión reutilizable por sesión, plazo total predeterminado 8 s, máximo de audio 65 s y respuesta de hasta 64 KiB/1600 caracteres. No SDK nuevo, reintentos, redirecciones, URL de audio ni fallback.
- Permiso específico `--allow-audio-upload`, distinto de la interpretación de texto, y selección temporal `--next-stt`. El supervisor no busca un modelo local para Groq; conserva Silero y el backend de voz transitorio. No consulta credenciales ni abre conexión al cargar el adaptador o alimentar audio.
- Privacidad: se recorta preroll y audio encolado anterior a activación, también en modo manual; se trata correctamente un paquete que cruza esa frontera. Una activación acústica aislada se descarta antes de transcribir. Cancelación, cierre y caducidad invalidan resultados tardíos. Se corrigió una carrera descubierta en revisión: un cuerpo de solicitud lento podía crear una conexión después de `unload()`.
- Se eliminó la copia de audio de recuperación que Next no usaba. La recuperación legacy explícita conserva su comportamiento. No se retiró ningún reconocedor ni se eligió un nuevo motor habitual por evidencia sintética.

Se conservaron residente/bandeja, Rustpotter, captura, micrófono/referencia, VAD de 1200 ms, GPT-OSS 120B Medium, contexto y barreras de confirmación. No hubo otro ajuste de prompt ni nueva cadena de reglas. TTS continúa con Piper como **compatibilidad temporal**, no voz principal definitiva; ElevenLabs no está conectado. No se cambió el inicio automático ni se habilitaron herramientas Windows reales.

## Pruebas y evaluación real realizada

El [primer informe](reports/stt-cloud-synthetic-2026-11-30.json) procede del commit `4764616` y conserva todos los fallos. Se generaron una vez ocho estímulos nuevos con Piper y se enviaron los mismos arrays a procesos aislados: Moonshine local y Whisper Turbo remoto. No se grabó ni subió audio del micrófono o del usuario, y las referencias textuales no se enviaron como prompt. Hubo **ocho intentos HTTP**, ninguno repetido, sin errores de servicio. No se gastaron solicitudes en el modelo Large V3, cuya comparación se reserva para cuando aporte evidencia útil.

| Medida observada | Moonshine Small | Groq Whisper Turbo |
|---|---:|---:|
| Transcripciones normalizadas exactas | 0/8 | 1/8 |
| Mediana tras alimentar el último audio | 0,181 s | 0,540 s |
| p95 tras el último audio | 0,459 s | 1,096 s |
| RSS muestreada del proceso aislado | 240,6–275,0 MiB | 44,3–44,7 MiB |
| CPU de los ocho turnos, proceso local | 14,47 s | 0,11 s |
| Solicitudes HTTP del STT | 0 | 8 |

**Resultado de precisión insuficiente en ambos.** No se cambia el motor habitual ni se afirma que Turbo ya reconozca bien la voz del usuario. Los clips son sintéticos y su pronunciación puede contribuir a los fallos. Exactitud/WER no es exactitud de intención: diferencias como números escritos con palabras frente a dígitos pueden penalizar texto aunque el valor coincida. Los errores y salidas originales permanecen visibles en el informe.

La comparación separa carga, alimentación y finalización. Moonshine recibe bloques acompasados, el remoto acumula el turno; no se compara alimentación total como si fuera latencia de decodificación. Los ocho turnos hacen que el p95 por rango sea el máximo. RSS se midió en límites de turno, no como pico, y solo incluye el proceso del reconocedor: no es consumo del residente completo ni coste de cómputo remoto. El proceso Turbo no cargó los módulos de modelos locales comprobados. No se volvió a medir hoy reposo, captura física, Piper, GPU, juegos ni latencia de extremo a extremo; los valores históricos no se presentan como nuevos.

La suite local completa pasa **661 pruebas**. Las pruebas automatizadas comprueban contrato, consentimiento, formato y minimización, cuota/autenticación, tamaños, cancelación, límite de tiempo, errores sanitizados, carreras de cierre, exclusión de activación/preroll y que un fallo STT termine sin invocar al intérprete. CI no usa claves ni llamadas externas. La prueba física del [Bloque B](groq_stt_first_test.md) sigue pendiente.

## Servicios, cuotas y costes

Se utiliza exclusivamente Groq en esta comparación remota y se reutiliza `JarvisNext/Groq` en Windows Credential Manager. No se añadió facturación, método de pago, compra de créditos ni consulta periódica. Los límites y precios públicos, verificados en la [auditoría](hybrid_voice_architecture.md#servicios-y-condiciones-verificadas), no garantizan el saldo o límites efectivos de una organización. El cliente exige la declaración de cuenta Free y se detiene ante cuotas; no puede certificar el plan desde la API de transcripciones.

ElevenLabs quedó investigado, no integrado: su disponibilidad de voces API en Free condiciona las muestras y la selección del Bloque C. No se usó una credencial de ElevenLabs, generó voz allí ni activó un servicio pago.

## Cómo probar y qué sigue

Sigue la [guía corta de STT](groq_stt_first_test.md). La siguiente evidencia necesaria es reconocimiento de español con la voz real del usuario, particularmente nombres de aplicaciones, confirmaciones, negaciones y números, antes de elegir un principal provisional. Después: Bloque C, comprobar voces realmente accesibles y preparar muestras limitadas; luego D, experiencia completa con herramienta simulada. El adaptador de volumen y su verificación quedan para E, con aprobación explícita antes de habilitar ejecución física. **La Fase 3.2 y los bloques posteriores siguen abiertos.**
