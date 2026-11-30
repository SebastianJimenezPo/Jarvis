# JARVIS NEXT — NUEVA ARQUITECTURA Y PLAN DE DESARROLLO

## 1. Nueva dirección del proyecto

Vamos a modificar la estrategia de Jarvis Next.

El objetivo ya no es desarrollar principalmente un sistema de interpretación textual, ni continuar perfeccionando indefinidamente simulaciones. Quiero convertir Jarvis en un asistente de voz residente para Windows, capaz de comprender instrucciones naturales y **realizar acciones reales en el computador**, con una voz agradable, natural y tiempos de respuesta bajos.

Mi uso probablemente será ocasional, por lo que prefiero aprovechar APIs gratuitas antes que mantener modelos grandes funcionando localmente.

Sin embargo, **no existe una prohibición de utilizar modelos locales**. Si un modelo pequeño aporta velocidad, precisión, privacidad o eficiencia, podemos conservarlo.

La prioridad, en este orden, es:

1. Comprender correctamente lo que digo.
2. Ejecutar las acciones solicitadas de forma fiable y segura.
3. Responder con una voz natural y agradable.
4. Minimizar la latencia de la experiencia completa.
5. Consumir muy pocos recursos cuando está en reposo.
6. Mantener el proyecto sencillo, modular y fácil de ampliar.

Principio fundamental:

**Jarvis debe consumir recursos para realizar tareas, no simplemente para permanecer disponible.**

No quiero convertirlo en un sistema de agentes autónomos complejo. Quiero un asistente personal rápido, eficiente y flexible.

## 2. Punto de partida

Trabaja sobre la rama `phase-3-2-jarvis-next`.

El último punto revisado fue el commit `70be8c3`, con aproximadamente 599 pruebas locales aprobadas y CI satisfactorio.

Antes de modificar el proyecto, comprueba el HEAD real, los commits posteriores, el estado del árbol de trabajo y los informes existentes. No asumas que el commit mencionado sigue siendo el último.

Actualmente ya tenemos:

- Núcleo residente y bandeja de Windows.
- Inicio automático.
- Activación Rustpotter.
- Captura y sesiones de voz.
- Silero VAD.
- Moonshine y otras opciones STT locales.
- Piper TTS.
- Jarvis Next con Groq conectado.
- GPT-OSS 120B Medium como candidato de comprensión.
- Contratos de decisiones.
- Gestión de planes, revisiones y cancelaciones.
- Preguntas pendientes y confirmaciones en simulación.
- Registro limitado de herramientas.
- Integración experimental de Next con la voz.

Los últimos informes muestran una buena evaluación textual interna, pero importantes problemas de reconocimiento en la integración sintética de voz, además de demoras de carga de Piper.

**No reconstruyas innecesariamente el núcleo residente ni la arquitectura principal de Jarvis Next.**

Preserva un punto de restauración antes de introducir cambios significativos.

## 3. Arquitectura objetivo

Quiero una arquitectura aproximadamente así:

**Rustpotter local → captura/VAD local → STT seleccionado → Groq GPT-OSS 120B → gestor de contexto y seguridad → herramientas Windows → verificación → TTS natural → regreso al reposo.**

Las responsabilidades serán:

### A. Activación local

Conservar Rustpotter inicialmente.

Debe escuchar la palabra «Jarvis» con consumo mínimo, sin conexión continua a internet.

La activación debe seguir funcionando con el sistema de bandeja, pausa/reanudación, inicio automático y recuperación tras suspensión.

No cambies mis referencias de activación ni el micrófono configurado sin necesidad demostrada.

### B. Captura y detección de voz

Conservar inicialmente Silero VAD.

No quiero enviar audio constantemente a internet.

La captura remota debe comenzar solamente después de la activación, y las peticiones deben contener únicamente el audio necesario para interpretar la orden.

Evalúa la duración del silencio final. Actualmente se utilizan aproximadamente 1.200 ms, que podrían influir en la sensación de lentitud.

No reduzcas ese tiempo arbitrariamente si provoca cortes durante pausas naturales.

### C. Reconocimiento de voz

Esta será una de las primeras partes que debemos mejorar.

Implementa un adaptador STT intercambiable y compara:

- Groq Whisper Large V3 Turbo como primera alternativa remota.
- Whisper Large V3 remoto, si resulta útil.
- Moonshine local como referencia.
- Otras alternativas eficientes únicamente cuando exista una razón técnica para evaluarlas.

