# #58 · P2 · Arranque, sesión y navegación

21 de diciembre de 2026 · [Plan aprobado](../ui-polish-58.md) · [Seguimiento](https://github.com/JFrancoG/SmartShoppingList/issues/58)

## Comportamiento implementado

- La aplicación espera a verificar la instalación antes de abrir los datos. Como decisión de implementación, la espera inicial usa el mismo umbral de 300 ms de la actualización automática. Cancelar permite reintentar sin elegir un entorno por defecto. La restauración del borrador oculta la lista hasta que hay datos locales.
- Se conserva una sesión y un único responsable de las operaciones pendientes en SharedShoppingViewModel. La pestaña se recuerda por escena. Cada ventana tiene identidad propia. ShoppingWindowCoordinator elige qué ventana presenta las hojas compartidas y coordina la activación del borrador y la actualización al volver a primer plano.
- Una invitación se presenta cuando el editor o la revisión ya se han cerrado. Si al resolver el destino coinciden una invitación y un atajo de borrador, se abre el borrador y la invitación sigue accesible desde Ajustes. Se comprueba el identificador de navegación antes de consumirlo. Repetir el mismo identificador de producto no vuelve a solicitar la apertura. Un enlace del otro entorno se explica en línea.
- La selección se guarda en memoria por cuenta, grupo y tienda durante un cambio explícito de grupo. Al volver, se comprueban pertenencia, tiendas disponibles e identificadores y versiones de productos. Si desaparece la pertenencia o se cierra la sesión se elimina ese contexto. No se asigna un motivo a un producto ausente.
- Una lectura fallida muestra una sola explicación con recuperación. Una sesión inválida mantiene la entrada local. El error contractual 426 impide usar la sesión como verificada y conserva los datos pendientes. Una lectura de sesión y grupos satisfactoria permite reanudar el uso.
- Los flujos de inicio, carga local, enlaces y atajos reutilizan los mecanismos de persistencia existentes. P5 mantiene la migración de los borradores por cuenta y grupo. P6 ampliará la revisión de productos modificados. Los controles definitivos de Comprar se integran en P3.

## Evidencia

Previews interactivas de Xcode en el simulador iPhone 17 con iOS 27.0, en español.

- [Espera del arranque](../assets/ui-polish-58/p2-espera.png)
- [Recuperación sin acceso a la instalación](../assets/ui-polish-58/p2-recuperacion.png)
- [Datos locales tras una lectura fallida](../assets/ui-polish-58/p2-sin-conexion.png)

Los resúmenes de Xcode de las 11:50:20 y 11:50:39 CET registran 331/331 pruebas Fast y 14/14 Integration superadas, sin omisiones. Los ocho métodos nuevos de Swift Testing se encuentran en ShoppingWindowTests, MultipleGroupTests y SharedShoppingViewModelTests. Incluyen reactivación concurrente de ventanas, atajo con enlace pendiente, revocación y reingreso, vuelta a la tienda con selección vigente o retirada, primera lectura sin Premium y actualización obligatoria. Se amplió también la prueba de sesión caducada. El validador del sistema de diseño supera los 71 pares y los 26 colores en cuatro apariencias.

La prueba de ventanas usa el coordinador con dos identidades. Faltan la validación interactiva en dos ventanas de iPad, Universal Links y Siri con cuentas reales y las pruebas físicas de accesibilidad. La incidencia previa de Premium en el simulador iOS 27.2 continúa abierta. No se modificaron los contratos ni se enviaron operaciones a los servicios reales.
