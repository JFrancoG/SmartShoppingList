# Preparación de Privacidad, Términos y eliminación de cuenta

**15 de diciembre de 2026 · Borradores sin publicar · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54)**

Base revisada en `main`, [PR #57](https://github.com/JFrancoG/SmartShoppingList/pull/57), commit `8267437`. Las decisiones de producto del 9 de noviembre siguen vigentes. No implican aprobación de la redacción ni autorización para publicar.

El contrato **0.6** incluye eliminación persistente, reautenticación, purga, grupos pendientes de administración y recuperación de Premium. El [ensayo de Sandbox](../validation/issue-54-account-deletion-rehearsal.md) y las [pruebas de la build 11](https://github.com/JFrancoG/SmartShoppingList/issues/54#issuecomment-7713008201) acreditan recorridos concretos. Los plazos de producción y las operaciones del proveedor de correo requieren verificación independiente.

## Documentos

La [vista previa local ES/EN](../../web/README.md) permite revisar la navegación y la ayuda. Sus resúmenes de privacidad y condiciones son provisionales. La traducción íntegra sigue pendiente de aprobación del original.

- [Política de privacidad, borrador español](privacy.es.md).
- [Condiciones de uso, borrador español](terms.es.md).
- [Ayuda y contacto, borrador español](support.es.md).
- [Procedimiento interno y ensayo de derechos](atencion-derechos.md).
- [Correo de soporte, respuesta de OVHcloud y consulta enviada](ovh-zimbra-starter.md).
- [Condiciones de alojamiento y recuperación, revisión interna del 30/12/2026](hosting-providers.md).
- [Railway y Cloudflare, revisión de configuración, contratos y transferencias](railway-cloudflare.md).
- [Diseño de eliminación de cuenta](../architecture/account-deletion.md), con estados, datos afectados, recuperación y casos de aceptación.

Los bloques editoriales y los datos pendientes impiden publicar los textos directamente. La versión inglesa se preparará sobre la redacción aprobada, antes de distribuir la app con enlaces legales en ambos idiomas. No copiar estos archivos a la raíz publicable de la web hasta resolver los pendientes.

## Decisiones aprobadas

Identidad interna del responsable, pendiente de revisar su presentación en el aviso legal: **Jesús Franco García**. El contacto público es `soporte@jesusfranco.dev`, operativo en OVHcloud Zimbra Starter desde el 18 de noviembre de 2026. El dominio elegido es `jesusfranco.dev`.

Salir de un grupo conserva la cuenta y permite incorporarse a otro si hay cupo. La opción de la build 11 para eliminar la cuenta está en **Ajustes → Eliminar cuenta**.

| Acción | Efecto |
|---|---|
| Salir de un grupo | Quita esa pertenencia y conserva la cuenta; si administra y quedan miembros, requiere el traspaso ordinario. Conserva el contenido según el estado del grupo, salvo la purga advertida al salir el último miembro de un grupo pendiente de administración. La plaza liberada puede usarse conforme al plan. |
| Cerrar sesión | Revoca la sesión actual; no borra cuenta, grupos ni el borrador. |
| Eliminar cuenta | Retira el acceso y las aportaciones de esa cuenta en el entorno actual. Borra el borrador del dispositivo iniciador. Los demás dispositivos conservan su propio borrador. Apple gestiona la suscripción por separado. |

Se recomienda mantener la **EULA estándar de Apple** para la licencia de la app y unas condiciones propias para el servicio y Premium. La [documentación de Apple](https://developer.apple.com/help/app-store-connect/manage-app-information/provide-a-custom-license-agreement/) explica que la EULA estándar se aplica si no se configura una personalizada; este documento no afirma haber comprobado o cambiado ese ajuste en App Store Connect.

El 9/11 el titular aprueba estas reglas para su implementación:

- **Grupos:** cuando quien elimina su cuenta administra un grupo con otros miembros, se conservan las aportaciones ajenas y el grupo queda **pendiente de administración**. Los miembros mantienen consulta, confirmación de compras y cancelación de pendientes conforme a sus permisos individuales; se pausan las incorporaciones, invitaciones y nuevas aportaciones o cambios de gestión. Cualquier miembro puede asumir voluntariamente la administración sin necesitar Premium; se aplica su plan y se conserva el contenido que exceda sus límites. La eliminación no espera esa aceptación. Si no quedan miembros, se purga el grupo. La salida de grupos administrados conserva sus reglas. Si el último miembro sale de un grupo que ya está pendiente de administración, la app advierte que elimina ese grupo y su historial.
- **Legado:** se retira el texto histórico cuya autoría no pueda demostrarse cuando la cuenta pudo aportarlo, con advertencia previa de que también puede afectar a textos antiguos de otros miembros. Se conserva el contenido ajeno de autoría demostrada y la estructura necesaria del grupo. No se inventan atribuciones.
- **Datos:** se bloquea el acceso al aceptar la eliminación, con objetivo de purga operativa en **24 horas**. Se aprueban un máximo de **30 días** para copias de seguridad y registros técnicos, y **12 meses** desde el cierre para consultas de soporte. Las copias restauradas deben volver a aplicar las supresiones antes de servir tráfico. Los registros técnicos no contendrán textos de listas ni credenciales. Cualquier excepción debe tener finalidad, alcance y plazo justificados.
- **Premium:** después de completar la eliminación, una nueva cuenta podrá recuperar un derecho todavía vigente mediante **Restaurar compras**, usando la cuenta compradora del App Store. No se exigirán códigos de recuperación guardados por la persona. Una suscripción solo se podrá vincular a una cuenta activa de Smart List; no recuperará los datos borrados ni cruzará Sandbox y producción. Se conservará únicamente la información comercial necesaria para gestionar el derecho o una obligación concreta, separada del perfil y las listas.

Los plazos aprobados son objetivos del proyecto. **Hay discrepancias abiertas** con los 90 días de registros en EE. UU. confirmados por Railway y con el año de disponibilidad de registros comunicado por OVHcloud. La recuperación de mensajes puede prolongarse más allá de la retirada de la papelera. No aplicar una excepción general ni ampliar los límites sin una decisión documentada.

## Lanzamiento en España · Decisión del 15 de diciembre de 2026

La web personal y la de Smart List usan **Jesús Franco** en español e inglés. Antes de publicar, comprobar que el aviso legal y la política identifican suficientemente al responsable conforme al [artículo 10 de la LSSI](https://www.boe.es/buscar/act.php?id=BOE-A-2002-13758#a10) y al [artículo 13 del RGPD](https://www.boe.es/buscar/doc.php?id=DOUE-L-2016-80807). No incorporar datos identificativos adicionales sin revisar su necesidad con el titular.

El lanzamiento inicial se limita a España. Servicio general y familiar, sin orientación específica a niños. El mínimo de 14 años para la cuenta es una decisión de producto, también para quienes reciben invitaciones. El borrador local sigue disponible sin cuenta. Entre los 14 y los 17 años se exige autorización de los representantes legales para contratar Premium. Se descarta el doble bloqueo de 16 y 18 años. No se solicitará el rango de edad de Apple, la fecha de nacimiento ni documentación de identidad para el alta. No habrá bloqueo por no compartir el rango.

El [artículo 7 de la LOPDGDD](https://www.boe.es/buscar/act.php?id=BOE-A-2018-16673#a7) regula el consentimiento como base jurídica. La capacidad contractual requiere un análisis separado conforme al [artículo 1263 del Código Civil](https://www.boe.es/buscar/act.php?id=BOE-A-1889-4763#a1263). La política aprobada no acredita que el requisito de autorización esté implantado ni que el pago de Apple lo pruebe.

Antes de distribuir, validar la autorización para ambas modalidades, la información antes del alta y del pago, el acceso a derechos y el tratamiento de posibles cuentas de menores de 14 años. Ante un aviso, evitar confirmar la existencia de una cuenta a terceros, verificar la legitimación por un canal seguro y revisar el caso antes de restringir o eliminar datos. No ejecutar borrados automáticos a partir de un correo. Comprobar por separado territorios y clasificación en App Store Connect.

## Información del titular pendiente

El titular dispone de domicilio particular, pero todavía no ha decidido qué dirección publicar. No se ha incorporado domicilio, NIF ni teléfono a estos archivos ni se ha inferido una situación de alta fiscal.

El 15/12/2026 el Ministerio para la Transformación Digital respondió por escrito con orientación general. El criterio es la actividad económica. Los ingresos directos o indirectos, incluso los que solo cubran gastos, cuentan. Una web vinculada a esa actividad puede tener obligaciones de información aunque la venta se tramite en Apple. Evaluar por separado la fase gratuita y la comercial. El Ministerio no declaró exenta la primera ni validó una dirección alternativa para este caso.

Si se aplica la [LSSI, artículo 10](https://www.boe.es/buscar/act.php?id=BOE-A-2002-13758#a10), facilitar de forma permanente, fácil, directa y gratuita el nombre legal, residencia o domicilio o, en su defecto, dirección de un establecimiento permanente en España, NIF, correo y demás datos exigibles para el contacto directo y efectivo. Verificar el acceso desde la web y la app antes de iniciar sesión en ambos idiomas. El Ministerio remite al cumplimiento de una obligación legal (art. 6.1.c RGPD) y a la minimización y limitación de finalidad (art. 5.1). Publicar únicamente lo necesario. No se ha autorizado publicar datos privados.

[Apple admite dirección o apartado postal para comerciantes individuales](https://developer.apple.com/help/app-store-connect/manage-compliance-information/manage-european-union-digital-services-act-trader-requirements/). Esto no acredita que un apartado, oficina virtual o coworking satisfaga por sí mismo la LSSI. Revisar por separado la dirección real, la información al consumidor y la declaración de comerciante.

## Hechos contrastados con la base `4596c2f`, anterior a esta implementación

| Tratamiento | Evidencia y límite |
|---|---|
| Cuenta Apple y nombre opcional | [Acceso iOS](../../ios/SmartShoppingList/SmartShoppingList/Features/SharedShopping/SharedShoppingViewModel.swift), [autenticación](../../server/Sources/SmartShoppingListServer/Identity/AppleAuthenticationService.swift). Se solicita nombre, no email como dato de perfil. El servidor guarda sujeto Apple y UUID; no la contraseña Apple. |
| Credenciales y sesiones | [Esquema de autenticación](../../server/Sources/SmartShoppingListServer/Identity/CreateAppleAuthentication.swift). Refresh tokens cifrados; hash de bearer; sesiones de 30 días. La caducidad lógica no acredita purga física. |
| Listas y colaboración | [Esquema inicial](../../server/Sources/SmartShoppingListServer/Persistence/CreateSharedShopping.swift), [pertenencias](../../server/Sources/SmartShoppingListServer/Persistence/AddGroupMemberships.swift). Se conserva contenido, actividad y autoría. Una tienda no tiene autor registrado y una edición no identifica a su editor; esto impide asumir atribución histórica completa. |
| Historial y reintentos | Productos comprados/cancelados, grupos cerrados y recibos JSON se conservan. Los recibos pueden duplicar datos de otra persona; borrar solo la fila de producto no basta. |
| Voz e interpretación | [Speech](../../ios/SmartShoppingList/SmartShoppingList/Features/AddItems/SpeechCaptureService.swift), [Foundation Models](../../ios/SmartShoppingList/SmartShoppingList/Features/AddItems/FoundationModelsDraftInterpreter.swift). No se envía audio al backend propio ni se llama a una API externa de IA. No extrapolar esto a todas las funciones de Siri o del teclado. |
| Datos del dispositivo | [Borrador](../../ios/SmartShoppingList/SmartShoppingList/Features/AddItems/DraftPersistence.swift), [Keychain](../../ios/SmartShoppingList/SmartShoppingList/Services/SharedAPI/SharedKeychainStore.swift), [aislamiento](../../ios/SmartShoppingList/SmartShoppingList/App/SharedAppStorage.swift). El borrador pertenece al entorno local, no exclusivamente a una cuenta. |
| Premium | [Esquema](../../server/Sources/SmartShoppingListServer/Persistence/AddAppStoreSubscriptions.swift), [servicio](../../server/Sources/SmartShoppingListServer/Subscriptions/SubscriptionService.swift). UUID de cuenta como `appAccountToken`; vínculo exclusivo de cadena y entorno. No se guardan tarjetas ni cuentas bancarias del comprador. |
| Diagnósticos | [HTTP iOS](../../ios/SmartShoppingList/SmartShoppingList/Services/SharedAPI/SharedHTTPAPI.swift), [servidor](../../server/Sources/SmartShoppingListServer/configure.swift). La [muestra de Railway](railway-cloudflare.md) confirma IP y agente de usuario en HTTP y rutas con identificadores en dos capas. Revisar también soporte y TestFlight. |
| Eliminación | No hay endpoint de supresión ni revocación Apple implementados. Cerrar sesión revoca un bearer; cerrar grupo conserva datos. La función nueva requiere migración y comprobaciones propias. |

La revisión no encuentra SDK propios de publicidad o seguimiento entre apps, geolocalización, contactos, fotos, vídeo, OCR ni push de usuario. Las notificaciones V2 son eventos de compras recibidos por el servidor. No declarar «ningún dato recogido» en App Store Connect: cuenta, contenido compartido y compras sí se procesan fuera del dispositivo.

## Información mínima en la app

Propuesta de primera capa junto al acceso Apple, con enlaces visibles y sin casilla de consentimiento global:

> Jesús Franco usa tu identidad de Apple y el nombre que facilites para crear tu cuenta y compartir listas con las personas de tus grupos. El servicio verifica con Apple las compras de Premium. Consulta Privacidad para conocer los datos, su conservación y tus derechos, y Términos para las condiciones del servicio.

El consentimiento del micrófono y la lectura de Privacidad no se presentan como una autorización general para otros usos. Los enlaces se podrán consultar sin iniciar sesión.

| Lugar | Enlaces y acciones previstos |
|---|---|
| Ajustes → Información y soporte | Privacidad, Términos, soporte y versión. |
| Acceso con Apple | Primera capa, Privacidad y Términos antes del acceso. |
| Premium, antes de comprar | Producto, duración, precio StoreKit, renovación, Restaurar compras, Gestionar suscripción y enlaces legales. |
| Ajustes → Eliminación de cuenta | Eliminar cuenta, separada de Cerrar sesión y de la gestión del grupo. |
| Web de Smart List y metadatos App Store | Mismos textos/versiones públicos; EULA estándar enlazada según las instrucciones de Apple. |

Rutas propuestas, **todavía no publicadas ni configuradas en la app**: `https://jesusfranco.dev/smart-list/privacidad/`, `https://jesusfranco.dev/smart-list/terminos/` y `https://jesusfranco.dev/smart-list/soporte/`. Un aviso legal común de `jesusfranco.dev` podrá reunir la identificación del titular para sus futuras apps.

## Condiciones para convertir el borrador en texto publicable

1. **Responsable y público:** completar dirección e identificación legal por un canal adecuado, validar la política de edad aprobada y revisar la declaración de comerciante DSA. No publicar datos personales del titular por inferencia.
2. **Correo operativo y firma DKIM verificada.** El 18/11 se recibió y abrió en Zimbra un mensaje enviado desde Gmail a las 17:50 CET. La respuesta de soporte llegó a la bandeja de entrada de Gmail a las 17:52 CET. A las 18:08 CET Gmail recibió un nuevo envío y confirmó `dkim=pass` para `jesusfranco.dev` y `spf=pass`. [Prueba de envío y recepción](https://github.com/JFrancoG/SmartShoppingList/issues/54#issuecomment-6985539683) · [Verificación de DKIM](https://github.com/JFrancoG/SmartShoppingList/issues/54#issuecomment-6985822971).
3. **Proveedores.** Consulta enviada al delegado de OVHcloud el 14/12. Falta resolver los plazos, el doble factor y los accesos del correo. Railway indica que el espacio no tiene DPA registrado. Confirmar la formalización y la política de copias. Cloudflare interviene en DNS y tráfico web. El contrato de autoservicio incorpora el DPA. Verificar la versión aplicable, los datos de visitantes adolescentes, los plazos de seguridad y las transferencias. Resolver las respuestas 521 y 525 antes de enlazar las páginas. [Estado y comprobaciones](railway-cloudflare.md).
   - Railway confirmó que Hobby admite la aplicación comercial. Resolver la cobertura del anexo A para 14 y 15 años, el plazo fijo de registros, las transferencias y los accesos de soporte antes del lanzamiento.
4. **Conservación efectiva:** aplicar y medir los plazos aprobados de 24 horas, 30 días y 12 meses; comprobar todas las copias, incluidas las del proveedor y las locales. Las sesiones de 30 días y las invitaciones de 24 horas no prueban borrado. Concretar los criterios todavía pendientes para productos terminados, grupos cerrados, recibos, autenticación y compras; no se ha aprobado una purga general del historial a los 30 días. Los marcadores mínimos de operaciones de otros miembros deben impedir reejecuciones sin conservar contenido ni referencias a la persona eliminada.
5. **Eliminación.** Conservar las pruebas de Sandbox. Validar los casos restantes de la #54 y ensayar migración y restauración en el entorno previsto. Conservar UUID, huellas o transacciones vinculables no equivale por sí solo a anonimizar.
6. **Derechos:** preparar acceso/exportación/rectificación y verificación de identidad para cuentas sin email de perfil, con entrega segura. El correo no será requisito para iniciar la eliminación dentro de la app.
7. **Publicación:** aprobar ES, preparar EN equivalente, publicar URLs accesibles, integrar enlaces y textos en app, revisar declaraciones de privacidad de App Store Connect y probar el flujo distribuido. Fijar fecha de vigencia real y conservar versiones.

## Atención de derechos · Ensayo local y verificación pendiente

El [procedimiento](atencion-derechos.md) incluye ocho pruebas sintéticas superadas. Falta acreditar la identificación y la entrega en el servicio integrado y la eliminación efectiva en el proveedor.

1. Registrar la recepción, el derecho solicitado, el vencimiento y un código de caso. Evitar reproducir el contenido del correo en el registro. Distinguir una consulta de soporte de una solicitud de ejercicio de derechos.
2. Acusar recibo sin revelar si una cuenta existe. Si la solicitud afecta a una cuenta, acordar cómo acreditar su control con una sesión autenticada. El perfil carece de correo. No pedir contraseñas, códigos de Apple ni comprobantes de eliminación por correo.
3. Delimitar los datos solicitados y proteger la información de terceros en los grupos. Validar la respuesta o la rectificación. Para exportaciones, definir y probar un canal de entrega restringido antes de enviar datos personales.
4. Responder en el plazo del artículo 12 del RGPD. Registrar resolución, fecha, justificación de cualquier prórroga y fecha de revisión o supresión. Ante una denegación, incluir motivos y vías de reclamación y recurso.
5. Ensayar el proceso con datos ficticios, incluido un remitente que no controle la cuenta. Verificar que no recibe datos y que funciona la entrega al titular. Vincular el cierre al [control de conservación](ovh-zimbra-starter.md). Quedan por implementar y comprobar el método de identificación y la entrega segura.

## Fuentes y validación de esta preparación

Las fuentes oficiales consultadas el 9/11/2026 incluyen [RGPD](https://eur-lex.europa.eu/eli/reg/2016/679/oj/spa), [AEPD: información](https://www.aepd.es/derechos-y-deberes/conoce-tus-derechos/derecho-de-informacion), [AEPD: derechos](https://www.aepd.es/derechos-y-deberes/ejerce-tus-derechos), [Apple: eliminación](https://developer.apple.com/help/app-review/guideline-reference/5-1-1-account-deletion), [TN3194: revocación Apple](https://developer.apple.com/documentation/technotes/tn3194-handling-account-deletions-and-revoking-tokens-for-sign-in-with-apple) y [Apple: suscripciones](https://developer.apple.com/app-store/subscriptions/). Los textos contienen sus referencias específicas.

La revisión del código acredita qué hay implementado; las propuestas no son resultados de pruebas. Se han realizado revisión independiente de coherencia legal/Apple y revisión de arquitectura con el perfil de mantenimiento. Se corrigieron el resultado terminal cuando Apple no confirma la revocación y los avisos que podían atribuir acceso de compra a miembros restringidos; se acotó la limpieza en otros dispositivos para no interpretar un `401` como una orden de borrar. Los enlaces locales y el formato se comprueban sobre los documentos nuevos y modificados.

La [CI de la integración](https://github.com/JFrancoG/SmartShoppingList/actions/runs/49388010446) pasó. El 14/12 se revisaron las comunicaciones del proveedor, las condiciones de Zimbra, el DPA y los criterios de información, derechos, encargados y seguridad de los artículos 12, 13, 28 y 32 del [RGPD](https://www.boe.es/buscar/doc.php?id=DOUE-L-2016-80807). La redacción y su aplicación práctica siguen pendientes de revisión antes de publicar.
