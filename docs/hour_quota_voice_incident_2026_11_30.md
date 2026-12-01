# Hora, cuota de Groq y tiempo de reproducción

30 de noviembre de 2026, hora de Bogotá. Base anterior `d08e4a3`. El usuario volvió a oír «el intérprete no está disponible» al preguntar la hora. Se revisaron únicamente eventos de estado, errores y tiempos; no se leyeron ni habilitaron transcripciones.

## Evidencia de la instancia real

La sesión registra tres problemas distintos, que no se deben presentar como uno solo:

- Una interpretación terminó correctamente (`conversation`, 1,801 s), comenzó a sonar y después produjo `TTS: timeout`.
- En otra sesión, una respuesta fue `invalid_response/schema_rejected` (1,136 s): el proveedor declaró un rechazo de JSON. No se conserva la frase ni el JSON original, de modo que no se atribuye retrospectivamente una causa concreta a ese rechazo.
- El siguiente turno produjo `quota` en 0,234 s. El código anterior pronunciaba la misma frase genérica de indisponibilidad para cuotas, conexiones y tiempos de espera.

Sin transcripción no se puede asignar inequívocamente cada frase hablada a esos eventos. Sí se puede confirmar que hubo cuota y un plazo TTS mal aplicado. Una consulta nueva de control a Groq respondió correctamente durante esta intervención; no hay evidencia de que se haya agotado toda la cuota diaria. El evento antiguo no distingue límite por minuto o por día.

## Cambios

**Hora local mínima.** Las peticiones completas e inequívocas «qué hora es», «dime la hora» y «hora actual» leen el reloj del sistema y responden con hora/minutos sin llamar al intérprete. Se limpia la pregunta pendiente de aplicación y se consulta el reloj cada vez; no se guarda la hora en caché. Frases compuestas, negadas o citadas siguen pasando al intérprete, sin ejecutar solo un fragmento de la solicitud. Esta es una ruta pequeña para una observación local, no una nueva cadena de clasificadores. Reconocimiento remoto y voz siguen siendo servicios externos: no se promete voz completamente offline.

**Errores específicos.** Cuota ahora indica «Groq alcanzó su límite de uso. Puedo seguir con consultas locales, como la hora». Tiempo de espera y conexión tienen mensajes diferenciados. No se activó facturación, cambió modelo ni añadió reintento automático.

**Contexto más compacto.** Se conservan los ámbitos y reglas de Jarvis y las observaciones del equipo, compactando la descripción y ordenando información estable antes de la variable. Se registra `cached_input_tokens` solo si la API lo facilita; no se supone que exista un acierto de caché. Groq documenta [caché automática sin garantía de acierto](https://console.groq.com/docs/prompt-caching) y que los tokens cacheados no cuentan para los límites después del procesamiento. Sus [límites publicados](https://console.groq.com/docs/rate-limits) para GPT-OSS 120B Free son 8000 tokens/minuto y 200000/día; los efectivos de una organización pueden diferir. El contexto ampliado todavía consume cuota y no habilita conversación ilimitada.

**Descarga TTS independiente de reproducción.** El generador anterior contaba el tiempo que el consumidor/altavoz tardaba entre fragmentos dentro del plazo de red de 12 s. Una respuesta larga podía fallar aunque el proveedor ya tuviera audio listo. Ahora un productor descarga dentro de ese plazo mientras la reproducción consume una cola acotada (máximo de PCM de 60 s, aproximadamente 2,9 MB más estructuras). No se añade audio ilimitado ni se aumenta el plazo de red. Cancelación, cierre del transporte, límite de tamaño y publicación de caché únicamente al completar siguen activos. La lectura de audio ya descargado o de caché no caduca por durar más que el plazo de red.

## Comprobaciones

Pasaron **717 pruebas headless**, con cinco de modelos/nativo/GUI excluidas. Incluyen hora sin peticiones remotas aun con cuota agotada, cambio de tema, exclusión de frases compuestas/negadas, mensaje de cuota, consumo lento con y sin caché y expiración real de una descarga bloqueada. Los tests no usan claves ni servicios reales.

Se hicieron además dos comprobaciones de servicio controladas, sin micrófono ni reproducción física:

1. «Cierra Steam» con contexto compacto: Groq devolvió `unsupported`, sin error ni acciones, en **2,004 s**. Informó **3336 tokens de entrada y 590 de salida**. No informó tokens cacheados; eso queda desconocido, no se convierte en cero ni en ahorro garantizado. La lectura posterior de «qué hora es» usó ruta local, sin petición al modelo.
2. Una única síntesis nueva de George de la respuesta local de hora: primer fragmento en **0,834 s**, audio de **1,858 s**. Se pausó deliberadamente el consumidor **13 s**, más que el plazo de red de 12 s; se completó sin error en **13,835 s** totales. No se reprodujo por altavoces ni se guardó la hora/audio en Git. Es una prueba de la separación entre descarga y consumo, no de calidad acústica.

Se preservan los fallos observados; la causa del rechazo de esquema de otro turno permanece sin reproducirse. No se afirma que todas las solicitudes remotas vayan a funcionar ni que hayan desaparecido los límites del plan Free. Falta la nueva prueba hablada de la hora y la cancelación física pendiente. La Fase 3.2 y el Bloque C no se declaran completados.
