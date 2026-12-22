# Smart List · Plan de implementación del pulido de interfaz

**Diseño aprobado el 21 de diciembre de 2026. Plan aprobado. [Ejecución local de P0 y P1](validation/ui-polish-58-p0-p1.md), [P2](validation/ui-polish-58-p2.md), [P3](validation/ui-polish-58-p3.md), [P4](validation/ui-polish-58-p4.md), [P5](validation/ui-polish-58-p5.md), [P6](validation/ui-polish-58-p6.md), [P7](validation/ui-polish-58-p7.md), [P8](validation/ui-polish-58-p8.md) y [P9 con aceptación parcial en iPhone 16](validation/ui-polish-58-p9.md).** El resultado esperado es una lista compartida que permite añadir, revisar y comprar sin cambiar de pestaña. Una acción cotidiana no debe obligar a cerrar un aviso cuando el resultado ya se ve. Todo fallo que requiera intervención conserva el trabajo y ofrece una salida.

La [issue #58](https://github.com/JFrancoG/SmartShoppingList/issues/58) es el seguimiento operativo. Este documento y las [reglas detalladas por flujo](implementation-plan.md#pulido-de-smart-list--58) forman el plan. Si cambia una regla, actualizar también la [especificación](mvp-spec.md), el [sistema de diseño](design-system.md) o el [protocolo de accesibilidad](accessibility.md) en la entrega que la implemente. Los prototipos fijan el aspecto y la interacción. Sus datos, alturas de ejemplo y secuencias programadas no son lógica de producción.

### Referencias visuales para implementar

Capturas de los prototipos SwiftUI en iPhone 17, tamaño normal y datos de ejemplo. En Comprar y Ajustes prevalece la revisión final. En Editor y Revisar la referencia es el contenido de la hoja. La lista atenuada del fondo corresponde al paso anterior al último ajuste de cabecera.

| Pantalla | Claro | Oscuro | Qué comparar |
|---|---|---|---|
| Comprar | [Claro](assets/ui-polish-58/comprar-light.png) | [Oscuro](assets/ui-polish-58/comprar-dark.png) | Sin icono, separación de 16 pt, contador y barra |
| Editor | [Claro](assets/ui-polish-58/editor-light.png) | [Oscuro](assets/ui-polish-58/editor-dark.png) | Campos, etiquetas, cierre y confirmación |
| Revisar | [Claro](assets/ui-polish-58/revisar-light.png) | [Oscuro](assets/ui-polish-58/revisar-dark.png) | Tiendas sin icono, acción por producto y destino |
| Ajustes | [Claro](assets/ui-polish-58/ajustes-light.png) | [Oscuro](assets/ui-polish-58/ajustes-dark.png) | Nombre de grupo dentro de la segunda tarjeta |

## 1. Orden de ejecución

Cada fila es una unidad comprobable. Las entregas deben poder revisarse por separado. Mientras se sustituye la navegación, conservar una ruta funcional a todas las acciones. No retirar la entrada anterior hasta probar su sustituta. El orden permite avanzar en interfaz aunque una operación compartida necesite trabajo adicional.

| Unidad | Depende de | Trabajo y punto de entrada en iOS | Criterio para avanzar |
|---|---|---|---|
| P0 · Base y alcance | Diseño cerrado | Preservar el trabajo local, reconciliar la rama con la base vigente, revisar Invitaciones y decidir los contratos de §2. Inventariar avisos y medir peticiones de referencia junto a #49. | Registrar base, diferencias, datos de prueba, pruebas iniciales y decisiones de compatibilidad. Separar las operaciones que aún no son seguras. |
| P1 · Componentes | P0 | Colores semánticos, texto, tarjetas, filas, hojas, botones, barra, cápsulas, prioridad de mensajes, movimiento y respuesta háptica. Actualizar catálogo de idiomas y ejemplos SwiftUI. | Una galería reproducible muestra los componentes de §3 y §4 en las cuatro apariencias, con VoiceOver y texto ampliable. |
| P2 · Estado y entrada | P0, P1 | En SharedRootView y SharedShoppingViewModel separar navegación por ventana, datos de la cuenta y operaciones pendientes. Resolver inicio, enlaces, sesión y restauración. | Volver del segundo plano, de una invitación o de un atajo no abre dos hojas, pierde texto ni repite escrituras. |
| P3 · Comprar | P1, P2 | Sustituir TabView en SharedRootView. Componer SharedGroupView, SharedPurchaseSection, SharedPurchaseItemRow, StoreQueryView y barra común. Conectar las acciones existentes, incluido el acceso al borrador. | Crear grupo, elegir tienda, añadir a mano, escribir, dictar y seleccionar sin pestañas. Lista larga, vacía y de consulta accesibles. |
| P4 · Editor y tiendas | P3 | SharedItemEditorView, SharedStoreManagementView, selector y gestión de plazas. | Teclado, validación, colisión de nombres y permisos probados. Integrar intercambio solo tras resolver D2. |
| P5 · Entrada, revisión y persistencia | P2, P3 | Reutilizar AddItemsView, SpeechCaptureService, ShoppingDraftViewModel, DraftPersistence, SharedReviewView y SharedAdditionMessage. | Texto y voz combinables. Recuperar dos borradores y reanudar un envío interrumpido sin pérdidas ni duplicados. |
| P6 · Compra y colaboración | P3, P4, P5 | Selección, actualización, conflictos, eliminación, compra y recuperación en SharedShoppingViewModel, SharedOperationSection y SharedErrorMessage. | Dos miembros operan sobre los mismos productos, con selección y resultado correctos. Deshacer y motivos verificados sujetos a D1 y D3. |
| P7 · Cuenta y grupos | P2, P3, P5 | SharedSettingsView, SharedGroupManagementView, SharedGroupTransferSection, SharedInvitationsView, SharedPendingInvitationSection, SharedFreeGroupView y SharedAccountDeletionView. | Ensayar administrador, miembro, invitado y usuario sin acceso. Recuperación del borrador y baja verificable tras reinicio. |
| P8 · Premium e información | P1, P7 | SharedPremiumView, SharedPremiumViewModel, información legal, Safari integrado y web ES/EN. | Precios y estados verificables, sin compra duplicada. Tres documentos navegables y consistentes en ambos idiomas. |
| P9 · Integración y aceptación | P1–P8 | Matriz de §8, revisión comparativa, regresiones y evidencia en #58. | Cada criterio tiene resultado reproducible o una limitación explícita. Los pendientes funcionales no se dan por entregados. |

Implementar iPad, localización y accesibilidad dentro de cada unidad. P9 comprueba el conjunto. Los nombres de las vistas indican dónde empezar, sin obligar a mantener la estructura actual. La raíz iOS es `ios/SmartShoppingList/SmartShoppingList`, principalmente `Features/SharedShopping`, `Features/AddItems`, `Shared` y `Resources/Localization`.

### Primera entrega

1. Comparar `codex/issue-58-shopping-ui-polish` (base observada `8267437`) con `main` y `origin/main` (observadas en `fd4fed7`). Revisar los cambios de #59 antes de integrar. Conservar este plan y el trabajo independiente sin confirmar de `codex/invitations-sheet-polish`. Revisar sus diferencias de interfaz, cliente HTTP, cadenas y pruebas antes de reutilizarlas. No copiar la rama completa.
2. Capturar la interfaz actual y ejecutar las pruebas de referencia. Preparar datos aislados de Casa y Familia, Mercadona Centro y Día Norte, dos cuentas, 0/1/4/50/51 productos, nombres largos y cantidades opcionales. Para 51 pendientes usar una tienda con capacidad suficiente. Registrar número de refrescos y mensajes por acción.
3. Construir los componentes comunes y una primera sección navegable de Comprar con datos de prueba. Comparar en el mismo dispositivo el repositorio actual y la propuesta con 0 y 4 seleccionados, sin conexión y en vacío. Verificar que se siguen pudiendo abrir Ajustes, el editor y la revisión antes de retirar las pestañas.

## 2. Contratos y datos compartidos

La [API vigente](contracts/mvp-api.md) y las reglas de [pertenencias](contracts/group-memberships.md), [administración](contracts/group-administration.md), [cupos](contracts/store-quotas.md) y [suscripción](contracts/premium-subscriptions.md) conservan la autoridad sobre los datos. El encargo original de #58 excluye cambios de contrato, permisos y reglas de compra. La revisión ha identificado dependencias que deben resolverse explícitamente antes de habilitar determinadas acciones. Se puede preparar su interfaz con datos simulados.

| Decisión | Tratamiento técnico propuesto | Prueba decisiva |
|---|---|---|
| D1 · Deshacer | Para eliminación inmediata, evaluar una cancelación diferida, persistida y recuperable antes de enviar. Tras confirmar una cancelación o compra, la API actual no garantiza revertirla. Definir recuperación autorizada por ID, versión y operación, con historial, cupo y carreras, en una entrega de contrato si hace falta. | Interrumpir antes y después del envío. Deshacer no crea copias, no revive productos ajenos ni sobrescribe una compra posterior. Sin soporte seguro, mantener la confirmación existente y dejar documentada la brecha. |
| D2 · Intercambiar plazas | Archivar y restaurar, o archivar, crear y trasladar, necesitan un resultado conjunto verificable. Especificar atomicidad, permisos, versión, destino, historial e idempotencia. | Introducir un fallo entre pasos y una alta concurrente. Se completa el conjunto o se conserva el estado anterior. No encadenar mutaciones independientes como si fueran atómicas. |
| D3 · Motivos remotos | Confirmar qué devuelven las lecturas y conflictos. Una ausencia de una página de pendientes no prueba compra, eliminación, traslado ni pérdida de acceso. Resolver versión y estado con datos autorizados. | Agotar paginación, reconciliar por ID y versión y volver a consultar ante inconsistencia. Si falta evidencia, ofrecer actualizar sin atribuir una causa. No asumir sincronización en tiempo real. |
| D4 · Persistencia | Separar borradores por identidad, grupo y origen, y selección por identidad, grupo y tienda. Migrar el borrador anterior sin asignarlo por defecto a otra cuenta. Mantener por separado texto no interpretado, operaciones en vuelo y lotes confirmados. | Fallos de lectura, escritura, migración, reinicio y dos ventanas. No sobrescribir original inaccesible ni exponer datos tras cambiar de usuario. Resolver el borrador sin grupo y la desvinculación definitiva conforme a privacidad. |
| D5 · Envíos y límites | Distinguir 50 seleccionados por compra, 50 entradas por lote y capacidad de cada tienda. #59 eleva el plan gratuito a 50 pendientes por tienda, con 1 grupo y 3 tiendas activas. Premium contempla 5/10/100. Comprobar la versión efectiva del servidor y el plan de quien administra. | Un lote normal sigue siendo atómico. La división excepcional de altas requiere revisión previa, progreso y resultado por envío. Nunca fraccionar automáticamente una compra. |

Para una mutación idempotente de resultado desconocido, conservar cuenta, ruta, grupo, tienda, `operationId` y cuerpo íntegro antes de enviar. Repetir exactamente esa operación cuando corresponda. Para un conflicto terminal revisado, usar una nueva intención y una nueva clave. No repetir una escritura confirmada por un fallo de lectura posterior. Bloquear los cambios de grupo incompatibles mientras siga pendiente una mutación. Conservar las reglas específicas de acceso Apple, invitaciones, cierre de sesión y eliminación de cuenta. Un recibo pendiente no cambia de destino. No registrar en diagnósticos textos de compra, audio, enlaces privados ni credenciales.

## 3. Contrato visual definitivo

| Elemento | Decisión aprobada |
|---|---|
| Composición | Pantalla única. Grupo centrado con Ajustes a la izquierda y documento con contador y actualización a la derecha. Documento relleno solo si hay borrador. Selector sin icono de tienda, nombre, contador si hay pendientes y flecha. Separación de 16 pt desde cabecera y 24 pt hasta productos. |
| Geometría | Márgenes de referencia de 16 pt, separación de tarjetas de 24 pt, radio de 20 pt. Filas de compra de 52 pt y navegación de Ajustes de 64 pt como mínimos. Controles con zona táctil mínima de 44 × 44 pt. Separadores interiores solo entre filas de igual fondo. |
| Texto | Título centrado en title3 seminegrita con crecimiento hasta AX1 para las cabeceras acordadas. Secciones, tiendas y acciones en headline. Nombres de productos en body regular tanto en lista como en revisión. Cantidades, etiquetas y «Cuenta de Apple» en subheadline (15 pt de base). Valores editables en body medio. Contadores en subheadline seminegrita. Escalar con Dynamic Type. |
| Símbolos | SF Symbols de peso medio, contornos en reposo y rellenos en estados activos. Iconos secundarios gris verdoso. Micrófono en contorno, lápices discretos, marca de guardar en círculo sólido. Sin iconos repetidos de tienda en Comprar, Revisar ni barra lateral. En Ajustes conservar iconos verdes intermedios y ocultar los decorativos como conjunto cuando falte ancho. Mantener iniciales. |
| Hojas | Altura según contenido, ampliables y desplazables. Cierre con ×, cabecera visible, foco restaurado. Acciones en línea si caben y apiladas en caso contrario. Botones secundarios con contorno donde se ha acordado. Indicador dentro del botón durante la operación, sin doble envío. Hojas ⓘ con símbolos, títulos y explicación breve sin tarjetas anidadas. |
| Barra y avisos | Fondo libre tras los controles. Cápsula Liquid Glass agrupada, confirmación sólida, menú + más opaco (referencia de superficie al 52 %). Una cápsula centrada ajustada al contenido a 8 pt de la barra. Con teclado y espacio escaso, aviso integrado. Reservar desplazamiento inferior suficiente para alcanzar la última fila. |

### Colores para integrar en los assets

Separar el relleno de acción del acento de navegación. Mantener los colores anteriores cuando el cambio solo se aprobó para un uso concreto. La columna de contraste aumentado conserva la base existente salvo las variantes específicas aprobadas. Revalidar cada par sobre su superficie y el material renderizado.

| Uso | Claro | Oscuro | Claro aumentado | Oscuro aumentado |
|---|---|---|---|---|
| Fondo | #F7FAF7 | #101A14 | #FFFFFF | #000000 |
| Tarjeta | #FFFFFF | #19271E | #FFFFFF | #0B120D |
| Acción sólida | #08764D | #68C990 | #004D29 | #9AF3B7 |
| Texto sobre la acción | #FFFFFF | #082113 | #FFFFFF | #000000 |
| Selección de fila | #E4F4E9 | #1C3C2B | #E3F4E7 | #102A19 |
| Iconos de Ajustes | #246344 | #9ED9B3 | #104128 | #BEF0CD |

Éxito neutro, advertencia ámbar y error rojo. En contraste normal usar el tinte suave del 5 % en claro y 9,5 % en oscuro para advertencia y error. Solo en oscuro normal añadir bajo el cristal una base oscura neutra en los tres casos, con y sin selección o en vacío. La referencia usa gris con componentes sRGB de 0,085 al 86 % de opacidad. Con contraste aumentado reforzar bordes y separación. Con Reducir transparencia sustituir cristal por fondos sólidos y conservar la tarjeta única para aviso persistente y controles cuando se combinan ambas preferencias. Comprobar lectura y acción en el fondo más desfavorable.

## 4. Movimiento, respuesta háptica y accesibilidad

| Acción | Movimiento | Respuesta B equilibrada |
|---|---|---|
| Marcar o desmarcar | Fondo y marca en 200 ms, contador animado, fila inmóvil | Una selección suave por toque efectivo |
| Primera o última selección | Barra C2 en 200 ms. Cápsula desde el centro, de 75 % a 100 % del ancho y vuelta. Escalonar textos. + y micrófono fijos | No sumar un segundo impulso por la transformación |
| Cambio de tienda | Tras cerrar el selector, C2 escalonada con 6 pt verticales en 200 ms. Salida de 90 ms y entrada de 110 ms sin texto solapado en nombre, contador ni productos. Fondos estables | Silencio al cambiar de tienda o grupo |
| Aviso flotante | Desplazamiento de 8 pt y fundido, 240 ms al entrar y 180 ms al salir. No mover lista ni barra | Silencio por presentar o retirar avisos |
| Alta y compra | Resultado verificado y una sola confirmación | Éxito al añadir o comprar. Error ante fallo explícito importante de alta, edición o compra |
| Eliminación y recuperación | Retirar o devolver la fila conservando el contexto | Impacto medio al quitar y recuperar productos del borrador. Impacto ligero al deshacer compra |
| Edición del borrador y gestión de tiendas | Mantener el contexto tras confirmar | Éxito al guardar cambios del borrador y al confirmar y refrescar un archivado o restauración. Sin respuesta al abrir o cancelar |
| Voz y límites | Mantener siempre texto y control de estado | Impacto ligero al iniciar o detener escucha. Advertencia al intentar superar el límite o ejecutar una acción restringida, sin repetición por insistencia |

Aplicar una única respuesta por intención, también con varios envíos. No vibrar al alcanzar 50, cancelar voz, terminar interpretación, navegar, validar al escribir, gestionar una cuenta, refrescar, reconectar ni recibir cambios ajenos. No duplicar respuestas nativas ni añadir ajustes propios. Respetar capacidades y preferencias del sistema. Con Reducir movimiento sustituir desplazamientos, escalado y transiciones numéricas por cambios estáticos o fundidos discretos. Mantener «Dictando…» sin onda y estado de interpretación accesible con cancelación.

- VoiceOver y Control por voz. Conservar nombres completos aunque se compacte texto, cantidades, grupo, tienda, rol, selección y número de pendientes. Exponer editar, eliminar, archivar, restaurar, abrir y revocar sin depender del gesto. Restablecer foco en el origen o siguiente fila, o en el vacío si desapareció la última. Anunciar un resultado una vez. No anunciar cada carácter ni ocultar controles al agrupar filas.
- Diferenciar sin color. Acompañar cambios con texto, marcas y símbolos de alta o edición cuando correspondan. Respetar Texto en negrita, Formas de botones, contraste y transparencia combinados. «Reintentar» con contorno y distribución adaptable incluso en AX5. No reducir ni truncar cantidades o nombres para forzar una línea.
- Casos compactos. Limitar a AX1 el crecimiento de círculo de selección, +, micrófono y envío. Desde AX1 colocar cantidades bajo el nombre y alinear la selección a la primera línea. Contador y flecha de tienda juntos, separación mínima de 8 pt respecto al nombre, segunda fila si no caben. En iPad, alinear ese bloque a la derecha. Mantener hasta AX5 los datos y textos de lectura.
- Español e inglés desde cada entrega en `Localizable.xcstrings`, con plurales, precios, fechas, horas y etiquetas accesibles. Usar «Mark as bought», «No connection», «Retry» y «Subscription» según contexto. «Añadir 5 productos a Casa» incorpora el destino real. Si no cabe, compactar la acción y mantener el nombre completo del grupo visible o accesible.

## 5. Recorridos de compra

### Entrada, barra y teclado

- Conservar el acceso a Ajustes, revisión, dictado, entrada manual, enlaces y App Intents. Reemplazar los destinos de las pestañas de SharedRootView por presentaciones inequívocas. Una reactivación no debe reiniciar la captura, perder una invitación ni duplicar el refresco. Lanzamiento rápido sin destello, progreso si se prolonga, «Error de verificación» con datos preservados y «Reintentar», versión incompatible con hoja «Actualiza Smart List» y enlace a App Store. No confundir error con lista vacía.
- Primer acceso con botón nativo de Apple. Priorizar invitación, permitir crear grupo en la propia pantalla y mantener el borrador sin grupo. Distinguir grupo sin tiendas, elegir tienda, «Sin productos pendientes» con carrito y sin cero, y «Compra completada». Archivo de tienda vacía solo cuando corresponde. No ofrecer compra en modo de consulta.
- Sin selección, +, «Añadir…» y micrófono. Escritura multilínea con altura según espacio útil y desplazamiento interno. La flecha de interpretación sustituye al micrófono al escribir. Con selección, «Confirmar compra · N» en el centro y + abre «Escribir» y «Añadir a mano». Preservar selección al añadir. Alta manual de un solo producto sin arrastrar el borrador.
- Selector de tienda a media altura con búsqueda por voz. Al escribir en iPhone, integrar el destino pulsable con flecha en la cabecera compacta. Al elegir, cerrar con × o deslizar, restaurar teclado, texto, rango de selección y cursor. Solo cambiar destino si se eligió otro. Evitar el salto de foco durante la transición.

### Captura, interpretación y borradores

1. Insertar el dictado en el cursor, sustituir el rango elegido y normalizar únicamente espacios de unión. Resaltar suavemente la sustitución unos 1,5 s sin depender del color. Al detener, interpretar automáticamente. Mostrar progreso en el propio control circular de cancelación. Cancelar recupera el texto y permite seguir dictando con el micrófono visible junto al envío.
2. Distinguir micrófono, reconocimiento de voz y disponibilidad de Apple Intelligence. Dar acceso a Ajustes del sistema cuando resuelva el permiso. Mantener entrada manual. Sin productos reconocidos conservar texto, mostrar aviso ámbar y × para retirar únicamente esa entrada. Si falla la interpretación, reintentar sin repetir la captura. Si hay tiendas ambiguas, pedir elección local o «Otra tienda». Permitir añadir lo resuelto conservando el resto en el borrador.
3. «Revisar» agrupa por tienda sin iconos repetidos. Pulsar encabezado cambia el destino del grupo de productos y el lápiz edita una fila. Cerrar conserva borrador y selección. Con dictados sucesivos, «Solo nuevos» o «Todo el borrador». Menú de tres puntos para descartar el último con deshacer sin temporizador. Vaciar todo exige confirmación explícita, incluso desde un filtro.
4. Si falla el guardado, indicar «Borrador sin guardar» y «Reintentar». Para «Borrador inaccesible», explicar que el original se conserva y que los cambios nuevos aún no se guardan. Usar una única tarjeta persistente sin separador entre aviso y entrada. Si no se puede recuperar, separar contenido nuevo y original. Al volver, conservar los dos. Coincidencias en tarjeta pulsable, cantidades breves con punto medio y «Original» / «Nuevo» cuando difieren las unidades o falta ancho. Revisar antes de «Unificar», sin sumar unidades incompatibles ni eliminar variantes distintas. Si suman más de 50, mostrar «Nuevos» y «Original» con contadores y explicación en ⓘ. Nunca truncar.
5. Resultado en tienda actual con línea verde temporal. Fuera de pantalla, mantener posición y ofrecer «Ver». Otra tienda con destino y acceso a lista. Varias tiendas con detalle desplegable, acceso separado «Abrir ›» y marca «Actual». Desde AX1 poner flecha y contador en fila inferior sin reservar ancho al título.

### Edición, compra y eliminación

- Editor compacto de nombre, cantidad opcional y tienda. × y guardar con marca. «Siguiente» y «Listo» gestionan teclado sin guardar. Teclado ocultable sin solapar tienda. Avisos rojos junto al campo y ámbar para disponibilidad, con «Reintentar» y progreso diferido 300 ms. Ningún guardado automático al recuperar disponibilidad. Confirmar descarte tanto con × como al deslizar si hay cambios. Seguir editando restaura valores, selección y foco.
- Si otro miembro edita, conservar entradas locales y resolver nombre y cantidad por separado. Mostrar solo conflictos aún abiertos, con cantidades completas, unidades y acciones adaptables. «Cantidad modificada por otro miembro» cuando quepa. Si desaparece, «Usar como nuevo» inicia un alta revisable. No recrear automáticamente.
- Selección provisional local. Límite «Confirmar compra · 50/50». El intento 51 conserva los 50 y muestra «Desmarca un producto para elegir otro». Si falta espacio, contador entre + y micrófono encima del botón «Confirmar». Confirmación parcial o completa sobre IDs y versiones elegidos, marca breve de éxito y «Deshacer compra» solo con D1 resuelta.
- Papelera y lápiz al deslizar, sin ejecución automática. Agrupar eliminaciones por tienda en una cápsula con papelera y «Deshacer». Recuperación parcial con plazo pausado, selección inicial de recuperables y una sección «Ya no están pendientes». Si desaparece el último producto, aplazar archivo mientras sea recuperable. Aplicar D1 incluso tras perder la conexión o reiniciar.

### Actualización, conflictos y espera del servidor

- Distinguir lista verificada, actualización, sin conexión y fallo con datos previos. Actualización manual con progreso en el control. Automática al recuperar conexión con retardo de 300 ms para evitar destellos. Coordinar con activación y gesto manual, sin consultas paralelas redundantes. Conservar datos previos durante un fallo y no mostrar éxito de refresco.
- Al reconciliar, resaltar temporalmente altas y solo campos realmente cambiados. Si afecta a seleccionados, punto ámbar al extremo derecho alineado con la primera línea, también sin cantidad. «Revisar cambios · N» abre diferencias y conserva el resto. Cantidad nueva en negrita. «Aplicar selección» vuelve a la lista, nunca compra. Con cero ocultar cifra y desactivar. Si no queda ningún candidato, «Cerrar».
- Comprados, eliminados y trasladados salen de la selección al verificarse. Una única cápsula con texto abre «Cambios en la lista». Agrupar por motivo y los trasladados por tienda de destino con acceso directo y nombres completos. Una tienda archivada exige refrescar destinos y adaptar acciones a permisos. No trasladar productos ni seleccionar en otra tienda por inferencia.
- Si falla confirmar, preservar selección y ofrecer reintento. Un conflicto de compra abre «Compra sin confirmar» con acceso al detalle. Si la escritura se confirmó y falla la consulta, «Actualizar lista». Sin resultado definitivo, «Envío sin confirmar». Respetar Retry-After y mostrar la espera sin permitir solicitudes repetidas.
- Si el servidor rechaza por tamaño (413), ofrecer revisar la división automática de las altas por tiendas antes de enviar. «Revisar envíos» con orden, grupos desplegables y «Confirmar N envíos». VoiceOver anuncia total de productos y envíos. Guardar progreso por envío, detenerse al fallar, reintentar el mismo y continuar con los siguientes. Al cerrar o reiniciar, «Reanudar» abre pendientes, con uno o varios confirmados resumidos según espacio. No reenviar confirmados ni liberar un lote sin resultado.
- Un único aviso flotante por contexto. Integrar el estado de conexión en la actualización y priorizar el error accionable. No tapar una acción de deshacer hasta hacerla irrecuperable. Conservar su estado mientras otra hoja impida actuar. Si hay teclado, usar el espacio integrado en la barra y mantener accesible el texto. Las advertencias persistentes no caducan mientras se necesite intervención.

## 6. Ajustes, permisos y servicios

### Cuenta, acceso y baja

- Ajustes en tres tarjetas. Mi cuenta con iniciales y «Cuenta de Apple». Segunda tarjeta con «Casa» dentro, en negrita, seguida de Miembros, Invitaciones si procede y Tiendas. Tercera con Mis grupos cuando haya una acción, Premium e Información y privacidad. Sin botón permanente de recarga. Mantener gesto y acción accesible. No esconder recuperación de borrador aunque haya un único grupo gratuito.
- Mi cuenta con hasta dos iniciales y símbolo de persona si faltan. Nombre accesible sin duplicar iniciales. Separar cierre de sesión de eliminación. Informar del borrador conservado cuando exista. Cancelar autenticación no genera un error. Fallo junto al botón nativo, sesión caducada recuperable y entrada local disponible según el estado de la cuenta.
- Eliminar cuenta explica la irreversibilidad, el alcance sobre datos y aportaciones compartidas y las consecuencias verificadas por grupo. «Tus grupos» en negrita con ⓘ y nombres en regular. Si procede, indicar que borrar la cuenta no cancela una suscripción de Apple y ofrecer gestionarla. Conservar reautenticación de Apple y confirmación explícita de la baja.
- Separar en curso, pendiente de verificar, sin red y completada. Tras reconectar comprobar automáticamente. Recuperar «Comprobar estado» si falla o se prolonga la consulta, con progreso dentro del botón. Nunca repetir la eliminación para consultar. Tras baja verificada, priorizar limpieza local pendiente con «Reintentar» y después «Cómo desvincular» si Apple lo requiere. Persistir la fase pendiente al reiniciar.

### Mis grupos, Miembros e Invitaciones

- Mis grupos muestra selección directa con marca, capacidad y creación cuando proceda, modo de consulta y acceso a Grupo gratuito si corresponde. Mantener grupo activo y elección gratuita como decisiones distintas. Confirmar esta última, indicar el plazo de 30 días o fecha disponible, conservar la marca actual y atenuar alternativas durante el bloqueo. Explicar alcance y excepciones mediante ⓘ.
- Volver de Casa a Familia y a Casa restaura borrador y selección propios tras verificar permisos y versiones. Al pasar temporalmente a «Solo consulta» conservar el contexto sin permitir escrituras. Al volver, «Compra disponible» solo si no existe un resultado más útil. Si cambiaron o desaparecieron seleccionados, aplicar la conciliación de §5 incluso si la tienda quedó vacía.
- «Acceso al grupo perdido» requiere pérdida definitiva verificada. Retirar datos compartidos del grupo y permitir recuperar ahora o desde Mis grupos únicamente el borrador local autorizado. Elegir destino, mostrar resultado en negrita, combinar sin sustituir el existente y volver a resolver tiendas y límites. No eliminar el original hasta persistir el resultado. Papelera al deslizar, con confirmación explícita.
- Miembros incluye grupo, total, «Tú», administración y nombres inequívocos. Al salir el administrador con otros miembros, ofrecer traspaso desde «Antes de salir» y conservar la acción independiente. Propuesta con efecto del plan del sucesor, plazo de siete días, destinatario y retirada. «Rechazar» con borde y «Aceptar» sólido, en horizontal si caben. La aceptación no expulsa al anterior administrador. Conservar el flujo específico del último miembro.
- Invitaciones de una persona y 24 horas. Crear abre compartir automáticamente. Al cancelar, conservar enlace mientras siga disponible. Evitar duplicarlo, separar enlaces activos de historial desplegable, ofrecer copiar y revocar desde el menú y revocar pendientes al deslizar con confirmación. No recrear un enlace automáticamente ante respuesta perdida.
- Al recibir enlace, distinguir invitado sin sesión, usuario sin grupo y usuario con contexto previo. Icono real de Smart List mientras quepa, «Invitación a un grupo», acceso nativo y reanudación tras autenticar. Con sesión, grupo, caducidad, «Descartar» y «Aceptar», explicación de selección o borrador solo si aplica. Verificar enlace caducado, revocado, usado, destinatario ya miembro y falta de cupo sin consumirlo por error.

### Tiendas y capacidad

- Grupo y uso de tiendas activas en cabecera, información de cupos en ⓘ, contador solo con pendientes, archivadas desplegables si existen. Acciones por gesto y vía accesible según permiso y estado. Mantener confirmación previa y omitir el éxito redundante si el cambio ya se ve. Si la actualización falla, conservar recuperación.
- Menú del editor con destino actual marcado y «Nueva tienda» en línea. Cancelar recupera el último destino y conserva campos. Resolver coincidencia antes de bloquear por cupo. Un miembro sin permiso recibe explicación con nombre disponible del administrador y «Elegir tienda existente».
- «Libera una plaza» conserva el destino, empieza sin candidata y explica ambas consecuencias. «Ver Premium» con borde e «Intercambiar» sólido, igual ancho, apilado adaptativo y límite AX4 para esas etiquetas cuando se necesite. Si no hay candidatas, gestionar pendientes dentro de la hoja y preseleccionar la primera tienda liberada tras verificarla. No ejecutar el intercambio al volver. Desde el editor mantener «Archivar y crear» y el producto sin guardar hasta resolver D2.

### Premium, Información y privacidad

- Gratis con «Tu plan» en la comparativa, mensual/anual y porcentaje solo si hay ahorro real según los precios del mismo mercado. Exigir elección antes de suscribir. Mantener condiciones y restauración cuando procedan. Premium verificado con «Tus límites», vigencia y gestión sin restauración duplicada. Renovación cancelada conserva beneficios hasta la fecha. Gracia de pago en ámbar y verificación pendiente en azul con reintento sin segundo cobro.
- Una señal en Ajustes desde Comprar. Prioridad de pago, verificación que exige acción y traspaso pendiente. Mostrar cada incidencia también en su destino y anunciar todas con VoiceOver. Al resolver una, mostrar la siguiente. Sin punto por renovación cancelada sin intervención.
- Información y privacidad accesible sin sesión. Tres enlaces, icono real de 56 pt, nombre, versión y compilación. Safari integrado con retorno. Conservar el canal de lanzamiento configurado, sin activar productos comerciales ni acciones exclusivas de Sandbox.
- En la web de #59, aplicar diseño compacto ES/EN con icono y selector de idioma. En la vista integrada omitir navegación redundante. Política y Términos con «Contenido» cerrado por defecto. Ayuda con cuatro acordeones independientes, «Contactar con soporte» y «¿Qué información debo incluir?» cerrado. Conservar textos legales autorizados, enlaces y canal de soporte. La publicación y las capturas comerciales se coordinan aparte con [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54).

## 7. iPad, orientación y multitarea

| Contexto | Resultado esperado |
|---|---|
| Ancho suficiente | Barra lateral con grupo, borrador y actualización, tiendas sin iconos y sin título duplicado. Al ocultarla, trasladar controles a la derecha y mantener acceso para volver a abrir. Grupo encima de tienda en cabecera centrada y bloque independiente si falta espacio. |
| Lista y barra inferior | Ambas centradas con el mismo ancho útil. Referencia de 664 pt y ampliación hasta 850 pt en horizontal AX5 con o sin teclado, limitada por la ventana. Ajustar el botón de compra y el espacio al teclado. Cápsulas centradas según contenido. |
| Hojas | Alto y ancho adaptativos en vertical y horizontal. Acciones de referencia de hasta 440 pt para «Guardar» y «Añadir productos» cuando quepan. Permitir crecer a «Guardar» si hace falta. Compactar textos antes de apilar sin perder el destino ni la etiqueta accesible. |
| Ventanas de 520 y 820 pt | Cabecera integrada a 520 pt. A 820 pt, referencia de barra lateral de 280 pt visible hasta AX4 y oculta automáticamente en AX5. Evaluar el espacio útil en tamaños intermedios sin oscilaciones. |
| Redimensionar y dos ventanas | Respetar apertura o cierre manual mientras sea viable. Deslizar a la izquierda para cerrar con botón equivalente. Preferencia por escena, sin replicar la visibilidad en la otra ventana. Conservar selección, foco, borrador y desplazamiento. Compartir la reconciliación de una misma escritura sin duplicarla. |

## 8. Verificación y entrega

La matriz combina ensayos dirigidos con regresión. No requiere multiplicar todos los flujos por todos los dispositivos. Para cada unidad registrar en #58 datos sintéticos, entorno, versión, resultado observado y evidencia comparable. Repetir las filas afectadas por un cambio o una regresión reproducible.

| Prueba | Preparación y acción | Resultado observable |
|---|---|---|
| V01 · Raíz | Lanzar rápido, con demora, actualización obligatoria o sesión vencida. Abrir invitación o atajo en frío y en caliente. | Un destino, sin destello de vacío ni pérdida del borrador. El acceso manual sigue disponible. |
| V02 · Lista | 0, 1, 4 y 50 seleccionados, intento 51, último desmarcado. Comprar parcialmente y después vaciar. | Sin petición al marcar. Cantidad y acción correctas, resto preservado y vacío solo tras verificar. |
| V03 · Texto y voz | Escribir cuatro líneas, sustituir selección por dictado, cancelar, continuar, cambiar tienda y cerrar con × o gesto. Probar sin permisos, sin modelo y con destino ambiguo. | Sin espacios duplicados, cursor y teclado restaurados, alternativa manual y revisión antes del envío. |
| V04 · Borradores | Dos grupos con contenido. Forzar fallo de lectura y escritura, añadir entradas, recuperar 48 + 5 con duplicados y unidades distintas. Reiniciar. | Sin pérdida, unificación explícita, grupos aislados y límite de envío respetado. |
| V05 · Envíos | Tres envíos. Perder respuesta del segundo antes y después de confirmar. Cerrar hoja, matar proceso y reconectar. Probar 409, 429 y refresco fallido. | Primero intacto, segundo resuelto una sola vez, tercero posterior. Sin confundir confirmación con actualización. |
| V06 · Concurrencia | Segundo miembro edita, compra, elimina, traslada o archiva mientras el primero selecciona, edita o confirma. Repetir con todos modificados. | Solo motivos comprobados, una vía de revisión, cantidades actuales destacadas y ningún producto ajeno afectado. |
| V07 · Recuperación | Borrar el último, borrar varios, recuperar un subconjunto, agotar plazo, perder red y reabrir. Probar compra deshecha solo con soporte D1. | Recuperación segura, sin duplicados ni archivo prematuro. Si hay una limitación, no afirmar que se deshizo. |
| V08 · Administración | Tres tiendas ocupadas, nombre coincidente, archivado concurrente y fallo intermedio. Miembro sin permiso, administrador y último integrante. | No hay cambios parciales ni acceso indebido. Se preserva el editor y se pide una única confirmación. |
| V09 · Acceso | Aceptar, rechazar o caducar traspaso e invitación. Cambiar grupo gratuito durante bloqueo. Perder y recuperar permisos con cambios remotos. | Roles y borradores correctos, destino verificado, salida separada y avisos sin duplicar. |
| V10 · Cuenta y Premium | Baja con corte, verificación tardía y doble tarea posterior. Combinar gracia de pago con traspaso. Simular restauración y verificación pendiente. | Sin baja o compra repetida, limpieza local prioritaria y pendientes accesibles. |
| V11 · Presentación | iPhone 13 mini e iPhone de referencia, texto normal, AX1 y AX5. iPad vertical, horizontal y dos ventanas a 520/820 pt con AX4 y AX5. Teclado abierto y cerrado. | Títulos, nombres largos, contadores de tres cifras, última fila y acciones legibles y alcanzables. Sin solapamientos que impidan actuar. |
| V12 · Accesibilidad | Claro/oscuro con contraste normal/aumentado, transparencia reducida y combinada con contraste. Negrita, formas, diferenciación sin color, movimiento reducido. ES/EN, VoiceOver, Control por voz y teclado. | Contraste según el sistema de diseño, objetivos táctiles de 44 pt, foco recuperable, texto no truncado y alternativa a gestos. |
| V13 · Web | Abrir los tres destinos desde la app en ambos idiomas, navegar índices y correo de prueba sin enviarlo, cerrar Safari. | Idioma, contenidos y retorno correctos. No publicar los documentos durante la prueba. |
| V14 · Percepción | En iPhone físico alternar selección rápida, voz, alta, deshacer y fallo. En iPad comprobar redimensionado y varias ventanas. | Sin vibración duplicada ni movimiento que obstaculice la interacción. Registrar aparte lo que solo se probó en simulador. |

### Pruebas y dependencias de entrega

- Extender Fast con transiciones de estado, prioridad de mensajes, planificación de hápticos, filtros del borrador, reglas de disponibilidad y reconciliación. Puntos de partida en SharedShoppingViewModelTests, ShoppingDraftViewModelTests, DraftExtractionRulesTests, ShoppingDraftSpeechTests, MultipleGroupTests, StoreQuotaTests, GroupAdministrationTests, PremiumSubscriptionTests y AccountDeletionTests.
- Extender Integration para persistencia, aislamiento, migración, reinicio, Keychain y limpieza. Cubrir enlaces y destinos de atajos en DraftIntentTests y recorrer la raíz real mediante SmartShoppingListUITests. Revisar capturas antes/después en el mismo tamaño. Las pruebas iOS de Xcode son independientes de la CI del servidor.
- Ejecutar los validadores aplicables de la [CI](../.github/workflows/ci.yml) con sus dependencias, incluyendo `scripts/validate_design_system.py` para colores y `scripts/validate_contract.py` para API. Si se amplía contrato, actualizar ejemplos y aceptación, probar transacciones, permisos, concurrencia y compatibilidad cliente/servidor antes de exponer la acción. Para la web integrada desde #59 ejecutar `python3 web/check.py` y comprobar enlaces reales por separado.
- Verificar que todas las acciones previas siguen alcanzables y que ningún aviso de éxito exige un toque innecesario. Comparar número de avisos y consultas con P0. Revisión final de regresiones, localización y evidencia física antes de cerrar. Una entrega sin dependencia resuelta mantiene la capacidad anterior y deja el requisito afectado abierto.
- Registrar en #58 las decisiones, resultados y límites efectivos. Conservar el inventario histórico, actualizar la descripción y registrar el cambio de alcance con fecha y evidencia cuando se publique el plan. Las unidades propuestas no crean por sí mismas nuevas issues. Actualizar documentación y changelog con las entregas reales, revisar la PR y comprobar integración en main. El trabajo no incluye publicar la web, activar Premium, desplegar servidor ni distribuir una compilación.
