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

## Antes de publicar

- Los límites de la vista previa corresponden al servidor actual. Actualizar conjuntamente español e inglés cuando se concrete el aumento aprobado de productos pendientes por tienda. Revisar la presencia de Premium según la modalidad de lanzamiento.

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

En otra terminal, desde la raíz, ejecuta `python3 web/check_pages.py RUTA_IMPRESA` con la ruta que termina en `/site`. Detén el emulador con Ctrl+C al terminar.

El [emulador de Pages](https://developers.cloudflare.com/pages/functions/local-development/) sirve rutas de directorio. La [página 404](https://developers.cloudflare.com/pages/configuration/serving-pages/) evita que una URL desconocida parezca válida. Las [cabeceras](https://developers.cloudflare.com/pages/configuration/headers/) restringen recursos y scripts. Web Analytics se desactivó el 14/12/2026 en jesusfranco.dev y se verificó tras recargar el panel. Comprobar la ausencia de medición en las páginas servidas tras desplegar. No se ha configurado un proyecto remoto.
