# Smart List · Lanzamiento gratuito y futura incorporación de Premium

Estudio del 15 de diciembre de 2026 para [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54). Propuesta pendiente de decisión. No se ha cambiado el producto, la distribución ni la infraestructura.

## Actualización del titular · 15 de diciembre

Se ha acordado subir el límite gratuito de productos pendientes por tienda. La cifra nueva sigue abierta. Los 20 actuales describen la implementación anterior a ese cambio. La referencia de precio para una futura oferta en España es **1,99 €/mes o 12,99 €/año**. No se han activado ventas ni cambiado precios en Apple.

Antes de publicar, acordar el nuevo máximo, revisar su efecto en una compra familiar y actualizar la política del servidor, contrato y ejemplos, pruebas de ambas ediciones, interfaz y accesibilidad, términos, web y ficha ES/EN. Distinguir el límite por tienda del tamaño de cada petición. Mantener el cupo de Premium en 100 salvo otra decisión. Verificar el último producto admisible, el siguiente, el reintento tras confirmar una compra y la conservación del contenido ya guardado.

## Decisión propuesta

Publicar en España la versión 1.0 con descarga gratuita y sin compras. Conservar su utilidad diaria sin fecha de caducidad para las listas. Revisar la aceptación a los tres meses. Si aún no hay evidencia suficiente y el presupuesto lo permite, prolongar la evaluación hasta seis meses. Estas fechas son internas. Nadie adquiere una suscripción, acepta una prueba ni pasa automáticamente a pagar.

| Alternativa | Consecuencia para quien usa la app | Consecuencia para el proyecto |
|---|---|---|
| Mantener la capacidad gratuita actual | Un grupo compartido, tres tiendas activas y veinte productos pendientes por tienda | El modelo de datos ya lo admite. Evita reducir capacidad al presentar Premium. Riesgo de que una compra semanal supere veinte productos. |
| Ampliar temporalmente a 5/10/100 | Permite probar varios grupos, pero se pueden crear listas que excedan los límites posteriores | Obliga a resolver qué hacer al reducir capacidad y a explicar la transición. No simular suscripciones para concederla. |
| Ofrecer una prueba de suscripción con renovación | La persona contrata un producto y debe conocer el cobro futuro | Requiere preparar compras y revisión comercial desde el inicio. No satisface el objetivo de posponer la venta. |

Partir de la primera opción con el aumento acordado. Invitar a otra persona no requiere que pague. Crear un grupo o unirse a uno consume la única plaza personal. Explicar esta regla antes de crear el grupo. El límite se aplica a cada tienda. Confirmar una compra parcial libera espacio para nuevos pendientes. No reducir los límites ya concedidos al introducir Premium.

## Oferta y textos preparados

Para la ficha usar la [descripción española](es-ES/descripcion.txt) y la [inglesa](en-GB/descripcion.txt) sin los anexos opcionales. Añadir, tras el párrafo de colaboración, el alcance siguiente si se aprueba.

- ES · «Puedes crear un grupo o unirte a uno. En él podéis organizar hasta tres tiendas activas y consultar cuántos productos podéis añadir a cada una. Esta versión no incluye compras dentro de la app.»
- EN · “You can create or join one group. Together you can use up to three active shops and check the item limit for each shop. This version has no in-app purchases.”

Para [App Review](app-review.txt), tras comprobar el binario, añadir “This version is free and offers no in-app purchases. Each account can create or join one group. Each group supports three active stores with a separate pending item limit per store. The app reads the verified AppTransaction environment to separate test and live data.”

Revisar la web, soporte, privacidad, términos, avisos de edad y borrado en los dos idiomas. Retirar ofertas, instrucciones de compra y renovación y condiciones comerciales ajenas a esta versión. Describir con exactitud los tratamientos que sí continúen, incluidos los datos de pruebas si procede. Conservar los borradores comerciales internos para la siguiente versión. No prometer que siempre será gratis ni anunciar algo que todavía no se puede contratar.

## Diseño técnico para la implementación posterior al pulido de UI

Separar la oferta del binario del entorno de datos. Propuesta de compilación con una condición explícita de Swift, por ejemplo SMART_LIST_PREMIUM, ausente de forma predeterminada en el candidato gratuito. Incluirla solo en la variante interna que ensaya compras y, más adelante, en el candidato con suscripciones. Usar el mismo identificador de app y una sola rama de producto. No crear una segunda ficha ni activar ventas mediante una fecha, parámetro remoto, error de red o detección de App Review.

