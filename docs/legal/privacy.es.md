# Política de privacidad de Smart List

> **Borrador para revisión · 15 de diciembre de 2026 · Sin publicar**
> Las indicaciones **PENDIENTE** son internas. La eliminación de cuenta y la recuperación de Premium se han ensayado en TestFlight y Sandbox. La publicación requiere comprobar los plazos, los proveedores y la configuración comercial.

## 1. Quién es responsable

El responsable del tratamiento de los datos de Smart List es **Jesús Franco**.

- Contacto de soporte y privacidad: **soporte@jesusfranco.dev**.
- Web prevista: **https://jesusfranco.dev**.
- **PENDIENTE:** validar la identidad legal y el domicilio o establecimiento admisible en el aviso legal según la fase de lanzamiento. Revisar el NIF y los medios de contacto exigibles conforme al artículo 10 LSSI. Aplicar minimización. La respuesta general del Ministerio no autoriza una dirección alternativa. No publicar datos privados sin aprobación.

Esta política se refiere a la app Smart List y a su servicio de listas compartidas. La futura web pública y el contacto por correo tienen tratamientos propios que se describen por separado en este documento cuando sean aplicables.

## 2. Qué datos utilizamos y de dónde proceden

### Datos que permanecen en el dispositivo

Smart List guarda un borrador con el texto que escribes o dictas, los productos, sus cantidades y las tiendas que estás preparando. El borrador permite revisar o completar una propuesta antes de añadirla a una lista compartida. También se conservan identificadores de solicitudes para evitar repetir acciones de Siri o Atajos.

El dispositivo guarda las credenciales de sesión, el grupo seleccionado, las invitaciones pendientes y las operaciones cuyo resultado necesita confirmación. Las credenciales y las operaciones pendientes se conservan en el almacén seguro del sistema. Una operación pendiente puede incluir productos o una transacción de suscripción firmada por Apple.

El borrador no se envía íntegramente al servidor para interpretar su contenido. Cuando confirmas una incorporación a la lista compartida, se envían los datos necesarios de los productos y de su destino. Siri y Atajos también pueden añadir un producto directamente a una tienda existente cuando has solicitado esa acción.

### Cuenta e inicio de sesión con Apple

Para utilizar las listas compartidas, Smart List usa **Iniciar sesión con Apple**. Apple proporciona la evidencia de autenticación y un identificador asociado a tu cuenta para esta app. Solicitamos tu nombre para mostrarlo dentro del servicio cuando Apple lo facilite. No solicitamos ni guardamos tu dirección de correo como un campo del perfil de Smart List.

El servidor conserva un identificador interno de cuenta, el identificador de Apple, el nombre disponible y la fecha de creación. También mantiene los datos necesarios para comprobar y revocar sesiones: credenciales de renovación de Apple cifradas, huellas de los tokens de sesión y fechas de validación, caducidad o revocación. No recibimos ni guardamos la contraseña de tu cuenta de Apple.

### Listas, grupos y actividad compartida

Conservamos los nombres de grupos y tiendas; los productos y cantidades que se añaden; su estado pendiente, comprado o cancelado; quién los creó y quién confirmó una compra, junto con las fechas correspondientes.

Para gestionar la colaboración también guardamos las pertenencias a grupos, el administrador y el creador histórico, las invitaciones y las propuestas de traspaso de administración. Estos registros incluyen sus estados y fechas. El secreto de una invitación se almacena como una huella; el enlace completo debe tratarse como un acceso privado que solo compartas con la persona que quieras invitar.

Los miembros del grupo pueden acceder al contenido compartido y a la información de miembros necesaria para colaborar. Otros miembros pueden aportar o modificar contenido y confirmar compras. Por ello, parte de la actividad que ves procede de esas personas, no exclusivamente de tus acciones.

Para reconocer un reintento sin duplicar cambios, el servidor conserva un identificador de operación, una huella de su contenido y su resultado. Ese resultado puede contener otra copia de datos de la lista.

### Suscripciones

Apple gestiona las compras de Premium. Smart List recibe los datos necesarios para verificar el acceso: identificadores de transacción y producto, fechas, estado de la suscripción y de su renovación y el entorno de compra. Un identificador de la cuenta de Smart List vincula la compra con la cuenta que la realizó.