No ejecutes varios reconocedores permanentemente ni realices transcripciones duplicadas por defecto.

Selecciona el motor principal según pruebas con español natural, especialmente:

- Steam, Spotify, Discord y Chrome.
- Órdenes cortas.
- Nombres propios.
- Negaciones.
- Números.
- Confirmaciones como «sí», «no» y «cancela».
- Frases coloquiales.
- Correcciones de una sola palabra.

Distingue precisión de transcripción, tiempo hasta disponer del texto y consumo.

Si Groq ofrece resultados considerablemente mejores sin demasiada latencia, prefiero adoptarlo y retirar Moonshine del funcionamiento habitual.

Si el reconocimiento local resulta más rápido y suficientemente preciso, podemos conservarlo.

No quiero elegir una opción únicamente porque es local o remota.

### D. Comprensión mediante Groq

Conservar inicialmente:

`openai/gpt-oss-120b`

con razonamiento `medium` como candidato principal, por sus resultados observados.

La API debe encargarse de:

- Comprender instrucciones naturales.
- Resolver referencias contextuales.
- Identificar intenciones.
- Seleccionar herramientas registradas.
- Proponer parámetros.
- Distinguir acciones inmediatas, futuras, negadas e hipotéticas.
- Comprender correcciones, adiciones y excepciones.
- Interpretar instrucciones que incluyen varias acciones.

No debe ejecutar código directamente.

No habilites Ollama, Qwen ni E5 por defecto. Su permanencia como dependencias opcionales debe estar justificada por pruebas.

Conserva una ruta local pequeña para comandos inequívocos, cancelaciones prioritarias y determinadas respuestas contextuales.

No reconstruyas otra gran cadena de expresiones regulares, embeddings y clasificadores.

La API debe utilizarse bajo demanda y no durante el reposo.

### E. Gestor local

El gestor debe recibir las decisiones estructuradas y determinar qué está permitido hacer.

Debe encargarse de:

- Contexto operativo.
- Referentes actuales.
- Preguntas pendientes.
- Planes compuestos.
- Correcciones.
- Cancelaciones.
- Validación de herramientas.
- Autorización.
- Concurrencia.
- Respuestas tardías.
- Estados reales conocidos.
- Resultados de ejecución.

Una propuesta del modelo no constituye por sí sola permiso para ejecutar una acción.

Conserva y mejora los contratos, revisiones atómicas y mecanismos de seguridad existentes.

### F. Ejecutor de Windows

Esta será una prioridad nueva.

Jarvis debe evolucionar de proponer acciones simuladas a utilizar herramientas reales.

El ejecutor debe ser local, con un registro explícito de capacidades.

Utiliza APIs de Windows y mecanismos apropiados para cada aplicación.

No permitas que el modelo genere y ejecute comandos arbitrarios de PowerShell, CMD o Python.

El modelo seleccionará una herramienta conocida y aportará argumentos validados.

Cada herramienta deberá devolver un resultado estructurado, que distinga ejecución, error y verificación real.

### G. Voz de respuesta

Quiero sustituir Piper como voz principal.

La voz actual no me resulta natural ni agradable.

Evalúa primero **ElevenLabs Flash v2.5**, u otra alternativa actual que ofrezca mejores resultados en español.

Antes de seleccionar un proveedor, verifica documentación, acceso API, cuotas gratuitas, voces disponibles y condiciones vigentes.

No habilites servicios pagos automáticamente.

Quiero una voz:

- Natural.
- Clara.
- Agradable.
- En español.
- Sin entonación excesivamente robótica.
- Con pronunciación correcta de nombres de aplicaciones.
- Rápida al empezar a reproducirse.
- Consistente entre respuestas.

Prepara varias muestras cortas para que pueda elegir la voz que prefiero.

El sistema TTS debe ser intercambiable, pero no construyas una infraestructura innecesariamente compleja.

Piper puede conservarse temporalmente para comparación o respaldo opcional si aporta valor, pero no será la voz principal.

## 4. Cómo debe responder Jarvis

La naturalidad depende tanto del TTS como del contenido de la respuesta.

No quiero respuestas técnicas o excesivamente formales después de cada acción.

Ejemplos del comportamiento esperado:

