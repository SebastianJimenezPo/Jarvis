# Auditoría de Jarvis Next del 17 de diciembre de 2026

La rama `phase-3-2-jarvis-next` partía de `436f857`. Se conservó y verificó ese punto en GitHub como `next-audit-pre-2026-12-17`. La rama y etiqueta de restauración de la Fase 3.1 siguen en `5337b86`. La referencia previa a la nube de voz sigue en `70be8c3`.

## El perfil que abría Windows

Los últimos 23 arranques del registro local anteriores a esta intervención usaron Legacy. En 20 de ellos la comprobación de arranque de Ollama superó su plazo. La tarea de inicio llamaba a `run_resident.pyw` sin seleccionar Next. Esto explica por qué un reinicio podía recuperar Piper y el intérprete anterior. Los plazos de Ollama pertenecen a Legacy y esta evidencia no determina la causa de un rechazo histórico de Groq.

Con autorización del usuario se guardó una copia de la tarea en la carpeta local de copias de JarvisCore y se cambió únicamente su acción. Ahora ejecuta `scripts/start_next_george.pyw` al iniciar sesión, con el mismo usuario y privilegios limitados. La tarea abrió Next dos veces desde el Programador de tareas. En ambas se verificaron el inicio, el audio listo y el estado `DORMANT`. La segunda ejecución cargó la corrección final de cancelación. Se cerró el proceso de Ollama que había quedado del residente anterior tras comprobar su ruta, origen y falta de clientes y modelos activos.

El [instalador](../scripts/install_startup.ps1) mantiene Legacy por defecto. El perfil NextGeorge exige permisos separados de texto, audio y síntesis y confirmación de cuenta gratuita. Se probaron las dos configuraciones con `-ValidateOnly` y se rechazaron cinco combinaciones incompletas. El [README](../README.md) contiene los comandos para seleccionar o revertir el perfil. Restaurar código por Git no restaura la tarea de Windows.

## Fallos reproducidos y cambios

| Prioridad | Evidencia | Cambio |
|---|---|---|
| Privacidad del micrófono | El remuestreador SOXR conservaba parte de la señal de prueba al pasar de activación a captura. Un recorte solo después de convertir podía incluir muestras anteriores. | Se limpia el filtro al entrar y salir, se corta el bloque a la frecuencia original y se descuenta el retardo de conversión. Se utiliza el reloj de entrada del dispositivo si está disponible. |
| Órdenes incompletas | Una orden sintética que alcanzaba el límite de duración se enviaba a transcripción y después a interpretación. Podía faltar una negación final. | En Next se descarta antes de finalizar el reconocimiento, se cierra la sesión, se invalida la revisión y se avisa desde la bandeja. El silencio de 1200 ms sigue igual. |
| Fidelidad de la confirmación | Al pedir el volumen tras hablar de Steam se podía ofrecer abrir Steam. Quitar el silencio se describía como silenciar. Se repetían pasos sin cambios. | El resumen usa la operación, sus parámetros y las acciones afectadas. Las retiradas identifican lo que se descarta. Una consulta simulada conserva el plan e informa de que el valor físico es desconocido. |
| Contexto | Después de rechazar Discord, «abre esa» podía apuntar a la propuesta rechazada. «Sí?» podía aprobar una revisión. | Solo los cambios aceptados crean referentes locales. Las preguntas y las citas reconocibles no confirman. Cuando falta el referente, Jarvis pide la aplicación. |
| Cancelación | Una señal de parada ya activa podía dejar pasar una llamada al proveedor o una simulación. Al cancelar durante la voz, el resultado podía ser un error o una espera de seguimiento. | El proveedor y el gestor comprueban vigencia antes de enviar, simular y actualizar el plan. En Next, **Cancelar respuesta** termina la sesión, descarta el borrador y requiere nueva activación. Decir «cancela» sigue siendo una orden conversacional. |
| Respuestas de red | En cuatro pruebas, el cliente aceptaba cuerpos truncados con JSON aún válido o un número par de bytes de audio. | Se rechazan respuestas con bytes pendientes según la longitud HTTP. Se cierra la conexión. Un fragmento reproducido antes del corte no habilita la confirmación ni se publica como caché completa. |
| Datos sensibles | Con una clave ficticia, una entrada rechazada podía incorporarse al historial truncado. El texto devuelto por un proveedor de prueba también podía repetirla. | Los errores y el eco diagnóstico quedan fuera del historial. Se comprueba la clave configurada de Groq en los campos decodificados de entrada y salida. El bloqueo local se distingue de una caída de red. |
| Cuotas | Una petición grande bloqueada por estimación imponía su espera a otra pequeña. Un cuerpo de error interrumpido podía hacer perder la espera del servidor. | Se recalcula el coste para cada solicitud. La espera indicada por el servidor se aplica al recibir las cabeceras. Se descartan estimaciones incompletas al restaurar el trabajador. |

