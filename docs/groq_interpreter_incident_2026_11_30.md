# Petición inválida presentada como intérprete no disponible

30 de noviembre de 2026. El usuario informó que Jarvis respondió «el intérprete no está disponible» durante la prueba con George. No recuerda la frase anterior; las transcripciones están deshabilitadas y no se habilitaron para reconstruirla.

## Evidencia y límites

El evento del turno afectado registra ruta `provider`, `invalid_response`, etapa `http_response` y 2,109 s de interpretación. No registra timeout, autenticación ni cuota en ese turno. El adaptador anterior asignaba esa combinación a HTTP 400, aunque otras excepciones de preparación también podían acabar en esa categoría; al no conservar estado HTTP ni cuerpo del error, **no se puede demostrar retrospectivamente el rechazo concreto**. El turno remoto posterior terminó sin error en 1,443 s. No hay evidencia de indisponibilidad permanente del servicio.

Se realizó una única comprobación remota nueva con texto sintético fijo: «Arranca Steam, que voy a jugar». Groq GPT-OSS 120B Medium devolvió `create_plan` con revisión pendiente en 1,459 s, sin error ni ejecución física. No reproduce la petición original ni demuestra que el mismo fallo no vaya a repetirse. No se realizaron reintentos, síntesis, llamadas STT o cambios de facturación para esta comprobación.

## Cambio aplicado

Una respuesta inválida ahora se comunica como **«No pude interpretar esa petición. Repítela de forma más concreta.»**, tanto en el motor textual como en la conversación hablada. No se presenta como una caída general del intérprete.

Se incorporan dos etapas cerradas de diagnóstico: `http_bad_request` para HTTP 400 y `schema_rejected` únicamente cuando su envoltorio JSON declara exactamente `json_validate_failed`. El cliente lee como máximo 8193 bytes para detectar un envoltorio mayor de 8192, dentro del plazo existente. No guarda ni publica el cuerpo, `message`, `failed_generation`, código arbitrario o cabeceras del proveedor. Si no reconoce el código, conserva únicamente la categoría HTTP 400. Esto permite distinguir futuros casos sin registrar frases privadas.

Se mantienen modelo, razonamiento Medium, presupuesto de tokens, plazo de 4 s, esquema estricto, validación de evidencia, revisión y herramientas simuladas. No se aumentaron cuotas, repitieron automáticamente peticiones ni relajaron políticas para ocultar el fallo. La causa de la petición original sigue sin reproducirse.

## Verificación

Cinco regresiones nuevas comprueban clasificación acotada, privacidad, ausencia de acciones/revisión tras fallo y recuperación de una petición posterior y de órdenes locales. Pasaron 692 pruebas headless, con cinco de modelos/nativo/GUI excluidas, y compilación local.

Durante la primera ejecución completa se detectó una prueba STT existente que dependía de que Windows iniciara un hilo en menos de 10 ms: bajo carga caducó antes de enviar y no alcanzó la lectura que pretendía comprobar. Se sustituyó esa dependencia por un reloj aislado del módulo que avanza exactamente al leer la respuesta; no se cambió el plazo ni código de producción del STT. La ejecución completa posterior pasó.

La cancelación física con George sigue pendiente: este incidente no cuenta como prueba de que el control de bandeja haya cortado una respuesta real. El Bloque C y la Fase 3.2 permanecen abiertos.
