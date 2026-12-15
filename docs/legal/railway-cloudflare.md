# Smart List · Alojamiento y distribución web

Revisión de infraestructura del 14/12/2026 y contractual del 15/12/2026 para la [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54). Documento interno. La revisión inicial del 14/12 se limitó a configuración y metadatos de copias. El 15/12 se analizaron en memoria muestras de registros, sin consultar el contenido de las bases de datos. No se firmaron contratos. El cambio autorizado de Web Analytics se documenta por separado.

## Railway Corporation

El proyecto SmartShoppingList pertenece a un espacio Hobby. La consulta autenticada `complianceAgreements` de la API pública devuelve **`hasDPA: false`** para ese espacio. El [DPA](https://railway.com/legal/dpa) establece que el cliente completa el formulario de DocuSign y el acuerdo se hace vinculante con la firma de Railway. El [procedimiento oficial](https://docs.railway.com/enterprise/compliance) da acceso al formulario. Pendiente de revisar con el titular, formalizar, conservar el ejemplar firmado en privado y comprobar después el estado del espacio. Si ya existe un ejemplar aplicable, aclarar la discrepancia con Railway antes de repetir la firma. [Consulta enviada el 15/12](https://github.com/JFrancoG/SmartShoppingList/issues/54#issuecomment-7717821350) sobre el plan Hobby, el uso comercial, la firma individual, la cobertura de usuarios de 14 y 15 años, la conservación y las transferencias.

### Respuesta escrita de Railway · 15/12/2026

El correo se conserva en privado. Hobby permite alojar la aplicación comercial propia con los límites del plan y las condiciones de uso. Cobrar por Premium por sí solo no obliga a pasar a Pro. Quienes usan la aplicación no necesitan cuentas ni licencias de Railway. El proveedor ofrece el mismo DPA sin modificaciones en todos los planes. No interpretó el anexo A para los usuarios de 14 y 15 años. Revisar la cobertura antes de admitirlos. La respuesta no acredita la firma del DPA ni resuelve la situación del titular individual.

| Comprobación | Producción | Sandbox |
| --- | --- | --- |
| API, PostgreSQL y volumen asociado | Ámsterdam | Ámsterdam |
| Programaciones de copias del volumen | 0 | 0 |
| Copias visibles en el volumen | 1 sin programación asociada | 1 sin programación asociada |
| Creación y caducidad indicadas, UTC | 12/12/2026 19:25 → 11/01/2027 19:25 | 12/12/2026 14:51 → 11/01/2027 14:51 |

La región procede del último despliegue de cada servicio y de la instancia de cada volumen. Railway identifica [Europe West](https://docs.railway.com/networking/edge-networking) con Ámsterdam. Se consultaron las listas de copias y sus programaciones con la CLI 5.71.0. Las fechas describen las copias visibles en ese momento. Quedan fuera otros mecanismos de recuperación, réplicas y exportaciones. La caducidad nominal de 30 días no acredita destrucción ni una restauración válida.

- **Copias.** Railway confirma que las copias del volumen caducan según su programación. Indica seis días para las diarias, un mes para las semanales y tres meses para las mensuales. La [guía](https://docs.railway.com/volumes/backups) consultada indicaba 6, 27 y 89 días respectivamente. Verificar la fecha de caducidad de cada copia antes de asumir un máximo de 30 días. Las bloqueadas no caducan mientras siga el bloqueo. Según soporte, el borrado manual elimina la copia en ese momento. Si se usa recuperación a un instante de PostgreSQL (PITR), el borrado de su contenedor de archivos inicia la eliminación y la destrucción definitiva tarda unos dos días. Esto no acredita que PITR esté activo.
- **Continuidad.** Railway no restaura los datos por el cliente. Acordar frecuencia y pérdida tolerable. Verificar también copias locales, exportaciones y volúmenes desmontados. Ensayar una restauración aislada y reaplicar las supresiones antes de servir tráfico.
- **Registros.** Railway conserva durante **90 días en la región oeste de Estados Unidos** los registros de aplicación, despliegue, compilación, HTTP, DNS y red. Los [siete días de Hobby](https://docs.railway.com/observability/logs) limitan la consulta en el panel. El proveedor descarta reducir el plazo a 30 días y el borrado anticipado o selectivo. Inventariar campos, rutas con identificadores y accesos. Minimizar la información desde el origen. Antes del lanzamiento, resolver la discrepancia con el máximo aprobado de 30 días mediante cambios técnicos o una excepción concreta revisada y aprobada. Actualizar los textos por sí solo no resuelve el incumplimiento del objetivo.
- **Ubicación.** Railway confirma que los servicios y volúmenes en EU West, las copias de esos volúmenes y los datos PITR de esa región permanecen en Ámsterdam. Los registros se almacenan en EE. UU. El equipo internacional puede acceder desde otros países al atender peticiones expresas de soporte. Railway no facilita una lista cerrada de esos países ni garantiza tratamiento exclusivamente europeo en ningún plan.
- **Transferencias.** El DPA indica operaciones principales en EE. UU. y contempla el marco de privacidad UE-EE. UU. para destinatarios cubiertos o las cláusulas contractuales tipo de la UE. Confirmar instrumento, vigencia y alcance para los flujos reales, incluidos soporte, registros y copias. La región de cómputo no acredita residencia exclusiva en la UE.
- **Subencargados.** El [Trust Center](https://railway.com/legal/subprocessors) enumera, entre otros, Google Cloud, AWS y DataPacket para infraestructura, Wasabi y Tigris para almacenamiento, Datadog para observabilidad y Cloudflare y Fastly para distribución. Hay ubicaciones en EE. UU., Europa y otros países según la actividad. Confirmar qué entidades acceden a qué datos del proyecto y conservar la lista aplicable. Revisar la suscripción a avisos de cambios que prevé el DPA.

### Muestra de registros y medidas de minimización · 15/12/2026

Consulta de solo lectura con Railway CLI 5.88, ventana relativa de seis días. Para HTTP y salida de servicios se amplió la consulta de 500 a 2.000 filas por origen. Se usó solo el último resultado, sin sumar las muestras solapadas. Para DNS, red y compilación se pidieron hasta 500 por origen. Procesamiento en memoria, sin guardar trazas ni valores individuales. Las cifras son entradas, no personas ni dispositivos. No se auditó el histórico de 90 días ni se comprobó que todos los despliegues correspondan al código local.

| Origen | Producción | Sandbox | Observación |
| --- | ---: | ---: | --- |
| HTTP | 23 | 619 | Todas las entradas contienen IP pública de origen, agente de usuario, fecha, método, ruta, host, estado, identificador de petición y tamaños. La IP puede ser de un intermediario. Solo una ruta de producción era de la API v1 y devolvió 4xx. |
| Salida del servicio de aplicación | 0 | 620 | En Sandbox, tanto en HTTP como en la salida de aplicación, 177 entradas por origen incluían un UUID de grupo y 30 de estas también uno de tienda. No se infiere que los registros sin resultados estén desactivados. |
| PostgreSQL | 27 | 475 | No se detectaron patrones de sentencias SELECT, INSERT INTO o UPDATE SET ni líneas STATEMENT o DETAIL. No se verificó la configuración de registro de errores o parámetros. |
| DNS y flujos | 2 y 500 | 190 y 500 | Nombres consultados y metadatos de red como direcciones, puertos y tiempos. No atribuir las direcciones de infraestructura a personas. |
| Compilación | 0 | 0 | Sin evidencia disponible en la ventana. |

Las rutas permiten inferir operaciones de autenticación, suscripción o eliminación. Los identificadores persistentes pueden vincular varias solicitudes. No aparecieron patrones de correo, Bearer o JWT en la muestra. El esquema HTTP observado no incluía cuerpos ni cabeceras completas. Estas comprobaciones no excluyen texto libre, fallos excepcionales ni otras fuentes.

**Prioridades antes del lanzamiento**

1. **Corrección local del 15/12, sin desplegar.** [Configuración](../../server/Sources/SmartShoppingListServer/configure.swift) sustituye los registros predeterminados de rutas y errores de Vapor por [diagnósticos HTTP](../../server/Sources/SmartShoppingListServer/API/RequestDiagnosticsMiddleware.swift). Se mantiene el tratamiento de errores del contrato y el bloqueo de trazas de bajo nivel. La línea de acceso usa solo la plantilla registrada con su método o una etiqueta fija para rutas desconocidas, el estado y una franja de duración. Se descartan los metadatos de petición heredados de X-Request-Id. El último recurso ante una excepción que escape del contrato devuelve 500 sin registrar el error sin filtrar. Las [pruebas locales](../../server/Tests/SmartShoppingListServerTests/RequestDiagnosticsTests.swift) capturan mensajes, errores y metadatos. No acreditan la eliminación de registros anteriores ni el comportamiento de infraestructura.
2. **Consulta y respuesta escrita del 15/12.** Railway confirma que no permite desactivar el registro HTTP, excluir servicios o rutas, truncar la IP, omitir el agente de usuario, sustituir segmentos por plantillas ni editar entradas almacenadas. DNS y flujos tampoco admiten controles por campo. El registro HTTP incluye la ruta enviada sin parámetros de consulta, método, host, IP, agente, estado y tiempos. Excluye cuerpos, cabeceras completas y cookies en bruto. Las trazas propias de Railway excluyen también los parámetros de consulta. Esto no cubre stdout, stderr ni trazas instrumentadas por el cliente. La ventana del panel no modifica la conservación de 90 días. Evaluar por separado rutas sin identificadores mediante una API versionada y alojamiento con controles adecuados si se mantiene el máximo de 30 días. No poner secretos en parámetros de consulta. Mantener el secreto de invitación en el fragmento.
3. Probar en Sandbox con marcadores sintéticos en rutas, cabeceras, cuerpo, paginación y errores 4xx/5xx. Comprobar por separado salida de aplicación, HTTP y PostgreSQL. Revisar parámetros y errores SQL, accesos al panel, exportaciones y compilaciones. Exigir ausencia de valores de prueba en los registros bajo control propio y documentar los que aún conserve el proveedor. Sin autorización para cambios de servicio o de contrato en esta revisión.

## Cloudflare

Los servidores autoritativos de `jesusfranco.dev` pertenecen a Cloudflare. El correo entrante sigue dirigido a OVH mediante MX. Las peticiones HTTPS al dominio reciben respuestas de Cloudflare. Distinguir el [proxy web y los registros de solo DNS](https://developers.cloudflare.com/dns/proxy-status/). El alojamiento en Pages o el uso de Workers no quedan acreditados por estos resultados.

| GET público del 14/12/2026 | Respuesta observada |
| --- | --- |
| `/` y `/smart-list/` | 521 |
| `/smart-list/privacidad/` | 525 en GET y 521 en HEAD |
| `/smart-list/terminos/` y `/smart-list/soporte/` | 521 |

Las páginas no estaban disponibles. Según Cloudflare, [521](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-521/) indica rechazo de conexión desde el origen y [525](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-525/) indica un fallo de negociación TLS con el origen. El resultado no identifica por sí solo la causa de configuración. No enlazar estas rutas como definitivas hasta probar respuesta 200, contenido correcto en cada idioma y acceso sin sesión.

La [revisión autenticada del 14/12](https://github.com/JFrancoG/SmartShoppingList/issues/54#issuecomment-7714032995) confirmó el plan Free, DNS completo y el mismo destino con proxy para el dominio raíz y www. Certificado perimetral activo y cifrado Full. Sin proyectos en Workers & Pages, rutas de Workers, Redirect Rules ni Page Rules. Los TXT sugieren una antigua bienvenida de OVH. Falta confirmar el origen HTTPS. No se cambiaron ajustes ni se aceptaron condiciones.

La primera revisión mostró Web Analytics con instalación automática y exclusión del EEE, Reino Unido y Suiza. La [opción de instalación](https://developers.cloudflare.com/web-analytics/get-started/) controla la inserción del script. El 14/12/2026, por indicación del titular, se seleccionó **Disable** en Web Analytics para jesusfranco.dev y se guardó con **Update**. Tras recargar, **Disable** seguía seleccionado. No se eliminó el sitio ni se modificaron DNS, TLS o correo. Verificar el comportamiento tras el despliegue. Los registros de red requieren revisión independiente. La [vista previa local](../../web/README.md) carece de scripts de analítica.

La [política de Cloudflare](https://www.cloudflare.com/privacypolicy/) distingue los datos de visitantes y los registros disponibles para el cliente. La [lista de subencargados por servicio](https://www.cloudflare.com/gdpr/subprocessors/cloudflare-services/) incluye filiales y terceros de soporte como Zendesk y Salesforce. Google y Oracle figuran para la plataforma de desarrollo. Comprobar qué servicios se utilizan antes de atribuirles datos de visitantes. La presencia de Cloudflare en la lista de Railway constituye una relación distinta.

### Revisión contractual · 15/12/2026

**Evidencia.** Los correos de alta y activación de 7/11/2026 acreditan el plan Free para jesusfranco.dev. Coincide con el panel revisado el 14/12. No se localizó un ejemplar personalizado con la versión aceptada ni un acuerdo alternativo. Conservar los justificantes en privado. Esta revisión distingue las condiciones públicas de la prueba de aceptación de una versión concreta.

**Encargo de tratamiento.** La introducción del [Self-Serve Subscription Agreement](https://www.cloudflare.com/terms/) contempla la aceptación mediante uso o acceso. El apartado 6.1 incorpora por referencia el [DPA de Cloudflare, Inc.](https://www.cloudflare.com/cloudflare-customer-dpa/) para los datos cubiertos. La [FAQ de protección de datos](https://www.cloudflare.com/trust-hub/gdpr/) confirma la incorporación. Con la evidencia disponible, no se identifica una firma separada ni un cambio de plan para incorporar este DPA. El texto anunciado para el [15/01/2027](https://www.cloudflare.com/terms-update/) mantiene la incorporación. Revisar la versión efectiva y cualquier aviso de la cuenta antes del lanzamiento.

- **Roles y alcance.** El DPA 6.4, efectivo desde el 03/04/2026, apartados 2 y 3 y anexo 1, incluye visitantes de dominios y webs, contenido y registros que Cloudflare pone a disposición del cliente, incluidas IP. La [política de privacidad](https://www.cloudflare.com/privacypolicy/) distingue estos tratamientos por cuenta del cliente de los que realiza Cloudflare como responsable, por ejemplo para sus propios fines de seguridad de red. No extender el encargo automáticamente a todos los datos de red. No hay constancia de que la web estática reciba listas, sesiones de la app o compras.
- **Edad.** La política excluye de su alcance las webs de clientes y reserva la referencia a menores de 18 a las webs y servicios propios de Cloudflare. También menciona la eliminación de información de menores de la que tenga conocimiento. No se ha identificado una edad mínima de 18 para consultar webs de clientes. Confirmar el alcance sobre metadatos de visitas de 14 a 17 años. Conservar la decisión de producto mientras se aclara.
- **Seguridad y derechos.** El apartado 2 y el anexo 2 prevén medidas de protección, asistencia en el ejercicio de derechos, notificación de brechas sin dilación indebida y devolución o eliminación de datos y copias al finalizar el servicio, salvo exigencia legal. El anexo 1 limita la conservación al primero de los hitos de fin del contrato o cese de la necesidad. No fija una purga general a los 30 días.
- **Subencargados.** Autorización general y lista publicada al menos 30 días antes del inicio del tratamiento por un nuevo subencargado. El apartado 4.4 prevé 10 días desde la notificación para objetar por escrito por motivos razonables de protección de datos. Establecer un canal de seguimiento antes del despliegue. La lista de servicios indica posibles destinos, no los accesos efectivos de este dominio.
- **Transferencias.** Apartados 6.2 y 6.4. Cloudflare declara cobertura por el marco UE–EE. UU. para transferencias amparadas y cláusulas contractuales tipo con salvaguardas adicionales para transferencias restringidas (módulo 2 cuando el titular es responsable y Cloudflare encargado). Verificar alcance y vigencia en el [registro oficial](https://www.dataprivacyframework.gov/list), países y garantías de cada flujo. No se acredita alojamiento o acceso exclusivamente europeo.
- **Sitio previsto.** El apartado 2.2.1(h) del contrato de autoservicio excluye la recogida o procesamiento de datos de tarjetas en propiedades con servicios gratuitos. Mantener el pago en Apple. Las [condiciones de CDN](https://www.cloudflare.com/service-specific-terms-application-services/) permiten páginas web y limitan la distribución intensiva de archivos y vídeo. Las [condiciones de Pages](https://www.cloudflare.com/service-specific-terms-developer-platform/) permiten alojar contenido, atribuyen su gestión y soporte al cliente y contemplan límites y suspensión. Usar el dominio propio para los enlaces estables. Pages sigue siendo una propuesta.

### Conservación y validación pendiente

El [anuncio de 02/10/2026](https://developers.cloudflare.com/changelog/post/2026-10-02-30-days-analytics-on-every-plan/) indica al menos 31 días para conjuntos adaptativos de HTTP, seguridad y DNS en Free. [Security Events](https://developers.cloudflare.com/waf/analytics/security-events/) describe registros muestreados, hasta 31 días de historial y consultas de hasta 30 días. No confundir esas ventanas con la destrucción de cada IP ni con el script de Web Analytics. La política de Cloudflare, sección 11, usa criterios por finalidad para los tratamientos propios.

1. Confirmar qué información identificable se conserva, durante cuánto tiempo y con qué función. Si supera el objetivo de 30 días, resolver el alcance y las medidas o documentar una excepción específica con el titular antes de prometer un plazo. No se amplía el objetivo.
2. Verificar origen, HTTPS y respuesta anónima en ambos idiomas tras publicar, manteniendo el correo. Revisar cookies, scripts, caché y exportaciones, sin identificadores privados en rutas. Contrastar web, iOS y App Store Connect.
3. Guardar evidencia contractual y de transferencias y revisar la respuesta del proveedor cuando llegue.

### Consulta a Cloudflare · Enviada el 15/12/2026

Envío verificado en Enviados a las 01:03 CET. [Seguimiento en la #54](https://github.com/JFrancoG/SmartShoppingList/issues/54#issuecomment-7718187214). Pendiente de respuesta.

Destinatario · [equipo de privacidad de Cloudflare](https://www.cloudflare.com/legal/article14-notice/) · privacyquestions@cloudflare.com

**Subject — Free plan, visitor data and retention for a Spanish website**

Hello Cloudflare Privacy Team,

I run jesusfranco.dev on the Free plan using authoritative DNS and the web proxy. I am considering Cloudflare Pages for static information and support pages for a Spanish shopping list app. Web Analytics is disabled. App accounts and purchases are handled separately.

1. Could you confirm which Self-Serve Agreement and DPA versions govern this Free subscription, activated in November 2026, and where I can obtain evidence of incorporation?
2. Can visitors aged 14–17 access these public pages under your terms? How does the under-18 provision apply to their traffic metadata when Cloudflare acts as a processor or as a controller?
3. For DNS, HTTP, security events and any historical Web Analytics data, which fields remain identifiable, in which role and for how long after collection or disabling the feature? Please distinguish dashboard history from deletion of raw data, samples, aggregates and backups. Can identifiable logs be limited to 30 days?
4. Which processing locations, subprocessors, support access and transfer safeguards apply to these services for visitors in Spain? Please distinguish current DNS and proxy services from a future Pages deployment.

Thank you,
Jesús Franco
