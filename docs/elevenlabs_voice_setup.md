# Bloque C: base de voz natural y caché

30 de noviembre de 2026. Rama `phase-3-2-jarvis-next`. La implementación inicial se publicó sin clave ni muestras. **Actualización posterior: George elegido y funcionamiento básico confirmado por el usuario**; ver [muestras y elección](elevenlabs_voice_samples_2026_11_30.md) y [tiempos reales, reposo y prueba pendiente](george_voice_validation_2026_11_30.md). Falta confirmar cancelación física. La Fase 3.2 sigue abierta y las herramientas Windows continúan simuladas.

## Decisiones y alcance

Se integra un único proveedor optativo: `eleven_flash_v2_5`, español, PCM mono de 24 kHz mediante HTTPS de biblioteca estándar, sin SDK nuevo. Se conserva Piper para los inicios que no eligen explícitamente ElevenLabs. No hay fallback, reintentos, segunda llamada LLM para redactar ni cambio persistente de micrófono, referencia, silencio de 1200 ms o arranque automático.

Los permisos de texto Groq, audio STT y texto TTS son independientes. ElevenLabs recibe solamente el texto de respuesta para sintetizar, no micrófono, historial, herramientas ni planes estructurados. La selección de lanzamiento no se guarda en `voice.json`. La clave se obtiene de `ELEVENLABS_API_KEY` o de la entrada independiente `JarvisNext/ElevenLabs` del Administrador de credenciales de Windows; no se escribe en archivos ni argumentos.

Antes de cada síntesis sin caché, una consulta de suscripción exige `tier=free`, saldo suficiente según el número de caracteres y datos válidos. Esto es una comprobación previa, no una reserva atómica del saldo: otro cliente puede consumirlo simultáneamente. Se rechazan cuota, autenticación, plan distinto o respuesta inválida; no se modifica la suscripción, el pago ni la extensión de créditos. El presupuesto de red es de 12 s por solicitud (consulta y síntesis por separado), cuerpo limitado, audio máximo de 60 s y texto de hasta 800 caracteres. Cancelación/cierre invalidan la generación y cierran el transporte incluso durante una espera de red. Errores remotos se comunican como códigos cerrados, sin cuerpo del servidor ni claves.

Se almacena exclusivamente una lista cerrada de frases fijas, incluida «¿Cuál aplicación quieres: Spotify, Steam, Chrome o Discord?». La identidad incluye proveedor, modelo, voz, idioma, formato y texto. El volumen se aplica al reproducir, sin regenerar. Cada archivo tiene comprobación de integridad; solo se publica tras finalizar el flujo completo, nunca por fragmentos o tras cancelar. Las respuestas dinámicas y las conversaciones no se guardan. La pregunta mantiene sus candidatos en el mismo orden para responder «el segundo». No se precalienta ni consulta red en reposo. La caché es local, fuera de Git, en `%LOCALAPPDATA%\JarvisCore\tts-cache`.

El trabajador mantiene el micrófono bloqueado durante síntesis/reproducción y conserva la barrera de presentación: solo una reproducción finalizada puede habilitar una confirmación. Se añaden mediciones neutrales `tts_preparation_seconds`, `tts_first_chunk_seconds` y `tts_cache_hit`; las antiguas métricas `piper_*` solo aparecen con Piper. Un fallo descarta el contexto pendiente y libera el sintetizador.

## Configuración segura

Ejecuta este comando en PowerShell normal. Funciona desde cualquier carpeta y no requiere ejecutar un archivo `.ps1` ni modificar la política de PowerShell:

```powershell
& "C:\Users\sebas\Documents\ChatGPT\Jarvis\.venv\Scripts\python.exe" "C:\Users\sebas\Documents\ChatGPT\Jarvis\scripts\elevenlabs_voice.py" configure
```

Introduce la clave cuando aparezca la solicitud oculta. No la pegues en el chat ni como argumento. El comando guarda la clave sin hacer consultas remotas. Si no tienes una cuenta Free con acceso API, detente aquí: este bloque no autoriza contratar ni activar facturación.

**Elección actual del usuario: George.** Tras configurar la clave, puedes abrir esa selección desde cualquier carpeta con el siguiente comando (cierra antes la instancia de Jarvis que esté abierta):

```powershell
& "C:\Users\sebas\Documents\ChatGPT\Jarvis\.venv\Scripts\pythonw.exe" "C:\Users\sebas\Documents\ChatGPT\Jarvis\scripts\start_next_george.pyw"
```

Este lanzador incluye los permisos específicos ya elegidos para Groq y ElevenLabs. No cambia el inicio automático de Windows ni requiere un archivo `.ps1`.

El perfil contextual actual dispone de 2048 tokens de salida para Groq y un plazo máximo de interpretación de 8 s. El control de cuota es general, con espera orientativa si falta margen; no significa que el servicio Free sea ilimitado. [Diagnóstico y verificación](general_provider_reliability_2026_11_30.md).

