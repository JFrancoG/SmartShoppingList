# Smart List · Validación local de la variante sin compras

23 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · [Configuración y límites de lanzamiento](../app-store/lanzamiento-gratuito.md)

Rama local `codex/issue-54-free-launch` desde `fd4fed7`. Sin distribución, ventas ni cambios de infraestructura. Se usaron datos sintéticos, un simulador exclusivo y PostgreSQL temporal en loopback.

## Servidor

- Swift 6.4.4, macOS y PostgreSQL 18.6. `swift build --build-tests --force-resolved-versions` y `swift test --skip-build` con la base aislada. Pasaron 217 pruebas en 14 suites. Se observó el aviso del manifiesto de JWTKit documentado en [EXC-001](../dependency-exceptions.md).
- Antes del cambio, el proveedor simulado aceptaba la compra y una notificación, y la consulta de estado podía aplicar una revocación posterior. La primera pasada completa detectó que el nuevo test esperaba `active`. Se corrigió a `subscribed` según el [contrato](../contracts/premium-subscriptions.md) y se comprobó también la fecha de caducidad.
- Con `free`, devuelven 503 los tres POST de suscripción con sesión válida y la ruta de notificaciones de Apple sin sesión de usuario. La consulta de estado conserva la cadena y el plazo anteriores. No se crean derechos, cadenas, transacciones, notificaciones, retos ni trabajos para la cuenta nueva. Una petición de cuenta sin sesión sigue recibiendo 401.
- Con dos miembros y sin proveedor se validaron el rechazo del segundo grupo y de la cuarta tienda, los pendientes 50 y 51 por tienda y la plaza recuperada al confirmar una compra parcial. Permanecen 50 pendientes después de añadir otro producto.
- Dos arranques nativos locales en modo production con claves sintéticas, con y sin configuración de App Store. Se verificaron salud, autenticación, rechazo de notificaciones y el [inventario](../../scripts/free_launch_inventory.sql) vacío sobre las migraciones reales. La prueba previa en PGlite incluyó datos de ambos entornos, desvinculaciones, trabajos sin resolver, un entorno imprevisto y un esquema incompleto.
- Pasaron los validadores locales de contrato (40 operaciones, 134 ejemplos positivos y 50 negativos) y diseño (65 pares y 23 recursos en cuatro variantes). Queda pendiente CI Linux sobre la entrega.

## Cliente

Xcode 27.3, simulador de iPhone 17 con iOS 27.0. [Ejecución reproducible de ambas ediciones](../../scripts/check_launch_editions.sh). Las ejecuciones por dispositivo incluyen los casos parametrizados.

| Edición | Fast, pruebas / ejecuciones | Integration, pruebas / ejecuciones | Release de simulador |
|---|---|---|---|
| Gratuita | 322 / 551 | 14 / 22 | Compilación y símbolos correctos |
| Premium interna | 321 / 550 | 14 / 22 | Compilación y símbolos correctos |

Los cuatro resultados xcresult registraron cero fallos, omisiones y avisos de ejecución. Antes del cambio, tras corregir la cabecera JSON del doble HTTP, la prueba detectó un adaptador activo y cuatro peticiones comerciales para cada entorno. La edición gratuita bloqueó las cuatro y permitió comprobar la baja. Con sesión simulada, las pruebas de carga, activación, refresco, intentos de compra y restauración y segunda composición conservaron los datos de verificación y recuperación en memoria. Las pruebas Integration cubren la persistencia por separado.

La primera Release conservaba referencias a compras incluso sin instanciar la tienda. Tras excluir el adaptador y la extensión de reembolso en compilación, ambas ediciones conservaron `AppTransaction.shared`. Solo Premium enlazó los seis símbolos comprobados de compra, catálogo, sincronización y transacciones. La inspección se limita al ejecutable de simulador.

## Integración y alcance

La interfaz de [#58](https://github.com/JFrancoG/SmartShoppingList/issues/58) sigue en su propia rama. El único archivo común es `StoreKitSubscriptionStore.swift`. La combinación a tres bandas de las dos directivas de compilación con `cd2b50c` en una copia temporal fue limpia y conservó el contenido de esa revisión. En la copia temporal combinada se compiló el plan Fast y se ejecutó únicamente LaunchEditionTests. Pasaron los tres casos gratuitos y los dos de Premium. Esta comprobación no cubre la regresión completa ni la aceptación visual de #58.

El primer script se editó durante su ejecución y terminó con un error de sintaxis tras compilar ambas variantes. Se validó la versión definitiva con `bash -n` y se repitió entera con resultados nuevos y código de salida cero. Las cifras de la tabla proceden exclusivamente de esta segunda ejecución.

Falta retirar navegación, mensajes, gestión de suscripciones y textos de baja de la interfaz gratuita. Repetir la regresión al integrar #58, comprobar ES/EN, accesibilidad, web, cuentas y servicios reales y revisar el archivo firmado. Antes de decidir un despliegue, comprobar los datos reales por entorno y la situación en App Store Connect. No usar el modo gratuito para retirar ventas de un servicio con compradores existentes.
