# #58 · P3 · Comprar en una pantalla

21 de diciembre de 2026 · [Plan aprobado](../ui-polish-58.md) · [Seguimiento](https://github.com/JFrancoG/SmartShoppingList/issues/58)

## Alcance local

- La raíz compartida muestra grupo, selector de tienda, lista y barra flotante. En iPad la lista comparte la ventana con una barra lateral adaptable. La elección de mostrarla u ocultarla pertenece a cada ventana.
- La barra permite escribir, dictar y añadir a mano. Con selección aparece «Confirmar compra · N» y el menú + permite seguir añadiendo. El documento con contador abre el borrador y se oculta sin productos. La tienda abierta sirve de valor inicial al añadir.
- El selector permite buscar por voz o texto. Al cerrarlo se recupera el foco y, si el texto sigue intacto, la posición guardada del cursor.
- El primer acceso prioriza una invitación, ofrece el inicio nativo de Apple y abre la creación de grupo en una hoja cuando se permite. Las filas de consulta conservan su contraste y carecen de acciones de compra.
- «Compra completada» requiere una operación confirmada y una nueva lectura vacía de la misma tienda. Al desaparecer la tienda se descarta la selección de tienda. Se conserva la confirmación previa al eliminar hasta resolver D1.

## Comprobaciones

Simulador iPhone 17 con iOS 27.0, esquema SmartShoppingList. Recuentos de los resultados xcresult, sin fallos ni omisiones en los casos seleccionados.

| Plan | Pruebas superadas | Cobertura |
| --- | ---: | --- |
| Fast | 336 | Incluye selección, tienda, alta manual, interpretación, barra lateral y compra parcial o completa con tienda disponible o desaparecida. |
| Integration | 14 | Persistencia local y Keychain. |
| ShoppingUI | 1 | Inicio con datos de ejemplo, elección de tienda, escritura antes y después de cerrar el selector, selección, apertura y cancelación del alta manual, borrador y Ajustes. Se comprueba que la selección continúa activa. |

Para repetir el recorrido, elegir el plan ShoppingUI en Debug y un simulador iPhone. La prueba lanza la app con datos locales mediante `-shopping-ui-validation`. Volver al plan Fast al finalizar. También pasan `git diff --check` y `python3 scripts/validate_design_system.py`.

## Capturas SwiftUI

[Entrada con texto](../assets/ui-polish-58/p3-entrada.png) · [Selección](../assets/ui-polish-58/p3-comprar.png) · [50 productos](../assets/ui-polish-58/p3-limite.png) · [AX5 oscuro](../assets/ui-polish-58/p3-ax5.png) · [Tienda vacía](../assets/ui-polish-58/p3-vacio.png) · [Solo consulta](../assets/ui-polish-58/p3-consulta.png) · [iPad Air 11 pulgadas](../assets/ui-polish-58/p3-ipad.png)

Las capturas usan datos de ejemplo. Quedan por validar el inicio real con Apple, la creación remota del grupo, el dictado con micrófono y modelos reales, VoiceOver, la respuesta háptica y dos ventanas físicas de iPad. P4 cubre editor y tiendas, P5 la revisión y persistencia de borradores y P6 la colaboración y recuperación de compras.