Inventario de la cuenta (solo GET, sin generar audio):

```powershell
& "C:\Users\sebas\Documents\ChatGPT\Jarvis\.venv\Scripts\python.exe" "C:\Users\sebas\Documents\ChatGPT\Jarvis\scripts\elevenlabs_voice.py" voices --allow-remote-tts --free-tier
```

Se consultan hasta tres páginas de veinte voces y solo se muestran sus metadatos; no se descargan URLs de previews. Una voz listada puede tener restricciones adicionales: el inventario no garantiza síntesis en el plan actual. Si la API devuelve `authentication`, revisa en ElevenLabs los permisos de la clave para leer suscripción/voces y sintetizar; no compartas la clave.

## Muestras y selección

Con uno o hasta tres identificadores reales del inventario, genera una pregunta fija por voz (sustituye `VOICE_ID`; cada muestra sin caché consume cuota):

```powershell
& "C:\Users\sebas\Documents\ChatGPT\Jarvis\.venv\Scripts\python.exe" "C:\Users\sebas\Documents\ChatGPT\Jarvis\scripts\elevenlabs_voice.py" sample --voice-id VOICE_ID --allow-remote-tts --free-tier
```

Se devuelve la ruta absoluta de un WAV nuevo en `build\voice-samples`, excluido de Git, y el tiempo hasta el primer fragmento/tiempo total. No reproduce automáticamente ni elige por ti. Puedes repetir `--voice-id` hasta tres veces. Después de escuchar y elegir, `warm --voice-id VOICE_ID --allow-remote-tts --free-tier` genera y guarda únicamente la pregunta fija en caché; repetirlo comprueba su reutilización sin solicitudes. No se precargan todas las frases gastando cuota.

Con Jarvis anterior cerrado desde su bandeja, inicia el perfil elegido con permisos explícitos:

```powershell
& "C:\Users\sebas\Documents\ChatGPT\Jarvis\.venv\Scripts\python.exe" "C:\Users\sebas\Documents\ChatGPT\Jarvis\scripts\run_resident.pyw" --profile next --allow-remote --free-tier --next-stt groq-whisper-turbo --allow-audio-upload --elevenlabs-voice VOICE_ID --allow-remote-tts --elevenlabs-free-tier
```

La consola permanece ocupada mientras Jarvis funciona. Un residente ya abierto no cambia de voz por editar código: hay que cerrarlo y relanzarlo. No se cambia el inicio automático ni se detiene tu instancia actual durante la preparación.

## Evidencia y límites

La prueba humana anterior logró la interacción, pero el primer turno tardó aproximadamente 9,88 s desde el último audio estimado hasta reproducción: silencio 1,22 s, finalización STT 1,11 s, carga fría Piper 6,83 s y primer fragmento Piper 0,56 s. La aclaración usó ruta local, sin espera de interpretación remota. Dos respuestas posteriores midieron 2,22 y 2,37 s. Son medidas del caso observado, no percentiles ni evaluación general.

Las pruebas nuevas son offline: PCM fragmentado, payload mínimo, caché completa/corrupta/por voz, exclusión de texto personal, cancelación, bloqueo de red acotado, suscripción/cuota, errores sanitizados, inventario sin URLs y confirmación no habilitada después de audio parcial. No demuestran calidad natural, disponibilidad de voces de tu cuenta o latencia real de ElevenLabs. No se realizaron solicitudes ni gasto de créditos de ElevenLabs en esta entrega. No se midieron de nuevo CPU, RSS, reposo, juegos o hardware.

Verificación local: **687 pruebas headless pasadas**, incluidas **31 nuevas** de TTS. Cinco pruebas de modelos/nativo/GUI se excluyeron de esta ejecución; no se presentan como hardware validado. Compilación de `jarvis`, `scripts` y `tests` comprobada. CI incluye las pruebas nuevas en Windows y en el perfil Next sin paquetes de modelos locales.

Siguiente paso: configurar la clave, consultar voces accesibles, escuchar muestras limitadas y elegir. Después medir en la misma voz pregunta sin caché, pregunta con caché y respuesta dinámica; comprobar cancelación y regreso a reposo con hardware real. El Bloque C y la Fase 3.2 quedan pendientes de esa validación. La ejecución física de volumen pertenece al Bloque E y requiere autorización separada.

## Fuentes oficiales

Contrato de [síntesis PCM en streaming](https://elevenlabs.io/docs/api-reference/text-to-speech/stream), [inventario de voces](https://elevenlabs.io/docs/api-reference/voices/search) y [suscripción/saldo](https://elevenlabs.io/docs/api-reference/user/subscription/get). La implementación no utiliza `optimize_streaming_latency`, que está obsoleto, ni activa retención cero, cuyo control de API está restringido a Enterprise según la documentación de streaming. No se promete retención cero en Free.
