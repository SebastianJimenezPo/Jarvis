# Causas generales y control de peticiones a Groq

30 de noviembre de 2026, Bogotá. El usuario pidió investigar la causa común y no limitar la solución a la hora. Base previa `91696e6`. [Evidencia numérica depurada](reports/groq-general-reliability-2026-11-30.json).

## Causas comprobadas y alcance

**Cuota por ventana de tokens, reproducida.** Dos preguntas diferentes enviadas al intérprete consumieron 3336/538 y 3351/529 tokens de entrada/salida. La API informó límite 8000 y saldos de 4533 y 857. La tercera petición recibió HTTP 429, saldo 719 y `Retry-After: 21`. Es una causa independiente del tema: no depende de preguntar la hora. Se observó capacidad disponible después; no se atribuye el episodio a agotamiento diario.

**Cuota confundida con caída y suspensión artificial.** El tratamiento anterior enviaba cuotas y otros errores al mismo mensaje. Además, tres cuotas seguidas activaban el mismo cortacircuito de 15 s que los fallos de conexión. Ese estado podía seguir bloqueando al intérprete por una causa distinta del límite real. Se separaron ambos mecanismos.

**Presupuesto de salida con poco margen.** Una petición válida de siete acciones consumió 961 de los 1024 tokens máximos; parte del presupuesto se usa en razonamiento. En otra variante de desarrollo consumió 842. Se hizo un control deliberadamente restrictivo de 256 tokens: el servidor devolvió HTTP 400, `json_validate_failed` y generación vacía. La misma petición con presupuesto 2048 devolvió siete propuestas en 2,794 s, con 966 tokens de salida, incluidos 712 de razonamiento, y sin ejecutar herramientas.

Este control demuestra que un presupuesto insuficiente puede producir ese tipo de rechazo, **no demuestra que esa fuera la causa del rechazo histórico con 1024 tokens**. No se conserva la frase/JSON de aquel turno y no se reconstruye a partir de suposiciones. Los experimentos no son un conjunto reservado ni una garantía estadística de ausencia de errores.

El plazo TTS que contaba reproducción como descarga ya se corrigió en `ee835fc`; no se presenta como un fallo del modelo. Se mantienen separadas las capas de captura/STT, interpretación, validación y síntesis.

## Cambios generales

`RateBudget` aplica el mismo control a todas las peticiones del proveedor. Lee únicamente cabeceras numéricas de capacidad, saldo, recuperación y `Retry-After`. Aprende el tamaño de entrada realmente informado, estima crecimiento del contexto y reserva margen de salida. Debita conservadoramente los tokens de salida para no depender de si las cabeceras preceden a su contabilidad final. La estimación puede esperar antes que el servidor; prioriza evitar solicitudes condenadas a cuota, no maximizar la tasa del plan Free.

Cuando falta margen conocido, devuelve inmediatamente una causa de cuota y una espera orientativa **sin abrir otra petición HTTP**. No duerme el hilo de voz, no reintenta en bucle, no cambia modelo/clave y no pone acciones en una cola para ejecutarlas después. La estimación no es un tokenizador exacto ni observa otras aplicaciones de la cuenta: todavía puede haber un primer HTTP 429, por ejemplo con estado desconocido o consumo externo. Si el servidor devuelve 429, se respeta su `Retry-After` y se distingue minuto/día cuando el mensaje de error lo declara. Un HTTP 413 se comunica como tamaño de petición, no como caída.

El estado numérico de cuota sobrevive a cambios de tema, nuevas sesiones y sustitución del trabajador de voz mediante la cola existente del residente. Se valida antes de restaurarlo; no contiene texto, planes, credenciales o historial y no se escribe en disco. Se pierde al cerrar completamente la aplicación; una instancia recién abierta deberá volver a aprender el estado del servidor. No se introdujo memoria conversacional persistente.

Las cuotas ya no alimentan el cortacircuito de fallos de servicio. Los diagnósticos y mensajes distinguen cuota, conexión, autenticación, modelo ausente, plazo, trabajo pendiente y pausa del cortacircuito. Un rechazo JSON no culpa a una frase supuestamente poco concreta: informa que Groq no devolvió una interpretación válida y que no se aplicó la petición.