| Compilación | Datos | Comportamiento |
|---|---|---|
| Candidata gratuita distribuida para prueba | Según la evidencia verificada, normalmente Sandbox en TestFlight | Sin compras ni ofertas. Probar exactamente el archivo que se pretende presentar. |
| Candidata gratuita en revisión y tienda | Según la evidencia verificada | La misma experiencia gratuita en ambos entornos. No inferir el entorno por el revisor. |
| Pruebas internas de Premium | Sandbox aislado | Conservar el circuito anterior de validación y sus fixtures. Nunca seleccionar esta compilación interna para publicación. |
| Versión comercial posterior, por ejemplo 1.1 | Test o producción según evidencia | Mismas listas y cuentas en su propio entorno. Venta voluntaria tras revisión. |

### Cliente

- [SharedAppFactory](../../ios/SmartShoppingList/SmartShoppingList/App/SharedAppFactory.swift) crea hoy el adaptador de compras siempre. En la variante gratuita pasar nil y excluir las entradas comerciales y el adaptador de compra en compilación. Mantener el contrato de datos compartido y el código fuente de Premium en Git. No basta con pasar nil mientras haya botones o tareas que lo presupongan.
- [AppEnvironmentResolver](../../ios/SmartShoppingList/SmartShoppingList/App/AppEnvironmentResolver.swift) usa AppTransaction.shared en Release. Conservar esa parte de StoreKit y la parada ante evidencia sin verificar. No forzar producción. Mantener almacenamiento por entorno y credenciales de Apple.
- [SharedShoppingViewModel](../../ios/SmartShoppingList/SmartShoppingList/Features/SharedShopping/SharedShoppingViewModel.swift) ya condiciona parte del refresco y del observador al adaptador opcional. Comprobar arranque, primer plano, refresco, reintentos y cambio de cuenta. Excluir catálogo, compra, escucha de transacciones de suscripción, restauración, AppStore.sync, recuperación y reembolso. No borrar ni finalizar verificaciones pendientes al cambiar la edición. Respetar la limpieza de cuenta y el aislamiento de [Keychain](../../ios/SmartShoppingList/SmartShoppingList/Services/SharedAPI/SharedKeychainStore.swift).
- [Ajustes](../../ios/SmartShoppingList/SmartShoppingList/Features/SharedShopping/SharedSettingsView.swift) presenta Premium y Grupo gratuito con sesión. Mantener acceso a capacidad, grupos e invitaciones con textos neutrales. Revisar SharedFreeGroupSection, SharedGroupSelector, SharedErrorMessage, avisos y accesibilidad. Al superar el límite, explicar cómo liberar espacio sin sugerir una renovación.
- En [eliminación de cuenta](../../ios/SmartShoppingList/SmartShoppingList/Features/SharedShopping/SharedAccountDeletionView.swift) adaptar sección de suscripción, gestión, restauración y confirmación final. Preservar el aviso irreversible, verificación con Apple, recuperación offline y borrado remoto. Probar cuentas desechables independientes de los compradores de Sandbox.
- Al introducir Premium, una versión gratuita antigua podría convivir con una suscripción adquirida en otro dispositivo. Antes de vender, resolver cómo comunica esa versión los derechos vigentes y el efecto de eliminar la cuenta. Probar compatibilidad o preparar actualización con aviso y vía accesible de borrado y gestión. Nunca invalidar una compra ni retirar acceso solo por la edición del cliente.

### Servidor y datos

- [AccountCapacityPolicy](../../server/Sources/SmartShoppingListServer/Shopping/AccountCapacityPolicy.swift) ya define 1/3/20 y 5/10/100. Mantener la autoridad del servidor y los valores que devuelve la API. No usar la inyección de pruebas, conceder permisos ficticios ni confiar en una bandera del cliente.
- [configure.swift](../../server/Sources/SmartShoppingListServer/configure.swift) y [AppStoreConfiguration](../../server/Sources/SmartShoppingListServer/Subscriptions/AppStoreConfiguration.swift) permiten el arranque sin la familia completa de variables de compras. Una configuración parcial falla. Ausencia de gateway no significa que se hayan desactivado todas las rutas o borrado derechos.
- [routes.swift](../../server/Sources/SmartShoppingListServer/routes.swift) registra rutas de compras y trata App Attest por separado. [SubscriptionService](../../server/Sources/SmartShoppingListServer/Subscriptions/SubscriptionService.swift) consulta estados guardados incluso sin gateway. Antes de decidir configuración, inventariar sin datos personales los permisos, cadenas, trabajos y notificaciones existentes por entorno. Si existen titulares reales, detener la hipótesis de lanzamiento sin ventas y diseñar continuidad.
- Solo si se confirma producción sin compradores, prever allí la desactivación explícita de nuevas compras y recuperación comercial, con rechazo controlado antes de escrituras. No retirar secretos de acceso con Apple, revocación ni borrado. No modificar URLs o credenciales de Sandbox. Mantener migraciones y tablas, incluida la desvinculación en [AccountDataPurger](../../server/Sources/SmartShoppingListServer/AccountDeletion/AccountDataPurger.swift). No desplegar ni desconfigurar servicios como parte de este estudio.
- La compilación gratuita no debe abrir compras ni con un servidor de pruebas que las admite. Usar cuentas nuevas para las cuotas, y una cuenta sintética con derechos previos para descartar pérdida de datos o reducción forzosa. Mantener pruebas de 0.6, migración, restauración y aislamiento.

