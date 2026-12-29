# #58 · Base de integración y componentes

21 de diciembre de 2026 · [Plan aprobado](../ui-polish-58.md) · [Seguimiento](https://github.com/JFrancoG/SmartShoppingList/issues/58)

## P0 · Base

La rama aislada avanzó de `8267437` a `fd4fed7` por avance rápido desde `origin/main`. Se reaplicó la sección de #58 sobre los cambios de documentación de #59. Se conserva el cupo gratuito de 50 pendientes por tienda y la web incorporada en #59. No se modificaron el worktree de main ni el de Invitaciones.

En `codex/invitations-sheet-polish` hay trabajo local en vistas de miembros, traspaso e invitaciones, presentación, catálogo, cliente HTTP y pruebas. P7 debe contrastar específicamente la identificación de miembros con prefijos coincidentes y la paginación de invitaciones antes de reutilizar cambios. No se ha importado esa rama.

### Compatibilidad

| Decisión | Alcance autorizado ahora |
|---|---|
| D1 | Mantener confirmación previa y compra vigente. Una cápsula de deshacer en la galería solo ilustra la presentación. Para revertir una escritura confirmada se necesita una garantía de servidor. |
| D2 | Mantener operaciones de tienda individuales. No simular atomicidad encadenando escrituras. |
| D3 | Nunca deducir compra o eliminación a partir de una ausencia en la lista. Si falta evidencia, recargar sin atribuir la causa. |
| D4 | Preservar el formato actual hasta probar migración y aislamiento por cuenta, grupo y origen en P2 y P5. |
| D5 | Separar límite de selección, lote y cupo real. Conservar la identidad y el contenido de cada operación pendiente. La muestra de 51 es exclusivamente de capacidad Premium. |

### Línea base de #49

Las medidas son llamadas al doble de API, sin tráfico de producción. Reproducir con el plan Fast, esquema SmartShoppingList. Las verificaciones de pertenencias y sesión usan los datos aislados de MultipleGroupTests y SharedShoppingViewModelTests. La galería visual usa Casa, Familia, Mercadona Centro y Día Norte, cantidades opcionales y muestras de 0, 1, 4, 5, 50 y 51 productos. Los ensayos entre cuentas reales y ventanas corresponden a P2–P9.

| Acción | Medida y comprobación |
|---|---|
| Volver a primer plano con Premium y tienda seleccionada | Una secuencia de seis lecturas en orden, suscripción, usuario, grupos, capacidad, tiendas y productos. Ninguna compra ni restauración. |
| Solapar tres peticiones de actualización, con o sin cancelación del primer solicitante | La misma secuencia de seis lecturas compartida. Conservarla al integrar la nueva barra. |
| Cambiar de grupo con invitación pendiente | Dos consultas de vista previa en total, inicial y revalidación. Una única consulta de usuario acumulada y cero mutaciones de pertenencia. |
| Fallo de lectura inicial | Un estado de fallo, cero alertas y cero lotes enviados. En la vista anterior aparecen el fallo y una explicación adicional del grupo. Tras recuperar la conexión se limpia el fallo. |
| Cancelar la lectura | Cero alertas y cero errores de lectura. Se conserva la cuenta. |
| Seleccionar en la galería | Cero peticiones de red. La selección solo modifica la presentación local. |

El inventario inicial distingue tres ayudas en Comprar, contador y botón desactivado incluso en vacío, resultado del alta con destino, éxito al archivar o restaurar, salida de grupo, fallos de lectura y conflictos. Conservar en P3–P7 los silencios tras edición o compra correcta y evitar repetir confirmaciones de éxito. Mantener la recuperación de una escritura incierta.

## P1 · Galería SwiftUI

Abrir `App/Debug/ShoppingBaseline.swift` y `App/Debug/ShoppingGallery.swift` en la app iOS, esquema Debug. Usar previews interactivas para esperar a que termine la carga de la vista anterior. Los datos se construyen en memoria. En la galería, tocar una fila cambia la selección, mantener pulsado permite editar, el engranaje abre Ajustes, el documento abre Revisar, + abre el menú y actualizar simula un fallo. Las hojas son ejemplos de componentes. No persisten datos ni conectan con el servidor.

La prioridad propuesta para una sola superficie visible es captura o interpretación cancelable, almacenamiento, conectividad, deshacer y resultado informativo. El llamante conserva los eventos pendientes. El temporizador de deshacer, el control de operaciones y el foco de cada flujo se integrarán en sus fases. La galería demuestra señales hápticas por intención, estados de botón, tamaños adaptativos y alternativas con reducción de movimiento, transparencia o diferenciación sin color.

### Evidencia

Previews de Xcode, iPhone 17, iOS 27.0. Las dos primeras parejas usan las mismas cinco filas. La referencia de conexión anterior corresponde a una lectura inicial fallida. La galería muestra el componente de recuperación. No simula la respuesta de un servidor.

| Escenario | Base P0 | Componentes P1 |
|---|---|---|
| Sin selección | [Anterior](../assets/ui-polish-58/base-0.png) | [Barra de entrada](../assets/ui-polish-58/galeria-0.png) |
| Cuatro seleccionados | [Anterior](../assets/ui-polish-58/base-4.png) | [Confirmación](../assets/ui-polish-58/galeria-4.png) |
| Sin conexión | [Anterior](../assets/ui-polish-58/base-red.png) | [Reintento](../assets/ui-polish-58/galeria-red.png) |
| Tienda vacía | [Anterior](../assets/ui-polish-58/base-vacio.png) | [Vacío](../assets/ui-polish-58/galeria-vacio.png) |

La muestra con cuatro selecciones combina deliberadamente un ejemplo de marca de modificación con el botón de compra para examinar los componentes. En P6 las modificaciones pendientes se resolverán antes de confirmar. Las muestras de alto contraste usan el ajuste de rasgos de UIKit, con texto AX1 y AX5.

- [Oscuro normal en inglés](../assets/ui-polish-58/galeria-en.png)
- [Contraste aumentado claro AX1](../assets/ui-polish-58/galeria-ax1.png)
- [Contraste aumentado oscuro AX5](../assets/ui-polish-58/galeria-ax5.png)
- [Acción en curso](../assets/ui-polish-58/galeria-progreso.png)

### Validación

- El validador del sistema de diseño comprueba 71 pares en cuatro apariencias y 26 colores con sus cuatro variantes. La acción reutiliza el color existente `on-primary` para su texto.
- Xcode MCP, simulador de iPhone 17 con iOS 27.0. Los resúmenes de los archivos `.xcresult` de las 11:34:21 y 11:34:28 CET registran 323 pruebas Fast y 14 Integration superadas, sin fallos ni omisiones. Se cuentan pruebas, sin sumar las variantes parametrizadas por separado.
- En el simulador de iPhone 17 con iOS 27.2, Fast se interrumpió dos veces, en la base y tras añadir componentes. Ambos informes de cierre señalan `Date.<=` en `SharedPremiumViewModel.recover` al ejecutar el caso de desafío caducado de `SubscriptionRecoveryTests`. Las 257 entradas fallidas del segundo intento comparten la firma de cierre. No se ha determinado la causa ni modificado la recuperación de Premium. Repetir en 27.2 y aislar este caso antes de aceptar la regresión global.
- Las previews y los tests no verifican VoiceOver, respuestas hápticas físicas, transiciones en hardware, servicios reales ni toda la matriz de dispositivos. Quedan para la integración de cada flujo y P9.