El resultado estructurado de una cuota usa `disposition=throttled`, conservando `error=quota`, origen servidor/admisión, ámbito conocido y tiempo de espera. No se etiqueta como `unavailable`; las herramientas y revisiones permanecen vacías para ese turno.

**Margen del perfil operativo:** voz Next y CLI contextual usan 2048 tokens de salida y 8 s de plazo predeterminado, manteniendo GPT-OSS 120B Medium. El lanzador de George declara el plazo explícitamente. El proveedor básico conserva 1024 por compatibilidad con evaluaciones anteriores; los experimentos pueden seleccionar 256/1024/2048 de manera explícita. No se espera siempre 8 s: es un límite superior. El mayor presupuesto puede reducir cuántas consultas consecutivas caben en Free; no crea tokens adicionales ni elimina la cuota.

Los futuros rechazos de esquema se clasifican por estructura, cuando el servidor proporciona información: JSON no analizable, campos requeridos ausentes, límites de campos o valores incompatibles. Se mantiene `completion_limit` para la señal explícita de finalización por longitud; no se deduce automáticamente a partir de JSON incompleto. No se guarda `failed_generation`, razonamiento, mensajes de excepción, cuerpo HTTP ni valores del usuario. No se repara silenciosamente una propuesta ni se relaja la validación para aceptar acciones.

## Prueba real después del cambio

Se forzó la pregunta de hora a pasar por el **motor remoto de texto**, evitando deliberadamente el atajo de reloj local para esta comprobación. Se usaron varios temas y sesiones distintas:

1. Consulta remota correcta: **1,980 s**, una petición HTTP.
2. Pregunta informativa distinta: detenida por admisión en **0,0014 s**, sin otro HTTP; espera estimada **11,98 s**.
3. Orden compuesta en otra sesión: también detenida localmente, sin otro HTTP.
4. Después de la espera, una consulta independiente respondió en **1,037 s**; contador total **dos HTTP**, ambos 200, sin resultados de herramientas.

La espera de esa secuencia fue parte de un experimento de desarrollo fijado expresamente, no un reintento automático de producción. El resultado demuestra prevención y recuperación en ese escenario, **no que cualquier llamada futura a una API externa vaya a funcionar**.

`scripts/diagnose_next_reliability.py` permite repetir casos sintéticos o una ráfaga acotada con permisos explícitos. El diagnóstico fuerza los casos a pasar por el motor textual y no abre micrófono, reproduce audio ni ejecuta herramientas. Ejemplo con Jarvis sin realizar otras consultas simultáneas:

```powershell
.\.venv\Scripts\python.exe scripts\diagnose_next_reliability.py --case burst --tokens 2048 --check-recovery --allow-remote --free-tier --output build\reliability-check.json
```

Este comando consume cuota real y tiene un máximo acotado de solicitudes; no debe confundirse con una prueba offline. `--check-recovery` habilita expresamente una comprobación independiente después de una espera de hasta 45 s. Los informes son numéricos y no contienen inventario personal ni texto generado.

## Verificación y límites restantes

Pasaron **736 pruebas headless**, con cinco de modelos/nativo/GUI excluidas, y las comprobaciones de límites de política. Se cubren saldo insuficiente para distintos contextos, `Retry-After`, ámbitos minuto/día, cambios de sesión, conservación del presupuesto al recrear trabajador, recuperación, rechazo de metadatos arbitrarios y propagación segura de causas. Las esperas de cuota y los máximos configurados ya no se mezclan con tiempos de procesamiento observados en `voice_latency`.

Las cabeceras pueden faltar, el saldo puede cambiar por otros clientes y el modelo puede devolver respuestas inválidas. La validación sigue cerrando esas propuestas sin ejecutarlas. Queda pendiente reproducir el rechazo histórico exacto si vuelve a ocurrir; el diagnóstico nuevo permitirá distinguir su estructura sin guardar contenido privado. No se promete fiabilidad absoluta ni se da por terminada la Fase 3.2. Las herramientas permanecen simuladas y la cancelación física pendiente de George no se considera completada por estas pruebas.

Fuentes: [límites y cabeceras de Groq](https://console.groq.com/docs/rate-limits), [razonamiento](https://console.groq.com/docs/reasoning) y [salidas estructuradas](https://console.groq.com/docs/structured-outputs). La caché automática del proveedor no es una garantía de admisión y no se usa para prometer capacidad adicional.
