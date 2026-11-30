# George: prueba humana, latencia y reposo

30 de noviembre de 2026. Perfil Next, George/ElevenLabs Flash v2.5, Whisper Turbo y Groq 120B Medium cuando corresponde. El usuario confirmó «vale funciona bien» después de probar el perfil. Se examinaron solo eventos de estado y tiempos existentes, sin leer transcripciones ni registrar audio. Esta comprobación no generó síntesis nueva ni solicitudes remotas.

Datos numéricos: [informe depurado](reports/george-live-2026-11-30.json). Base del código `6edac31`.

## Tiempos observados

| Caso observado | Hasta comenzar a sonar | Primer fragmento TTS | Finalización STT | Interpretación |
|---|---:|---:|---:|---:|
| Frase con caché | 1,930 s | 0,015 s | 0,625 s | 0 s |
| Sin caché, turno 1 | 3,605 s | 1,829 s | 0,516 s | 0,001 s |
| Sin caché, turno 2 | 4,667 s | 1,094 s | 0,453 s | 1,884 s |
| Sin caché, turno 3 | 4,738 s | 0,796 s | 0,703 s | 1,967 s |
| Sin caché, turno 4 | 2,510 s | 0,907 s | 0,343 s | 0 s |
| Turno con límite de duración | 6,146 s | 1,140 s | 3,328 s | 1,620 s |

La medida completa empieza en el final estimado del último frame de voz capturado y termina cuando el reproductor inicia su primera escritura. Incluye cola, detección de silencio, transcripción, interpretación cuando existe, síntesis y apertura de salida; excluye latencia física de entrada y salida. No es una medición acústica con micrófono de retorno. En los cinco primeros turnos la detección final fue por silencio (aproximadamente 1,21–1,26 s). La carga del sintetizador fue 0 s a la resolución de los eventos: no hubo carga Piper.

El sexto turno terminó por `max_duration`, el límite configurado de captura, no por el silencio normal. No se usa como benchmark de una orden breve ni se cambia el límite personal a partir de esta observación. Queda registrado porque la mayor finalización STT y la segmentación distinta requieren contexto al interpretar su demora.

Se trata de seis observaciones de dos sesiones, no de un conjunto controlado ni percentiles de rendimiento. No se deduce qué frases concretas se dijeron: el informe no contiene su texto. El resultado anterior de Piper de 9,88 s permanece como observación histórica; no se calcula una mejora porcentual comparando condiciones diferentes.

## Reposo y recuperación

Se observaron regresos a `DORMANT` por inactividad. Los eventos también muestran pausa por suspensión y recuperación a `DORMANT` después de reanudar, sin una prueba nueva de reinicio de Windows.

En una ventana posterior sin sesiones ni cambios fuera de `DORMANT`, se tomaron 30 muestras de aproximadamente un segundo (30,60 s en total):

- CPU media del árbol de Jarvis: **0,657 %** del equipo; máximo por muestra **0,962 %**. Delta de CPU de procesos padre/descendientes dividido entre tiempo real y 16 procesadores lógicos.
- RSS sumada: **105,88–105,99 MiB**. Sumar RSS puede contar memoria compartida más de una vez; no representa memoria privada exclusiva.
- Al finalizar: lanzador/residente Python, auxiliar de activación y `conhost`; no se encontró un trabajador `multiprocessing.spawn` de voz retenido en la comprobación posterior.

La captura de activación permaneció funcionando. No se midieron GPU, FPS, juegos, rendimiento bajo carga ni reposo prolongado. Las muestras no prueban ausencia de fugas a largo plazo.

## Cancelación y pruebas

Pasaron **49 pruebas offline** de `test_elevenlabs_tts`, `test_remote_tts_worker`, `test_voice_control` y `test_next_voice`. Cubren interrupción de una espera de transporte, cancelación entre fragmentos, descarte de audio parcial, caché, errores, eco y que una propuesta no quede habilitada para confirmación tras reproducción fallida. Los transportes, audio o proveedores de esas pruebas son simulados; no equivalen a pulsar el control con reproducción real.

Prueba física pendiente, solicitada al usuario: mientras George responde, pulsar **Cancelar respuesta** en el menú de la bandeja. La voz debe cortarse y una activación posterior debe seguir funcionando. Este control usa la bandeja; no se ha añadido escucha simultánea para interrumpir hablando durante la salida.

## Estado exacto

Voz elegida y funcionamiento básico confirmados por el usuario; rutas con y sin caché observadas, liberación del trabajador y consumo en reposo medidos. Cancelación física pendiente. No se habilitaron herramientas reales, pagos, nuevas voces ni cambio de inicio automático. Se conservan las fases anteriores, el micrófono, referencia y silencio de 1200 ms.

El Bloque C no se declara cerrado hasta recibir el resultado de cancelación. Después corresponde la aceptación del Bloque D: activación, contexto entre órdenes y recuperación en la experiencia completa con herramientas todavía simuladas. La Fase 3.2 sigue abierta; el volumen real requiere autorización separada en su bloque.
