# Plan de implementación

Fecha de creación: 18 de septiembre de 2026. Última revisión: 15 de diciembre de 2026.

Especificación de referencia: [MVP aprobado](mvp-spec.md). Este documento conserva las fases, dependencias y condiciones para avanzar; no amplía el contrato funcional ni registra el progreso de cada tarea.

Las decisiones y ensayos fechados describen el momento indicado, incluidos sus pendientes de entonces. Las condiciones de cierre vigentes se concretan en [fases 4 y 5](#fases-4-y-5-entrega-reproducible-y-margen); el estado operativo de cada bloque permanece en GitHub Issues.

## Organización y seguimiento

Una persona desarrolla con ayuda de Codex, con jornadas disponibles de 4–8 horas. La planificación no depende de disponer siempre de ocho horas ni trata la generación de código como sustituto de las comprobaciones reales.

| Lugar | Responsabilidad |
|---|---|
| [Especificación](mvp-spec.md) | Alcance aprobado, reglas funcionales y criterios de aceptación |
| [Contrato técnico](contracts/mvp-api.md) | Tipos y operaciones compartidos, integridad, sesiones, invitaciones y conflictos; ejemplos verificables |
| [Sistema de diseño](design-system.md) y [accesibilidad](accessibility.md) | Tokens y componentes, pares permitidos, criterios de interfaz y protocolo de comprobación; fuentes y ratios enlazados |
| Este plan | Fases, ventanas objetivo, dependencias y resultados esperados |
| [GitHub Issues](https://github.com/JFrancoG/SmartShoppingList/issues) | Plan de cada bloque, situación, bloqueos, decisiones de ejecución y evidencia de cierre |

GitHub Issues es el único seguimiento operativo. El [hito «MVP · September 27»](https://github.com/JFrancoG/SmartShoppingList/milestone/1) agrupa el trabajo de la entrega. El correo final de la organización, facilitado por el usuario el 27, confirma el formulario de entrega y su cierre a las 23:30 CET de ese día: repositorio GitHub público, una entrega por equipo con el email del registro y evaluación de commits anteriores al cierre. Permite reenviar el formulario hasta esa hora. El 27 de septiembre, antes del cierre, el usuario confirma que la demo está grabada y la entrega realizada; se registra en la [evidencia de entrega](validation/release-2026-09-27.md#entrega-del-hackathon). El porcentaje del hito sólo representa las issues creadas, no todo el alcance del MVP.

Se detallan las unidades del bloque inmediato. Las fases posteriores permanecen aquí hasta que corresponda concretarlas en issues. No se crean tareas por conversación, archivo o commit, ni issues retrospectivas para trabajos ya entregados. Tampoco se mantiene una segunda lista de estados en un archivo de progreso.

Cada issue contiene resultado, fuentes, alcance, plan vigente identificado como Draft o Approved, dependencias, criterios de aceptación y validación prevista. Su descripción identifica si está pendiente, en curso o bloqueada; crearla no significa empezar la implementación. Al cambiar materialmente el plan se actualiza la descripción y se añade un comentario fechado con la decisión, su motivo y evidencia. Las decisiones duraderas se reflejan en la spec o en el documento técnico correspondiente.

La evidencia se registra en la issue con fecha, entorno, resultados y referencia al commit o PR. Los informes extensos pueden guardarse en archivos enlazados. Una issue se cierra cuando cumple sus criterios, se valida y sus cambios están entregados en `main`; compilar pruebas, abrir una PR o escribir un plan no equivale a completar el trabajo.

## Preparación de producción después del alcance Sandbox

La [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) reúne la preparación de distribución,
requisitos dentro de la app, migración del backend real, App Store Connect y publicación controlada.
Parte del alcance Sandbox cerrado en #39, sin extender esa evidencia a distribución ni producción.

### Avance del 15 de diciembre

- [Servidor y recuperación](validation/issue-54-backend-recovery.md). Se verificaron localmente los diagnósticos, la separación de permisos y la restauración cifrada con reaplicación de bajas. Quedan las pruebas distribuidas, la configuración del proveedor y un registro de bajas duradero e independiente.
- [Derechos de privacidad](legal/atencion-derechos.md). Ocho pruebas sintéticas superadas. Falta validar la entrega segura y la retirada efectiva del correo.
- [Ficha de España](app-store/README.md) y [estudio de lanzamiento gratuito](app-store/lanzamiento-gratuito.md). Se aprueba e implementa el máximo gratuito de **50 pendientes por tienda**. El [contrato de cupos](contracts/store-quotas.md) mantiene un grupo y tres tiendas activas. El despliegue queda pendiente. Como referencia para Premium se mantienen 1,99 €/mes y 12,99 €/año. Sin activación comercial.
- Permanecen abiertos el [seguimiento de proveedores](https://github.com/JFrancoG/SmartShoppingList/issues/54#issuecomment-7748885866), la publicación legal y la decisión de despliegue. Coordinar cambios de interfaz y capturas con #58.

### Antecedentes y evidencias

El 18/11 quedó operativo `soporte@jesusfranco.dev` con la cuenta Zimbra Starter incluida.
El correo de prueba llegó a Zimbra desde Gmail y la respuesta llegó a la bandeja de entrada de Gmail.
[Prueba de envío y recepción en #54](https://github.com/JFrancoG/SmartShoppingList/issues/54#issuecomment-6985539683).

Los dos CNAME de DKIM están publicados en Cloudflare en modo «Solo DNS» y el diagnóstico de Zimbra
muestra «Configuración OK». A las 18:08 CET, Gmail recibió otro correo de soporte y confirmó
`dkim=pass` con el dominio firmante `jesusfranco.dev` y el selector `ovhmo-selector-1`, además de
`spf=pass`. [Verificación de DKIM en #54](https://github.com/JFrancoG/SmartShoppingList/issues/54#issuecomment-6985822971).

El pedido entregado el 9/11 incluye una cuenta Zimbra Starter anual con el dominio. El área de cliente
confirma que el 7/11 se aceptaron las condiciones de Zimbra y el acuerdo de tratamiento con OVH Hispano SL.
El 14/12 se revisó el caso de soporte de noviembre, contestado el 20/11 y cerrado automáticamente el 27/11.
Soporte indica 30 días de recuperación desde la retirada de la papelera, un año de disponibilidad
de registros de acceso, envíos y conexiones y ausencia de segundo factor para el buzón. La ficha
comercial anuncia 14 días de restauración. Los 15 días tras la baja corresponden al servicio completo.
Quedan por conciliar los plazos, confirmar la purga efectiva, los accesos internacionales y las garantías
del buzón, y probar el borrado de consultas dentro de los 12 meses desde el cierre.
[Ficha del proveedor y consulta enviada al delegado el 14/12](legal/ovh-zimbra-starter.md) · [Borradores ES](legal/README.md).

La [revisión de Railway y Cloudflare](legal/railway-cloudflare.md) del 14/12 confirma la región
de Ámsterdam en producción y Sandbox. El espacio de Railway no registra un DPA y cada volumen
tiene una copia visible sin programación recurrente. Antes del lanzamiento quedan pendientes
la formalización, las garantías de transferencia, la verificación de copias y registros y el acceso
a las páginas legales, que en la última comprobación devolvieron errores 521 y 525 a través de Cloudflare.

El 14/12 se [desactivó Web Analytics](https://github.com/JFrancoG/SmartShoppingList/issues/54#issuecomment-7715888553) y se verificó el ajuste tras recargar el panel. El [ensayo local](../web/README.md) incluye la portada personal en la raíz y Smart List en `/smart-list/`, en español e inglés. Las diez páginas pasaron las comprobaciones locales. Falta sustituir los resúmenes legales por textos aprobados y verificar el comportamiento tras publicar.

El 15/12 se [consultó a Railway](https://github.com/JFrancoG/SmartShoppingList/issues/54#issuecomment-7717821350) y se [revisó el contrato de Cloudflare](https://github.com/JFrancoG/SmartShoppingList/issues/54#issuecomment-7717906075). El acuerdo de autoservicio incorpora el DPA para los datos cubiertos. Quedan por contrastar la versión aplicable, las visitas de adolescentes, las transferencias y la eliminación efectiva de registros frente al objetivo de 30 días. La [consulta a Cloudflare](https://github.com/JFrancoG/SmartShoppingList/issues/54#issuecomment-7718187214) se envió el 15/12 y queda pendiente de respuesta.

El 15/12 respondieron Railway y el Ministerio. Hobby admite el uso comercial. Los registros de Railway se conservan 90 días en Estados Unidos sin borrado selectivo. Resolver la discrepancia con los 30 días aprobados, el DPA, el alcance para 14 y 15 años y las transferencias. La [revisión legal](legal/README.md) distingue la identificación del prestador de la declaración de comerciante de Apple. Verificar la fase gratuita y completar los datos exigibles antes de publicar. Los borradores locales no implican aprobación de nuevos plazos.

La [muestra de registros de Railway](https://github.com/JFrancoG/SmartShoppingList/issues/54#issuecomment-7733830526) del 15/12 confirma IP y agente de usuario en HTTP y rutas con identificadores de grupo y tienda tanto en HTTP como en la salida de Vapor en Sandbox. Minimizar cada capa y comprobar errores con valores sintéticos antes de publicar. Véase el [inventario y alcance](legal/railway-cloudflare.md).

[Corrección local y respuesta de Railway](https://github.com/JFrancoG/SmartShoppingList/issues/54#issuecomment-7734456137) del 15/12. Se sustituyeron los registros predeterminados de Vapor por plantillas de ruta, estado y duración agrupada. Pasaron 207 pruebas locales del servidor con PostgreSQL, incluidas dos nuevas de privacidad. Railway confirmó que no admite exclusiones ni anonimización por campo. Falta validar en Sandbox tras un despliegue autorizado y decidir cómo reducir los identificadores de ruta y resolver la conservación y las transferencias.

La [PR #57](https://github.com/JFrancoG/SmartShoppingList/pull/57) integra la build 11 en main.
La [validación en dispositivos y simulador](https://github.com/JFrancoG/SmartShoppingList/issues/54#issuecomment-7713008201)
cubre la recuperación tras una eliminación sin conexión. Siguen pendientes los requisitos de producción.

El siguiente bloque dispone de [borradores de Privacidad y Términos](legal/README.md) y un
[diseño de eliminación de cuenta](architecture/account-deletion.md). El 9/11 el propietario aprueba
grupos pendientes de administración con asunción voluntaria, bloqueo inmediato y objetivo de purga
en 24 horas, copias de hasta 30 días, logs de hasta 30 días, soporte hasta 12 meses tras cerrar la consulta
y recuperación de Premium vigente mediante Restaurar compras, sin recuperar datos borrados.
Autoriza actualizar los borradores e iniciar la implementación local en
`codex/issue-54-privacy-account-deletion`. La implementación local incorpora proceso persistente,
reautenticación específica, purga y señal explícita para otros dispositivos, grupos pendientes,
recuperación de Premium acreditada con App Attest y contrato **0.6**. El propietario aprueba
retirar texto histórico incierto con aviso previo, conservando contenido ajeno demostrado.
Eliminar cuenta y mis datos es independiente de salir de un grupo y cerrar sesión.
La activación requiere cliente compatible, validación Apple/TestFlight, copia/restauración,
retenciones verificadas y textos públicos completos; esta implementación no despliega servicios.
La [validación local de eliminación](validation/issue-54-account-deletion-local.md) separa las pruebas
automatizadas de los ensayos con Apple y dispositivos pendientes. El
[procedimiento de ensayo](validation/issue-54-account-deletion-rehearsal.md) prepara Sandbox y
TestFlight Internal Only con identidades dedicadas; no ejecuta borrados ni cambios en producción.
El [diseño de entornos de distribución](architecture/distribution-environments.md) está aprobado para
implementación local: arranque antes de sesión/datos, App Intents, compras e invitaciones separados.
La [validación de #54](validation/issue-54-distribution-environments.md) registra 441 ejecuciones Fast y
21 Integration correctas. El ensayo físico del build comercial **1.0 (3)** detecta que el aviso Sandbox
oculta Ajustes; la corrección pasa la validación local. **1.0 (4)** tiene Archive validado y está
**En pruebas** en TestFlight Internal Only para **core**. El 30/10 Apple y la base Sandbox confirman que
la suscripción previa del iPhone 16 caducó el 29/10 a las 19:58:41 CET; Gratis tras restaurar es coherente
con ese estado. Se conservan los datos de prueba. La nueva compra mensual desde el build distribuido
muestra Premium y coincide con Apple y el backend: **30/10 12:33:33–13:03:33 CET**, autorrenovación activa,
transacción registrada y titular coincidente. El propietario confirma que reiniciar conserva datos y
Premium, y que restaurar una vez mantiene Premium. También acepta Ajustes y Datos de prueba desde
Añadir y Comprar sin solapamientos, incluido texto al máximo. La V2 de compra queda correlacionada por
UUID/hash con Apple (**SUBSCRIBED / RESUBSCRIBE, SUCCESS**). El dictado y envío del producto de prueba
a Test1/Aldi quedan aceptados, conservando Alpro. Siri abre la app y añade directamente a esa lista;
la primera renovación **13:03:33–13:33:33 CET** y su V2 **DID_RENEW / SUCCESS** coinciden con el backend.
El 7/11 se confirma también el segundo cliente de TestFlight en el iPhone 11: incorporación a Test1,
alta visible una sola vez en el 16 y compra reflejada en ambos, conservando Alpro y los otros productos.
La recuperación de conexión restaura automáticamente el contexto; VoiceOver permite abrir/cerrar
Datos de prueba y Ajustes sin perder el foco. Se conservan estas aceptaciones para no repetirlas.
Los tres hallazgos de #49 —invitación al cambiar grupo, mensajes de ausencia de grupo sin red y avisos y
refrescos al volver a primer plano— tienen corrección local y 481 ejecuciones Fast correctas. La
consolidación Git y el siguiente Archive interno dan paso a una regresión física acotada de esos cambios.
El 503 de AASA Sandbox está corregido y verificado por HTTPS. El feedback al restaurar sin derecho
activo y los demás requisitos de publicación conservan sus gates; no cambian el contrato 0.5.

## CI mínimo antes de la entrega

El 25 de septiembre se autoriza [#26: CI mínimo de servidor y contrato](https://github.com/JFrancoG/SmartShoppingList/issues/26), con un máximo de una hora de configuración. GitHub Actions ejecutará las pruebas existentes del servidor con PostgreSQL temporal y los validadores de contrato y colores. La [configuración](setup/ci.md) mantiene separados este control automático, las pruebas físicas y el despliegue. CI de iOS queda para después del MVP; el resultado real y la entrega se registran en la issue.

## Fases y resultados

| Fase | Ventana objetivo | Resultado verificable |
|---|---|---|
| 0. Definición | 18–19 septiembre | Spec aprobada, requisitos de arranque y organización del trabajo concretados |
| 1. Preparación y pruebas iniciales | 19–20 septiembre | Entrada manual en físico, voz/IA con evidencia de su entorno y colaboración mínima desplegada por HTTPS |
| 2. Recorrido funcional | 21–23 septiembre | Las dos pestañas completan los flujos del grupo y las compras |
| 3. Validación y acabado | 24–25 septiembre | Casos de error, concurrencia, accesibilidad y persistencia comprobados |
| 4. Preparación de entrega | 26 septiembre | Código congelado, instrucciones verificadas y demostración reproducible |
| 5. Margen y entrega | 27 septiembre | Incidencias de cierre resueltas y repositorio entregado por el canal oficial |

Estas fechas son objetivos, no evidencia de trabajo realizado. Las pruebas acompañan a la implementación desde la fase 1. Se congelan funcionalidades al finalizar el 25; el 27 no se reserva para añadir nada nuevo.

## Bloques iniciales: fases 0 y 1

| Issue | Resultado | Dependencias |
|---|---|---|
| [#1: viabilidad de Vapor y PostgreSQL](https://github.com/JFrancoG/SmartShoppingList/issues/1) | Arranque, persistencia, pruebas ejecutadas, verificación técnica de identidad Apple y contenedor Linux | Entorno local y toolchain compatibles; coordinar identidad con #2 |
| [#2: contrato mínimo](https://github.com/JFrancoG/SmartShoppingList/issues/2) | Esquema y contrato de identidad, grupos, invitaciones y productos | Puede avanzar junto a #1; concreta reglas de sesión, reintentos y conflictos |
| [#3: entrada e interpretación en iOS](https://github.com/JFrancoG/SmartShoppingList/issues/3) | Borrador editable, adaptadores Speech/Foundation Models y reglas verificadas con Swift Testing | Tipos y límites de #2; validación real separada en #7 |
| [#7: validación real del borrador](https://github.com/JFrancoG/SmartShoppingList/issues/7) | Entrada manual física, voz/IA verificadas en su entorno y accesibilidad con interacción | Implementación de #3, dispositivo y modelos disponibles |
| [#4: recorrido compartido con dos usuarios](https://github.com/JFrancoG/SmartShoppingList/issues/4) | Identidad, invitación y producto compartido persistente, comprobados por HTTPS | #1 y #2; implementación de #3 y evidencia de #7 para cerrar la integración del borrador; capacidades Apple y alojamiento |

El primer bloque técnico es [#1](https://github.com/JFrancoG/SmartShoppingList/issues/1). El [contrato de #2](contracts/mvp-api.md) incluye OpenAPI, ejemplos y una matriz de aceptación para los bloques de implementación. El estado vigente y el siguiente paso concreto se consultan en cada issue.

El 19 de septiembre el usuario autorizó entregar y cerrar #3, manteniendo pendientes sus comprobaciones reales. Se separan expresamente en #7 los criterios físicos, voz, inferencia real y accesibilidad, con la [evidencia y limitaciones observadas](validation/issue-3-ios-draft.md). El cierre de la implementación no acredita esos criterios ni completa la fase 1 o el hito; su alcance y la condición de avance permanecen intactos.

La evaluación de Vapor 5 tiene un límite máximo de cuatro horas de trabajo técnico acumulado: resolución de dependencias, arranque, PostgreSQL/transacciones, viabilidad de verificar identidad Apple y ejecución Linux. Ante un bloqueo de compatibilidad confirmado se puede adoptar antes la alternativa Vapor 4 aprobada, manteniendo iOS 27 y el alcance. El bloque 1 fija Vapor 4.122.2; la decisión se conserva en [su informe de validación](validation/issue-1-server-bootstrap.md) y el seguimiento en #1. No se actualizan betas durante el cierre.

La preparación confirma el iPhone de prueba, un segundo cliente, firma/capacidades, Sign in with Apple, enlaces universales y disponibilidad de modelos. La estrategia de [validación acordada](mvp-spec.md#estrategia-de-validación-acordada) usa entrada manual en el iPhone físico sin Apple Intelligence y Foundation Models en un simulador compatible del Mac. La captura/transcripción de voz se comprueba por separado, identificando el entorno real. La prueba manual no sustituye voz/IA ni los resultados del simulador se atribuyen al iPhone.

Railway se contrata/configura cuando existe un backend mínimo listo para desplegar. Se acuerda el presupuesto antes de contratar y se configuran alertas; un límite estricto de gasto puede detener los servicios. La preparación de las issues no autoriza gastos.

**Condición para avanzar al finalizar el segundo día técnico:** demostrar tanto el borrador y su interpretación como identidad, invitación y datos compartidos persistentes por HTTPS. Si falla un recorrido, se registra la evidencia y se acuerda la corrección o reducción necesaria, sin retirar funcionalidades aprobadas unilateralmente.

## Fase 2: completar el MVP

El resultado de esta fase es el recorrido completo descrito en la spec:

- Onboarding y sesión conservada, invitaciones válidas e inválidas y guardado atómico del lote confirmado con reintentos seguros.
- Consulta de tiendas por voz y selector sobre datos reales del grupo; edición de pendientes y distinción entre compra y cancelación.
- Checks locales reversibles, contador y finalización con IDs explícitos: mantener pendientes los no seleccionados, conservar selección ante errores y resolver conflictos sin duplicar compras. El 25 se acuerda desmarcar automáticamente los afectados tras una carga válida y avisar para que puedan volver a seleccionarse; se elimina la deselección manual obligatoria, manteniendo intactos los envíos inciertos.
- Historial mínimo por entrada y nueva entrada para una nueva necesidad; estados de carga, vacío y error, refresco y consulta de la última lista recuperada.
- Preparar las nuevas pantallas para español e inglés y adaptar la selección de idioma de Speech/Foundation Models, evitando el español fijo del recorrido inicial. Comprobar disponibilidad real por idioma con #7; la traducción y revisión completas se consolidan en fase 3.

La primera unidad es [#11: selección y finalización segura de compra](https://github.com/JFrancoG/SmartShoppingList/issues/11), sobre el código compartido de #4. Comprende checks locales por tienda, compra atómica de IDs/versiones explícitos, recuperación del envío y conflictos. Su [diseño](architecture/shared-shopping.md#selección-y-finalización-de-compra-11) y [validación](validation/issue-11-purchase-flow.md) separan pruebas locales de activación alojada y ensayo físico. Abrir este bloque no cierra #4/#7 ni da por completa la fase 2.

La siguiente unidad, entregada mediante PR #23 y cerrada el 25 de septiembre, es [#22: edición y cancelación segura de pendientes](https://github.com/JFrancoG/SmartShoppingList/issues/22). Incluye las rutas de edición/cancelación, su cliente iOS y los conflictos con compra; las pruebas de #11 sobre filas modificadas previamente no acreditan estos endpoints. El historial mínimo se comprueba conservando registros, estados, autor y fechas según la spec; no exige una pantalla nueva ni una API analítica.

Tras cerrar #22, se implementa en `97b0997` [#24: consulta de tienda por voz dentro de Comprar](https://github.com/JFrancoG/SmartShoppingList/issues/24), autorizada el 25 de septiembre en `codex/issue-24-store-voice-query`. Se implementa captura Speech reutilizada, texto editable y coincidencias sobre las tiendas reales del grupo, con dictado inline iniciado desde el micro, apertura automática de la coincidencia única, elección solo ante ambigüedad y alternativa manual. El usuario confirma coincidencia y ausencia de tienda y autoriza PR, merge y cierre de #24; el resultado definitivo se registra en la issue. Después se realizará el recorrido conjunto con dos usuarios. La consulta por voz pertenece al MVP y es distinta del extra Siri/App Intents #10. Se reutiliza la evidencia vigente de acceso, invitaciones y recuperación; la regresión se concentra en transiciones, concurrencia, reintentos y persistencia afectados. La matriz visual extensa ES/EN se ejecuta tras aplicar el design system a las pantallas, conforme al acuerdo de #17.

La fecha objetivo del 25 no acredita el cierre: antes de congelar deben estar implementados y comprobados los recorridos anteriores. La issue #22 conserva su [evidencia de entrega y ensayo físico](validation/issue-22-edit-cancel-items.md). La [validación de #24](validation/issue-24-store-voice-query.md) recoge coincidencia y ausencia de tienda confirmadas por el usuario, y distingue las pruebas locales de la accesibilidad física pendiente; no requiere otro despliegue del servidor. La localización de las nuevas acciones y la accesibilidad focalizada acompañan a su implementación.

### Extra opcional después del recorrido de compra: Siri

El 22 de septiembre el usuario decidió planificar [#10: entrada al borrador con Siri y App Intents](https://github.com/JFrancoG/SmartShoppingList/issues/10) después de completar el recorrido de compra. La primera acción recibirá producto, tienda y cantidad opcional para añadir una entrada al borrador local, conservando los datos existentes y la revisión posterior. Se preparará para español e inglés y se validará con Siri/Atajos reales. La frase exacta de invocación y la ejecución con app cerrada necesitan validación; no se acreditan por habilitar Siri AI. El 26 de septiembre se autoriza un intento de 3–4 horas en `codex/issue-10-app-intents`, después de integrar el recorrido principal y la UI. Se implementa una única acción en primer plano con parámetros explícitos y revisión local, sin escrituras compartidas. Si los problemas técnicos o la validación comprometen ese margen, lo restante se aplaza hasta después de entregar el MVP. El extra no sustituye los criterios pendientes del MVP ni bloquea el cierre de #4/#7. La evidencia y los límites del intento se registran en [la validación de #10](validation/issue-10-app-intents.md).

El 27 de septiembre el propietario confirma el alta correcta en el borrador al ejecutar la acción desde Atajos en el iPhone 14. Se registra como primera ejecución física satisfactoria, sin extender esa evidencia a Siri, arranque frío ni al resto de los criterios. El propietario aclara que la experiencia buscada es dar la orden a Siri AI; la configuración manual del atajo se usa como prueba técnica y no demuestra todavía esa experiencia de uso.

Ese mismo día se acuerda probar primero Siri tradicional mediante las frases publicadas y las preguntas de producto/tienda, manteniendo compatibilidad con teléfonos sin Apple Intelligence. Se corrige el catálogo de frases ES/EN y se valida su compilación. El primer intento por voz falla al aceptar la activación de atajos. Se añade la actualización de App Shortcuts al arrancar siguiendo el sample de Apple y se instala sin warnings. Tras indicarle abrir la app en primer plano e invocar «Añade un producto en SmartShoppingList» fuera de Device Hub, el propietario confirma que funciona. Después confirma que también funciona en segundo plano y, finalmente, con la app cerrada: Siri la abre y añade el producto al borrador. Se acredita el recorrido básico de Siri tradicional en los tres estados según el ensayo físico del propietario, sin atribuir de forma concluyente la causa de la recuperación. La evidencia distingue las variantes no ensayadas y la entrega Git pendiente. La ampliación conversacional con Siri AI se documenta para después del MVP y reutilizará la operación de guardado existente. El ensayo escrito en Siri AI del Mac termina ofreciendo abrir la app, sin ejecutar el intent. Los requisitos, límites y próximos pasos están en [el plan de evolución de #10](validation/issue-10-app-intents.md#siri-tradicional-ahora-y-ampliación-con-siri-ai).

La ampliación de #10 aprobada el 27 de septiembre añade una acción separada «Añadir a la lista»: tienda existente con coincidencia exacta única → envío exclusivo de la entrada, confirmación del servidor y aviso «Ver lista / Cerrar»; tienda desconocida o ambigua → borrador editable. Se conservan la acción local anterior, la persistencia y los reintentos del flujo compartido, sin backend nuevo ni envío de otros borradores. El trabajo comprende resultado explícito de la operación, coordinación del arranque y exclusión de mutaciones concurrentes, localización ES/EN, regresiones de envío/fallback/reintento y ensayo físico de ambas ramas. Se mantiene el margen del intento opcional y la entrega Git separada. El alcance está ratificado en la spec; su validación se registra en #10. El propietario solicita después la variante «Añade a mi lista de la compra en SmartShoppingList» y una pregunta separada para la cantidad. Se añade esa frase sin retirar la anterior y se declara la cantidad literal como requerida sólo en la nueva acción; el borrador mantiene su contrato. Tras instalar ese ajuste, el propietario confirma que el recorrido funciona mejor, lo acepta y autoriza commit y push. Las variantes no descritas expresamente permanecen identificadas en la validación; PR, merge y cierre de #10 son pasos posteriores.

### Propuesta posterior al MVP: compra y cancelación por voz con Apple Intelligence

El 25 de septiembre el usuario propone órdenes como «Marca la leche de Aldi como comprada» o «Quita el pan de Mercadona», interpretadas con Foundation Models. Se registra como posibilidad posterior al MVP; podría reconsiderarse antes solo si el alcance comprometido, las validaciones y la entrega están resueltos con margen. No se inicia implementación ni se amplía #24 o el extra de alta al borrador #10.

Diseño preliminar: Speech transcribe; el modelo propone una acción estructurada (compra o cancelación), producto y tienda; la app resuelve IDs y versiones contra pendientes reales del grupo. Ante duplicados o ambigüedad pide concretar. Se propone una confirmación breve en la misma pantalla antes de modificar datos compartidos. «Quitar» usaría la cancelación existente, conservando historial y sin contar como compra. La ejecución reutilizaría permisos, transacciones, conflictos y reintentos actuales, sin delegar la autorización al modelo. Quedan por acordar el flujo de confirmación y la distinción entre marcar el check local y confirmar la compra.

Requiere Apple Intelligence disponible en dispositivo/idioma; conserva alternativa manual. La [documentación de Foundation Models](https://developer.apple.com/documentation/foundationmodels/generating-content-and-performing-tasks-with-foundation-models) respalda generación estructurada y comprobación de disponibilidad; no acredita esta función ni su precisión. Evaluar con modelos reales ES/EN, negaciones/correcciones, productos repetidos, cambios concurrentes y reconocimiento erróneo antes de activarla.

## Fase 3: validar y corregir

### Sistema de diseño y accesibilidad: decisión del 23 de septiembre

El usuario solicita un sistema coherente inspirado en el icono candidato, actualizado respecto a la referencia de iOS 26. La [definición visual](design-system.md) fija verde como acento, amarillo como apoyo, colores semánticos y cuatro variantes automáticas. La [revisión de actualidad](research/design-system-sources.md) incorpora las novedades de Apple para iOS 27 y las guías W3C recientes, manteniendo WCAG 2.2 como base estable. No se amplía el alcance funcional.

La revisión del 23 entrega documentación y [ratios reproducibles](validation/design-system-contrast.md). El 25 se autoriza [#20: base visual del sistema de diseño](https://github.com/JFrancoG/SmartShoppingList/issues/20) como unidad independiente: 21 tokens en assets con cuatro variantes, acceso directo mediante los símbolos que genera Xcode y `AppPrimary` como tinte global sin duplicar `AccentColor`. Los assets usan PascalCase sin prefijo, salvo `AppPrimary` y `AppSeparator` por colisiones nativas. Los tokens del acento pasan a llamarse `primary`, `on-primary` y `primary-soft`, conservando sus valores. El tinte global sí afecta a los controles nativos que lo heredan; esta unidad no completa la aplicación de colores a las pantallas ni su ensayo de accesibilidad. #7 conserva la validación del borrador y sus hallazgos, sin duplicar su seguimiento ni cerrar criterios por esta base.

Orden de ejecución previsto:

1. Preparar y comprobar en #20 los assets sRGB con cuatro variantes, acceso semántico y tinte global. Ejecutar el verificador de pares y comprobar la compilación de recursos, sin introducir librerías de UI. Esta base puede preceder al acabado del recorrido funcional.
2. Aplicar después los tokens mediante componentes reutilizables, tipografía, espaciado y estados al recorrido de Añadir/Comprar, sesión e invitación; conservar controles y materiales nativos donde proceda. Usar inferencia de tipo cuando sea suficiente, por ejemplo `.foregroundStyle(.primary)` para el estilo nativo y `.foregroundStyle(.appPrimary)` para el token propio. Mantener selección provisional, confirmación del servidor y reintentos del contrato.
3. Corregir los hallazgos de avisos/foco/recorte ya registrados y consolidar ES/EN. Preparar previews de estados y tamaños, con layouts adaptables a iOS 27.
4. Ejecutar la [matriz de accesibilidad](accessibility.md#ejecución-de-la-validación): cuatro apariencias, texto grande, controles alternativos, material y preferencias. Registrar evidencia por entorno/idioma en las issues e informes existentes; la página de invitación tiene evaluación web separada.
5. Revisar todos los criterios aplicables antes del congelado. Exigir ≥4,5:1 para texto normal propio, ≥7:1 en HC y ≥3:1 para gráficos esenciales, más los resultados del recorrido real. No afirmar AAA global ni publicar etiquetas de accesibilidad por pasar el cálculo.

### Interfaz y flujos abreviados: decisión del 25 de septiembre (#28)

Refinamiento acordado el 26: las filas pendientes muestran Editar/Quitar mediante swipe nativo desde trailing, con ayuda localizada y acciones accesibles del sistema. Se retiran los iconos permanentes, se desactiva full swipe y se conserva la confirmación estable de retirada. La comprobación se centra en gesto, editor, conservar producto y texto grande; la lógica y las pruebas de dominio no cambian.

El usuario autoriza [#28](https://github.com/JFrancoG/SmartShoppingList/issues/28): aplicar el sistema de diseño a Añadir, Comprar y Ajustes; mostrar el nombre real del grupo arriba; mover cuenta, invitaciones y cierre de sesión a Ajustes; usar iconos accesibles para micro/editar/quitar y cápsulas primary para acciones explícitas.

Refinamiento de Añadir acordado el 26: con Apple Intelligence disponible, el inicio muestra la pregunta y el micro centrados. Terminar el dictado interpreta automáticamente y presenta una propuesta con productos, cantidades y tiendas mediante Confirmar/Editar. Confirmar envía sólo ese lote; Editar, ausencia de productos, rechazo o error muestran texto, filas y entrada manual para recuperar el flujo. Reinterpretar sólo sustituye sugerencias intactas identificadas durante la sesión y conserva correcciones y otros borradores. La interpretación nunca envía por sí sola. Las tiendas exactas se resuelven sin otra revisión y la ambigüedad usa la elección existente. Persistencia, reintentos y confirmación del servidor siguen vigentes; el éxito conserva Ver lista/Cerrar aviso. El formulario manual envía sólo su producto, los dispositivos sin modelo priorizan esa entrada y Comprar conserva su consulta de tiendas por voz.

El 26 el usuario acepta el acabado visual observado y confirma el alta manual de una tienda nueva (Lidl) con su producto. Autoriza el atajo opcional «Ver lista» desde la confirmación de una sola tienda al comprobar que reutiliza la selección y carga de Comprar. Se usa el ID confirmado por el servidor y se conserva la posibilidad de cerrar y seguir añadiendo; no requiere otro endpoint ni una pantalla nueva. La prueba física del atajo se registra por separado.

Después confirma el funcionamiento de «Ver lista» y pide una jerarquía visual distinta para acción y cierre, los iconos de Cerrar a la izquierda y Refrescar a la derecha en Ajustes, contador centrado y «Confirmar compra · N» como acción única sin encabezado redundante. La ayuda inferior lleva un icono informativo. El límite de nombres pasa a 60 para productos y 40 para tiendas nuevas, con ayuda sólo ante exceso; este ajuste exige sincronizar validación iOS/servidor y preservar recibos históricos. Su activación alojada se documentará separadamente de la instalación visual.

La entrada universal por voz, el borrado/compra por órdenes y App Intents quedan fuera de esta unidad. El backend sólo cambia para sincronizar los nuevos límites de nombres, conservando los recibos anteriores; su despliegue queda identificado en la validación. La [validación de #28](validation/issue-28-shopping-ui.md) registra compilación, regresiones, previews e interacción física por separado. El siguiente paso tras integrar la UI es comprobar los recorridos cambiados y resolver defectos que bloqueen la entrega, reservando el resto del tiempo para documentación, demostración y congelado; no se amplía la funcionalidad por terminar antes el acabado visual.

El 26 queda aceptada la ronda focalizada de UI: recorridos físicos en iPhone 11 y 14, visibilidad de cambios al refrescar el otro dispositivo, errores por nombres demasiado largos y texto máximo en las pantallas probadas. Se suma la evidencia del iPad y la interpretación real con Apple Intelligence registrada en #28. Quedan pendientes el despliegue de los límites del servidor y la entrega Git de la rama; esta aceptación no cierra por sí sola la issue ni acredita el MVP completo. El intento opcional de App Intents #10 se valorará después de entregar esta unidad, según el margen restante.

### Alcance de comprobación de Comprar: decisión del 25 de septiembre

En [#17](https://github.com/JFrancoG/SmartShoppingList/issues/17), el usuario decide limitar las comprobaciones actuales a defectos concretos y recuperación funcional porque la UI cambiará al aplicar el design system. Se conserva la evidencia física en inglés del botón de compra a tamaño máximo, VoiceOver y pérdida/recuperación de conexión, junto con las pruebas de carga, vacío confirmado y error. La [validación del flujo](validation/issue-11-purchase-flow.md) detalla sus límites.

La matriz extensa ES/EN de tamaños, apariencias y foco/anuncios de éxito, conflicto y reintento se ejecutará sobre la UI integrada con el design system. El vacío confirmado cuenta ahora con prueba automatizada; su inspección física se incorpora a ese recorrido. Esta decisión limita el cierre de #17 a las correcciones y evidencia registradas; no acredita toda la accesibilidad ni cierra la fase 3 o el MVP.

### Iconos de la app: decisión del 24 de septiembre

[#16](https://github.com/JFrancoG/SmartShoppingList/issues/16) incorpora los archivos Icon Composer Brain y Check y los originales de `design/` aportados por el usuario. Brain es principal; Check se selecciona únicamente cuando Foundation Models informa hardware no compatible. iOS presenta un aviso nativo al cambiar de icono. La [evidencia](validation/issue-16-app-icons.md) distingue reglas probadas, bundles compilados y ensayo real. Esta entrega directa en `main`, autorizada por el usuario, incluye los ajustes recomendados de Xcode 27.2 y no cierra la fase ni integra los tokens de las pantallas.

### Comprobaciones de consolidación

La implementación bilingüe se concreta en [#13: localización ES/EN](https://github.com/JFrancoG/SmartShoppingList/issues/13), autorizada el 24 de septiembre en rama independiente sobre el recorrido de compra. Inglés es el idioma fuente; español conserva traducción completa. La [decisión técnica](architecture/ios-draft.md) conecta voz e IA con el idioma efectivo de la app; #7 conserva el ensayo real de ambos idiomas. Esta unidad no sustituye la integración visual ni los hallazgos de accesibilidad pendientes.

Las comprobaciones acompañan al desarrollo y se consolidan antes de congelar funcionalidades:

- Swift Testing para reglas y contratos críticos, sin pruebas que sólo reproduzcan la implementación; compilación sin warnings propios y únicamente con las [excepciones externas aceptadas](dependency-exceptions.md).
- Autorización por grupo e invitaciones caducadas, revocadas, consumidas o abiertas sin sesión.
- Altas concurrentes, lotes atómicos y reintentos sin duplicados. Finalizar tres de cinco pendientes compra sólo tres; las altas posteriores y los otros dos quedan intactos. Ediciones, compras o cancelaciones concurrentes no se sobrescriben ni generan doble compra.
- Checks sin escrituras, selección separada por tienda, conservación del borrador/selección ante errores y correcciones del usuario respetadas. Persistencia tras cierre/reapertura y reinicio del servidor.
- Micrófono/IA no disponibles, tiendas ambiguas, pérdida de red y reintento explícito; VoiceOver, texto grande y uso manual en la interfaz real.
- Conservar las comprobaciones físicas restantes de [consulta de tienda por voz #24](validation/issue-24-store-voice-query.md#remaining-physical-checks-for-phase-3): foco/anuncio con VoiceOver, scroll a tamaño máximo, ambigüedad, silencio e interrupciones. Los casos de coincidencia y ausencia de tienda ya confirmados no se repiten por registro. Las pruebas deterministas cubren las transiciones; no acreditan su ejecución física.
- Revisar la presentación de errores al confirmar un envío y de avisos de interpretación con borradores largos: el aviso debe percibirse desde la posición actual de la pantalla, sin obligar a hacer scroll hasta arriba o abajo y sin depender únicamente del color. El 22 de septiembre se confirmó que el aviso de interpretación queda oculto al final cuando ya hay varios productos. Hallazgo físico y aplazamiento acordado a esta fase en la [validación de #4](validation/issue-4-shared-flow.md#ensayo-físico-con-railway--21-de-septiembre-de-2026).
- Consolidar los estados de compra observados el 22 de septiembre en [#11](validation/issue-11-purchase-flow.md#ajustes-de-interfaz-registrados-para-fase-3): evitar los dos avisos repetidos ante falta de red, adaptar «sin duplicar productos» al tipo de operación y hacer perceptible el conflicto que aparece al final del formulario. Distinguir «No hay productos pendientes en esta tienda» tras una consulta vacía de una lista todavía no cargada o una consulta fallida. Revalidar con VoiceOver y scroll sin perder el envío recuperable.
- El 24 de septiembre se implementa en `codex/issue-7-speech-diagnostics` la presentación nativa de avisos del borrador/editor/grupo, almacenamiento y conflicto de selección. Se conserva el reintento pendiente y se evita competir con hojas en cierre. Tests técnicos superados; el usuario confirma en iPhone 14 lectura automática del error del editor y del permiso de micrófono, alerta del editor a tamaño máximo y recuperación del envío sin red con confirmación y sin duplicados. Evidencia y límites consolidados en la validación de localización/#7; no equivale a cerrar toda la matriz de accesibilidad. Los hallazgos de placeholder, retorno a la fila editada y estado vacío siguen separados.
- El reemplazo de avisos detectado durante esa validación se corrige aislando la identidad de cada presentación y sus callbacks. Ensayo en iPhone 17 simulado y confirmación del usuario: un segundo aviso pendiente se muestra al cerrar el primero, sin quedarse oculto. El fixture Debug no construye servicios reales; también permite verificar almacenamiento y ocultación/reactivación. La evidencia de texto máximo, IA inglesa con tiendas alternativas y límites de VoiceOver se conserva en [el informe de #7](validation/issue-13-localization.md).
- Comunicar automáticamente los errores de validación del editor a VoiceOver, mediante anuncio o foco apropiado y sin duplicaciones. Al pulsar Aplicar sin tienda, el ensayo del 22 de septiembre no anunció el error; solo pudo leerse al navegar hasta él. Conservar los datos y revalidar error/corrección en [#7](https://github.com/JFrancoG/SmartShoppingList/issues/7).
- Evitar que el ejemplo del campo de entrada se recorte con texto de accesibilidad al máximo: el ensayo del 22 de septiembre terminó el placeholder en «yo…» (yogures). Valorar un ejemplo más breve o ayuda multilínea; mantener una etiqueta accesible independiente. En la repetición del 24 de septiembre, el usuario confirma el ejemplo completo al tamaño máximo en inglés y español; el recorte no se reproduce y no se modifica el campo.
- Hallazgo distinto del 24 de septiembre: «Cantidad, opcional» se recorta al añadir manualmente. La primera etiqueta persistente superó lectura/edición con VoiceOver, pero generó demasiado espacio al volver a texto normal (captura 19:20:32). Se sustituye por el placeholder breve «Cantidad» / «Quantity»; el nombre accesible conserva «Cantidad, opcional» y el pie explica la opcionalidad. Previews EN/ES Large/XXX Large/AX5 y revisión independiente correctas. El usuario aprueba la opción compacta y confirma en iPhone 14 que se ve bien en todos los tamaños ensayados y VoiceOver anuncia «Cantidad, opcional». Ajuste incluido en la entrega de accesibilidad del editor de #7; el resultado remoto se registra en la issue.
- Restaurar el foco de VoiceOver al producto editado o a su acción Editar al cerrar el editor del borrador. El ensayo del 22 de septiembre desde Device Hub conectado al iPhone 14 devolvió el foco al encabezado Añadir, perdiendo la posición; registrar la revalidación en [#7](https://github.com/JFrancoG/SmartShoppingList/issues/7). El 24 de septiembre se reproduce de nuevo con Cancel y se implementa localmente la restauración al control Edit por UUID al terminar `onDismiss`; el usuario confirma después el retorno al Edit de origen con Cancel y Apply en iPhone 14.
- Ajustar la invitación pendiente cuando el usuario ya pertenece al grupo indicado: informar de esa pertenencia y permitir descartar el enlace, sin ofrecer una aceptación que el servidor rechazará. Evidencia y protección actual del servidor en la misma validación de #4.
- Completar localización español/inglés, requerida por el usuario el 21 de septiembre para el jurado bilingüe: interfaz, avisos, errores, permisos, accesibilidad y demostración. Revisar formatos y textos en inglés de Reino Unido/Estados Unidos y en español, conservando los datos introducidos por usuarios. Validar transcripción e interpretación en ambos idiomas por separado; traducir el catálogo no acredita voz ni IA. Objetivo de acabado: 24–25 de septiembre.

Las evidencias y limitaciones se enlazan desde las issues correspondientes, distinguiendo ejecución física, simulador, macOS y Linux.

## Fases 4 y 5: entrega reproducible y margen

El README debe permitir reproducir compilación, arranque, firma/capacidades, variables, servicios y recuperación de los datos persistentes, sin credenciales. La demostración con dos usuarios cubre invitación, alta, consulta, selección y finalización, conservando pendientes para otra visita. Se documentan voz/IA en el entorno acordado, el recorrido físico manual y los límites conocidos.

Consolidación del 27 de septiembre: el [README bilingüe](../README.md) describe la UI vigente, con cuenta, grupo e invitaciones en Ajustes y alta de una propuesta completa mediante Confirmar en el aviso; el borrador permite corregir o recuperar el flujo. La app se presenta como **Smart List** en iPhone/iPad. Los ensayos anteriores con el nombre SmartShoppingList o con iOS sobre Mac conservan su valor histórico, sin convertir Mac en un destino actual ni acreditar Siri con el nombre nuevo.

La [validación Release iOS](validation/release-2026-09-27.md) se repite tras publicar `99efa02`, incluidos los últimos textos e icono de cierre: Xcode 27.2 beta, cero errores y warnings, firma válida y fuentes sin cambios durante la comprobación. El usuario confirma el arranque de la Release anterior en iPhone 11 y después la compilación para iPhone 11 y 14 tras esos ajustes, sin indicar la configuración ni versión de iOS de estas últimas. La [validación Release del servidor](validation/server-release-2026-09-27.md) acredita 82 funciones en 8 suites y arranque local contra PostgreSQL temporal. El [CI de `6fd8452`](https://github.com/JFrancoG/SmartShoppingList/actions/runs/36314523700), comprobado como completado y correcto, aporta servidor Linux arm64, contrato y colores. Son evidencias complementarias: CI no compila iOS ni despliega Railway; los ensayos Release no prueban por sí mismos un despliegue nuevo.

El ajuste posterior elimina la preparación manual del acceso con Apple en la sección común de Ajustes. Supera Release sin errores ni warnings y 287 casos del plan Fast. El ajuste posterior de «Añadir a mano» también supera Debug y previews. El usuario confirma el arranque y los últimos cambios en iPhone 17 Simulator con iOS 27.0, sin especificar configuración de compilación; no se atribuye esta confirmación a un dispositivo físico. La evidencia y sus límites están en [acceso directo con Apple](validation/release-2026-09-27.md#acceso-directo-con-apple).

El [recorrido de lista por Siri con Smart List en español e inglés](validation/issue-10-app-intents.md#siri-con-smart-list-en-español-e-inglés) queda confirmado desde cero por el usuario. También confirma el [recorrido focalizado de VoiceOver en español e inglés](accessibility.md#recorrido-focalizado-de-voiceover-en-español-e-inglés) sobre Ajustes, cancelar edición/conservar producto y confirmar compra, antes del posterior ajuste de textos e icono de cierre. El arranque reciente en el mínimo iOS 27.0 queda confirmado en simulador. Siguen pendientes las comprobaciones de accesibilidad no cubiertas por la evidencia registrada, incluida la comprobación física de los controles modificados después de ese ensayo. Se conserva lo ya aceptado en #7, #22 y los recorridos posteriores, sin repetirlo por esta consolidación ni extenderlo a toda la matriz. Los resultados, límites y decisiones de cierre se registran en las issues existentes; esta revisión documental no cambia su estado administrativo.

El 27 de septiembre, antes del cierre, el usuario confirma la grabación de la demo y la entrega realizada. Se comprueban el repositorio público, `main` sincronizado y el [CI correcto del último commit funcional, `fc79681`](https://github.com/JFrancoG/SmartShoppingList/actions/runs/36349452576), con las dos correcciones finales aceptadas por el usuario. La grabación es material de apoyo; el envío se acredita mediante la confirmación del usuario. Esta entrega no amplía la cobertura técnica ni cierra las comprobaciones pendientes de accesibilidad descritas arriba.

Las propuestas posteriores al 27 permanecen en la sección de futuro de la spec. No se convierten en tareas de este MVP. La decisión sobre varios grupos y traspaso se enlaza en [su bloque posterior](#después-del-mvp-varios-grupos-y-traspaso).

### Ajuste acotado para iPhone Duo: decisión del 26 de septiembre

Después de aceptar y entregar #28 mediante PR #29, el usuario autoriza [#30](https://github.com/JFrancoG/SmartShoppingList/issues/30) en `codex/issue-30-duo-controls`: adaptar los bloques de entrada y confirmación a regiones reservadas, calcular anchos locales de acciones y limitar el botón nativo de Apple. Se conservan las pestañas, el selector de tienda, la lista continua y las hojas nativas. `NavigationSplitView` permanece fuera de esta unidad. Se respeta el mínimo iOS 27.0; para compilar las nuevas APIs hace falta SDK 27.1 o posterior.

La validación focalizada comprueba geometría y continuidad de estado en abierto, libro, pliegue horizontal y exterior. Los fixtures aislados no acreditan micrófono real, interpretación real ni servidor; los límites pendientes constan en [el informe de #30](validation/issue-30-duo-controls.md). El usuario confirma el aspecto en todas las posiciones ensayadas y acepta el texto abreviado «Añadir a mano» / «Add manually». Autoriza commit, push, PR, merge y cierre de issue y rama, manteniendo explícitas las comprobaciones generales pendientes. El resultado definitivo se registra en #30 y su PR. Esta adaptación no cierra las comprobaciones finales de entrega ni incorpora App Intents.

## Después del MVP: varios grupos y traspaso

Decisión del 27 de septiembre: preparar para una iteración posterior la pertenencia a varios grupos y el traspaso de administración, con un administrador por grupo y sin limitar a uno los grupos administrados por persona. El [documento de diseño futuro](architecture/multiple-groups.md) conserva las reglas aprobadas, el motivo de descartar ese límite, los impactos de migración y los casos que deberán validarse.

El 9 de octubre el usuario autoriza retomar la evolución, con un primer grupo gratuito y premium para grupos adicionales, más futuros cupos ampliables de tiendas por grupo y productos pendientes por tienda. La [ampliación de acceso y límites](architecture/group-access-and-limits.md) conserva las decisiones aprobadas, las alternativas de plan compartido y los efectos sobre concurrencia, reintentos y pérdida de capacidad.

La primera unidad, [#33: administración transferible y acceso según el plan](https://github.com/JFrancoG/SmartShoppingList/issues/33), está integrada mediante [PR #34](https://github.com/JFrancoG/SmartShoppingList/pull/34), con CI de la PR y de `main` superado. Se separan creador y administrador, se implementan traspaso y salida/cierre y se prepara la frontera de capacidades de las tres dimensiones. El [informe de validación](validation/issue-33-group-administration.md) delimita la evidencia local; no acredita despliegue ni pagos.

La segunda unidad, [#35: pertenencias múltiples y selección de grupo](https://github.com/JFrancoG/SmartShoppingList/issues/35), está integrada mediante [PR #36](https://github.com/JFrancoG/SmartShoppingList/pull/36) en `10f9617`, con CI de la PR y de `main` superado, issue cerrada y rama eliminada. Se migran pertenencias y autorización, se adapta creación/invitaciones/salida y se añade un selector local por cuenta y dispositivo, aislando cargas, compras, confirmaciones y reintentos por destino. El borrador personal se conserva. La acción de Siri para la lista mantiene el envío directo únicamente con una pertenencia verificada; con varias guarda para revisión explícita. El contrato concreto se conserva en [pertenencias de grupo](contracts/group-memberships.md); el [informe de validación](validation/issue-35-multiple-groups.md) registra 104 funciones de servidor y 346 ejecuciones iOS, previews y límites. La issue contiene las referencias verificadas de integración y CI. El despliegue permanece fuera de esta entrega.

El 10 de octubre el propietario aprueba **gratis: 1 grupo, 3 tiendas activas por grupo y 20 pendientes por tienda; premium: 5 grupos en total, 10 tiendas activas y 100 pendientes por tienda**. Una única suscripción personal reúne todas las ampliaciones, con modalidades mensual/anual equivalentes. La capacidad de tiendas/productos sigue dependiendo del administrador actual y la de pertenencias de cada cuenta. Recibir invitaciones no consume cupo; aceptar una pertenencia nueva lo comprueba y un rechazo conserva el enlace sin consumir, sujeto a su caducidad/revocación normales.

Autoriza la tercera unidad, [#37: cupos y archivo/restauración de tiendas](https://github.com/JFrancoG/SmartShoppingList/issues/37), en `codex/issue-37-store-product-quotas`, desde `main` limpio y sincronizado en `10f9617`. El archivo solo lo realiza el administrador sobre una tienda sin pendientes, libera una plaza y conserva identidad e historial; restaurar exige capacidad y es explícito. El exceso tras cambio de plan o administrador conserva los datos y permite comprar, cancelar, archivar y editar sin crecer. Las admisiones completas y los movimientos se comprueban bajo coordinación por grupo antes de crear tiendas. Los rechazos confirmados conservan recibo y borrador; reintentar tras liberar capacidad requiere otra intención explícita, mientras una operación incierta conserva exactamente su identidad.

La tercera unidad está integrada mediante [PR #38](https://github.com/JFrancoG/SmartShoppingList/pull/38) en `2ec7f57`, con CI de la PR y de `main` superado, #37 cerrada y rama eliminada. El [informe de #37](validation/issue-37-store-product-quotas.md) registra 120 funciones de servidor, 382 ejecuciones iOS, previews y revisiones independientes, con sus límites; la issue conserva el resultado verificable de la entrega. La política predeterminada aplica los cupos gratuitos; el plan premium se valida mediante una política confiable inyectada en pruebas, sin un ajuste del cliente ni una concesión real. El despliegue permanece fuera de esta entrega.

El 10 de octubre el propietario autoriza preparar [#39: suscripciones premium verificadas y vuelta al plan gratuito](https://github.com/JFrancoG/SmartShoppingList/issues/39), creando la issue y la rama `codex/issue-39-premium-subscriptions` desde `main` limpio y sincronizado en `2ec7f57`. Posteriormente aprueba los plazos y reglas propuestos y autoriza **implementar**: siete días para organizar las pertenencias existentes desde el final ordinario efectivo de premium, sin nuevas admisiones, cupos de administrador gratuitos desde ese final, elección gratuita por cuenta y cambio móvil cada treinta días con sustitución segura del grupo perdido. Se conserva la gracia de cobro acreditada por Apple, acordando configurar dieciséis días para pago a pago; cancelar renovación no termina el periodo contratado y reembolso/revocación no genera otra cortesía.

La unidad integra StoreKit, verificación de transacciones/estado actual en servidor, vinculación exclusiva a la cuenta y reconciliación de notificaciones V2. El [contrato 0.5](contracts/premium-subscriptions.md) y la [decisión comercial](architecture/group-access-and-limits.md) conservan las reglas duraderas; la issue mantiene el plan operativo aprobado, pendientes y evidencia. Los grupos restringidos conservan consulta, resolución de responsabilidades, cancelación/archivo para reducir exceso y recuperación de recibos; nuevas operaciones ordinarias se comprueban en el servidor. La [validación local de #39](validation/issue-39-premium-subscriptions.md) registra builds, pruebas, previews y revisiones independientes con sus límites, separando la evidencia sintética de StoreKit y sandbox reales.

Precio y alcance de regalos/promociones siguen abiertos sin bloquear el desarrollo. La inscripción en Small Business, configuración y aprobación real de productos/ofertas, distribución, despliegue y activación de cobros no se ejecutan en esta implementación. No se incorpora esta unidad al hito del MVP del 27 ni se presume su cierre por actualizar este documento; el resultado definitivo permanece en #39.

Tras la validación local, el propietario autoriza commit, push, PR, CI, merge y eliminación de la rama de esta unidad. **#39 permanece abierta hasta comprobar Apple Sandbox**; la entrega Git se registra en la issue sin cierre automático. Esta autorización no activa productos, pagos ni despliegues.


### Controles y herramientas Sandbox — 16 de octubre

La unidad UI de [#49](https://github.com/JFrancoG/SmartShoppingList/issues/49) reúne mínimo táctil común de 44 puntos, gestión de suscripción sin tarjeta redundante, archivo de tienda vacía desde Comprar y avisos nativos con acciones coherentes, título genérico Smart List y contraste adaptado. El propietario acepta la revisión física en iPhone 11 y autoriza la entrega Git. El [informe de controles](validation/ui-controls-and-refresh-review.md) separa validación, decisiones y límites.

Se incluye la solicitud de reembolso de prueba limitada a Debug y backend Sandbox para continuar #39; enviar la solicitud no concede ni revoca Premium. #39 sigue abierta para la evidencia comercial pendiente y #49 para medir y corregir refrescos/avisos redundantes pantalla a pantalla. No se despliega servidor ni se activan cobros como parte de esta entrega.
