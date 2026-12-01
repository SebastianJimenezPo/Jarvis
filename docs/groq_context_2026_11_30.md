# Contexto de proyecto, computador y conversación para Groq

30 de noviembre de 2026. El usuario pidió dar a Groq el contexto necesario de la filosofía de Jarvis, de este computador y de los ámbitos de trabajo previstos. Referencia previa publicada: `next-context-pre-2026-11-30` → `8c9881a`.

## Qué recibe ahora

El bloque revisado de propósito vive en `jarvis/next/project_context.py`. Explica uso ocasional por voz en Windows, prioridades de comprensión/fiabilidad/naturalidad/latencia/reposo y el ámbito previsto: aplicaciones y ventanas, escritorio, archivos y búsquedas, música/audio, dispositivos y conectividad, ajustes e instalación, rendimiento/almacenamiento/energía, trabajo, desarrollo, automatización y diagnóstico. Permite comprender y explicar esos temas aunque todavía falten herramientas para ejecutarlos. La conexión de una capacidad futura no se deduce de ese documento.

El catálogo enviado en cada petición sigue siendo la autoridad sobre herramientas disponibles. Los planes permanecen simulados, las revisiones son locales y el modelo no ejecuta shell, Python, acciones físicas ni confirma sus propias propuestas. Software instalado, historial y texto no conceden permisos.

`ComputerContextSource` obtiene únicamente observaciones acotadas:

- Windows/versión, arquitectura, procesadores lógicos, modelo de CPU, RAM total y hasta cuatro modelos de adaptador gráfico.
- RAM disponible y capacidad/espacio libre del disco del sistema, como instantáneas de consulta, no monitorización continua.
- Hasta 40 nombres de aplicaciones de las entradas de desinstalación de Windows, priorizando aplicaciones habituales de trabajo. El inventario se marca expresamente **parcial**, sin afirmar que contiene programas portables o todos los instalados. Presencia no implica que estén abiertos ni que exista una herramienta para controlarlos.
- Fecha/hora local con offset y zona expresada como `UTC±HH:MM`, actualizadas al construir la petición. La etiqueta UTC evita traducir ambiguamente nombres regionales de Windows.

No enumera documentos, carpetas personales, ventanas, historial del navegador, portapapeles, procesos abiertos, variables de entorno ni credenciales. No transmite rutas, usuario/hostname, IP, números de serie o grabaciones. Se omiten metadatos con aspecto de ruta, correo o secreto. La información se mantiene en RAM; no se escribe un inventario personal en Git ni en registros.

Los datos estáticos se recogen de forma perezosa una vez por instancia del proveedor; reloj y recursos se actualizan al consultar. No hay consultas de nube ni sondeos nuevos en reposo. Una medida local de recogida inicial tardó **0,054 s**, con 40 nombres de aplicaciones y dos adaptadores gráficos; es una observación, no un percentil ni una medición nueva del consumo residente completo.

## Contexto entre turnos y respuesta

Groq recibe hasta cuatro intercambios recientes de la sesión, con un máximo de 600 caracteres por intervención del usuario y del asistente y una marca de truncamiento. Incluye intención/parámetro/candidatos de la pregunta pendiente y un referente actual. No se envían IDs internos de sesión/turno. El plan operativo y su revisión siguen separados de ese historial. Se vacía al cancelar, cerrar o comenzar otra sesión; no hay memoria conversacional persistente ni garantía de continuidad después de terminar la sesión.

Se corrigió el bloqueo de respuestas cortas cuando hay una pregunta pendiente: con un proveedor semántico, una nueva petición se remite al modelo junto con esa pregunta. Los candidatos inequívocos y las cancelaciones prioritarias conservan su ruta local. Un pronombre inequívocamente ambiguo no selecciona una app al azar. El comportamiento offline conserva sus aclaraciones locales y no abre conexión.

Una sola llamada estructurada puede devolver ahora `reply` (hasta 600 caracteres) para `conversation`, `unsupported` o `clarify`. Esto permite responder consultas del sistema y explicar una capacidad ausente de manera natural. El texto va fuera del contrato de acciones: no añade herramientas, resultados ni permisos. Si se intenta adjuntar una respuesta libre a una operación de acción, se rechaza. Las confirmaciones y resultados de acciones siguen redactándose localmente, con las barreras de validación/presentación vigentes. La redacción informativa es generada por el modelo y requiere evaluación de precisión: no convierte todas las afirmaciones en observaciones verificadas.

## Comprobación realizada

Pasaron **707 pruebas headless**, con cinco de modelos/nativo/GUI excluidas. Se añadieron quince pruebas: cambio de tema desde la pregunta de aplicaciones, ventana de historial y limpieza, metadatos permitidos, minimización del payload, ausencia de datos conversacionales en diagnósticos y rechazo de herramientas/respuestas de acción no autorizadas. CI incluye el conjunto nuevo en el perfil sin modelos locales.

La comprobación adicional de límites de política cubrió 49 combinaciones de respuestas forzadas: cero resultados de herramientas sin revisión y cero mutaciones de estado. Se conservó la posibilidad de ofrecer 21 borradores revisables. Estos casos comprueban las barreras de la implementación, no la precisión general del modelo.

Hubo cuatro consultas de desarrollo reales a Groq 120B Medium, sin reintentos ni otras llamadas de interpretación por turno:

| Consulta controlada | Resultado | Interpretación | Tokens entrada/salida |
|---|---|---:|---:|
| «qué hora es», después de «Abre una aplicación» | `conversation`, respondió la hora en vez de pedir otra aplicación | 1,528 s | 3601 / 338 |
| «Cierra Steam», después de la misma pregunta pendiente | `unsupported`, explicó que cerrar no está habilitado | 1,393 s | 3632 / 307 |
| «¿Por qué no puedes hacerlo?», a continuación del cierre | `conversation`, explicó la limitación usando el contexto enviado | 1,572 s | 3654 / 443 |
| «Necesito que abras Steam y pongas el volumen al treinta por ciento» | `create_plan`, borrador con apertura y ajuste de volumen retenido para revisión | 2,261 s | 3605 / 518 |

No hubo error en las cuatro consultas. Las tres primeras no produjeron acciones ni propuestas; la cuarta produjo únicamente un borrador con `applications.open` y `system_audio.set_volume`, sin resultados de herramientas ni ejecución física. La primera consulta se realizó antes de normalizar la etiqueta regional a offset UTC; se comprobó la respuesta de hora, no una nueva evaluación geográfica. La respuesta al seguimiento fue genérica; esta muestra no demuestra resolución perfecta de todos los referentes. Son ejemplos de desarrollo conocidos, no un conjunto reservado, evaluación de voz física ni latencia hasta oír la respuesta. No se enviaron audios ni texto personal para estas consultas y no se sintetizaron respuestas nuevas en ElevenLabs. El contexto adicional consume tokens de la cuota Free: estos valores no equivalen a una garantía de saldo o capacidad para mantener conversaciones ilimitadas.

La implementación `c8a8082` pasó los dos trabajos de CI (`headless-windows` y `next-offline`). Jarvis se reinició con el lanzador de George para cargar esta versión; la aceptación hablada de estas nuevas capacidades corresponde a la siguiente prueba del usuario.

## Qué queda pendiente

Se debe probar hablando el cambio de tema, una pregunta sobre el equipo y un seguimiento. La precisión general, respuestas naturales más variadas y continuidad de contexto necesitan evaluación adicional. El catálogo de acciones y la ejecución física no se ampliaron. La cancelación física de George sigue pendiente; no se declara completado el Bloque C ni la Fase 3.2.