**Usuario:** «Jarvis, abre Spotify».

**Jarvis:** «Listo».

**Usuario:** «Baja un poquito el volumen».

**Jarvis:** «Ahí está».

**Usuario:** «Otro poquito».

**Jarvis:** «Ya quedó».

**Usuario:** «Abre Steam y cierra Spotify».

**Jarvis:** «Listo, Steam está abierto y Spotify cerrado».

**Usuario:** «No, deja Spotify abierto».

**Jarvis:** Corrige únicamente la acción correspondiente o recupera el estado cuando sea posible.

Estas respuestas son objetivos de comportamiento, no afirmaciones de capacidades implementadas.

Jarvis solo puede afirmar que una acción ocurrió cuando su ejecutor haya recibido y, cuando sea posible, verificado el resultado.

No debe inventar estados.

### Estrategia de respuestas

Utiliza respuestas locales breves para resultados comunes:

- «Listo».
- «Ya está».
- «Hecho».
- «Ahí quedó».
- «¿Cuál aplicación?».
- «No te entendí bien».
- «No pude hacerlo».

Permite variaciones controladas para evitar repeticiones excesivas.

No quiero realizar una segunda llamada al LLM únicamente para redactar «Listo».

Para respuestas frecuentes, evalúa generar previamente pequeños archivos de audio con la voz seleccionada y almacenarlos localmente.

Eso permitirá reproducir confirmaciones comunes sin gastar créditos TTS ni añadir latencia.

Los audios almacenados no deben afirmar éxito antes de conocer el resultado de la herramienta.

Las respuestas específicas o dinámicas se sintetizarán mediante la API de voz.

Evalúa streaming de audio si ofrece una mejora real en el tiempo hasta la primera reproducción, sin introducir complejidad excesiva.

## 5. Recursos y ciclo de vida

Mantén separadas las responsabilidades del residente y los trabajadores.

### En reposo

Solo deben permanecer activos los elementos estrictamente necesarios:

- Bandeja.
- Micrófono.
- Detector de activación.
- Supervisión mínima del sistema.

No deben mantenerse cargados modelos grandes de STT, LLM o TTS sin necesidad.

No debe haber solicitudes periódicas a Groq o ElevenLabs.

### Durante una interacción

Activa los recursos necesarios.

Utiliza conexiones reutilizables durante la sesión cuando ayuden a reducir latencia.

Mantén temporalmente los recursos útiles durante los turnos consecutivos, si sus beneficios justifican el consumo.

Al finalizar, libera los trabajadores innecesarios y regresa al reposo.

### Videojuegos

Evita consumir recursos significativos durante juegos.

No utilices GPU para inferencia local de forma predeterminada si puede afectar el rendimiento.

No implementes mecanismos complejos para detectar videojuegos hasta que exista una necesidad demostrada.

La prioridad es mantener un residente ligero y utilizar la nube para el procesamiento pesado.

## 6. Herramientas reales de Windows

Quiero que Jarvis pueda comenzar a realizar acciones útiles.

Desarrolla estas capacidades progresivamente:

### Primera prioridad: audio

- Consultar volumen actual.
- Establecer volumen absoluto.
- Aumentar o disminuir volumen.
- Silenciar.
- Quitar silencio.
- Verificar el resultado.

### Segunda prioridad: multimedia

- Reproducir.
- Pausar.
- Continuar.
- Siguiente canción.
- Canción anterior.
- Consultar sesión multimedia activa cuando sea posible.

### Tercera prioridad: aplicaciones

- Abrir aplicaciones registradas.
- Enfocar ventanas.
- Minimizar ventanas.
- Consultar si una aplicación está abierta.
- Cerrar aplicaciones de manera segura cuando corresponda.

No fuerces cierres que puedan ocasionar pérdida de información.

No permitas rutas de ejecutables arbitrarias sugeridas por el modelo.

### Cuarta prioridad: escenas y dispositivos

Posteriormente:

- Modo jugar.
- Modo estudiar.
- Modo película.
- Luces.
- Dispositivos inteligentes.
- Alias de aplicaciones.
- Rutinas definidas por mí.

No implementes todas estas capacidades simultáneamente.

Comienza con una experiencia completa de control de volumen, porque es fácil de observar y generalmente reversible.

**Desarrollar el adaptador real no implica habilitar su ejecución automáticamente.**

