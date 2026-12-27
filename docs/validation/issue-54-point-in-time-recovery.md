# Smart List · Recuperación a un instante concreto · #54-Y

27 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#84](https://github.com/JFrancoG/SmartShoppingList/pull/84) en `047aedd`.

## Resultado que debe demostrar el ensayo

La misma copia física permite recuperar dos estados de compra distintos utilizando el registro de escritura anticipada de PostgreSQL (WAL). La decisión de volver atrás afecta a la compra. Las dos bajas aceptadas deben respetarse en ambos destinos, incluida la aceptación posterior al último segmento guardado.

| Momento del ensayo | Tres artículos del hogar de control | Estado esperado |
| --- | --- | --- |
| Copia física | Valores iniciales | Una baja pendiente de purga y otra preparada |
| Primera modificación confirmada | Pan | Se guarda la hora UTC del servidor entre las dos transacciones |
| Segunda modificación confirmada | Arroz | Se cierra y verifica el último segmento requerido en ambos depósitos |
| Tercera modificación confirmada | Sal | Queda en el segmento abierto y se pierde junto con el origen |
| Último punto archivado | Arroz | Se aplican las dos bajas |
| Recuperación por hora | Pan | Se aplican las mismas dos bajas |

La pérdida deliberada de «Sal» permite medir qué protege el archivo y qué queda pendiente. Una baja aceptada durante esa misma ventana se recupera mediante el [testigo de #54-G](issue-54-independent-recovery.md). El laboratorio comprueba el borrado local. La conciliación de efectos externos sigue siendo una condición previa a la reapertura.

## Repetición

Seguir la [preparación de recuperación](../../server/recovery/README.md#repetir-el-ensayo). Ejecutar como usuario normal desde `server/` con Swift 6.4, Python 3.11.4 o posterior y las utilidades de una misma instalación de PostgreSQL 18, incluidas `pg_basebackup`, `pg_verifybackup`, `pg_waldump` y `pg_isready`.

```bash
python3 -m venv recovery/.venv
source recovery/.venv/bin/activate
python3 -m pip install --only-binary=:all: -r recovery/requirements.txt
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py pitr
```

El [ejecutor de CI](../../server/recovery/ci_rehearsals.py) exige salida cero, cinco marcas `PASS pitr` ordenadas y un único informe `PITR` con tamaños y tiempos válidos. El comando de diagnóstico `bash recovery/rehearse.sh --pitr` muestra también la salida del escenario Swift. Usar únicamente datos sintéticos. El ejecutor inicia los clústeres en un directorio temporal privado, descarta las variables externas de conexión y elimina los procesos y archivos al salir. El origen usa loopback para la prueba Swift. El testigo y los dos destinos solo aceptan conexiones por socket Unix.

## Secuencia y condiciones de bloqueo

1. Crear las doce migraciones y tres hogares con el escenario Swift `localRecoverySource`. Instalar el registro de bajas y comprobar que una aceptación revertida no consume posición. El primer hogar ya tiene una baja pendiente. El segundo aceptará su baja tras el último corte. El tercero debe conservarse.
2. En el [origen desechable](../../server/recovery/pitr.py), activar `archive_mode` y configurar el [archivador](../../server/recovery/pitr_archive.py) invocado por PostgreSQL. Hacer `pg_basebackup` con manifiesto SHA-256 y `--wal-method=none`. Verificarlo con `pg_verifybackup` y los WAL de origen. Eliminar el directorio de copia en claro tras comprimir, cifrar, publicar y releer la copia en los dos depósitos.
3. PostgreSQL entrega los segmentos completos a `archive_command`. En el ensayo se fuerza su cierre con `pg_switch_wal()` para evitar esperas por volumen. Cada archivo se publica de forma atómica y se vuelve a leer en ambos depósitos. AES-GCM autentica los bytes con el identificador de sistema y el nombre del archivo. Un reintento admite el mismo contenido y rechaza sustituirlo por otro. El comprobante externo cifrado fija el rango desde `backup_label`, la hora, las dos posiciones del WAL, la identidad del registro de bajas y las características del clúster.
4. Conectar el testigo síncrono, confirmar el cambio fuera de cobertura, purgar la primera cuenta y aceptar la segunda baja. Detener inmediatamente el origen sin exportación final. Eliminar sus datos, la clave activa y el primer depósito. Exigir el testigo original y el registro completo, recuperar la clave con los dos materiales de custodia y usar solo el segundo depósito.
5. Comprobar el rechazo de un hueco en el historial de bajas, un segmento intermedio ausente, un segmento manipulado y una versión incompatible. Cada fallo debe impedir publicar la cadena para restauración. Se inyectan los daños únicamente en el depósito temporal del ensayo y se reponen los bytes originales para el recorrido válido. El conjunto caduca a los 14 días. Los controles unitarios cubren también clave incorrecta, intercambio de segmentos, origen diferente, rango inválido y pérdida del último segmento.
6. Preparar una cadena continua en un directorio privado. Para cada destino volver a extraer la base en un directorio vacío y repetir `pg_verifybackup` con el WAL recuperado. Configurar `recovery.signal`, `restore_command` y la línea temporal 1. Desactivar el archivado en el destino. Primero agotar el archivo verificado. Después destruir el destino y repetir con `recovery_target_time`. Ambos salen de recuperación en cuarentena, sin tráfico, trabajadores ni conexión al origen.
7. Esperar disponibilidad y comprobar el identificador de sistema, el final de la recuperación, la posición alcanzada, las migraciones, los tres nombres y el cursor del registro. Renombrar la base con el patrón temporal permitido. Verificar que la cuenta dada de baja después del corte todavía existe en la copia y aplicar el purgador Swift con la lista del testigo. Exigir una sola cuenta superviviente con su sesión, autorización, grupo, pertenencia y tres artículos. Detener y retirar cada destino antes de terminar.

La [guía de recuperación de PostgreSQL 18](https://www.postgresql.org/docs/18/continuous-archiving.html) explica la necesidad de una copia física y una secuencia continua. [Verificar el manifiesto](https://www.postgresql.org/docs/18/app-pgverifybackup.html) y [comprobar la posición reproducida](https://www.postgresql.org/docs/18/functions-admin.html) complementan las aserciones sobre los datos de compra. Los volcados lógicos de #54-W y #54-X siguen cubriendo sus propios escenarios.

## Evidencia local y límites

Tres ejecuciones completas en macOS arm64 con Swift 6.4.4. Cada una usó la misma versión de PostgreSQL al crear y recuperar la copia. Cada cadena necesaria ocupó 50.331.648 bytes de WAL sin cifrar, tres segmentos de 16 MiB. La cifra excluye segmentos anteriores a la copia, ficheros auxiliares, sobrecarga del cifrado y duplicación. El volumen refleja los cambios de segmento forzados.

| PostgreSQL | Base cifrada (bytes) | Preparar copia (s) | Edad del cambio archivado (s) | Desde pérdida hasta verificar el último corte (s) | Restaurar el corte anterior (s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 18.6 | 4.845.549 | 1,693 | 0,658 | 0,973 | 0,650 |
| 18.7 | 4.870.572 | 1,671 | 0,665 | 0,992 | 0,649 |
| 18.6 | 4.845.349 | 1,662 | 0,658 | 0,979 | 0,643 |

`archive_age_s` mide desde la lectura del reloj posterior al segundo cambio hasta el comienzo de la pérdida. `loss_to_verified_s` incluye apagar y retirar el origen, recuperar claves e historial, ejecutar los controles negativos, preparar el WAL (`stage_s`) y comprobar el primer destino (`latest_s`). `earlier_s` mide por separado la reconstrucción por hora con el WAL ya preparado. Estos tiempos terminan antes de cualquier reapertura.

Pasaron los 132 controles Python y los recorridos de restauración original, pérdida total, conciliación y monitorización. La compilación presentó el [aviso conocido de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571). La ejecución remota de la nueva prueba queda pendiente de publicar la rama.

## Antes de confiar en el escenario B

- El laboratorio comparte equipo, usuario, almacenamiento, reloj y credenciales sintéticas de acceso. El testigo, los custodios y el comprobante deben sobrevivir de forma independiente, con protección frente al retroceso de versiones. El destino físico hereda los roles del origen. Validar renovación y aislamiento antes de habilitar una aplicación.
- El ejercicio limita la línea temporal, el tamaño de segmento, la versión y el número de archivos. Usa una base pequeña en memoria. Faltan rotación de varias bases, historial de líneas temporales tras una promoción, retención y eliminación efectiva de todas las copias y pruebas a volumen representativo. No retirar un segmento requerido por una base vigente.
- Medir desde fuera el último punto recuperable incluso con poco tráfico. Ensayar caída de un depósito durante el envío, reintentos, consumo de disco, alertas y bloqueo antes de perder cobertura. En este ensayo se fuerza el cierre de segmentos y se verifica un único intervalo.
- Mantener la cuarentena ante cualquier duda sobre bajas, sesiones, compras o [efectos externos](issue-54-uncertain-outcomes.md). Comprobar aislamiento del escritor anterior, trabajadores, HTTPS y clientes instalados. Los [objetivos propuestos de 15 minutos y 4 horas](issue-54-hosting-capacity.md) siguen pendientes de aprobación y validación en alojamiento independiente.
