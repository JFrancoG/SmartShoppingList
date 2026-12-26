# Smart List · Aprovisionamiento y reconstrucción del servidor · #54-W

26 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#82](https://github.com/JFrancoG/SmartShoppingList/pull/82) en `b3b069d`.

## Qué se reconstruye

El [ejecutor](../../server/recovery/provision.py) crea una instalación de la API y PostgreSQL desde un proyecto Docker vacío. Primero verifica la persistencia al sustituir los contenedores. Después elimina también la red y el volumen de origen. Debe recuperar la misma lista en otro proyecto con un clúster nuevo y sin modificar los datos de Sandbox.

El punto de partida es un equipo con Docker y Compose instalados, la imagen Release y las dependencias de prueba. Los dos perfiles son sintéticos y comparten el motor Docker local. La prueba no instala el sistema operativo ni contrata o configura un VPS. El equipo que ejecuta el ensayo conserva la imagen, el material de prueba y la copia cifrada fuera del proyecto destruido.

## Cómo repetirlo

Desde la raíz del repositorio, usar un contexto Docker local con socket Unix, Compose con soporte para `up --wait`, Bash, OpenSSL y Python 3.11 o posterior. El primer build y la preparación descargan dependencias. El ensayo usa las imágenes ya disponibles.

```bash
cd server
python3 -m venv recovery/.venv
source recovery/.venv/bin/activate
python3 -m pip install --only-binary=:all: -r recovery/requirements.txt
python3 -m pip check
python3 recovery/check_archive_tests.py
docker build --tag smartshoppinglistserver:ci .
bash ../scripts/check_server_image.sh smartshoppinglistserver:ci
python3 recovery/ci_rehearsals.py provision
```

Para conservar una etiqueta local existente, elegir otra etiqueta de `smartshoppinglistserver` en la compilación y en la prueba de arranque y pasarla al último comando con `--image smartshoppinglistserver:mi-ensayo`. El [control de imagen](../../scripts/check_server_image.sh) deja disponible PostgreSQL 18.6 por digest. El ejecutor fija el ID local de Release durante toda la prueba. Para diagnóstico con salida por fase, ejecutar `python3 recovery/provision.py smartshoppinglistserver:ci`.

El [Compose del laboratorio](../../server/recovery/provision.yml) es independiente del de desarrollo. El ejecutor genera nombres de proyecto y claves temporales. Descarta las variables del despliegue, omite los archivos de entorno y exige una red interna sin puertos publicados y un volumen propio por proyecto. La API se ejecuta como `vapor` y conecta con un rol propietario de su base sin privilegios de superusuario, creación de roles o creación de bases. El administrador solo interviene en la preparación y la identificación del clúster.

**Usar solo datos ficticios.** Los secretos de prueba se inyectan en los contenedores y son visibles para el operador de Docker durante la ejecución. El ejecutor no admite una base externa, una copia del usuario ni un proyecto existente. Evitar volcar el entorno o la configuración resuelta en registros.

## Siete resultados exigidos

| Paso | Condición de aceptación |
|---|---|
| 1. Configuración | Una clave de cifrado ausente y la combinación Sandbox con el entorno de tienda Production se rechazan antes de crear recursos. |
| 2. Instalación limpia | Cada perfil arranca una sola API con su propio PostgreSQL. Las 12 migraciones coinciden en nombre, orden y lote. La sesión sintética permite crear un grupo y añadir un artículo por el contrato 0.6. Una sesión del otro perfil recibe 401. |
| 3. Disponibilidad | Al detener PostgreSQL, `/hello` sigue respondiendo pero se bloquea la comprobación de disponibilidad. También se bloquea si se altera el lote de una migración sin cambiar el número de filas. Corregido el historial, `GET /v1/me` debe devolver la cuenta y el grupo esperados. |
| 4. Reinicio y persistencia | Tras terminar el proceso de Vapor se observa un reinicio automático. Se recrean la red y ambos contenedores. El identificador del clúster, el contenido de las tablas y el recibo original se conservan. |
| 5. Pérdida del origen | Se detiene la API, se captura el inventario y se cifra un `pg_dump` en formato personalizado con el [archivo de recuperación](../../server/recovery/archive.py). Se comprueba su lectura y se rechaza la restauración cruzada en Sandbox. Se verifica la retirada del proyecto de origen y su volumen. |
| 6. Reconstrucción | Se exige otro clúster vacío, la misma imagen, el mismo perfil y las claves previstas. Se restaura en una transacción. Antes de iniciar la API se comprueban el historial y la huella del contenido ordenado de todas las tablas públicas. Una segunda restauración sobre el destino ocupado se rechaza. Repetir el envío con el mismo identificador devuelve el mismo recibo y deja un solo artículo. Sandbox conserva su inventario. |
| 7. Limpieza | Desaparecen los contenedores, redes y volúmenes del ensayo. El directorio privado de claves y copia se elimina al salir. |

La [CI](../setup/ci.md#provisioning-and-rebuild--54-w) exige los siete resultados en orden en el trabajo de imagen. Los [controles negativos](../../server/recovery/test_provision.py) también se ejecutan sin Docker en el trabajo de recuperación. Si se interrumpe el equipo de forma abrupta, comprobar los proyectos `sl54w-` de esa ejecución antes de repetir. No usar una limpieza global.

## Límites para el alojamiento

- El control de disponibilidad se ejecuta desde el laboratorio. El `HEALTHCHECK` de la imagen sigue midiendo el proceso. Falta integrar una comprobación equivalente con el encaminamiento real antes de abrir tráfico.
- La copia se toma sin escrituras. No simula bajas posteriores al corte ni la pérdida del equipo custodio. Para esos casos se mantienen las pruebas de [recuperación independiente](issue-54-independent-recovery.md) y [conciliación](issue-54-restore-reconciliation.md).
- La huella comprueba filas y migraciones de este conjunto pequeño. No certifica permisos de todo el esquema, secuencias, volumen real ni tiempos de recuperación. La [medición completa](issue-54-capacity-recovery.md#decisiones-pendientes-para-alojamiento) debe incluir la provisión del equipo y la reapertura.
- Antes de elegir proveedor quedan por ensayar máquinas independientes, suministro de la imagen por digest, custodia externa, arranque tras reiniciar el equipo, [HTTPS y clientes instalados](issue-54-domain-continuity.md), alertas, retención y recuperación con tiempos acordados. Se mantiene una réplica de aplicación por entorno.

## Evidencia local del 26 de diciembre

Con Docker 29.10.2 y Compose 5.8.1 en macOS arm64 se construyó la imagen Linux arm64 de Release y pasó la prueba de arranque. El ejecutor de CI completó los siete pasos con PostgreSQL 18.6. Se verificó que al terminar no quedaban contenedores, volúmenes ni redes de los proyectos del ensayo.

Pasaron los 112 controles Python tanto en el árbol de trabajo como en la carpeta preparada con las versiones fijadas de #65 y #66. La compilación mostró el [aviso conocido de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571) y avisos de `rehash` al procesar el paquete de certificados del sistema. Queda pendiente ejecutar el trabajo remoto en Linux amd64.
