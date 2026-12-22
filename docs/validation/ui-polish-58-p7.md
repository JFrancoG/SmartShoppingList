# #58 · P7 · Cuenta y grupos

21 de diciembre de 2026 · [Plan aprobado](../ui-polish-58.md) · [Seguimiento](https://github.com/JFrancoG/SmartShoppingList/issues/58)

## Ajustes y acceso

Ajustes agrupa cuenta, grupo activo y opciones generales en tres tarjetas. Las acciones de recuperación se muestran cuando hay una incidencia. La actualización se mantiene por gesto y como acción de accesibilidad. La tarjeta del grupo muestra la señal de traspaso también visible en Comprar. «Mis grupos» se ofrece si hay una elección, creación o recuperación disponible. La pantalla de información enlaza a los documentos en el idioma correspondiente. Safari integrado y el pulido de esos documentos corresponden a P8.

Mi cuenta utiliza las iniciales o el símbolo de persona si falta el nombre. El cierre de sesión explica la conservación del borrador y se separa de la eliminación de la cuenta. Cancelar la autorización de Apple no genera un fallo. El acceso sigue utilizando el botón nativo.

## Grupos, miembros e invitaciones

- La selección del grupo activo es local. La elección de grupo gratuito es otra operación, confirmada explícitamente y sujeta a la disponibilidad del servidor. La hoja informativa explica la transición, las excepciones y el plazo de 30 días.
- La pérdida de acceso se comunica después de verificar las pertenencias. Si no queda un destino, el borrador se puede consultar desde Mis grupos para trasladarlo más adelante. El selector de destino cambia el grupo activo. El traslado requiere confirmación, conserva el contenido de destino y reutiliza la persistencia de P5. El descarte por gesto requiere otra confirmación.
- Los nombres ambiguos se distinguen con un sufijo de identificación que se amplía ante coincidencias. «Antes de salir» y el traspaso independiente utilizan el mismo selector. «Revisar propuesta» identifica al proponente y permite aceptar o rechazar. La propuesta no expulsa al administrador. Se conserva la confirmación específica del último miembro.
- Los enlaces locales se mantienen en memoria por identificador durante el contexto del grupo. Crear un enlace abre la hoja nativa de compartir. Cancelarla conserva el enlace. El historial es desplegable. La revocación por menú y gesto requiere confirmación. Al cambiar de contexto o perder permisos se retiran los enlaces. Una respuesta perdida no inicia otra creación.
- Al recibir una invitación, se mantiene el enlace durante el acceso con Apple y se consulta el estado autorizado antes de decidir. La explicación de selección o borrador aparece según el contenido del grupo actual.

## Baja

Se conservan la revisión de consecuencias por grupo, la advertencia de suscripciones, la verificación con Apple, la confirmación irreversible y el recibo persistido. Al recuperar la red se consulta el estado de la operación existente. «Comprobar estado» muestra progreso y evita consultas simultáneas. Si la baja se completó y falta la limpieza local, «Reintentar» tiene prioridad. «Cómo desvincular» aparece tras la limpieza cuando Apple requiere intervención manual.

## Validación local

[Vista previa de Ajustes](../assets/ui-polish-58/p7-ajustes.png) · [Miembros](../assets/ui-polish-58/p7-miembros.png) · [Invitaciones](../assets/ui-polish-58/p7-invitaciones.png) · [Grupo gratuito](../assets/ui-polish-58/p7-gratuito.png) · [Eliminar cuenta](../assets/ui-polish-58/p7-baja.png)

Las capturas son vistas previas SwiftUI con datos de ejemplo. Cada escenario es independiente. En Ajustes se muestra una cuenta gratuita con un único grupo, sin acciones pendientes en Mis grupos.

Simulador iPhone 17, iOS 27.0, esquema SmartShoppingList. Recuentos de los resultados xcresult.

| Plan | Pruebas superadas |
| --- | ---: |
| Fast | 355 |
| Integration | 14 |
| ShoppingUI | 5 |

Se han ejercitado el cambio y la pérdida de grupo, la conservación de la selección, la separación de borradores al descartar, el estado de los enlaces, la revocación selectiva y la recuperación de operaciones de administración. La cancelación de Apple se simula tanto para el inicio de sesión como para la reautenticación de la baja. Las pruebas de persistencia comprueban la reapertura del recibo de eliminación sin reenviar la baja. El nuevo recorrido de interfaz abre Mi cuenta y Miembros por separado desde Ajustes. Se mantienen los cuatro recorridos anteriores. Pasan también `git diff --check` y `python3 scripts/validate_design_system.py`.

No se enviaron invitaciones reales ni se eliminaron cuentas. Quedan pendientes el inicio de sesión con Apple en dispositivo, compartir y recibir un enlace entre dos cuentas reales, la entrega de permisos y la baja contra el servidor en un entorno autorizado, la reconexión física, VoiceOver y la matriz completa de iPad, idiomas y accesibilidad de P9.
