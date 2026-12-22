# #58 · P4 · Editor y tiendas

21 de diciembre de 2026 · [Plan aprobado](../ui-polish-58.md) · [Seguimiento](https://github.com/JFrancoG/SmartShoppingList/issues/58)

## Edición

- Nombre, cantidad opcional y tienda comparten tarjeta. La marca de guardar requiere cambios válidos respecto al producto verificado. La × y el gesto de cierre permiten descartar o seguir editando. Durante el envío se bloquea el cierre.
- Los campos conservan la entrada y muestran el exceso según los límites Unicode del contrato. «Nueva tienda» recupera el último destino al cancelar. Una coincidencia única usa el identificador de la tienda antes de comprobar el cupo. Si hay varias, el menú permite elegir explícitamente.
- La disponibilidad dudosa se señala en ámbar. El reintento manual o tras reconexión comprueba la lista sin enviar la edición. El progreso aparece tras 300 ms. Los miembros sin permiso reciben una salida a tiendas existentes y el nombre del administrador si se conoce.
- Al recibir una nueva versión, se resuelven por separado nombre y cantidad. Las decisiones quedan ligadas a la versión revisada. Si el producto ya no figura en una lectura correcta, «Usar como nuevo» abre un alta editable. Una lectura fallida no autoriza esa recuperación.

## Tiendas

- Cabecera con uso y hoja de información. Pendientes solo cuando los hay. Archivadas en un desplegable si existen. Acciones por deslizamiento, menú contextual y accesibilidad, con confirmación y verificación de permisos.
- Cuando no hay plazas, la hoja muestra candidatas. Si todas tienen pendientes, se pueden gestionar sin navegar a otra tienda. La gestión conserva el editor y excluye el producto que se está editando. Tras vaciar una tienda, se vuelve a verificar antes de preseleccionarla.
- **D2 sigue pendiente.** La confirmación «Archivar» solo archiva. El usuario decide después si guarda el producto o restaura el destino. No se encadenan escrituras ni se anuncia un intercambio atómico. Se mantiene la operación pendiente si el resultado no se puede verificar.

## Evidencia local

Simulador iPhone 17, iOS 27.0, esquema SmartShoppingList. Recuentos de los resultados xcresult.

| Plan | Pruebas superadas |
| --- | ---: |
| Fast | 340 |
| Integration | 14 |
| ShoppingUI | 2 |

El plan ShoppingUI conserva el recorrido de P3. El segundo recorrido selecciona el producto, abre el editor al deslizar, cambia el nombre, detecta una tienda coincidente, cancela el alta de tienda, continúa editando tras la × y descarta mediante el tirador. Verifica la selección inicial y abre la información de capacidad desde Ajustes.

[Editor](../assets/ui-polish-58/p4-editor.png) · [Editor AX5 oscuro](../assets/ui-polish-58/p4-editor-ax5.png) · [Tiendas](../assets/ui-polish-58/p4-tiendas.png) · [Tiendas AX5](../assets/ui-polish-58/p4-tiendas-ax5.png)

Las capturas son vistas previas SwiftUI. Los conflictos, permisos y fallos de lectura se ejercitan con dobles de prueba. Queda por comprobar el cambio de conectividad del dispositivo, la concurrencia con dos cuentas reales y la experiencia física con VoiceOver y teclado.
