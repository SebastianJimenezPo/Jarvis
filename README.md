# JARVIS — voz híbrida y ejecución local segura (en desarrollo)

Repositorio público: [SebastianJimenezPo/Jarvis](https://github.com/SebastianJimenezPo/Jarvis). Rama de desarrollo: `phase-3-2-jarvis-next`. Cada cambio terminado se comprueba, confirma y publica; la base `phase-3-intelligence` se conserva.

**Estado al 17 de diciembre de 2026.** El perfil de uso seleccionado es Jarvis Next con activación local, Whisper Turbo para transcripción, Groq 120B Medium bajo demanda y George de ElevenLabs para las respuestas. El inicio automático de este equipo ya usa ese perfil. La instalación general conserva la opción local por defecto. [Auditoría, mediciones y límites](docs/auditoria_next_2026_12_17.md). Las herramientas siguen simuladas y la Fase 3.2 continúa abierta.

La [dirección del proyecto](docs/jarvis_next_direction_2026_11_30.md) y la [arquitectura híbrida](docs/hybrid_voice_architecture.md) explican el diseño. Consulta la [base del reconocimiento](docs/hybrid_voice_delivery_2026_11_30.md) y la [guía de voz](docs/elevenlabs_voice_setup.md) para ver los permisos independientes de transcripción, interpretación y síntesis. Hay caché local de frases fijas. No se habilitaron pagos.

Para la prueba humana de STT remoto, consulta la [guía breve](docs/groq_stt_first_test.md). La comparación sintética inicial no justifica cambiar el motor habitual (Moonshine 0/8, Turbo 1/8 transcripciones exactas). Se conservaron los fallos y no se subió audio personal.

**Validación posterior con George:** el usuario confirmó funcionamiento básico. Se observaron respuestas con caché y sin caché, regreso a reposo y unos 106 MiB de RSS total en una muestra de 30 s; falta la cancelación física. [Resultados, límites y siguiente prueba](docs/george_voice_validation_2026_11_30.md). La Fase 3.2 continúa abierta.

**Contexto de Groq ampliado:** propósito y ámbitos de Jarvis, observaciones acotadas del computador, reloj local, pregunta pendiente y cuatro intercambios de la sesión. Una consulta nueva ya puede cambiar el tema de aplicaciones; Groq puede redactar respuestas informativas y explicar capacidades ausentes en la misma llamada estructurada. [Datos enviados, pruebas y límites](docs/groq_context_2026_11_30.md). Las acciones siguen simuladas y no se añadió acceso a archivos personales.

**Corrección posterior de hora/cuota/voz:** la pregunta inequívoca de hora consulta el reloj sin usar el intérprete; los mensajes distinguen cuota, conexión y demora. Se corrigió un plazo de descarga que también contaba la reproducción de voz. [Incidente, causas comprobadas y pruebas](docs/hour_quota_voice_incident_2026_11_30.md).

**Control general del intérprete:** se reprodujo el límite por tokens en una ráfaga de temas diferentes. Ahora se anticipa el margen usando las cabeceras de Groq, se respeta `Retry-After` y el control numérico permanece aunque cambie la sesión o el trabajador. El perfil de voz tiene 2048 tokens/8 s y diagnósticos que separan cuota, esquema, conexión y plazo. [Causas, pruebas reales y límites pendientes](docs/general_provider_reliability_2026_11_30.md).

**Jarvis Next — perfil experimental textual y de voz de Fase 3.2.** Base textual nueva en `jarvis.next`, con ruta directa mínima, proveedores offline/falso/Groq opcional, contratos estrictos y gestor central de planes simulados. La ruta offline no necesita E5, Ollama ni API key; Groq requiere credencial local y habilitación explícita. [Estado exacto y pruebas](docs/phase_3_2_stage_1.md), [arquitectura y límites](docs/jarvis_next_architecture.md).

```powershell
.\.venv\Scripts\python.exe -m jarvis.next "Abre Steam" "Volumen al 30%" "Olvida todo lo anterior"
```

Cada argumento es un turno de una sesión temporal. Todo sigue en simulación. Las peticiones complejas pueden usar Groq de forma optativa, con revisión de borradores simulados; su autorización automática sigue pendiente. Ver [etapa 2, pruebas y uso](docs/phase_3_2_stage_2.md), [etapa 3, evaluación y correcciones](docs/phase_3_2_stage_3.md), [etapa 4, alcance de la intención](docs/phase_3_2_stage_4.md), [etapa 5, coherencia de petición](docs/phase_3_2_stage_5.md) y [etapa 6, comparación de razonamiento](docs/phase_3_2_stage_6.md). No se inventan ejecuciones. **La Fase 3.2 no está terminada.**

El lanzador experimental `.\scripts\start_next.ps1` conserva Piper para comparaciones. La primera prueba sintética acertó 1/9 turnos en el perfil inicial. La [guía física original](docs/next_voice_quick_test.md) y el [informe de consolidación](docs/phase_3_2_voice_experimental.md) documentan esa referencia histórica. Legacy permanece disponible por separado. La referencia `5337b86` sigue intacta en `phase-3-1-hardening` y `phase-3-1-restore`.

**Versión 0.3.1 — estabilización para revisión, fase pendiente de aceptación.** Validador con evidencia del turno completo, contexto atómico, planes acotados, aclaraciones y recuperación STT conservadora. **Todas las acciones siguen siendo simuladas.** El [informe de Fase 3.1](docs/phase_3_1.md) contiene resultados, limitaciones y pruebas físicas pendientes; la evaluación distingue datos reservados de regresión y conserva los fallos.

Se mantiene el perfil de dos hilos por prioridad de consumo. Consulta la [comparación de rendimiento](docs/phase_3_1_performance.md), el [diagnóstico de voz](docs/phase_3_1_voice.md), la [auditoría](docs/phase_3_1_audit.md) y el [protocolo de evaluación](docs/evaluation/PROTOCOL.md). La recuperación alternativa está desactivada por defecto; micrófono, umbral y silencio aceptados se conservan.

Bases: Fase 1 `695c068`; Fase 2 `f6ac68a` en `phase-2-baseline`; Fase 3 `fed3f11`. Para volver a respuestas de Fase 2: `python -m jarvis --disable-intelligence` y reiniciar. Para activación de Fase 1: `python -m jarvis --disable-voice` y reiniciar.

La documentación siguiente describe la base y sus procedimientos de calibración/inicio.

La base residente utiliza micrófono único, Rustpotter, pausa, bandeja y recuperación. Conserva STT local español, Silero, Piper, varios turnos, cancelación y protección semidúplex contra eco. La interpretación de Fase 3 añade planes simulados y conversación; la ejecución real pertenece a una fase posterior.

La implementación es ejecutable, el auxiliar Rust está compilado y la referencia personal está calibrada en este equipo. Se comprobó activación con voz, pausa/reanudación, reinicio, suspensión y salida. La validación funcional básica está completada; quedan pruebas prolongadas y mediciones de precisión acústica. Sin referencia válida, la bandeja muestra `DEGRADED`.

## Empezar en este equipo

La bandeja de Windows muestra el perfil, el motor de reconocimiento y la voz. Solo debe abrirse una instancia. Si necesitas iniciar Next con George manualmente, cierra la instancia previa y ejecuta desde la carpeta del proyecto con las cuentas Free configuradas. Este lanzador autoriza enviar las órdenes de audio después de la activación a Groq, texto y contexto limitado a Groq y la respuesta a ElevenLabs.

```powershell
Start-Process -FilePath '.\.venv\Scripts\pythonw.exe' -ArgumentList '"scripts\start_next_george.pyw"' -WorkingDirectory (Get-Location).Path -WindowStyle Hidden
```

Para instalar el inicio automático en otro equipo que ya tenga las credenciales configuradas, valida la selección y registra la tarea solo si autorizas el uso remoto en cada inicio de sesión. El instalador sin opciones selecciona Legacy.

```powershell
.\scripts\install_startup.ps1 -Profile NextGeorge -AllowRemote -AllowAudioUpload -AllowRemoteTts -FreeTier -ValidateOnly
.\scripts\install_startup.ps1 -Profile NextGeorge -AllowRemote -AllowAudioUpload -AllowRemoteTts -FreeTier
```

### Perfil anterior y calibración opcional

Estos procedimientos son para la instalación inicial o una recalibración deliberada. El arranque habitual conserva la referencia existente.

```powershell
.\.venv\Scripts\python.exe -m jarvis --list-devices
.\.venv\Scripts\python.exe -m jarvis --calibrate-wakeword
.\.venv\Scripts\python.exe -m jarvis --debug
```

La calibración solicita escribir `GRABAR` y obtiene seis muestras explícitas. Después, para iniciar sin consola:

```powershell
Start-Process -FilePath '.\.venv\Scripts\pythonw.exe' -ArgumentList '"scripts\run_resident.pyw"' -WindowStyle Hidden
```

En la bandeja: estado, pausar, reanudar/reintentar, activación manual, diagnósticos, registros y salir. La activación manual solo funciona cuando los recursos están preparados en `DORMANT`. Pausar cierra el micrófono y el auxiliar.

Para volver al perfil Legacy en el siguiente inicio de sesión, o quitar el arranque automático:

```powershell
.\scripts\install_startup.ps1 -ValidateOnly
.\scripts\install_startup.ps1
# Para quitarlo:
.\scripts\uninstall_startup.ps1
```

## Verificación

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m jarvis --diagnostics
# Abre el micrófono real, no guarda audio; usa una referencia sintética temporal:
.\.venv\Scripts\python.exe scripts\benchmark.py --seconds 60
```

Los resultados actuales están en el [informe de Fase 3.1](docs/phase_3_1.md) y `docs/reports/`. CI ejecuta la selección headless; las pruebas con modelos, auxiliar nativo y bandeja se verifican localmente. Los conjuntos revisados y las pruebas sintéticas no demuestran precisión con lenguaje o voces nuevos.

## Documentación

- [Instalación reproducible](docs/installation.md)
- [Calibración y uso](docs/phase_1.md)
- [Arquitectura y protocolo](docs/architecture.md)
- [Configuración y recuperación](docs/configuration.md)
- [Solución de problemas](docs/troubleshooting.md)
- [Decisiones y dependencias](docs/decisions.md)
- [Visión](docs/vision.md) y [fases posteriores](docs/future_roadmap.md)
- [Documento original del usuario](docs/project_spec.md)

Datos modificables: `%LOCALAPPDATA%\JarvisCore`. Modelos, referencia acústica, configuración, registros y diagnósticos se guardan localmente. El audio capturado y contexto conversacional permanecen en RAM; los registros de texto están deshabilitados por defecto. La caché TTS solo admite frases fijas del programa. Legacy utiliza Ollama por loopback; Next puede utilizar Groq y ElevenLabs con permisos independientes. Las descargas requieren ejecutar el instalador explícitamente.
