# Smart List · Vista previa local

Desde la raíz del proyecto, ejecuta `python3 web/check.py` con Python 3.10 o posterior. Genera y comprueba las páginas sin instalar dependencias. Abre `web/preview/index.html` o `web/preview/smart-list/index.html` en un navegador. Los enlaces relativos permiten usar la copia sin servidor.

La carpeta generada queda fuera de Git. Edita `content.py` para cambiar la redacción, `build.py` para la estructura y `style.css` para el diseño. La ilustración pertenece al proyecto. La guía de soporte parte de [Ayuda](../docs/legal/support.es.md). Privacidad y condiciones son resúmenes para revisar la navegación. No se importan los archivos de trabajo ni las notas de proveedores.

| Español | English |
|---|---|
| / | /en/ |
| /smart-list/ | /smart-list/en/ |
| /smart-list/soporte/ | /smart-list/en/support/ |
| /smart-list/privacidad/ | /smart-list/en/privacy/ |
| /smart-list/terminos/ | /smart-list/en/terms/ |

## Documentos de la aplicación

Los seis destinos de Safari integrado comparten la misma presentación compacta al abrirlos directamente en el navegador. El selector de idioma conserva el documento. Privacidad y Términos mantienen las secciones visibles y el índice cerrado. En Ayuda se pueden abrir varias preguntas a la vez. El botón de contacto abre el cliente de correo y las recomendaciones están plegadas debajo.

## Antes de publicar

- Comprobar que el servidor desplegado admite los 50 pendientes por tienda del plan gratuito antes de publicar. Revisar la presencia de Premium según la modalidad de lanzamiento.

- Resolver los [pendientes legales](../docs/legal/README.md), sustituir los resúmenes por textos íntegros aprobados y verificar ambas versiones con la app. Revisar la fecha de vigencia, la analítica real y los avisos de borrador.
- La raíz se reserva para la web personal y /smart-list/ para la app. Queda concretar el destino de www. La marca noindex no restringe el acceso. Mantener el borrador local.
- Para un futuro despliegue en Pages, generar en una carpeta limpia y aislar los recursos de Smart List del resto del repositorio. Conservar los registros de correo. Comprobar HTTPS, redirecciones, rutas desconocidas, analítica y acceso anónimo al contenido correcto en cada idioma. Validar enlaces desde iOS y App Store Connect.

## Ensayo local de Cloudflare Pages

Desde la raíz del repositorio con Node y npm disponibles, ejecuta en una terminal los siguientes comandos. El segundo generador exige un destino nuevo. Solo copia la web, sus recursos y las reglas de ensayo.

```sh
ensayo=$(mktemp -d)
python3 web/check.py
python3 web/prepare_pages.py "$ensayo/site"
printf '%s\n' "$ensayo/site"
(cd "$ensayo" && WRANGLER_SEND_METRICS=false npx --yes wrangler@4.173.1 pages dev site --ip 127.0.0.1 --port 8795 --compatibility-date 2026-01-01)
```

En otra terminal, desde la raíz, ejecuta `python3 web/check_pages.py RUTA_IMPRESA` con la ruta que termina en `/site`. Con el emulador aún en ejecución, selecciona un simulador de iPhone en Xcode y ejecuta el plan **ShoppingWeb** del esquema SmartShoppingList. Las dos pruebas abren Ajustes sin sesión, acceden a cada documento, despliegan el índice o una pregunta y comprueban el retorno a Información y privacidad. El botón de contacto se comprueba sin enviar correo. El destino de ensayo queda limitado a Debug en simulador con el argumento de la prueba. Vuelve al plan Fast y detén el emulador con Ctrl+C al terminar.

El [emulador de Pages](https://developers.cloudflare.com/pages/functions/local-development/) sirve rutas de directorio. La [página 404](https://developers.cloudflare.com/pages/configuration/serving-pages/) evita que una URL desconocida parezca válida. Las [cabeceras](https://developers.cloudflare.com/pages/configuration/headers/) restringen recursos y scripts. Web Analytics se desactivó el 14/12/2026 en jesusfranco.dev y se verificó tras recargar el panel. Comprobar la ausencia de medición en las páginas servidas tras desplegar. No se ha configurado un proyecto remoto.
