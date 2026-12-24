# Smart List 1.0 · Ficha de App Store para España

Borrador interno del 23 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54). Sin envío ni cambios en App Store Connect. Los archivos de texto contienen únicamente el valor propuesto para cada campo.

**Tu lista, en una frase.** La primera línea combina la compra del súper y un cuaderno de la papelería. El subtítulo explica que la lista se comparte. La descripción concreta cómo repartirse los recados y cuándo hay que actualizar.

| Campo | Español de España | Inglés británico |
|---|---|---|
| Nombre | [Smart List](es-ES/nombre.txt) | [Smart List](en-GB/nombre.txt) |
| Subtítulo | [Lista de la compra compartida](es-ES/subtitulo.txt) | [Shared shopping list by store](en-GB/subtitulo.txt) |
| Texto promocional | [ES](es-ES/promocion.txt) | [EN](en-GB/promocion.txt) |
| Descripción base | [ES](es-ES/descripcion.txt) | [EN](en-GB/descripcion.txt) |
| Palabras clave | [ES](es-ES/keywords.txt) | [EN](en-GB/keywords.txt) |
| Anexo si se vende Premium | [ES](es-ES/premium-opcional.txt) | [EN](en-GB/premium-opcional.txt) |

## Configuración propuesta

- Territorio inicial España. Priorizar es-ES y añadir en-GB, localización adicional para España. Comprobar el idioma principal y la disponibilidad del nombre en el registro existente. No cambiar el idioma principal automáticamente.
- Categoría principal propuesta Compras (Shopping) por la tarea del usuario. Secundaria Productividad (Productivity) por la organización compartida. El proyecto local declara Utilities. Revisar la diferencia antes del envío.
- Versión 1.0, identificador com.plusprojects.SmartShoppingList. El destino local indica iPhone y iPad desde 27.0. Verificar en el archivo candidato. No seleccionar una compilación exclusiva de TestFlight interno. Primera publicación sin texto de novedades. Sin vídeo en esta propuesta.
- Completar copyright con año de publicación y titular de derechos confirmado. Introducir los datos de contacto de revisión únicamente en App Store Connect. Resolver identidad pública y condición de comerciante antes de publicar.
- [Guion de capturas](capturas.md) y [notas para App Review en inglés](app-review.txt). Comprobar etiquetas con la interfaz final.

## Direcciones candidatas

Rutas tomadas del generador local de la web. Verificar por HTTPS, sin sesión, en ambos idiomas, con documentos definitivos, navegación cruzada y contacto operativo. No se ha comprobado el contenido público en este trabajo.

| Uso | ES | EN |
|---|---|---|
| Marketing | https://jesusfranco.dev/smart-list/ | https://jesusfranco.dev/smart-list/en/ |
| Soporte | https://jesusfranco.dev/smart-list/soporte/ | https://jesusfranco.dev/smart-list/en/support/ |
| Privacidad | https://jesusfranco.dev/smart-list/privacidad/ | https://jesusfranco.dev/smart-list/en/privacy/ |
| Condiciones | https://jesusfranco.dev/smart-list/terminos/ | https://jesusfranco.dev/smart-list/en/terms/ |

## Decisión comercial antes de copiar los textos

El [plan de lanzamiento](lanzamiento-gratuito.md) recoge los precios de referencia y el aumento acordado del límite gratuito. Verificar que el servidor desplegado aplica el máximo de 50 pendientes por tienda antes de publicar.

**Si se lanza sin compras**, usar las descripciones preparadas con los límites de 1/3/50 tras verificar que la versión candidata funciona sin ofertas de pago, precios ni llamadas a contratar. El borrador local de la web todavía menciona Premium. Alinear app, web, condiciones y notas de revisión. No prometer gratuidad indefinida.

**Si se lanza con Premium**, identificar expresamente los límites del plan gratuito, retirar la frase de ausencia de compras tanto de la descripción como de las notas de revisión y añadir el anexo del idioma correspondiente. Validar enlaces, licencia aplicable, renovación y restauración en la app. Comprobar el precio localizado y los dos productos en la misma oferta de servicio. Presentar las primeras suscripciones con la versión y sus evidencias de revisión. No incluir precios estimados en la ficha.

| Propuesta condicionada | ES | EN |
|---|---|---|
| Grupo | Smart List Premium | Smart List Premium |
| Mensual | Premium mensual | Monthly Premium |
| Anual | Premium anual | Annual Premium |
| Descripción para ambos | Hasta 5 grupos y 10 tiendas por grupo que administras. | Up to 5 groups and 10 shops per group you manage. |

Añadir a las notas de revisión solo si se ofrecen ambas modalidades y se confirma el recorrido final.

> Open Settings and select Premium. Monthly and annual subscriptions provide the same benefits. Select a plan and complete the purchase in the review environment. Check the updated group limit, then use Restore purchases with the same purchasing Apple Account. The administrator’s plan determines each group’s store and item limits. Deleting the app account does not cancel the Apple subscription.

## Controles de envío abiertos

1. **Acceso de revisión.** La cuenta permite compartir. Confirmar con Apple una vía completa y reproducible para Sign in with Apple y un segundo miembro. Preparar cuenta de demostración activa o modalidad completa de demostración con la autorización que proceda. El texto adjunto no resuelve este requisito por sí solo. No incluir contraseñas personales ni enlaces efímeros. Ensayar el acceso, la conectividad y la eliminación solo en identidades desechables.
2. **Privacidad y edad.** Revisar con el proveedor elegido el inventario de cuenta, contenido compartido, compras, soporte, registros técnicos y servicios de terceros. Verificar finalidad, vinculación, seguimiento y conservación antes de responder el cuestionario. No dar por hecho que no se recogen datos. Revisar invitaciones y contenido compartido en la clasificación por edades. La política prevista de cuentas desde 14 años y autorización para Premium a los 14–17 requiere validación propia y no predetermina la clasificación de Apple.
3. **Producto.** Ensayar la frase de las dos tiendas en ambos idiomas, el camino manual, permisos denegados, Siri y actualización de otra cuenta en la versión candidata. Verificar accesibilidad antes de declarar prestaciones. Capturar la UI definitiva y revisar la ficha en ambos tamaños.
4. **Distribución.** Verificar acuerdos, fiscalidad, disponibilidad, exportación de cifrado, servidor, separación entre entornos, compilación apta y decisión explícita de publicación. Mantener la revisión separada de la activación comercial.

## Referencias de Apple

[Información de la app](https://developer.apple.com/help/app-store-connect/reference/app-information/app-information/) · [Campos de versión y revisión](https://developer.apple.com/help/app-store-connect/reference/app-information/platform-version-information/) · [Localizaciones](https://developer.apple.com/help/app-store-connect/reference/app-information/app-store-localizations/) · [Suscripciones](https://developer.apple.com/app-store/subscriptions/) · [Primera presentación](https://developer.apple.com/help/app-store-connect/manage-submissions-to-app-review/submit-an-in-app-purchase/) · [Directrices](https://developer.apple.com/app-store/review/guidelines/)