Primero verifica contratos, parámetros, permisos, cancelaciones y resultados con pruebas. Después prepara un modo experimental para que pueda aprobar explícitamente la activación de esa herramienta concreta.

No habilites por defecto acciones físicas de alto riesgo.

## 7. Gestión de contexto y acciones consecutivas

Jarvis debe comprender instrucciones encadenadas sin necesitar que repita nombres y parámetros constantemente.

Ejemplo:

«Abre Spotify».

«Bájale un poquito».

«Otro poquito».

«Ahora pausa».

La implementación debe conservar el referente operativo correcto y consultar el estado real cuando sea necesario.

Separa:

- Planes pendientes.
- Acciones ejecutadas.
- Estados verificados.
- Referentes activos.
- Preguntas pendientes.
- Preferencias.

No confundas un plan simulado con el estado real del computador.

Cuando el usuario corrige una solicitud, modifica únicamente lo indicado.

Una acción ejecutada y una acción todavía pendiente requieren tratamientos distintos.

La cancelación de una acción pendiente no debe confundirse con deshacer una operación ya realizada.

Mantén las protecciones frente a solicitudes futuras, negaciones, citas, hipótesis y respuestas obsoletas.

## 8. Estrategia de API y gratuidad

Mi uso será ocasional.

Por eso prefiero utilizar niveles gratuitos, siempre que ofrezcan suficiente calidad y rendimiento.

Requisitos:

- No habilitar facturación automáticamente.
- No agregar métodos de pago.
- No comprar créditos.
- No cambiar a un proveedor pago sin autorización.
- No asumir cuotas gratuitas fijas sin verificar documentación vigente.
- Manejar límites de solicitudes y créditos.
- Evitar reintentos innecesarios.
- Evitar solicitudes duplicadas.
- Informar claramente cuando un servicio no esté disponible.

Groq ya está conectado mediante Windows Credential Manager.

Reutiliza esa configuración.

Para proveedores adicionales, utiliza también almacenamiento seguro de Windows o variables de entorno apropiadas.

Nunca publiques claves en Git, logs o informes.

No envíes audio, archivos personales, capturas de pantalla ni información del sistema que no sea necesaria.

La transcripción remota debe ser una función configurable y conocida por el usuario.

## 9. Medición de latencia

Quiero evaluar la experiencia completa, no solamente el tiempo de Groq.

Mide:

- Activación.
- Captura.
- Detección del final de frase.
- Transcripción.
- Interpretación.
- Validación.
- Ejecución.
- Verificación.
- Síntesis.
- Inicio de reproducción.

Registra mediana y p95.

Compara:

- STT local frente a remoto.
- TTS actual frente a remoto.
- Primer turno frente a turnos preparados.
- Respuestas frecuentes almacenadas frente a TTS bajo demanda.
- Procesamiento local directo frente a Groq.

No sacrifiques comprensión por pequeñas mejoras artificiales de latencia.

Quiero que Jarvis se sienta rápido, no que un benchmark aislado muestre cifras pequeñas.

## 10. Nueva estrategia de desarrollo

No intentes implementar todo en una única intervención.

Desarrolla por bloques funcionales.

### Bloque A — Auditoría y arquitectura definitiva

- Inspeccionar el código actual.
- Preservar la referencia anterior.
- Identificar componentes reutilizables.
- Diseñar interfaces STT y TTS.
- Mantener Groq como inteligencia principal.
- Definir la integración con herramientas reales.
- Documentar los cambios.

### Bloque B — Reconocimiento de voz

- Integrar Groq Whisper.
- Preparar comparaciones reproducibles.
- Medir latencia y precisión.
- Preparar pruebas con mi voz.
- Elegir un motor principal provisional según evidencia.

### Bloque C — Voz natural

- Integrar ElevenLabs u otro candidato adecuado.
- Evaluar voces españolas.
- Preparar muestras para mi selección.
- Implementar confirmaciones breves.
- Evaluar caché de respuestas frecuentes.
- Medir la primera respuesta fría y las respuestas posteriores.

### Bloque D — Experiencia completa por voz

Conseguir una cadena funcional:

«Jarvis» → reconocer orden → Groq → decisión → herramienta simulada → respuesta natural.

Después integrar, de manera controlada, la primera herramienta real aprobada.

No necesitamos completar todos los posibles casos lingüísticos antes de comenzar a comprobar la experiencia práctica.