## Comprobaciones antes de enviar

| Ensayo pendiente | Criterio observable |
|---|---|
| Archivo gratuito desde instalación limpia y tras actualización | Sin catálogo, precios, acciones de compra, gestión ni mensajes de renovación en ES/EN, también con VoiceOver y texto máximo. Sin solicitudes de suscripción al iniciar, refrescar, volver al primer plano o borrar. |
| Cuenta e invitación | Borrador sin sesión. Dos personas comparten un grupo. Un segundo grupo se rechaza sin perder el primero ni la invitación por un falso éxito. |
| Límites desde ambos miembros | Probar tiendas 3 y 4 y ambos lados del nuevo máximo de pendientes. Confirmar una compra y volver a añadir. Comprobar que archivar una tienda vacía libera una plaza. |
| Regresión de privacidad | Borrado local, remoto y reintento sin red, sin referencias comerciales improcedentes. Mantener la protección de los datos de otros miembros. |
| Canales de distribución | Verificar aislamiento, sustitución y vuelta entre instalaciones sin cruzar sesiones, borradores, invitaciones o permisos. Ensayar proveedor de compras ausente y solicitudes comerciales directas en entorno aislado. |
| Premium interno y futura actualización | Ejecutar las dos variantes en CI. Ensayar paso de gratuita a comercial sin pérdida, compra opcional, restauración, renovación, caducidad y convivencia de clientes. Mantener los resultados aceptados y repetir solo lo afectado. |

## App Store Connect y reactivación

1. Revisar la ficha y los contratos vigentes. Fijar la app en gratuita y España al preparar la publicación autorizada. Mantener los productos y el grupo existentes fuera del envío gratuito. Comprobar su estado, disponibilidad, promociones y enlaces externos antes de presentar la app. Sin eliminar identificadores ni modificar su configuración en este estudio.
2. Completar privacidad, contacto, clasificación por edades, acceso de revisión y evaluación de comerciante en la UE. La ausencia de ingresos es solo un factor. No inferir exención de obligaciones fiscales, de alta o de publicación de domicilio.
3. Revisar a los tres meses costes observados, uso recurrente, consultas por límites y demanda voluntaria de más grupos. Emplear información agregada disponible y comentarios voluntarios. No registrar productos ni activar seguimiento adicional. Decidir si mantener el modelo, ajustar límites o preparar suscripciones. No interpretar descargas como compradores.
4. Si se decide vender, confirmar obligaciones administrativas, acuerdo de pago, banco, fiscalidad, precios y territorios. Conservar la descarga gratuita y presentar la primera oferta mensual y anual junto con el grupo y una versión nueva si aún son las primeras suscripciones. Verificar el estado real de revisión de cada producto. Actualizar contratos, ficha, soporte, información de privacidad y avisos en la aplicación. Ensayar y desplegar el servidor compatible antes de abrir ventas.
5. Tras la primera venta, una retirada de nuevas contrataciones debe preservar restauración, gestión, verificación, notificaciones y acceso de clientes con derechos vigentes. No reutilizar la variante inicial sin compras como mecanismo de reversión.

## Fuentes y alcance

- [Acuerdos de distribución y de pago](https://developer.apple.com/help/app-store-connect/manage-agreements/sign-and-update-agreements/) y [precio de la app](https://developer.apple.com/help/app-store-connect/manage-app-pricing/set-a-price/).
- [Revisión de Apple, apartados 2.3 y 2.5.19](https://developer.apple.com/app-store/review/guidelines/). La separación en compilación es una elección técnica propuesta para evitar funciones ocultas y presentar una experiencia coherente.
- [Primera presentación de compras y suscripciones](https://developer.apple.com/help/app-store-connect/manage-submissions-to-app-review/submit-an-in-app-purchase/) y [evaluación de comerciante en la UE](https://developer.apple.com/help/app-store-connect/manage-compliance-information/manage-european-union-digital-services-act-trader-requirements).
- [Arquitectura de distribución](../architecture/distribution-environments.md), [configuración de Premium](../setup/premium-subscriptions.md) y [ficha provisional](README.md).

Revisión estática del árbol local, incluidos cambios aún sin integrar. Pendiente comprobar el estado de la cuenta de Apple y del alojamiento, implementar y ensayar las variantes. No hay un candidato gratuito validado.