La bandeja identifica el perfil, reconocedor y voz. Indica cuándo la prueba de voz usa cuota y comunica fallos de transcripción o síntesis mediante textos fijos. Cambiar temporalmente el reconocedor en Next conserva el archivo de preferencias de Legacy y permite volver al motor remoto autorizado al iniciar.

## Validación y límites

- Pasaron **803 pruebas locales**. Se ejecutaron por separado 798 pruebas sin interfaz ni modelos, dos de Windows con Qt y tres con detector nativo o modelo local. Las 418 pruebas de la selección Next son un subconjunto. También se compiló el código Python.
- En 49 combinaciones forzadas de política se obtuvieron cero resultados de herramientas sin revisión y cero mutaciones de estado. En 21 se seguía ofreciendo un borrador. Un borrador puede tener errores semánticos y no equivale a autorización.
- Se usaron señales sintéticas a 16, 44,1 y 48 kHz, colas atrasadas y bloques que cruzan la activación. Sin un reloj de entrada válido se estima la frontera a partir de la entrega del bloque. No hay evidencia de una transmisión personal previa ni una medición acústica nueva. La distinción de preguntas y citas depende de la puntuación que entregue el reconocedor.
- La comprobación HTTP usó el lector real de Python con tráfico en memoria. Hubo pruebas de respuestas completas, truncadas y segmentadas. No se enviaron grabaciones ni se generaron solicitudes de prueba a Groq o ElevenLabs. No se midió latencia de extremo a extremo en esta auditoría. Las [mediciones anteriores](george_voice_validation_2026_11_30.md) son históricas.
- En reposo se midió el árbol del proceso cada segundo, con el micrófono y Rustpotter activos. En la primera ventana de 30,42 s se obtuvo 0,517 % de CPU media y 71,95–89,41 MiB de RSS sumada. Tras recargar los últimos cambios, en 30,44 s se obtuvo **0,661 % de CPU media**, 1,153 % de máximo por muestra y **88,07–90,20 MiB de RSS sumada**. El cálculo divide tiempo de CPU entre tiempo transcurrido y 16 procesadores lógicos. RSS puede contar páginas compartidas dos veces. En ambas ventanas el árbol fue estable, sin trabajador de voz ni Ollama. Estas muestras cortas no miden fugas, FPS o rendimiento durante juegos.
- Se mantienen Rustpotter, Silero, la referencia personal, el dispositivo y el tiempo de silencio. Solo las órdenes tras la activación usan Whisper remoto. Groq recibe el texto y el contexto limitado cuando se necesita interpretación. ElevenLabs recibe la respuesta por sintetizar cuando no hay caché. Las cuotas externas siguen aplicando. No se habilitó facturación, otro proveedor ni ejecución física de acciones.

## Siguiente comprobación

1. Con George respondiendo, pulsa **Cancelar respuesta** en la bandeja. Debe cortarse la voz y volver a reposo. Tras unos segundos, llama otra vez a Jarvis.
2. Di «abre Steam», luego «dime el volumen». Debe hablar del volumen sin atribuirse una lectura real. Rechaza una propuesta y comprueba que «abre esa» conserva solo una referencia aceptada o pide aclaración.
3. Tras el próximo inicio de sesión, comprueba en la bandeja que aparezcan Next, Groq Whisper y George. La ejecución manual de la tarea no sustituye esta prueba.

Después conviene medir con voz real activaciones, palabras cortas, correcciones, cambios de tema y latencias de primera respuesta y turnos consecutivos. Con esa evidencia se podrá evaluar reducir el peso del contexto enviado a Groq sin perder comprensión. El siguiente paso hacia acciones reales será validar lectura, cambio y verificación de volumen con un adaptador aislado. Su activación física requiere aprobación específica. La Fase 3.2 sigue abierta.
