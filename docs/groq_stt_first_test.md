# Probar la base del Bloque B

30 de noviembre de 2026. STT remoto experimental; las herramientas **siguen en simulación**. Seleccionar STT remoto permite enviar a Groq el audio del turno posterior a activación, no una escucha continua. El permiso de audio es independiente del permiso para interpretar texto.

1. Cierra cualquier Jarvis anterior desde la bandeja.
2. Desde la carpeta del proyecto, abre la variante experimental:

```powershell
.\scripts\start_next.ps1 -Stt groq-whisper-turbo -AllowAudioUpload
```

El lanzador usa la cuenta Groq Free previamente autorizada y la credencial existente en Windows. No añade pagos ni guarda estos cambios en `voice.json`. Piper sigue temporalmente disponible mientras se implementa el Bloque C; no es la nueva selección definitiva de voz.

3. Di «Jarvis», espera el tono y prueba **«Abre Spotify»**. Debe describir una simulación; no abrir Spotify realmente. Repite en turnos nuevos con Steam, Discord y Chrome, anotando qué reconoce. Esperar el tono evita perder el comienzo de una orden al excluir el preroll remoto.
4. Prueba **«Abre una aplicación» → «Spotify»**, después **«el segundo»** en otra pregunta, y **«No abras Steam»**, **«Volumen al treinta y cinco por ciento»**, **«Cancela»**. El control físico de volumen todavía no está activado. Para un borrador que lo necesite, escucha la propuesta entera antes de «sí»; «no» debe descartarlo.
5. Anota frase, texto entendido (puedes usar el diagnóstico de reconocimiento), respuesta y primera activación frente a turnos calientes. El registro de transcripciones sigue desactivado por defecto. Si el STT falla, Diagnósticos muestra `Transcripción no disponible: ...`; la sesión termina sin reintentar ni llamar al intérprete con un texto inventado.

Para volver a local, cierra esa instancia y usa el lanzador normal o `-Offline`. No mezcles `-Offline` con permiso de audio remoto. La configuración de micrófono, referencia y silencio de 1200 ms se conserva. La prueba humana sigue pendiente; no damos por validado un motor por clips sintéticos.

## Comparación reproducible, no modo de uso normal

Se puede repetir una comparación deliberada con estímulos sintéticos, eligiendo **otro informe** para conservar el primero:

```powershell
.\.venv\Scripts\python.exe scripts\compare_stt_cloud.py --synthetic --allow-audio-upload --free-tier --output build\otra_comparacion.json
```

Hace ocho clips nuevos, una pasada por Moonshine y otra por Whisper Turbo, sin interpretación ni acciones. No hace falta repetirla para usar Jarvis; ya se conservó una primera ejecución. `groq-whisper-large` queda disponible mediante selección explícita, sin fallback ni prueba automática adicional.

Para comparar grabaciones tuyas, solo si decides enviarlas, crea en `build` un JSON con hasta ocho elementos `{"audio":"clip.wav","text":"referencia"}`. Deben ser WAV mono de 16 bits, de 0,01 a 20 s por clip, con solo la orden. El archivo de referencia no se envía: se convierte cada audio en WAV mínimo en RAM, con nombre fijo, sin rutas ni metadatos personales.

```powershell
.\.venv\Scripts\python.exe scripts\compare_stt_cloud.py --dataset build\mis_ordenes.json --allow-audio-upload --free-tier --output build\mis_resultados.json
```

Esto sí sube los clips seleccionados a Groq. No graba micrófono, recorre carpetas, compra créditos ni descarga modelos. Guarda grabaciones y resultados personales en `build`, fuera de Git. Devuelve exactitud textual/WER, tiempos y recursos del proceso de cada reconocedor; no demuestra por sí solo comprensión, ejecución o latencia de voz completa.
