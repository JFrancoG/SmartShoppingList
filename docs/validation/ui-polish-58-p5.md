# #58 · P5 · Entrada, revisión y persistencia

21 de diciembre de 2026 · [Plan aprobado](../ui-polish-58.md) · [Seguimiento](https://github.com/JFrancoG/SmartShoppingList/issues/58)

## Flujo implementado

- La entrada escrita y el micrófono conviven. El dictado sustituye la selección o se inserta en el cursor. Cada transcripción parcial parte del mismo texto original. La cancelación de captura restaura el texto previo. La cancelación de interpretación conserva la transcripción.
- «Revisar» agrupa las filas por tienda. Un encabezado permite cambiar el destino de las filas visibles. «Solo nuevos» limita el envío a la última entrada. «Todo el borrador» incluye las anteriores. Es posible editar, descartar la última entrada, deshacer incluso al reabrir, o vaciar con confirmación explícita. Los elementos con tienda ambigua requieren resolución o se pueden dejar pendientes.
- El resultado confirmado ofrece «Ver» y una marca temporal en las filas nuevas. Los destinos múltiples se consultan en una hoja con acceso a las listas. El alta manual sigue siendo de una sola fila.

## D4 · Datos locales

El archivo anterior de cada entorno se conserva como borrador del dispositivo. No se asigna a la primera cuenta que inicia sesión. Los archivos nuevos se separan por cuenta y grupo, con un espacio personal cuando aún no se ha elegido grupo. «Recuperar borrador» exige confirmar el destino. Se escribe primero la copia de destino y después se limpia el origen. El traslado no envía productos al servidor. Las selecciones de compra siguen el modelo de P2.

Si falla la lectura, se bloquean las escrituras sobre el original. La entrada nueva permanece en memoria hasta recuperar el acceso. Cerrar el proceso antes de recuperar el archivo puede perder esos cambios nuevos. Al reintentar se mantienen ambos contenidos. Si se superan las 50 filas se conservan dos listas. Las coincidencias de nombre y tienda admiten elegir una cantidad explícita. No se suman unidades ni se eliminan variantes automáticamente.

## D5 · Envíos

Se conserva el lote atómico habitual. Solo un rechazo inequívoco 413 con código `body_too_large` y varias filas ofrece revisar una división por tiendas. Si solo hay una tienda, se proponen dos partes. Cada parte tiene una identidad fija. Antes de empezar se puede volver al borrador. Una vez aceptada la división, se guardan las partes pendientes, los recibos y el progreso en la credencial de la operación. Al interrumpirse se reanuda el envío sin volver a crear una solicitud para las partes confirmadas. Nunca se dividen compras. Cada parte aceptada es independiente y la serie no tiene reversión conjunta.

## Evidencia local

Simulador iPhone 17, iOS 27.0, esquema SmartShoppingList. Recuentos de los resultados xcresult.

| Plan | Pruebas superadas |
| --- | ---: |
| Fast | 346 |
| Integration | 14 |
| ShoppingUI | 3 |

Se probaron la inserción con espacios y puntuación, el aislamiento de cuenta y grupo al reabrir, la conservación de un archivo ilegible y recuperación de 51 filas, el traslado explícito, deshacer tras reinicio y la interrupción de la segunda parte de tres. El nuevo recorrido de interfaz combina dictado simulado, edición escrita, filtros, descarte, deshacer y confirmación. Se mantienen los recorridos de Comprar y del editor.

[Revisión por tiendas](../assets/ui-polish-58/p5-revisar.png) · [Coincidencias en oscuro](../assets/ui-polish-58/p5-recuperar.png) · [Revisión AX5](../assets/ui-polish-58/p5-ax5.png)

La prueba adicional de migración verifica que un envío pendiente anterior a P5 solo limpia las filas confirmadas del archivo del dispositivo. La interfaz se probó antes de este último ajuste, que afecta exclusivamente al almacenamiento en disco. También pasan `git diff --check` y `python3 scripts/validate_design_system.py`.

Las capturas son vistas previas SwiftUI. Las pruebas de envío usan un servicio de prueba. Quedan por validar el micrófono y los permisos reales, Apple Intelligence en hardware compatible, VoiceOver, dos ventanas simultáneas, la migración en una instalación existente y la respuesta real del servidor ante una interrupción.
