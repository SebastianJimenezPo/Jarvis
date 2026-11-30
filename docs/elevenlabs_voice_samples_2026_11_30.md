# Primera validación remota de ElevenLabs

30 de noviembre de 2026, implementación `0e20277`. El usuario proporcionó la credencial y autorizó continuar la configuración. Se guardó y verificó en Windows Credential Manager, entrada `JarvisNext/ElevenLabs`, mediante entrada oculta; no en archivos del proyecto ni argumentos de proceso.

La API de suscripción confirmó Free. El inventario devolvió 21 voces predefinidas. Se sintetizó una única pregunta fija por cada una de tres voces, en español con Flash v2.5 y PCM mono de 24 kHz: «¿Cuál aplicación quieres: Spotify, Steam, Chrome o Discord?». No se envió audio del micrófono, historial o texto personal, ni se activó facturación. Se realizaron tres POST de síntesis, cada uno precedido por comprobación de suscripción/saldo, sin reintentos ni fallback.

| Voz | Identificador público | Primer fragmento | Audio completo recibido |
|---|---|---:|---:|
| Roger | `CwhRBWXzGAHq8TQ4Fs17` | 1,217 s | 1,691 s |
| George | `JBFqnCBsd6RMkjVDRZzb` | 0,997 s | 1,295 s |
| Brian | `nPczCjzI2devNBz1zQrb` | 1,230 s | 1,955 s |

Los tiempos proceden del CLI, incluyen consulta previa de suscripción y red, y excluyen reproducción, STT y detección de silencio. Cada muestra usa una instancia y transporte nuevos, sin caché. Son tres observaciones individuales, no percentiles ni una comparación controlada con Piper. No se ha evaluado auditivamente su pronunciación ni su naturalidad; la elección corresponde al usuario.

Los WAV se guardaron únicamente en `build/voice-samples`, excluido de Git. Se comprobó formato y contenido no vacío. Las etiquetas originales del inventario describen voces inglesas; sintetizar en español no demuestra por sí solo un acento apropiado. La síntesis real de estas tres voces funcionó en la cuenta probada; no se extiende esa afirmación a todo el catálogo ni a otras cuentas.

No se modificó la voz del residente, el arranque automático, el micrófono ni el silencio. Falta escuchar las muestras y elegir una voz; después precargar solo la pregunta fija elegida, medir reutilización sin red y probar la conversación real. El Bloque C y la Fase 3.2 siguen abiertos. Las herramientas permanecen simuladas. No se midieron CPU, RAM o reposo en esta comprobación.
