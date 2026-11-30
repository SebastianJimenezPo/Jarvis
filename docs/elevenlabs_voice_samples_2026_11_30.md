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

## Corrección tras escuchar las muestras

El usuario rechazó Roger, George y Brian por su acento inglés y pidió voces con acento español. Generar texto en español con `language_code=es` no satisface por sí solo ese requisito. Las tres muestras anteriores no son voces aceptadas para Jarvis.

Una nueva consulta de las 21 voces de la cuenta no encontró ninguna etiquetada con idioma español. Se consultó además el catálogo público mediante GET `/v1/shared-voices`, filtrando `language=es`, género masculino y locales `es-ES`/`es-MX`. Se encontraron, entre otras, Alejandro (`w5dVoIaN7PmYJH3s3f2r`) y Chuco (`6DpofVWAh160AHtuPGJR`), con acento peninsular, y Tony (`iKbJv5o59Jiheyc2f77A`), con acento mexicano. Se ofrecen sus previews públicos originales para escuchar, no nuevas síntesis de la pregunta ni una selección automática.

La [documentación oficial de Voice Library](https://elevenlabs.io/docs/eleven-creative/voices/voice-library/) indica que las voces de biblioteca no están disponibles por API en Free. El indicador de catálogo `free_users_allowed` no prueba que la síntesis por API esté habilitada en ese plan. No se intentó eludir esa restricción, agregar voces a la cuenta, cambiar el plan ni contratar facturación. En esta comprobación no se realizaron POST de síntesis ni se descargaron previews al repositorio. La integración con una voz española nativa sigue pendiente de una opción accesible y elegida por el usuario.
