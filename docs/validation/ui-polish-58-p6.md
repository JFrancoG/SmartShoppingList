# #58 · P6 · Compra y colaboración

21 de diciembre de 2026 · [Plan aprobado](../ui-polish-58.md) · [Issue](https://github.com/JFrancoG/SmartShoppingList/issues/58)

## Selección y conflictos

La selección conserva la versión marcada por el usuario. Al actualizar, los productos modificados siguen marcados con un indicador ámbar y bloquean la compra. «Revisar cambios» muestra los valores anteriores y los actuales, con la cantidad nueva en negrita. «Aplicar selección» adopta las versiones revisadas y conserva las filas sin cambios. No envía la compra. Con cero seleccionados se oculta la cifra y se desactiva la acción. La confirmación posterior usa una nueva identidad de operación si se rechazó la anterior.

Las filas ausentes salen de la selección al terminar una lectura válida de la tienda. Si hay una operación incierta, se conserva su selección original para repetir exactamente el mismo envío. La actualización manual muestra progreso inmediato y la automática espera 300 ms. La lectura fallida conserva las filas anteriores y bloquea la compra hasta verificarlas.

## Límites del contrato

- D1. Se mantiene la confirmación previa a la eliminación. No se ofrece deshacer después de cancelar o comprar. Recrear una fila produciría otro ID y otro historial. La recuperación parcial, el plazo de cancelación y el aplazamiento de archivo asociados siguen pendientes de soporte seguro.
- D3. El cliente conserva los productos de un conflicto 409 validado y comprueba identidad, grupo, versión y destino. La hoja agrupa compras, eliminaciones y traslados por destino. Un producto ausente sin evidencia se muestra en «Ya no están pendientes». El cliente agota los cursores de pendientes y permite actualizar. No hay suscripción en tiempo real.
- Se conserva la operación guardada ante una respuesta incierta. «Reintentar» respeta la espera comunicada por el servidor durante la sesión. Si la compra se confirmó y falla la consulta, «Actualizar lista» solo repite la lectura.

## Interfaz y evidencias

[Compra sin confirmar](../assets/ui-polish-58/p6-compra.png) · [Revisar cambios](../assets/ui-polish-58/p6-revisar.png)

Las capturas son vistas previas SwiftUI en español. El ejemplo simula una actualización de 2 a 4 briks. El aviso abre la revisión, que también se puede abrir desde el botón inferior. El punto ámbar permanece hasta resolver el cambio. El resaltado temporal solo afecta a los campos que cambian. Las altas usan la marca lateral. Un fallo de lectura mantiene las diferencias visibles y desactiva «Aplicar selección» hasta volver a verificar la lista.

Si la tienda deja de figurar en las activas, la app comprueba su ID en las archivadas antes de explicar el motivo. El usuario elige el siguiente destino. No se asignan las filas a otra tienda.

| Plan | Pruebas superadas |
| --- | ---: |
| Fast | 350 |
| Integration | 14 |
| ShoppingUI | 4 |

Simulador iPhone 17, iOS 27.0. Recuentos de los resultados xcresult. Se han verificado el intento 51, los cambios y ausencias durante una revisión, compra parcial y completa, espera de reintento, reapertura de operaciones inciertas, rechazo mixto y archivo de la tienda abierta. El recorrido de interfaz comprueba que al aplicar sigue seleccionada la fila de 4 briks y solo desaparece al confirmar otra vez. También pasan la validación del sistema de diseño y `git diff --check`.

Los escenarios concurrentes usan servicios de prueba. Quedan pendientes dos cuentas contra el servidor real, cambios físicos de red, VoiceOver, iPad en multitarea y la comprobación en dispositivo del tiempo de los indicadores.
