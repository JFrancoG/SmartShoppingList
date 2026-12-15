# Tratamiento y conservación del correo de soporte en OVHcloud

Revisión del 18 de noviembre, actualizada el 14 de diciembre de 2026 para la primera publicación de Smart List. Abarca la correspondencia de `soporte@jesusfranco.dev` y los datos técnicos que genera su uso. [Seguimiento y evidencia en la issue #54](https://github.com/JFrancoG/SmartShoppingList/issues/54#issuecomment-6986751935).

## Pedido y contratos de esta cuenta

El pedido del dominio `jesusfranco.dev` del **7 de noviembre de 2026**, entregado el **9 de noviembre**, incluye una cuenta gratuita con el dominio y las líneas de instalación y tarifa anual de **Zimbra Starter**. El buzón ya envía y recibe correo. [Prueba de ida y vuelta](https://github.com/JFrancoG/SmartShoppingList/issues/54#issuecomment-6985539683) · [Firma DKIM verificada por Gmail](https://github.com/JFrancoG/SmartShoppingList/issues/54#issuecomment-6985822971).

En **Área de cliente → Mi cuenta → Ver mis contratos**, los tres documentos figuran como **aceptados el 7 de noviembre de 2026 a las 19:09**. Se abrió el texto aceptado de cada uno para verificar su versión. El justificante del pedido y los identificadores de la cuenta se consultan en el área privada.

| Documento aceptado | Versión que muestra la cuenta | Aplicación a Smart List |
| --- | --- | --- |
| Condiciones generales | 17/01/2025 | Integran el pedido, las condiciones particulares y el anexo de tratamiento. [Condiciones generales](https://contract.eu.ovhapis.com/1.0/pdf/contrat_genServices-es.pdf) |
| Condiciones particulares de Zimbra | 20/01/2025 | Regulan las copias operativas (§3), el fin del servicio (§6), el filtrado del correo (§7) y los deberes del cliente (§9). [Condiciones Zimbra](https://contract.eu.ovhapis.com/1.0/pdf/Zimbra-es.pdf) |
| Contrato de tratamiento de datos (DPA) | 17/10/2025 | Identifica a **OVH Hispano SL**. El titular de Smart List determina para qué usa las consultas y OVH actúa como encargado cuando trata ese contenido siguiendo sus instrucciones. OVH describe aparte los tratamientos que realiza para fines propios. [DPA](https://contract.eu.ovhapis.com/1.0/pdf/OVH_Data_Protection_Agreement-es.pdf) · [Política de OVH](https://www.ovhcloud.com/es-es/terms-and-conditions/privacy-policy/) |

## Respuesta del proveedor

El [caso de soporte de noviembre](https://github.com/JFrancoG/SmartShoppingList/issues/54#issuecomment-6986944150) se abrió el 18/11/2026. Soporte propuso una solución el **20/11**, envió un recordatorio el **23/11** y notificó el **cierre automático el 27/11** por falta de respuesta. Los correos originales se conservan en privado. La respuesta deriva las preguntas sobre datos al [equipo especializado](https://console.eu.ovhcloud.com/procedures/). El cierre administrativo deja cuestiones sin resolver.

| Asunto | Respuesta de soporte del 20/11 | Consecuencia para Smart List |
| --- | --- | --- |
| Papelera y recuperación | Al borrar un mensaje pasa a la papelera. Al retirarlo de ella comienza una ventana de **30 días** para recuperarlo. Después deja de ser recuperable mediante las copias disponibles. | La [ficha pública](https://www.ovhcloud.com/es-es/emails/secure-email-address/) seguía indicando **14 días** el 14/12. Falta distinguir los mecanismos y obtener un límite de purga de réplicas y copias. Evitar sumar las ventanas o equiparar irrecuperabilidad y destrucción. |
| Acceso, envío y conexión | Los registros están disponibles **un año**. | Supera los 30 días aprobados. Falta precisar inicio, eliminación, finalidades, acceso y papel de OVH para cada categoría. No extrapolar un año a todos los registros ni a mensajes ordinarios. |
| Países y subencargados | Soporte carece de información específica y remite al equipo especializado. | Identificar los accesos efectivos de soporte y filtrado, las transferencias y sus garantías. |
| Segundo factor | Soporte indica que Starter carece de doble factor para el buzón y no ofrece alternativa. | La cláusula 9 de las [condiciones](https://contract.eu.ovhapis.com/1.0/pdf/Zimbra-es.pdf) contempla el uso de dos factores. Pedir aclaración escrita sobre su cumplimiento y evaluar el riesgo antes de usar este canal para datos de cuenta. Proteger el área de cliente no acredita la protección del correo. |

## Qué plazo corresponde a cada dato

| Dato o situación | Plazo y alcance acreditados | Qué queda por comprobar |
| --- | --- | --- |
| Copias durante el servicio | OVH anuncia **copias diarias** y una **ventana de 14 días para restaurar mensajes**. Las condiciones particulares (§3) describen copias para la continuidad del servicio y atribuyen al cliente la protección de sus contenidos. [Ficha de Zimbra](https://www.ovhcloud.com/es-es/emails/secure-email-address/) · [Condiciones Zimbra](https://contract.eu.ovhapis.com/1.0/pdf/Zimbra-es.pdf) | Confirmar qué mecanismo cubre cada ventana y la purga final tras retirar el mensaje de la papelera. OVH explica que fija la retención de las copias técnicas según el activo. [Seguridad de las infraestructuras, §§23–24](https://www.ovhcloud.com/es-es/personal-data-protection/security/) |
| Baja del servicio completo | El contenido queda inaccesible de inmediato y se conserva **15 días tras la baja**, sin garantía de recuperación (§6). El DPA §10 prevé borrar los datos al expirar el servicio, salvo obligación legal o judicial. El cliente debe exportar antes lo que necesite conservar. [Condiciones Zimbra](https://contract.eu.ovhapis.com/1.0/pdf/Zimbra-es.pdf) · [DPA](https://contract.eu.ovhapis.com/1.0/pdf/OVH_Data_Protection_Agreement-es.pdf) | Este plazo empieza al terminar el servicio. La eliminación de un mensaje o el cierre de una consulta con la cuenta activa tienen otro punto de partida. |
| Registros de fallos y seguridad que OVH facilita al cliente | La política de OVH fija **hasta 12 meses, según el servicio**, para esta categoría. En otras operaciones de seguridad de la infraestructura el plazo depende del riesgo. [Política de OVH, §§4–5](https://www.ovhcloud.com/es-es/terms-and-conditions/privacy-policy/) | Delimitar las tres categorías de la respuesta y obtener los datos de autenticación, transporte y entrega SMTP, administración y filtrado. Faltan también la ubicación y el plazo de sus copias. |
| Mensajes que el filtro bloquea | El correo saliente bloqueado por spam o fraude se conserva **12 meses desde su emisión**. El malware saliente se conserva **un año** y el malware entrante se elimina automáticamente (§7). [Condiciones Zimbra](https://contract.eu.ovhapis.com/1.0/pdf/Zimbra-es.pdf) | El contrato contempla estadísticas y análisis de metadatos o URL. Falta el plazo de estas trazas y la identificación de los colaboradores del filtro que intervienen en el servicio. |
| Consulta ordinaria de soporte | Smart List ha fijado **un máximo de 12 meses desde el cierre de la consulta**, con las excepciones concretas y justificadas recogidas en su borrador de privacidad. [Decisión de conservación del proyecto](README.md#decisiones-aprobadas) | Registrar cuándo se cierra la consulta y verificar su borrado en recibidos, enviados y cualquier copia bajo control del proyecto. |

## Ubicaciones y personas que pueden acceder

OVH publica que aloja el **correo en Francia**. El DPA §§6–7 permite el acceso remoto necesario para operar, mantener y proteger el servicio. Su §6.5 prevé las cláusulas contractuales tipo de la UE cuando proceda por un tratamiento desde un país sin decisión de adecuación. La lista pública de subencargados, fechada el 16/10/2025, recoge las filiales y los servicios a los que se aplica. La ubicación del buzón por sí sola no determina la de las copias, los registros o el personal de soporte. [Ficha Zimbra](https://www.ovhcloud.com/es-es/emails/secure-email-address/) · [DPA](https://contract.eu.ovhapis.com/1.0/pdf/OVH_Data_Protection_Agreement-es.pdf) · [Lista de subencargados](https://contract.eu.ovhapis.com/1.0/pdf/OVH_Sub_processors-es.pdf).

## Consulta al delegado de protección de datos · Enviada

El 14/12/2026 a las 22:01 CET se envió desde la cuenta que recibió el caso anterior al [contacto del delegado de OVH SAS](https://www.ovhcloud.com/en/compliance/informations-legales/). Se pidió derivación interna si corresponde a otro equipo. El envío consta en Gmail, pendiente de respuesta. No se ha reabierto el caso inicial. Se reproducen las preguntas sin identificadores privados.

**Asunto** — Zimbra Starter · aclaración de plazos y medidas tras el caso de soporte de noviembre

Buenos días:

Gestiono un buzón de soporte Zimbra Starter contratado con OVH Hispano SL. Para documentar el tratamiento de la correspondencia, agradecería una respuesta por escrito a estas cuestiones.

1. ¿Qué cubren los 14 días de restauración anunciados y los 30 días desde la retirada de la papelera indicados por soporte? Con el buzón activo, ¿cuándo se purga la última copia de cada mensaje y adjunto, incluidas réplicas, áreas recuperables y copias de contingencia? ¿Cómo se evita reintroducir mensajes eliminados al restaurar?
2. Para acceso, autenticación, envío, conexión, entrega SMTP, administración y filtrado, ¿qué datos se conservan, para qué fin, bajo qué función de OVH, desde qué evento y hasta cuándo, incluidas copias? ¿El año indicado es de consulta o de conservación total? ¿Puede reducirse a 30 días?
3. ¿Qué entidades y subencargados intervienen en Starter, incluidos filtrado y asistencia? ¿En qué países se almacenan y desde dónde se accede a mensajes, copias y registros? ¿Qué garantías corresponden a cada transferencia fuera del EEE y cómo podemos consultarlas?
4. ¿Cómo puede cumplirse la cláusula 9 de las condiciones de Zimbra si el buzón Starter no admite segundo factor? ¿Hay medidas equivalentes admitidas por escrito o una modalidad que lo permita en todos los accesos utilizados?

Gracias por su ayuda.

## Verificación de conservación · Pendiente de ejecución

1. Abrir una consulta ficticia sin datos personales ni credenciales. Identificar con un código de prueba el mensaje, su adjunto y la respuesta. Registrar fecha de cierre y fecha límite de doce meses. Atender antes cualquier supresión que proceda.
2. Inventariar recibidos, enviados, carpetas, clientes sincronizados y exportaciones bajo control del titular. Borrar solo la conversación de prueba, incluida su copia en la papelera, y registrar cuándo se retiró. No vaciar carpetas completas.
3. Verificar por código que el hilo y sus adjuntos han desaparecido de esas ubicaciones. Comprobar la recuperación al terminar el plazo comunicado y solicitar evidencia del proveedor para lo que no sea observable. Registrar fechas, alcance y resultado sin copiar el mensaje.
4. Si el máximo de doce meses incluye toda posibilidad de recuperación, adelantar la retirada con el margen acreditado. Borrar en el último día y añadir otros 30 días no acredita el objetivo. Mantener el control abierto hasta confirmar el límite final y las excepciones.
5. Resolver la diferencia de plazos de registros y la protección del buzón. Documentar la decisión del titular sobre configuración, proveedor o alcance justificado de cada tratamiento antes de publicar. Mantener los límites aprobados hasta esa decisión.
