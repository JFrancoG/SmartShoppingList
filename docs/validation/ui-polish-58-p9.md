# #58 · P9 · Integración y aceptación

21–22 de diciembre de 2026 · [Plan y criterios V01–V14](../ui-polish-58.md#8-verificación-y-entrega) · [Seguimiento](https://github.com/JFrancoG/SmartShoppingList/issues/58)

Rama local `codex/issue-58-shopping-ui-polish`, base `fd4fed7`. Evidencias con cuentas, tiendas, productos y operaciones sintéticos. La aceptación física es parcial. Siguen abiertos los requisitos que dependen del servidor.

## Correcciones de integración

- **V10.** En el simulador iOS 27.2 se reprodujo el cierre registrado en P0. El informe de las 16:19:18 CET muestra SIGSEGV en la comparación de fechas durante la recuperación de un desafío caducado aún sin enviar. Se compara el tiempo restante con cero, incluyendo la igualdad. Una prueba ya enviada se conserva. Tras el cambio, Fast pasó en ambos sistemas, incluido el caso de SubscriptionRecoveryTests. La pila identifica el punto de fallo, sin determinar la causa interna del runtime.
- **V04.** La revisión solo buscaba coincidencias entre filas visibles. Ahora comprueba también la segunda lista. Al unificar se vuelve a validar el par completo y se retira exclusivamente la variante descartada. El ensayo usa 48 originales y 5 nuevos, café en dos tiendas, 500 g y 2 paquetes. Rechaza una cantidad obsoleta, elige cada variante por separado, guarda y vuelve a abrir con 52 filas y sin una segunda coincidencia. Ninguna lista supera 50.
- **V11–V12.** Las vistas previas preparadas ya no vuelven a solicitar datos al activarse la escena. El botón de compra conserva su identificador cuando pasa a dos filas. El campo de entrada y el reintento de inicio de sesión tienen un mínimo vertical de 44 pt. El reintento alcanzaba solo 34,3 × 17 pt en inglés. ShoppingWeb mide ambos ejes del botón en ES y EN.
- **V13.** La prueba de interfaz encontró dos fallos que la previsualización estática no mostraba. Al pulsar una fila se podía permanecer en Información. Al cerrar Safari se podía regresar hasta Comprar. Cada enlace presenta su propio navegador y Safari gestiona el cierre sin una segunda orden de descarte.

## Comparación con P0

![Base y pantalla integrada con cuatro seleccionados](../assets/ui-polish-58/p9-antes-despues.png)

Mismo tamaño de captura, 689 × 1500 px, cinco productos y cuatro seleccionados. La base mostraba dos ayudas de uso bajo la última fila. La vista integrada muestra cero en este estado y mantiene la acción visible. El grupo aparece una vez y el contador de pendientes está en el selector. El inventario de [P0](ui-polish-58-p0-p1.md) cubre también otros estados.

| Comprobación con doble de API | P0 | P9 |
|---|---|---|
| Activación con Premium | 6 lecturas, 0 compras, 0 restauraciones | Igual, en orden de suscripción, usuario, grupos, capacidad, tiendas y productos |
| Tres refrescos solapados, incluso si se cancela el primero | 6 lecturas en total | 6, sin duplicar la secuencia |
| Cambio de grupo con invitación pendiente | 2 previsualizaciones, 1 consulta de usuario, 0 mutaciones | Igual |
| Fallo inicial de lectura | 0 alertas, 0 lotes | Se conserva el borrador y no se envía un lote |
| Marcar filas | 0 peticiones | Selección local y escritura solo tras confirmar |

Las medidas de refresco proceden de MultipleGroupTests. Los casos de lectura, selección y envío se ejecutan en SharedShoppingViewModelTests. No son mediciones de tráfico real.

## Matriz de aceptación

Cada fila separa la comprobación realizada de la parte pendiente. Los informes enlazados detallan los casos, datos y límites.

| ID | Evidencia local y resultado | Pendiente o límite |
|---|---|---|
| V01 | [Raíz](ui-polish-58-p2.md), ShoppingWindowTests, DraftIntentTests y actualización obligatoria. Un destino por ciclo, borrador conservado, escritura bloqueada hasta verificar. | Apertura externa real en frío y caliente y autenticación de Apple. |
| V02 | [Compra](ui-polish-58-p6.md). Selección, último desmarcado, 50, intento 51, compra parcial y completa. ShoppingUI recorre la confirmación después de revisar cambios. | Probar el límite con un grupo real de capacidad suficiente. |
| V03 | [Entrada](ui-polish-58-p3.md) y [revisión](ui-polish-58-p5.md). Speech con dobles, cancelación, edición, cambio de tienda y restauración del texto tras cerrar el selector. En iPhone 16 se recuperaron el teclado en pantalla y la posición del cursor en la cantidad. También se verificaron el dictado real en español con VoiceOver y la denegación y reactivación del micrófono (pasos 414–474). | Primera solicitud de permiso en instalación limpia, casos pendientes en inglés y posición del cursor con teclado físico. |
| V04 | Persistencia aislada por cuenta y grupo. Recuperación 48 + 5, unidades diferentes, dos decisiones, reinicio y migración. | Si el archivo original sigue inaccesible, las entradas nuevas solo están en memoria. Terminar el proceso en ese intervalo puede perderlas. |
| V05 | [Envíos](ui-polish-58-p5.md). Tras un 413 confirmado, tres partes autorizadas, interrupción de la segunda y reapertura. Se repite la misma solicitud y se respeta el orden. Se cubren conflictos, espera y refresco fallido. | Pérdida de respuesta antes y después de confirmar en servidor real. |
| V06 | Conflicto 409 mixto, revisión obsoleta, selección sin filas válidas y tienda archivada. El cambio de cantidad se mantiene al aplicar. | D3. Una ausencia sin prueba no permite atribuir compra, eliminación o traslado. Falta concurrencia real entre cuentas. |
| V07 | [Recuperación](ui-polish-58-p6.md). Se mantiene la confirmación previa y se recuperan operaciones de resultado incierto. | D1. Sin reversión de compra o borrado confirmados. No se simula recreando filas. |
| V08 | [Editor y tiendas](ui-polish-58-p4.md). Cupo, permisos, coincidencias y tiendas ocupadas con dobles. En iPhone 16 se verificaron los contadores al archivar y restaurar y la continuidad del aviso tras desbloquear. | D2. Archivar y restaurar o crear siguen siendo decisiones separadas hasta disponer de una operación atómica. |
| V09 | [Grupos](ui-polish-58-p7.md). Invitaciones, traspaso, pérdida de acceso, selección por grupo y borradores separados. | Intercambio de enlaces, traspaso y recuperación de permisos con dos cuentas reales. |
| V10 | [Cuenta](ui-polish-58-p7.md) y [Premium](ui-polish-58-p8.md). Baja incierta, limpieza, prioridad de incidencias, recuperación y elección de periodo sin comprar. | Sin baja, cargos ni restauraciones comerciales reales. |
| V11 | Capturas de 375 pt, iPhone 17 e iPad, anchos fijos, selección y teclado en pruebas de interfaz. | Los 375 × 812 pt reproducen el espacio del mini sin su simulador exacto. Los anchos fijos no prueban el redimensionado continuo ni dos ventanas reales. |
| V12 | Matrices visuales y validador de diseño. ShoppingUI comprueba nombres, áreas táctiles y selección en AX5. Auditoría XCTest de descripciones y texto recortado en Comprar. | Falta completar el [protocolo A/AA](../accessibility.md) con tecnologías de asistencia y combinaciones de ajustes del sistema. |
| V13 | ShoppingWeb sin sesión, Safari integrado, tres destinos por idioma, despliegue de índices y pregunta, enlace de soporte y retorno a Información. | No se abrió el compositor de correo ni se envió nada. Los destinos públicos no están operativos en la comprobación de esta fase. |
| V14 | ShoppingPresentationTests comprueba señales y configuración de movimiento. Se ejercita la coordinación de escenas con dos identificadores. | Se percibió vibración en cinco acciones en iPhone 16. Falta comprobar repeticiones, temporización y multitarea en iPad. |

## Evidencia visual

[Comprar ES](../assets/ui-polish-58/p9-home-es.png) · [Comprar EN](../assets/ui-polish-58/p9-home-en.png)

Cada lámina usa tamaños normal, XXXL y AX5 de arriba abajo. Las columnas muestran claro normal, claro aumentado, oscuro normal y oscuro aumentado. Los nombres de productos son datos de usuario. Las capturas son de SwiftUI, no de hardware.

- [375 pt, AX1 y AX5](../assets/ui-polish-58/p9-mini.png). A AX5 la acción y el contador se separan. La cantidad aparece debajo del nombre.
- [520 pt](../assets/ui-polish-58/p9-520.png) y [820 pt](../assets/ui-polish-58/p9-820.png), AX4 y AX5. A 520 pt se conserva una columna. A 820 pt la barra lateral se oculta en AX5.
- iPad Air 11 en [vertical](../assets/ui-polish-58/p9-ipad-vertical.png) y [horizontal](../assets/ui-polish-58/p9-ipad-horizontal.png). En horizontal se mantiene espacio para la barra lateral en ambos tamaños.

| Pantalla | Español | Inglés |
|---|---|---|
| Ajustes | [12 variantes](../assets/ui-polish-58/p9-ajustes-es.png) | [12 variantes](../assets/ui-polish-58/p9-ajustes-en.png) |
| Revisar | [12 variantes](../assets/ui-polish-58/p9-revisar-es.png) | [12 variantes](../assets/ui-polish-58/p9-revisar-en.png) |
| Editor | [12 variantes](../assets/ui-polish-58/p9-editor-es.png) | [12 variantes](../assets/ui-polish-58/p9-editor-en.png) |

En Ajustes, AX5 dejó ver que los símbolos de Miembros y Tiendas excedían su columna. Se ajustaron a una caja común de 24 × 22 pt, manteniendo el texto escalable y el control del tamaño de la fila. El aviso de traspaso pasa bajo el título en accesibilidad. La repetición de las 24 variantes de Ajustes confirmó la separación de icono y texto. Las láminas cubren el área inicial visible. No prueban el orden de foco, la lectura de toda la pantalla desplazada ni el resto de estados de cada flujo.

## Regresión reproducible

Esquema SmartShoppingList en Xcode MCP. Recuentos de pruebas de xcresult para los planes seleccionados. Las variantes parametrizadas se agrupan en su método y las repeticiones se excluyen del total.

| Simulador | Fast | Integration | ShoppingUI | ShoppingWeb |
|---|---:|---:|---:|---:|
| iPhone 17, iOS 27.0 | 360 | 14 | — | — |
| iPhone 17, iOS 27.2 | 360 | 14 | 7 | 2 |

- Compilación sin avisos. Los cuatro planes suman 383 pruebas superadas en iOS 27.2. Tras ajustar los iconos se repitieron ShoppingWeb y las tres pruebas de ShoppingUI que abren Ajustes, sin fallos. El catálogo conserva las 198 incorporaciones locales de P0–P8.
- Fast y Integration se ejecutan sin servicios externos. ShoppingUI usa datos sintéticos. Para ShoppingWeb se ejecuta primero el [ensayo de Pages](../../web/README.md#ensayo-local-de-cloudflare-pages) en 127.0.0.1:8795. La sustitución de origen requiere Debug, simulador y el argumento del plan de ensayo. El navegador es SFSafariViewController.
- El validador del contrato cubrió 40 operaciones, 134 ejemplos positivos y 50 peticiones negativas. Diseño comprobó 71 pares y 26 recursos en cuatro variantes. La web pasó 10 páginas y 122 referencias. Wrangler comprobó 14 archivos, cabeceras, dos recursos y tres rutas inexistentes. Sin cambios en servidor, contrato ni empaquetado.
- Las consultas GET a los seis destinos públicos devolvieron 521 en las tres rutas españolas y en privacidad inglesa, y 525 en términos y soporte en inglés. No se modificaron el dominio, el servidor ni la publicación. Revalidar los seis enlaces y el correo cuando [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) disponga de los documentos autorizados.

## Antes de cerrar

1. En iPhone, completar los casos sin evidencia en ES y EN. La ronda en español de dictado con VoiceOver y denegación y recuperación del permiso se cerró en el paso 474. Comprobar foco, acceso a las acciones sin gesto, lectura de cantidades y errores, teclado, contraste combinado, transparencia, formas, negrita y movimiento reducido. Confirmar una respuesta háptica por acción y silencio en repeticiones.
2. En iPad, redimensionar con el teclado abierto, alternar dos ventanas y comprobar que la última fila y los controles permanecen alcanzables. Validar que una segunda escena no se apropia de una presentación pendiente.
3. En un entorno autorizado, contrastar las operaciones entre dos cuentas, conectividad, Apple y persistencia real. Resolver o mantener explícitamente abiertos D1–D3 antes de aceptar las capacidades dependientes del servidor.
4. Vincular la revisión de la entrega y los resultados de integración cuando exista una PR. Los cambios de esta ronda siguen pendientes de integración. Esta evidencia no acredita integración en main, publicación web ni distribución.

### Aceptación parcial en iPhone 16 · 21 de diciembre de 2026

Con datos locales de prueba, en español y modo oscuro, se comprobó la selección de dos productos, el menú de añadir y la escritura. Al cerrar el selector con la X o con un gesto se recuperaron el teclado y el cursor al final del texto. El recorrido Mercadona Centro → Día Norte → Mercadona Centro conservó la selección. Cancelar devolvió el control de compra. La animación se percibió fluida y la vibración al marcar y desmarcar resultó demasiado sutil.

En los pasos 17 y 18, la simulación de error de transporte mantuvo la leche seleccionada y volvió a mostrar «Envío sin confirmar» tras reintentar. No se pudo evaluar la vibración de éxito ni se observó el progreso.

La prueba adicional de ShoppingUI testRetryPurchasePreservesSelectionAndCompletes pasó en el simulador iPhone 17 con iOS 27.2. Con -shopping-recovery-validation, cada intento simulado tarda 1,5 s. El primero falla, el reintento confirma la leche y la compra del pan completa la lista. En los pasos 19 a 23 se observó el progreso en el iPhone y se completaron ambas compras simuladas. El impacto medio al seleccionar seguía siendo sutil. La vibración de éxito se distinguió en ambas compras. En la captura de «Compra completada» faltaba el icono de verificación.

En los pasos 24 a 38 se verificaron el traslado por tienda, la separación en dos tiendas, la conservación al cerrar la revisión, la cancelación del vaciado y el vaciado explícito. La segunda tarjeta quedó parcialmente oculta hasta ampliar la hoja. El editor de borrador presenta la tienda como texto libre y descarta cambios sin preguntar al cancelar. La eliminación individual fue inmediata. Se aprobó incorporar «Deshacer» al borrador.

En los pasos 39 a 49 el alta manual mostró una alerta para el nombre vacío. El fallo simulado de envío conservó el producto. Se repitió el aviso en una alerta, en la pantalla principal y en Ajustes. Se aprobó una hoja de consulta «Envío pendiente» con reintento. Falta validar el alta satisfactoria. No se percibió vibración al fallar o reintentar. Se accedió a Ajustes y Mi cuenta.

En el paso 50 se observó dos veces la transición lateral de «Mi cuenta» a otra pantalla con el mismo contenido al intentar consultar «Eliminar cuenta». La verificación física de la corrección está pendiente. No se solicitó eliminar la cuenta.

En el simulador iPhone 17 con iOS 27.2 falló la apertura del detalle también sin envío pendiente. Tras unificar la navegación por valores, pasaron testAccountDetailsWithPendingSubmission y testAccountAndMembersUseSeparateSettingsDestinations. Se verificaron la entrada al detalle y el regreso a Mi cuenta y Ajustes. La compilación para iPhone 16 terminó correctamente.

En los pasos 51 y 52 se repitió también el detalle de eliminación al volver en la versión instalada. Inicialmente falló la preparación y seguía visible Continuar con Apple. Se volvió a Ajustes sin autenticar ni confirmar.

En los pasos 53 a 58 se revisaron Miembros y Tiendas. Un administrador, dos tiendas activas de tres, una archivada y capacidad de 50 productos pendientes por tienda. Cerrar el grupo estaba inactivo y los gestos de archivo y restauración no ofrecían acciones con el envío pendiente. El modelo requiere poder modificar el grupo. La ejecución sin bloqueo queda pendiente.

En los pasos 59 y 60 se comprobaron las columnas de Gratis y Premium (1/3/50 y 5/10/100), el indicador del plan actual y la hoja de límites. En la simulación de recuperación no se inyecta la tienda de suscripciones. Usar el escenario Premium para comprobar precios y restauración.

En los pasos 61 a 64 se verificaron Información y privacidad, los tres enlaces visibles, la marca y la versión 1.0 (11). Privacidad abrió el navegador integrado con respuesta 521 de Cloudflare. La X devolvió a Información y privacidad y el cierre de Ajustes a Casa con el envío pendiente. No se repitieron los otros dos destinos públicos en el teléfono.

[Registro de la ronda en #58](https://github.com/JFrancoG/SmartShoppingList/issues/58#issuecomment-7925765616). Continúan pendientes la regresión física de los cambios, el alta correcta, las tiendas sin bloqueo, Premium, voz e IA y los controles indicados arriba.

### Correcciones locales tras la ronda física

- Casa y escritura. Ajustes de cursor, altura del campo y buscador, archivo oculto al escribir o sin permisos, símbolo explícito al completar la tienda y señal háptica de error para envíos inciertos.
- Borrador. Cápsula para deshacer la última eliminación individual incluso al quitar el último producto. Hoja ampliada para varias filas, tienda actual marcada, separación de Otra tienda, menú destructivo y texto de vaciado según contenido oculto.
- Alta y edición. Cierre con X, confirmación de cambios sin guardar, validación en línea, acción desactivada con datos inválidos, foco y teclado, elección de tienda existente o nueva.
- Envío pendiente. Acceso desde Casa y hoja de solo lectura limitada a las filas de la operación original. Reintento con progreso y espera del servidor. Se conserva el aviso interno sin repetirlo en alertas y secciones. En Miembros y Tiendas se explica el bloqueo. Se mantienen los controles de sesión, grupo y operaciones por lotes.
- Ajustes. Navegación de cuenta por valores, preparación de baja con reintento y acceso a Apple condicionado al resumen, fila de administrador compacta, límites de tiendas y cierre unificado de hojas informativas. El escenario de recuperación carece de tienda de suscripciones. El escenario Premium sí presenta la oferta.

**Verificación local** en iPhone 17 simulado, iOS 27.2. Fast 361, Integration 14 y ShoppingUI 10, sin fallos finales. ShoppingUI se dividió en tres grupos al superar el tiempo de Xcode. Se corrigió la disposición de Deshacer junto a Añadir y se repitió la recuperación del dictado. Fast detectó la pérdida del aviso interno, corregida manteniendo la información en el modelo. Se repitieron Fast, Integration y la prueba de envío pendiente. El validador de diseño superó 71 pares y 26 recursos en cuatro variantes.

Quedan pendientes la instalación y la comprobación física de los cambios, incluida la percepción de vibración, las tiendas sin bloqueo, Premium, el alta correcta y voz/IA. Se mantienen las demás limitaciones de P9 y la publicación web de #54. Sin cambios en producción, commit, push ni PR.

## Segunda ronda física, pasos 65–114 · 21 y 22 de diciembre
iPhone 16, Smart List 1.0 (11), Debug, español y modo oscuro. Datos de prueba en memoria con fallo simulado de envío.

- **65–70.** En Casa se ven dos productos de borrador. Buscar «Dia» encuentra Día Norte, seleccionar cierra el teclado y conserva el texto. Cabecera compacta y campo de cuatro líneas al escribir. El cursor se situó donde se tocó.
- **71–84.** Eliminar y deshacer devuelve la leche en su posición, con 2 briks. «Seguir editando» conserva 2 unidades pero pierde el teclado. Tocar el nombre de tienda edita texto y solo la flecha abre opciones. El pan cambia a Día Norte y el borrador se agrupa correctamente. Cancelar el vaciado conserva ambos productos. Cerrar conserva texto, selección y contador.
- **85–100.** Navegación de vuelta sin duplicaciones. Sin envío pendiente, archivar y restaurar Día Norte cambia los contadores 2→1→2 y 1→2→1. Casa vuelve sin selección. El borrador conserva ambos destinos y cantidades. Mercadona Centro con dos pendientes no ofrece acción ni explicación al deslizar.
- **101–105.** Fallo y reintento con vibración leve perceptible, progreso y botón temporalmente bloqueado al reintentar. Tanto Ver como el documento muestran los dos productos en solo lectura. Cerrar conserva texto, aviso y contador.
- **106–114.** Sin aviso general repetido en Ajustes o Premium. Miembros y Tiendas explican las restricciones. Invitaciones aparece deshabilitado sin explicación. Con envío pendiente también se vuelve de Eliminar cuenta a Mi cuenta y a Ajustes en un toque por pantalla. El resumen no se carga. No se autenticó ni se eliminó ninguna cuenta. Cerrar Ajustes conserva el estado de Casa.

### Cambios acordados
Revisar háptica no percibida al eliminar, deshacer, guardar, archivar y restaurar. Simplificar editor, selector y vaciado, recuperar foco y cursor, usar ✓ accesible. Mejorar legibilidad de gestos, confirmaciones y bloqueos. Mover la X del envío a la izquierda y abreviar el error. Unificar indicadores de navegación, quitar contenedores redundantes en Miembros y Tiendas y alinear planes.

Esta ronda no acredita entrega al servidor, deduplicación real, compras, eliminación real ni persistencia tras reiniciar.

### P9 · Correcciones locales tras los pasos 65–114

- El borrador usa impacto medio al quitar y deshacer, y señal de éxito al guardar cambios. El editor recupera el foco y la selección tras «Seguir editando», desactiva ✓ sin cambios y abre la lista desde el nombre de la tienda. «Otra tienda» permite escribir. La papelera es directa cuando no hay un dictado reciente que descartar.
- Tiendas explica el bloqueo al deslizar sobre una tienda con productos pendientes. Las confirmaciones identifican la tienda en el título. Archivar y restaurar emiten la señal de éxito tras confirmar y actualizar. En esa revisión se conservaba el gesto nativo.
- La X del envío pendiente pasa a la izquierda y el error se abrevia. Ajustes explica el bloqueo de Invitaciones. Se simplifican los fondos en Miembros y Tiendas y se alinean los encabezados de Premium.

**Pruebas en iPhone 17 simulado con iOS 27.2**. Fast 361, Integration 14 y ShoppingUI 12 sin fallos finales. La primera prueba de Mercadona Centro no encontró la acción por etiqueta. Tras identificar la fila disponible y la acción por separado, pasó y verificó el aviso sin opción de archivar. El validador de diseño superó 71 pares y 26 recursos en cuatro variantes.

## P9 · iPhone 16 · Pasos 115–184 · 22 de diciembre de 2026

**Cerrada la ronda de correcciones en iPhone 16** con Smart List 1.0 (11) Debug, español, modo oscuro y datos sintéticos en memoria. Se instalaron varias compilaciones locales con ese mismo número. Cada repetición se limitó a los cambios de la ronda.

- **115–130 · Borrador y editor.** Quitar y deshacer recuperó la posición y la cantidad. «Seguir editando» devolvió el teclado y el cursor a la posición elegida dentro de la cantidad. El nombre abrió el selector y guardar actualizó la agrupación. Cancelar el vaciado conservó los dos productos.
- **131–158 · Tiendas y envío pendiente.** Se reprodujo el aviso amarillo al desbloquear. Archivar y restaurar Día Norte cambió las activas de 2 a 1 y de vuelta a 2, y las archivadas de 1 a 2 y de vuelta a 1. Se percibió la vibración al quitar, deshacer, guardar, archivar y restaurar. Tras el fallo simulado y el reintento se conservaron el texto de cuatro líneas y los dos productos revisados. Se comprobaron los avisos de bloqueo en Invitaciones, Miembros y Tiendas.
- **159–175 · Presentación.** Tras corregir la recarga, se conservaron los contadores sin actualización manual ni aviso amarillo. El gesto mantuvo legible el nombre largo de la tienda archivada. Se revisaron la X de envío pendiente, la alineación de Invitaciones y su explicación. Las alertas habían perdido jerarquía y aún se percibía un parpadeo al volver a Ajustes.
- **176–182 · Alertas nativas.** Se recuperó la jerarquía. Se aceptó el gris del sistema con mayor grosor. Ajustes volvió sin parpadeo perceptible. La confirmación siguió abierta al desbloquear con permisos vigentes. Persistía un destello en los controles de Tiendas.
- **183–184 · Última compilación.** En dos bloqueos de más de un minuto, el icono desplegado permaneció visible y la confirmación de Día Norte siguió abierta. El usuario no percibió parpadeo en ninguno de los dos controles. El último paso dejó el aviso abierto sin confirmar el archivo.

**Simulador iPhone 17, iOS 27.2.** Pasaron las pruebas específicas de reactivación y revocación del permiso. Se comprobó el archivo tras revalidar y, con una lectura simulada de cuatro segundos, «Archivar» deshabilitado, «Cancelar» disponible y cierre del aviso sin archivar ante la pérdida del permiso. Pasaron `testStoreActionsRecoverOnActivation` y `testRevalidationDismissesRevokedArchive`. El filtro individual de Fast para `activationRevalidatesVisibleStoresWithoutRepeatingChanges` seleccionó cero pruebas y no se contabiliza como aprobado. Los resultados de los planes completos corresponden a revisiones anteriores.

**Alcance pendiente.** Mantener abierta #58 para los casos restantes de la matriz V01–V14, la revisión de la entrega y la integración. Quedan el alta satisfactoria, voz y permisos reales, accesibilidad e idiomas, iPad y dos ventanas, y escenarios autorizados con cuentas y servicios reales. D1–D3 mantienen sus límites contractuales. Los enlaces públicos se coordinan con #54. No hace falta repetir los pasos 183–184 salvo cambio o regresión.

[Registro en #58](https://github.com/JFrancoG/SmartShoppingList/issues/58#issuecomment-7970513492)

### 23 de diciembre · Continuación de la prueba de cupo

En el iPhone, las cuatro altas aparecieron en su destino sin actualizar manualmente. El grupo Casa quedó con Mercadona Centro (3), Día Norte (2), Lidl sur (1) y una tienda archivada. El usuario informó de destellos al volver a primer plano y de ausencia de vibración al añadir y marcar. La vibración al confirmar el café coincidió con un envío sin confirmar. El doble de altas simulaba un fallo de transporte al confirmar compras.

Para retomar en Debug, iniciar con `-shopping-capacity-validation` como único argumento de escenario. Cada lanzamiento reconstruye los seis productos en memoria y deja las tres plazas ocupadas. Mantener la misma sesión durante el recorrido. El escenario de fallo y reintento sigue disponible con `-shopping-recovery-validation`.

En el simulador iPhone 17 con iOS 27.2 pasaron `testManualAdditionShowsDestination`, `testCapacityPurchaseAfterActivation` y `testRetryPurchasePreservesSelectionAndCompletes`. El recorrido de cupo comprobó que se puede cancelar el archivo, archivar después y restaurar por separado. Fast compiló para pruebas, pero Xcode indicó que las dos pruebas seleccionadas estaban deshabilitadas. No se computan como ejecutadas.

En el iPhone queda observar el icono de restaurar y la hoja al reactivar, marcar Café molido y comprobar la respuesta háptica. Confirmar la compra debe dejar Lidl sur vacía. Solo el archivo debe bajar el cupo a 2 de 3. Restaurar Tienda del barrio anterior requiere una acción aparte. Revisar el selector con contadores y, al final, una sola alta de prueba para comprobar el icono, el aviso y la vibración. No repetir las cuatro altas.

### 24 de diciembre · Pasos 208–224 y siguiente comprobación

En el iPhone 16 con datos de prueba, el usuario confirmó que tanto el icono desplegado como «Libera una plaza» permanecieron estables tras más de un minuto en segundo plano. Percibió vibración al marcar el café, archivar, restaurar y añadir Limones, pero no al confirmar la compra del café. Tras cancelar el aviso se mantuvo la selección. Al archivar se vio brevemente una hoja. El cupo pasó de 3 a 2 y de nuevo a 3 al restaurar por separado. El selector mostró 3, 2 y 0 pendientes, sin Lidl sur. El usuario confirmó el aviso de alta y la captura posterior mostró Limones, 1 kg y contador 1 sin refrescar.

La revisión siguiente separa la vibración de compra del aviso de la tienda abierta, cierra la hoja al confirmar el archivo, simplifica el aviso y cambia solo el color de los textos de ayuda. En el simulador iPhone 17 con iOS 27.2 pasaron `testEmptyManualPromptsWithoutSaving` y `testCapacityPurchaseAfterActivation`, incluidas las comprobaciones del ancho de los botones y el texto del aviso. Compilación Debug firmada para iPhone 16.

Comprobación física acotada con `-shopping-capacity-validation`. Revisar los textos de ayuda y cerrar el formulario vacío sin guardar. Revisar la explicación breve y los dos botones de «Libera una plaza». Confirmar el café precargado y comprobar la vibración. Revisar el aviso de archivo y comprobar si desapareció el destello al confirmar. No repetir altas, restauración ni ciclos en segundo plano salvo regresión.

### 24 de diciembre · Pasos 225–233 y reactivación de Casa

En el iPhone 16 se aceptó el tono de los textos de ayuda. Se comprobaron los botones del mismo ancho y el aviso abreviado. El usuario percibió vibración al marcar el café, confirmar la compra y archivar. Observó el cierre del aviso y la hoja sin destello. Casa quedó en 2 de 3 y Archivadas en 2 sin refresco manual. Bloque de liberación de plaza cerrado.

Al desbloquear, el usuario observó un parpadeo en el selector vacío y después con Mercadona Centro y sus tres productos. Durante la revalidación, el estilo de los botones atenuaba el contenido al deshabilitarse. Se mantiene la intensidad de las filas durante el refresco y se conserva el bloqueo de interacción.

En iPhone 17 simulado con iOS 27.2, `testHomeAppearanceDuringReactivation` falló antes del ajuste en la comparación del selector vacío y pasó después. Con respuesta demorada solo para la prueba, compara las capturas del selector vacío, el selector con tienda y Arroz integral antes y durante la revalidación y comprueba el bloqueo y la recuperación de los controles.

Pasos 234 y 235 superados en el iPhone 16 con `-shopping-capacity-validation` sin demora artificial. Tras el bloqueo automático y el desbloqueo, el usuario no percibió parpadeos en «Selecciona una tienda» (234) ni en el nombre de Mercadona Centro, el contador o la lista de tres productos (235). Sin marcar productos, actualizar manualmente ni repetir altas o liberación de plaza. Comprobación del parpadeo de Casa cerrada.

### 27 de diciembre · Pasos 236–329 y reanudación en el 330

En el iPhone 16 se revisaron las acciones de Casa, la edición y la cancelación, el dictado simulado, la revisión por entradas, el vaciado cancelado, el descarte y Deshacer. El mensaje «Producto eliminado» se pudo leer al enfocarlo. Al volver al borrador aparecían ambas filas en «Todo el borrador». La confirmación conjunta dejó Yogurts con cantidad 6 en Mercadona Centro (4 pendientes) y cantidad 8 en Día Norte (3 pendientes) sin refrescar. La confirmación produjo vibración. El usuario vio brevemente «Productos añadidos» y «Ver». VoiceOver volvió a «Datos de prueba» tanto al confirmar como al cambiar de tienda.

La revisión separa la apertura desde el icono de la revisión de entradas nuevas, saca el selector de la lista, adapta la altura a las filas visibles y distingue las acciones homónimas. Ajusta etiquetas, foco y señales al desmarcar y mover productos. El aviso de resultado dispone de cierre propio y de una acción «Ver» más grande. El temporizador de diez segundos se inicia con el aviso visible y se suspende con VoiceOver.

Reanudar en el paso 330 con `-shopping-voiceover-validation` en Debug. Casa incluye un borrador local con dos Yogurts en Mercadona Centro (6 y 8, última entrada 8). Para aislar el aviso se puede añadir `-preview-addition-result`, que presenta un resultado simulado sobre dos filas existentes sin enviar productos. Primer gesto con VoiceOver en Casa, un toque en el icono de borrador para escuchar su contador. Verificar solo las etiquetas, la presentación, los retornos de foco, las vibraciones modificadas y la lectura y permanencia del aviso. No repetir altas, liberación de plaza ni el recorrido completo del borrador. Cerrar el bloque cuando las diferencias estén comprobadas o haya una incidencia concreta identificada. La voz, el foco efectivo y las vibraciones siguen pendientes del iPhone.

En el simulador iPhone 17 pasaron las tres pruebas dirigidas de ShoppingUI (`testVoiceOverReviewStartsWithEntireDraftAndDistinguishesRows`, `testExistingProductFieldLabelsAndSaveState` y `testAdditionNoticeCanBeReadAndDismissedWithoutSubmitting`). Se verificaron el singular accesible, la distinción de filas, las etiquetas y estado inicial de Guardar, el tamaño mínimo de Ver de 80 × 48 puntos, la permanencia del aviso durante tres segundos y su cierre. Tras los últimos ajustes de foco se compiló Debug 1.0 (11) para iPhone16 de Jesús sin avisos de compilación y se verificó la firma local. Sin instalación en este paso.

### 27 de diciembre · iPhone 16, pasos 330–387

Se comprobó la apertura del borrador completo, la lectura del contador, la identificación de filas homónimas, el cambio de tienda con vibración, la altura de «Solo nuevos» y la locución «Añadir un producto». El editor del borrador recuperó el campo y el teclado. Al descartar volvió al lápiz. El cierre de «Revisar» devolvió el foco a «Borrador». Al elegir Mercadona Centro se anunció el selector con tres pendientes. Se percibió vibración al marcar y desmarcar. Guardar anunció su estado sin «Seleccionado». Se descartan repeticiones de estos recorridos.

El ciclo completo del rotor observado dos veces fue Editar, Quitar, Quitar, Editar y Activar. En el paso 372, «Seguir editando» volvió a Cerrar sin teclado aunque conservó 3 briks. El descarte posterior mantuvo 2 briks. Durante el dictado simulado el foco saltó a Arroz integral. Al terminar se anunció «Revisar». El usuario verificó «Descartar última entrada» y el retorno desde el menú.

El aviso simulado se anunció y siguió visible más de diez segundos con VoiceOver. Al desactivar VoiceOver para AirDrop desapareció. La secuencia fue mensaje, Ver y Cerrar. Cerrar devolvió el foco al selector. Ver abrió Mercadona Centro y enfocó Leche sin lactosa. No consta si vibró y no se requiere repetir esa activación. La captura mostró un botón Ver más alto que la X.

### Reanudación en el paso 388

Usar Debug con `-shopping-voiceover-validation -preview-addition-result`. Primer gesto, tocar una vez «Ver» para escuchar la nueva pista y comparar su altura con la X. Comprobar solo los cambios del selector, un ciclo completo del rotor, la vuelta a Cantidad con teclado y cursor, las etiquetas de tienda y el foco durante el dictado. No repetir altas, liberación de plaza, confirmaciones, conservación del borrador ni el recorrido completo. La prueba física de los cambios se mantiene separada de las comprobaciones del simulador.

Compilación Debug 1.0 (11) de las 22:05:52 preparada para iPhone16 de Jesús, firma local verificada y sin avisos de compilación. No se instaló en esta fase. En iPhone 17 simulado pasaron seis comprobaciones dirigidas de ShoppingUI tras ajustar las etiquetas y consultar los selectores por su rol de botón desplegable. Cubren la continuación de la escritura en Cantidad sin tocarla de nuevo, el tamaño y cierre del aviso simulado, los contadores singular y plural, la apertura del menú de edición, los menús del borrador y la exposición del estado de dictado y del control de parada. También pasaron la validación del sistema de diseño y `git diff --check`. Falta comprobar en el dispositivo las locuciones, el ciclo del rotor y los cambios efectivos de foco. Los campos conservan la edición nativa y su marco visual sobre el valor editable.

### Bloque de correcciones de VoiceOver cerrado en el paso 413

Validación física del 27 de diciembre de 2026 en iPhone 16 con datos de prueba.

- Pasos 388–400. Se verificaron la pista y el tamaño de «Ver», el foco en «Cambiar tienda», los contadores en singular y plural y el retorno al selector. El rotor recorrió «Quitar», «Editar» y «Activar, por omisión» sin duplicados. El editor anunció «Tienda» con un único rol de botón desplegable.
- Pasos 401–405. «Seguir editando» recuperó teclado, foco en «Cantidad», valor «3 briks» y anuncio de inserción al final. Al descartar se conservaron «2 briks». El foco pasó a «Dictando» al iniciar el dictado y al campo de entrada al cancelarlo.
- Pasos 406–410. Los selectores del borrador y del editor anunciaron el rol una sola vez. «Otra tienda» enfocó el campo con «Nombre de la nueva tienda». Al seguir editando, VoiceOver leyó «Indica una tienda». Tras descartar y cerrar se volvió a «Borrador, dos productos, botón» sin confirmar productos.
- Paso 411. El cursor tampoco se distinguía al iniciar la edición de «Cantidad» con VoiceOver. Las capturas mostraron que el extremo derecho del marco coincidía con la posición del cursor al final del texto.
- Pasos 412–413. Con Debug 1.0 (11) de las 22:47:48 y el margen horizontal de seis puntos, Jesús confirmó que el cursor verde parpadeaba separado del marco de VoiceOver al final de «2 briks» y «Leche sin lactosa». No modificó los valores. Se cierra este bloque sin repetir recorridos ya validados.

### Regresión del 27 de diciembre tras el paso 413

Xcode 27.3 (27C46), simulador iPhone 17 con iOS 27.3. Fast pasó 363 pruebas e Integration 14 según los resúmenes de xcresult. ShoppingUI pasó los 29 métodos habilitados de ShoppingHomeUITests. En total se verificaron 406 pruebas distintas, sin fallos pendientes. Se restablecieron Fast y el destino físico sin lanzar pruebas en el teléfono.

La primera ejecución de ShoppingUI superó el límite de 300 segundos después de nueve pruebas superadas. El primer reintento de `testDraftUndoAndDiscardChanges` también se canceló tras esperas de XCTest por las animaciones. Se verificaron los otros 19 métodos en cuatro grupos y el caso de descarte pasó aislado sin cambiar las aserciones. El recuento excluye las ejecuciones canceladas. Se comprobó el resultado de cada método habilitado.

Pasaron los validadores de contrato (40 operaciones, 134 ejemplos positivos y 50 peticiones negativas), diseño (71 pares y 26 recursos en cuatro variantes) y web (10 páginas y 122 referencias). No se repitió ShoppingWeb ni se validaron destinos públicos en esta ronda.

La aceptación física en español con datos locales cubre las altas, la liberación de plaza y el bloque de VoiceOver hasta el paso 413. No repetir estos recorridos salvo cambios o regresiones. Para completar P9 quedan los casos de la matriz sin evidencia, en particular voz y permisos reales, ajustes de accesibilidad e idiomas, teclado físico, respuesta háptica en repeticiones, iPad y dos ventanas, recuperación y conflictos entre cuentas con servicios autorizados. Se mantienen los límites D1–D3 y la coordinación de los enlaces con #54. La integración depende de la revisión y de la CI de la PR #60.

### Dictado y permisos del 28 de diciembre, pasos 414–447

- En el iPhone 16, el dictado real reconoció yogures y manzanas con sus cantidades y tiendas. Se detectaron locuciones de VoiceOver en la transcripción y desapariciones del texto parcial. Tras los primeros cambios se mantuvo el texto, con vibración al iniciar, terminar y enviar.
- En los pasos 432–438 se reconoció la frase de los yogures sin añadir «Pantalla atenuada». El aviso de fallo simulado se mostró completo y recibió el foco tanto al terminar como al reenviar.
- En los pasos 439–446 se verificaron la denegación del micrófono, la lectura del aviso, la apertura directa de Ajustes y el inicio tras restablecer el permiso. En la vuelta se observó otro proceso y otro grupo. En silencio apareció «D.» y tras la captura apareció «Capturas». El bloqueo conservó el texto. No se llegó a probar la X del paso 448.
- Debug 1.0 (11) de las 22:14:23. Con `-shopping-ai-validation -real-dictation` se recuerda el escenario en la misma instalación, con lista en memoria. El aviso «Simulación local · Dictado real» permite salir en el siguiente arranque. Reiniciar sin argumentos conserva el modo y reinicia el borrador. Fast 367 y tres casos dirigidos de ShoppingUI pasaron en iPhone 17 simulado, incluidos reinicio sin argumentos y cancelación. Firma verificada.
- Pendiente desde 448 en el iPhone. Comprobar el distintivo, silencio inicial, captura con VoiceOver y cancelación con la X. La detección de fragmentos aislados por tiempo es heurística. No repetir permisos ni confirmar productos.

### Dictado local, pasos 448–450

El iPhone mostró «Casa» y VoiceOver anunció «Simulación local, dictado real, botón». En silencio se observó una D fugaz, un punto aislado y, tras la captura, «.par.». La X retiró todo el texto y devolvió el foco al campo de compra vacío.

La compilación Debug 1.0 (11) de las 22:39:08 ignora puntuación inicial aislada y retiene los fragmentos provisionales de hasta tres letras o cifras con VoiceOver hasta que se amplían o confirman. Se mantienen los productos cortos confirmados. Fast pasó 370 pruebas y ShoppingUI tres casos dirigidos en el iPhone 17 simulado. El segundo arranque con una lista vacía de argumentos mantuvo «Casa» y el distintivo local. Firma verificada sin instalar. Desde el paso 451 queda la comprobación física del reinicio sin argumentos y de los fragmentos en silencio y al hacer la captura. No repetir permisos.

### Inicio del dictado con VoiceOver, pasos 451–458

El iPhone conservó «Casa» y el distintivo local en el segundo arranque sin argumentos. Tras el silencio inicial apareció «tando.». La captura no añadió texto. La locución del usuario sustituyó el fragmento y la revisión mostró solo Manzanas, dos kilos, Día Norte. Se cerró sin confirmar. En el siguiente intento apareció «tado.» a los 4–5 segundos. El bloqueo interrumpió el paso 458 antes de pulsar Terminar y dejó ese texto en el campo.

Debug 1.0 (11) de las 22:57:34. El foco se mueve durante la preparación. El iPhone encola «Habla después de la vibración.» y espera la notificación de finalización de ese aviso antes de iniciar la captura. El límite de espera de diez segundos cancela el inicio si no hay confirmación. Se retiraron las exclusiones léxicas del anuncio inicial. Fast pasó 374 pruebas y ShoppingUI los dos casos de parada y cancelación en el iPhone 17 simulado. Firma y localización verificadas, sin instalación.

Pendiente desde el paso 459 en el iPhone. Comprobar la secuencia de anuncio, vibración y silencio, terminar sin hablar y verificar una frase al empezar tras la vibración. No repetir permisos ni el reinicio del escenario.

Paso 459 pendiente de repetir. En el iPhone, VoiceOver anunció «Iniciar dictado, Dictando» y leyó el aviso «El dictado no se ha iniciado». La captura no permite distinguir una interrupción de la locución de la falta de confirmación.

Debug 1.0 (11) de las 23:10:05. Si se interrumpe el anuncio o falta la confirmación, la app continúa tras una espera limitada siempre que siga activa y el usuario no haya cancelado. Fast pasó 375 pruebas. Firma verificada. Pendiente de instalar y comprobar el inicio con VoiceOver.

Pasos 459–463 en el iPhone. Tras 50 segundos en silencio, terminar dejó el campo vacío. En el siguiente intento se solaparon la indicación y «Dictando». La primera frase se perdió y apareció «pantalla atenada.». La segunda frase conservó ese prefijo. Cancelar vació el campo y devolvió el foco.

Preparación del paso 464. Con VoiceOver, la indicación tiene prioridad alta y la señal de inicio más intensa espera la primera muestra solicitada por el analizador. La app suspende la atenuación automática durante la preparación y la captura y restaura el valor previo al terminar, cancelar o fallar. Fast pasó 377 pruebas y ShoppingUI los dos casos de parada y cancelación en el iPhone 17 simulado. Falta validar en el iPhone la primera frase al vibrar y el silencio prolongado sin atenuación. Sin repetir permisos.

### Pasos 464–466 y preparación del 467

En el iPhone se oyó «Dictando, habla después de la vibración, dic ... tando» con una vibración ligera. Sin dictar, una notificación leída por VoiceOver dejó «Salud.» delante de la frase posterior. Cancelar eliminó la transcripción y devolvió el foco al campo vacío.

Para el micrófono real de la compra, la indicación pasa a la pista del botón y se usa [startsMediaSession](https://developer.apple.com/documentation/swiftui/accessibilitytraits/startsmediasession). Se retiran el anuncio programado y el desplazamiento automático del foco al estado al empezar a grabar. La señal háptica sigue esperando la primera muestra. Con VoiceOver y altavoz integrado se intenta primero la [cancelación de eco del altavoz](https://developer.apple.com/documentation/avfaudio/avaudiosession/setprefersechocancelledinput(_:)) y se comprueba su activación. Si falla, se intenta procesamiento de voz y se conserva la captura nativa como último recurso. No se clasifica al hablante ni se descartan palabras de notificaciones por su contenido.

Paso 467 pendiente en el iPhone. Comprobar el arranque y el comienzo de la frase tras la vibración. Comprobar por separado si una notificación de prueba inocua se incorpora al texto. El silencio sin una notificación no valida este último caso.

Fast pasó 376 pruebas y ShoppingUI los dos casos de parada y cancelación en el iPhone 17 simulado. Debug 1.0 (11) con firma verificada, pendiente de instalación.

### Pasos 467–474 · Dictado con VoiceOver en el iPhone 16

Validación manual comunicada por el usuario en iPhone 16, simulación local con dictado real, Debug 1.0 (11) de las 23:41:16.

- 467–468. El micrófono anunció «Iniciar dictado, botón, habla después de la vibración». Arranque sin locución, vibración ligera y 15 segundos sin texto.
- 469. La lectura de «Cancelar, botón» y la de una notificación completa de correo no generaron texto.
- 470–472. Frase completa de las manzanas. Revisar recibió el foco como encabezamiento y mostró solo Manzanas, dos kilos, «Díanorte». Queda sin determinar en qué fase se unió el nombre de la tienda. Cerrar devolvió el foco a Borrador, un producto, sin confirmar.
- 473–474. Al vibrar se dictó «Añade seis yogures en Mercadona Centro» y apareció íntegra sin locución inicial. Cancelar dejó vacío «Añadir…» y devolvió el foco al campo.

Bloque cerrado para las condiciones probadas. No se confirmó ningún producto.

### Regresión del 29 de diciembre tras el paso 474

Pasaron 422 pruebas de iOS en iPhone 17 simulado con iOS 27.3 (Fast 376, Integration 14 y ShoppingUI 32), 212 pruebas del servidor con PostgreSQL aislado y los validadores de contrato, diseño y web. Tras el límite de 300 s del cliente de Xcode se completaron los 24 casos restantes en seis grupos. Se verificaron los 32 identificadores en los informes xcresult. ShoppingWeb y los destinos públicos no se repitieron.

El primer intento local del servidor no tenía PostgreSQL disponible. La repetición completa pasó en 14 suites con una base temporal. Se comprobó el contrato con 40 operaciones, 134 ejemplos positivos y 50 peticiones negativas, el diseño con 71 pares y 26 recursos en cuatro variantes y la web con 10 páginas y 122 referencias.
