# #58 · P8 · Premium e información

21 de diciembre de 2026 · [Plan aprobado](../ui-polish-58.md) · [Seguimiento](https://github.com/JFrancoG/SmartShoppingList/issues/58)

## Premium

- La comparativa identifica el plan gratuito y explica los límites en una hoja. El periodo se elige explícitamente. Al cambiar de cuenta o renovar el catálogo se descarta la selección. Los precios se muestran con el formato de StoreKit.
- Se compara la anualidad con doce mensualidades del mismo grupo de suscripción, moneda y mercado. Solo se muestra un porcentaje entero positivo, redondeado hacia abajo. Con 6,99 € al mes y 49,99 € al año resulta un 40 %. Se comprobó el caso en que la conversión directa de un decimal de alta precisión perdía el valor y se añadieron pruebas a ambos lados del 1 %.
- El acceso lo determinan las capacidades verificadas. Premium activo conserva gestión y vigencia, también con renovación cancelada. En gracia se muestra el plazo de pago. La verificación de una compra pendiente ofrece reintento sin iniciar otra compra. Una recuperación anterior sin terminar conserva la vía de restauración.
- El punto de Ajustes prioriza pago, verificación que requiere atención y traspaso. VoiceOver recibe las incidencias ordenadas. Los detalles se conservan en las filas de destino.

### Previsualizaciones SwiftUI

Los precios, la compilación y las fechas de estas capturas corresponden al entorno local con datos de ejemplo.

| Gratis | Activo | Sin renovación |
|---|---|---|
| ![Comparativa](../assets/ui-polish-58/p8-gratis.png) | ![Límites](../assets/ui-polish-58/p8-activo.png) | ![Vigencia](../assets/ui-polish-58/p8-renewal.png) |

| Gracia | Gracia EN AX5 | Verificación ES AX5 | Información |
|---|---|---|---|
| ![Pago](../assets/ui-polish-58/p8-pago.png) | ![Pago AX5](../assets/ui-polish-58/p8-grace.png) | ![Reintento](../assets/ui-polish-58/p8-pending.png) | ![Enlaces](../assets/ui-polish-58/p8-info.png) |

## Información y privacidad

Ajustes conserva el acceso sin sesión. La tarjeta abre los tres destinos localizados en SFSafariViewController. El icono activo de 56 pt se acompaña de nombre, versión y compilación. La oferta incluye acceso a Privacidad y Términos.

Los documentos comparten cabecera e idioma en Safari y en navegador. Privacidad y Términos conservan los resúmenes de revisión, con el índice cerrado. Ayuda presenta cuatro preguntas independientes, contacto por correo y recomendaciones desplegables. Se mantiene el aviso de borrador y la exclusión de indexación.

## Comprobaciones locales

- El generador y el verificador de la [web](../../web/README.md) validaron 10 páginas y 122 referencias. El ensayo local de Pages con Wrangler comprobó 14 archivos, las rutas ES/EN, dos recursos, cabeceras y tres rutas inexistentes.
- El validador del sistema de diseño comprobó 71 pares y 26 recursos en cuatro variantes.
- Xcode MCP compiló sin errores ni avisos. En el simulador iPhone 17 con iOS 27.0, los resultados xcresult registraron 359 pruebas Fast, 14 Integration y 6 ShoppingUI superadas, sin fallos ni omisiones dentro de la selección. La prueba de interfaz comprueba que Suscribirme empieza desactivado y que al elegir mensual se desmarca anual.
- El catálogo ES se normalizó tras cerrar Xcode para conservar las traducciones del worktree y descartar cambios automáticos de extracción. Se verificó el JSON y el diff.

## Alcance de la evidencia

P9 conserva la aceptación en dispositivos, VoiceOver y el recorrido completo por Safari integrado, incluido abrir el cliente de correo sin enviar y volver a la aplicación. La comprobación de las rutas locales no acredita disponibilidad pública. Los textos legales siguen en revisión y la publicación corresponde a [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54). No se realizaron compras, recuperaciones, renovaciones ni cargos reales. No se modificaron el canal de lanzamiento, la configuración comercial, Sandbox ni el servidor.