El servidor consulta el estado en Apple y recibe sus notificaciones de cambios en la suscripción. Conserva los registros verificados y los datos mínimos para reconocer notificaciones repetidas. No recibimos el número de tu tarjeta, tus datos bancarios ni la contraseña que utilizas para comprar en Apple.

Para recuperar una suscripción tras una eliminación se comprueba también que la petición procede de una versión admitida de la app mediante App Attest de Apple. Se conservan temporalmente el desafío, la prueba necesaria para reintentar y el estado de la reasociación. Una respuesta externa incierta puede requerir conciliación antes de permitir otra asociación; no se recupera por ello la identidad ni las listas borradas.

### Datos técnicos y consultas de soporte

Los diagnósticos HTTP de la app iOS usan plantillas de rutas. El detalle de un error del modelo puede contener texto y se marca como privado en el registro del sistema.

Para operar y proteger el servicio y detectar errores, Railway registra la dirección IP de origen, información del cliente y su versión cuando está disponible, fecha y hora, identificador de petición, método, dominio, ruta, estado, duración y volumen de tráfico. Según Railway, su registro HTTP excluye los parámetros de consulta, el cuerpo de la petición y los valores de las cookies. Algunas rutas permiten conocer el tipo de operación o relacionar solicitudes con el mismo grupo o tienda. En la versión observada en Sandbox, el servidor también escribe rutas con identificadores en los registros de la aplicación.

Si escribes a **soporte@jesusfranco.dev**, recibimos tu dirección, el asunto, el contenido de tu mensaje y los adjuntos. Usamos esos datos para gestionar y responder a tu consulta. Envía solo la información necesaria. Evita incluir listas completas, enlaces de invitación, contraseñas, códigos de acceso, datos bancarios o documentos de identidad.

**PENDIENTE:** comprobar la corrección local de Vapor después de desplegarla en el entorno de pruebas y actualizar la descripción según el resultado. Completar la [revisión de registros](railway-cloudflare.md), minimizar los datos y comprobar errores, compilaciones, accesos, exportaciones y diagnósticos de Apple antes de publicar.

## 3. Dictado, Apple Intelligence y funciones del sistema

El dictado integrado utiliza las herramientas de reconocimiento de voz de Apple. Smart List pide permiso para utilizar el micrófono cuando eliges dictar; puedes continuar introduciendo productos a mano si no lo autorizas. La app procesa la entrada de audio mediante esas herramientas, no crea un archivo de grabación ni envía el audio a su servidor. Sí puede guardar el texto reconocido en tu borrador.

Para identificar productos, cantidades y tiendas, la app utiliza el modelo del sistema mediante Foundation Models cuando está disponible. Smart List no envía el texto a un proveedor externo de inteligencia artificial contratado por el desarrollador. El dispositivo puede necesitar descargar recursos de Apple para estas funciones. La disponibilidad depende del dispositivo, del idioma y de la configuración del sistema.

Siri, el dictado del teclado y otras funciones de iOS tienen sus propias opciones y condiciones de privacidad de Apple. Su tratamiento no debe confundirse con el dictado que Smart List inicia desde su propio botón. Puedes revisar sus permisos y configuración en los ajustes del dispositivo.

Smart List no toma fotografías, graba vídeo ni analiza imágenes. Tampoco solicita acceso a contactos ni a la ubicación para organizar las listas. La versión revisada no incorpora anuncios, identificadores publicitarios ni herramientas propias para seguir tu actividad entre apps o sitios web.

## 4. Para qué utilizamos los datos

| Finalidad | Base propuesta para la versión comercial |
|---|---|
| Crear y autenticar tu cuenta, gestionar pertenencias e invitaciones y prestar la lista compartida que solicitas. | Ejecución del servicio contratado, también cuando utilizas su modalidad gratuita. |
| Verificar compras, mantener Premium y recuperar el tiempo de acceso vigente en una cuenta nueva tras eliminar la anterior. | Ejecución de la suscripción. |
| Atender preguntas sobre el servicio o solicitudes previas a su uso. | Ejecución del servicio o atención de medidas previas solicitadas por ti, según el caso. |
| Prevenir accesos no autorizados, evitar operaciones duplicadas e investigar fallos. | Interés legítimo en proteger las cuentas y mantener la integridad del servicio, con datos limitados a esa finalidad. |
| Atender derechos de protección de datos y obligaciones legales concretas que resulten aplicables. | Cumplimiento de dichas obligaciones. |