### Bloque E — Primera capacidad real

Implementar lectura y control de volumen, verificación de resultados y pruebas de seguridad.

Solicitar mi aprobación explícita antes de habilitar su ejecución física.

Después ampliar a multimedia y aplicaciones.

### Bloque F — Optimización y limpieza

- Medir consumo completo.
- Retirar del perfil principal componentes innecesarios.
- Simplificar dependencias.
- Verificar estabilidad.
- Comprobar funcionamiento con videojuegos.
- Adaptar inicio automático y configuración definitiva.
- Mantener reversibilidad y recuperación.

## 11. Criterios para aceptar el resultado

No quiero que el éxito se mida únicamente por la cantidad de pruebas.

Necesito demostrar que:

1. Jarvis se activa correctamente.
2. Reconoce bien mi voz.
3. Comprende órdenes naturales.
4. Mantiene el contexto durante instrucciones consecutivas.
5. Selecciona herramientas correctas.
6. Ejecuta acciones autorizadas.
7. Comprueba los resultados.
8. Responde mediante una voz natural.
9. Tiene baja latencia.
10. Regresa a un reposo de consumo mínimo.

Mantén pruebas automatizadas, CI y evaluaciones reservadas, pero concede especial importancia a pruebas completas con hardware real.

No presentes los resultados de audio sintético como equivalentes a pruebas con mi voz.

Cuando necesites una prueba física, prepara instrucciones cortas y concretas.

## 12. Restricciones

No quiero:

- Reconstruir innecesariamente las fases 1 y 2.
- Ejecutar Qwen, E5 y Groq simultáneamente.
- Mantener modelos grandes cargados en reposo.
- Utilizar varias APIs para interpretar la misma orden sin necesidad.
- Construir otro framework de agentes complejo.
- Usar el LLM para ejecutar comandos arbitrarios.
- Generar respuestas habladas demasiado largas.
- Conservar Piper como voz principal por obligación.
- Seleccionar un STT únicamente por resultados sintéticos.
- Ampliar indefinidamente las expresiones regulares.
- Convertir Jarvis en un chatbot genérico.
- Activar herramientas físicas sin validación y autorización.
- Consumir cuotas gratuitas innecesariamente.
- Reestructurar nuevamente componentes que ya funcionan bien.

Tienes libertad para eliminar, modificar o sustituir componentes cuando las mediciones lo justifiquen.

Prioriza las soluciones sencillas.

## 13. Entregables y forma de trabajo

Trabaja mediante commits pequeños y verificables.

Al finalizar cada bloque, informa:

- Qué cambió.
- Qué se conservó.
- Qué se eliminó.
- Qué pruebas pasaron.
- Qué falló.
- Qué recursos consume.
- Qué latencia obtuvo.
- Qué servicios externos utiliza.
- Qué cuotas o costos podrían existir.
- Qué debo probar personalmente.
- Qué conviene desarrollar después.

No declares completada una capacidad que todavía está simulada.

No inventes resultados de servicios remotos ni pruebas físicas.

Conserva los informes fallidos y sus limitaciones.

**La prioridad inmediata es construir y medir la nueva experiencia de voz, sin volver a reconstruir toda la inteligencia.**

Después concentraremos el desarrollo en que Jarvis pueda realizar acciones reales en Windows.

## OBJETIVO FINAL

Quiero poder encender mi computador y utilizarlo normalmente mientras Jarvis permanece en reposo.

Cuando diga:

«Jarvis, abre Spotify y baja un poquito la música».

El asistente debe comprenderme, ejecutar las acciones autorizadas mediante herramientas locales, comprobar sus resultados y responder naturalmente:

«Listo, ya está más bajito».

Después debe volver a reposo.

Si vuelvo a decir:

«Jarvis, otro poquito».

Debe comprender el contexto y ajustar nuevamente el volumen.

No quiero preocuparme por qué modelo está utilizando internamente.

Quiero que funcione rápido, entienda bien y no consuma recursos innecesariamente.

**Esta es la nueva dirección oficial de Jarvis Next: arquitectura híbrida eficiente, inteligencia remota, voz natural y ejecución local segura.**

Comienza auditando el estado actual e implementa el Bloque A y la base del Bloque B. Continúa con los cambios y pruebas que puedas completar, sin limitarte a entregar únicamente un plan.