Estas bases se proponen conforme al [artículo 6 del Reglamento General de Protección de Datos](https://eur-lex.europa.eu/eli/reg/2016/679/oj/spa). **PENDIENTE:** documentar la ponderación del interés legítimo para diagnósticos y prevención de abuso, y concretar cualquier obligación legal de conservación; no utilizarla como justificación genérica para guardar todos los datos.

El permiso de micrófono habilita una función opcional del dispositivo. No se utilizará como consentimiento general para finalidades ajenas al dictado. Las reglas de acceso y capacidad de Premium se aplican a partir del estado verificado de tu compra; la interpretación de texto propone productos que puedes revisar. No utilizamos estas funciones para elaborar perfiles publicitarios ni para tomar decisiones sobre tu empleo, crédito u otros ámbitos similares.

No necesitas crear una cuenta para preparar un borrador local. Para colaborar hacen falta la autenticación y los datos de lista que quieras compartir. El micrófono, la interpretación automática y una consulta de soporte son opcionales.

## 5. Quién puede tratar los datos

- **Las personas de tus grupos**, dentro de los permisos del servicio, acceden a las listas e información compartida para colaborar.
- **Apple** interviene en la autenticación, las compras, su verificación, la distribución de la app y las funciones del sistema que utilices. Sus servicios se rigen también por la información de privacidad que Apple te ofrece.
- **Railway Corporation** aloja el servicio de listas compartidas y su base de datos. Además de los datos de las listas, su plataforma genera registros de funcionamiento y de red, por ejemplo sobre las peticiones HTTP.
- **OVH Hispano SL (OVHcloud)** presta el servicio de correo Zimbra Starter. Trata la correspondencia por cuenta del responsable y aplica filtros de seguridad. Las listas compartidas se alojan por separado. Si incluyes una lista en un mensaje, ese contenido también formará parte de la consulta.
- **Cloudflare** proporciona el servicio de nombres de dominio y recibe las peticiones web dirigidas a jesusfranco.dev. Para dirigir y proteger el tráfico puede tratar datos como tu dirección IP y la ruta solicitada, incluso si una página no llega a cargarse. Cloudflare Web Analytics está desactivado para este dominio. Cloudflare trata por nuestra cuenta el contenido y los registros de visitas que nos facilita. También puede tratar datos para fines propios de seguridad de su red conforme a su [política de privacidad](https://www.cloudflare.com/privacypolicy/).
- Los datos podrán comunicarse a una autoridad cuando exista una obligación legal aplicable, atendiendo a su alcance.

**PENDIENTE:** consta la aceptación del acuerdo de tratamiento con OVH Hispano SL. Identificar los subencargados y accesos efectivos y delimitar qué operaciones lleva a cabo cada proveedor para fines propios. Verificar los demás acuerdos aplicables.

**PENDIENTE:** a 14/12/2026, Railway no registra un acuerdo de tratamiento en el espacio del proyecto. Formalizar el acuerdo o acreditar su vigencia. El contrato de autoservicio de Cloudflare incorpora el acuerdo de tratamiento. Documentar la versión aplicable, los registros y el alcance para visitas de adolescentes. Comprobar tras el despliegue que las páginas se sirven sin analítica. Véase la [revisión interna de proveedores](railway-cloudflare.md).

## 6. Dónde se tratan los datos

Los borradores locales permanecen en tu dispositivo. Railway aloja el servicio, la base de datos y su volumen en Ámsterdam (Países Bajos). Las copias del volumen y los datos de recuperación a un instante, cuando se generan, permanecen en esa región. OVHcloud aloja el correo en Francia.

Railway guarda los registros técnicos de la plataforma en el oeste de Estados Unidos. Cuando solicitamos asistencia, su equipo internacional puede acceder a datos desde otros países. Los servicios de Apple, Cloudflare y otros proveedores también pueden implicar tratamiento fuera del Espacio Económico Europeo. Puedes escribir a **soporte@jesusfranco.dev** para solicitar información sobre las garantías aplicables.

**PENDIENTE antes de publicar:** identificar el país, el destinatario, la finalidad y la garantía aplicable a cada transferencia. Verificar los accesos de soporte, las ubicaciones de registros y copias, el alcance de las certificaciones y las cláusulas contractuales que correspondan. Explicar cómo obtener una copia de las garantías.

## 7. Cuánto tiempo se conservan

Cerrar sesión o salir de un grupo no elimina la cuenta. En la versión revisada, comprar o cancelar un producto lo retira de los pendientes, pero el servidor conserva el registro. Archivar una tienda o cerrar un grupo tampoco equivale a borrar su historial.

**Nota interna.** La tabla distingue los objetivos de Smart List de las condiciones comunicadas por el proveedor de correo. Faltan pruebas de la rotación efectiva y una decisión sobre los plazos incompatibles antes de publicar.

| Datos | Criterio aprobado y comprobaciones pendientes |
|---|---|
| Cuenta y aportaciones propias, incluidas las compartidas. | Al aceptar la eliminación, bloquear el acceso inmediatamente y ejecutar la purga de datos operativos con un objetivo de **24 horas**. Informar del estado y confirmar la finalización; un fallo exige seguimiento, no conservar la cuenta indefinidamente. |
| Productos, historial, tiendas, grupos e invitaciones de cuentas vigentes. | Mientras sean necesarios para prestar el servicio. La eliminación de una cuenta retira sus aportaciones y conserva las ajenas. Todavía deben concretarse los criterios para historial comprado/cancelado y grupos cerrados sin utilidad actual; no se ha fijado un plazo general de 30 días para ese contenido. |
| Sesiones, concesiones de Apple y operaciones pendientes. | Limitar su conservación a autenticación, revocación y confirmación de operaciones; la fecha de caducidad no implica que la fila se borre automáticamente. |
| Transacciones, derechos Premium y notificaciones. | Conservar la información comercial mínima necesaria para gestionar y recuperar un derecho vigente, separada de la cuenta eliminada y sus listas. Al dejar de ser necesaria, borrarla salvo una obligación o reclamación concreta con alcance y plazo documentados. Los identificadores comerciales vinculables no se consideran anónimos. |
| Seguimiento de eliminación y revocación. | Comprobante hasta siete días desde el resultado; los trabajos activos no caducan sin resolver y requieren seguimiento si superan el objetivo operativo. Material cifrado de revocación: máximo siete días desde aceptación. La marca temporal de identidad se retira cinco minutos después del resultado para rechazar accesos iniciados antes del borrado. Huella de la sesión retirada para confirmar la limpieza en otros dispositivos: treinta días, sin acceso a la cuenta. |
| Registros técnicos propios bajo control directo de Smart List. | Objetivo de hasta **30 días**, sin textos de listas ni credenciales. |
| Registros de aplicación, despliegue, compilación, HTTP, DNS y red de Railway. | **90 días** desde el registro. El panel del plan actual permite consultar siete días. Railway no permite acortar la conservación ni borrar entradas concretas. Eliminar la cuenta no adelanta ese vencimiento. |
| Registros de la web. | Cloudflare documenta hasta 31 días de historial de eventos de seguridad muestreados en el plan Free. Falta confirmar qué datos identificables conserva y cuándo los elimina. Desactivar Web Analytics no desactiva los registros de seguridad. |
| Correspondencia de soporte, incluidos adjuntos y respuestas. | Smart List prevé retirarla de los buzones y copias que gestiona cuando deje de ser necesaria y como máximo **12 meses desde el cierre** de la consulta. Una obligación o reclamación concreta puede justificar conservar una parte durante más tiempo. Eliminar tu cuenta en la app no borra automáticamente tus correos. |
| Recuperación del correo eliminado. | Según el soporte de OVHcloud, el mensaje puede recuperarse durante **30 días después de retirarlo de la papelera**. Moverlo a la papelera no inicia ese plazo. Falta confirmar cuándo se elimina la última copia técnica. |
| Registros del servicio de correo. | OVHcloud indica que los registros de acceso, envíos y conexiones están disponibles durante **un año**. No ha precisado desde cuándo se cuenta ni cuándo se borran definitivamente. |
| Mensajes bloqueados por los filtros de correo. | Las condiciones de Zimbra prevén conservar los envíos bloqueados por spam o fraude **12 meses desde su emisión** y el correo saliente con malware **un año**. El filtro elimina automáticamente el correo entrante con malware. |
| Copias de seguridad de la aplicación. | Las copias de volumen observadas tienen caducidad prevista a los 30 días. La eliminación de la cuenta no borra de inmediato una copia anterior. Antes de reanudar el servicio tras una restauración deben reaplicarse las supresiones. |

**PENDIENTE:** los 90 días de Railway exceden el máximo aprobado de 30. Resolver la discrepancia y verificar los campos registrados, las copias locales y la caducidad efectiva. No hay programación recurrente acreditada. No asumir que una copia mensual o bloqueada cumple el máximo. El DPA y la cobertura para usuarios de 14 y 15 años siguen pendientes.

**PENDIENTE:** conciliar los plazos del correo con los límites aprobados. La ficha de Zimbra anuncia 14 días de restauración y soporte indica 30 tras retirar el mensaje de la papelera. No está acreditado que ambas ventanas correspondan al mismo mecanismo. El año de disponibilidad de registros supera el objetivo de 30 días. No se ha aprobado ampliar los límites. Véase la [revisión de OVHcloud](ovh-zimbra-starter.md). Documentar por separado cualquier excepción, su finalidad y su duración.

Para evitar repetir una acción ya ejecutada, pueden permanecer marcadores mínimos de operaciones de otros miembros, sin contenido ni referencias a la persona eliminada, mientras esas operaciones sean recuperables y exista la cuenta de ese otro miembro. Los recibos de la cuenta eliminada se borran. Esto no permite conservar copias completas de las listas con el pretexto de evitar duplicados.

**PENDIENTE:** programar las purgas, configurar las rotaciones y comprobarlas; concretar los criterios indicados para autenticación, historial y evidencia comercial. No se ha verificado una caducidad general de datos, registros o copias. Esta tabla sigue bloqueando la publicación hasta que corresponda al funcionamiento real.

## 8. Cómo eliminar tu cuenta

Abre **Ajustes → Eliminar cuenta** en Smart List. Revisa el resumen de los grupos afectados, verifica tu identidad con Apple y confirma la eliminación. Puedes cancelar la preparación antes de enviar la solicitud. Salir de un grupo o cerrar sesión conserva tu cuenta.

La eliminación abarcará la cuenta, sus credenciales y sus datos y contenido propios, incluidos los compartidos. Conservará el contenido aportado por otras personas sin mantener vínculos personales innecesarios con la cuenta eliminada. No se utilizará la simple sustitución del nombre por una etiqueta como sustituto de borrar contenido propio. Si desaparece el último miembro, se purgará el grupo y su contenido.

Cuando el historial antiguo no permite demostrar quién escribió un nombre o una cantidad, la app lo advertirá antes de confirmar. Ese texto se retirará si la cuenta pudo aportarlo, conservando la estructura necesaria y el contenido ajeno de autoría comprobada. Esta limitación puede hacer que desaparezcan también textos antiguos de otros miembros.

Si quedan otros miembros y se elimina al administrador, el grupo quedará **pendiente de administración**. Los miembros podrán consultar, confirmar compras o cancelar productos pendientes conforme a sus permisos individuales; se pausarán incorporaciones, invitaciones y nuevas aportaciones o cambios de gestión. Cualquier miembro podrá asumir voluntariamente la administración sin necesitar Premium. Se aplicarán los límites de su plan conservando los datos existentes, aunque excedan esos límites. La eliminación de la cuenta anterior no dependerá de conseguir esa aceptación.

Cuando el servicio acepta la solicitud, bloquea el acceso a tu cuenta y comienza la eliminación. El objetivo para los datos operativos es de 24 horas. Si pierdes la conexión, abre **Ver detalles** y pulsa **Comprobar estado**. Una solicitud que ya se ha aceptado continúa aunque intentes cancelarla. Espera al resultado de la misma solicitud.

Al completar la eliminación, se borra el borrador local del dispositivo desde el que la solicitaste. En los demás dispositivos, la app necesita volver a conectarse y confirmar la eliminación para retirar el acceso local. El borrador local de esos dispositivos se conserva para que puedas revisarlo.

Eliminar la cuenta no cancela la suscripción de Apple. Puedes gestionarla desde **Gestionar suscripción** y solicitar la eliminación sin esperar a que termine el periodo pagado.

Si creas otra cuenta de Smart List, puedes usar **Restaurar compras** con la misma cuenta de compras de Apple para recuperar el tiempo restante de una suscripción válida. El servicio comprueba la vigencia y la titularidad. Una suscripción solo puede estar vinculada a una cuenta activa. Los datos eliminados no se recuperan y los derechos de prueba no pasan a producción.

## 9. Tus derechos

Puedes solicitar acceso a tus datos, corregir los inexactos, pedir su supresión y, cuando corresponda, limitar u oponerte al tratamiento o solicitar su portabilidad. Si algún tratamiento se basa en tu consentimiento, podrás retirarlo para el futuro. Estos derechos no dependen de tener Premium.

Escribe a **soporte@jesusfranco.dev** indicando qué derecho deseas ejercer. La dirección desde la que escribes no identifica por sí sola tu cuenta de Smart List. Si hay dudas razonables sobre tu identidad, te pediremos solo la información necesaria para verificarla. No adjuntes documentación de identidad de entrada.

Responderemos sin dilación indebida y, en general, en el plazo de un mes desde la recepción. Si la complejidad o el número de solicitudes lo exige, podremos ampliar el plazo hasta dos meses más. Te avisaremos dentro del primer mes y explicaremos el motivo. Puedes reclamar ante la [Agencia Española de Protección de Datos](https://www.aepd.es/derechos-y-deberes/ejerce-tus-derechos).

**PENDIENTE:** preparar el procedimiento de atención, exportación y rectificación, verificar la identificación de una cuenta que no guarda email y concretar la entrega segura de respuestas. La eliminación de cuenta se inicia en la app sin necesidad de escribir a soporte.

## 10. Edad y privacidad

Smart List se dirige al público general y familiar, incluidos los adolescentes. Para crear una cuenta debes tener al menos 14 años. No te pedimos la fecha de nacimiento ni solicitamos a Apple tu rango de edad. Si tienes entre 14 y 17 años, consulta con tu madre, padre o representante legal las condiciones de Premium antes de contratarlo. Necesitas su autorización.

Si crees que alguien menor de 14 años ha creado una cuenta, escribe a **soporte@jesusfranco.dev**. No envíes documentos de identidad ni datos de otras personas en el primer mensaje.

## 11. Versiones de prueba y cambios de esta política

TestFlight y las instalaciones de Sandbox usan cuentas, datos y compras de prueba separados de producción. La app los identifica como **Datos de prueba**. No traslada automáticamente esas listas ni sus derechos Premium al servicio comercial. Que los datos sean de prueba no elimina su carácter personal cuando contienen información de una persona real.

La versión final de esta política deberá indicar su fecha de entrada en vigor. Los cambios relevantes en finalidades, proveedores o condiciones del tratamiento deberán comunicarse de forma adecuada antes de aplicarse cuando corresponda.

**PENDIENTE:** validar las bases jurídicas para adolescentes y el procedimiento ante indicios de una cuenta de una persona menor de 14 años. Revisar si la gestión de autorizaciones requiere algún dato adicional y reflejarlo antes de publicar.

## Notas internas para cerrar el borrador

La publicación requiere resolver las notas anteriores y mantener coherencia con el [diseño de eliminación](../architecture/account-deletion.md) y los [Términos de uso](terms.es.md). La política debe corresponder al comportamiento que se vaya a distribuir, no solo a este documento.

La evidencia de código incluye: [identidad Apple](../../server/Sources/SmartShoppingListServer/Identity/AppleAuthenticationService.swift), [datos compartidos](../../server/Sources/SmartShoppingListServer/Persistence/CreateSharedShopping.swift), [suscripciones](../../server/Sources/SmartShoppingListServer/Persistence/AddAppStoreSubscriptions.swift), [borrador local](../../ios/SmartShoppingList/SmartShoppingList/Features/AddItems/DraftPersistence.swift), [dictado](../../ios/SmartShoppingList/SmartShoppingList/Features/AddItems/SpeechCaptureService.swift), [interpretación](../../ios/SmartShoppingList/SmartShoppingList/Features/AddItems/FoundationModelsDraftInterpreter.swift) y [almacenamiento de credenciales](../../ios/SmartShoppingList/SmartShoppingList/Services/SharedAPI/SharedKeychainStore.swift). Consultada el 9 de noviembre de 2026; no acredita por sí sola la configuración actual de los proveedores.
