# Creación de copias físicas durante la rotación con el archivador WAL activo · #54-AS

28 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#104](https://github.com/JFrancoG/SmartShoppingList/pull/104) en `7494205`.

## Regla de seguridad

La decisión de retirada solo incluye los nombres caducados del catálogo inicial. Una copia que empieza después del corte añade archivos que conservar. No permite ampliar la lista de borrado, retirar antes una evidencia de baja ni sustituir una de las dos copias que ya justificaban la rotación.

El [ensayo](../../server/recovery/live_backups.py) parte de tres copias físicas. La primera contiene una cuenta cuya baja ya se purgó. Las dos sustitutas incorporan esa purga. La baja 2 está pendiente al sellar el catálogo y el servicio Swift acepta otras dos durante el ensayo. Se usa el mismo servicio de pruebas que en [#54-AR](issue-54-live-deletions.md), con Apple simulado.

| Fase | Copias y archivos | Comprobación |
| --- | --- | --- |
| Antes de retirar | Tres copias del catálogo inicial | Restaurar las tres en cuarentena. Conservar las dos cuentas que todavía no han solicitado la baja |
| Retirada en A | Crear la cuarta copia con el escritor activo | Aceptar la baja 3 y archivar el segundo cambio mientras avanza la copia |
| Retirada en B | Crear la quinta copia tras verificar la cuarta en ambos depósitos | Aceptar la baja 4 y archivar el tercer cambio durante esta segunda copia |
| Cierre | Dos sustitutas originales y dos copias nuevas | Mantener el testigo y el comprobante 1 hasta verificar el inventario completo. Repetir la retirada de evidencias y archivar el cuarto cambio |

## Cómo se demuestra la concurrencia

El coordinador ejecuta `pg_basebackup` por el socket privado del origen. Usa formato tar, manifiesto SHA-256 y `--wal-method=none`. Así, las restauraciones necesitan los segmentos obtenidos por el archivador. El proceso de limpieza mantiene su exclusión frente a otro limpiador y libera el bloqueo de publicación durante la retirada de los archivos.

1. Esperar a que PostgreSQL identifique un único emisor de la copia en `pg_stat_progress_basebackup` y a que la salida de datos espere al lector.
2. Tras el primer borrado, leer al menos 4 MiB del flujo y exigir que aumente `backup_streamed` para el mismo PID. Todavía queda al menos un archivo por retirar.
3. Aceptar la nueva baja, contrastar sus dos registros externos, confirmar un cambio de artículos y esperar a que el WAL llegue a ambos depósitos. Completar los borrados y sincronizar el directorio.
4. Comprobar que sigue presente el mismo emisor y terminar de leer la copia. Exigir salida correcta de `pg_basebackup`.

La prueba regula la lectura de la salida para reproducir el solapamiento. El tiempo empleado no es una medida de rendimiento.

## Admisión, fallos y reanudación

El [archivador](../../server/recovery/pitr_archive.py) admite un historial `.backup` por solicitud. Comprueba etiqueta, línea temporal, posiciones inicial y final, nombre y desplazamiento. Un reintento solo puede completar la misma entrega. La segunda solicitud depende de la confirmación de la primera.

Cada nueva base debe pertenecer al clúster esperado. Se cotejan su manifiesto, su etiqueta y su historial. Se ejecuta `pg_verifybackup` con los segmentos recuperados del depósito B. La propuesta cifrada vincula la copia y el historial al catálogo original y a la huella de las bajas confirmadas hasta esa fase. La numeración de los cuatro cambios se mantiene separada del número de segmentos WAL.

- Interrumpir cada entrega después de guardar la base en A. Comprobar que la limpieza no avanza con la entrega incompleta. Alterar un byte en A y exigir que se rechace la publicación sin emitir la confirmación.
- Reponer el archivo de prueba y completar B a partir de A. Contrastar ambos inventarios con las huellas, la continuidad del WAL y los dos registros de bajas. Repetir la entrega sin cambiar el resultado.
- Ocultar el historial de la cuarta copia en A, retirar temporalmente un segmento de la quinta en A y alterar la quinta base en B, de uno en uno. Cada fallo debe detener la retirada de las evidencias de la baja 1. Comprobar que sobreviven tanto el testigo como su comprobante.
- Recuperar los archivos de prueba, verificar la decisión original y completar la rotación. La confirmación de entrega acredita el inventario y la verificación física. La capacidad de restauración se comprueba después, sin depender de las nuevas bases para autorizar el borrado inicial.

## Pérdida del origen

Destruir el origen, la clave activa y el depósito A. Recuperar la clave desde custodia, verificar las huellas del inventario de B y rechazar la recuperación si falta el último comprobante de baja. Con los registros completos se ejecutan cuatro restauraciones independientes, además de las tres iniciales.

- **Copia intermedia original.** Restaurar a un instante anterior a las tres bajas pendientes. Exigir que las cuentas existan en ese punto y aplicar las tres bajas desde los registros independientes.
- **Última copia original y cada copia nueva.** Arrancar cada una por separado con su propio intervalo de WAL hasta la posición final. Comprobar las tres confirmaciones, los cuatro cambios en orden y el valor final de los tres artículos antes de purgar.

En cada destino final solo deben quedar la cuenta de control, su sesión, su concesión de Apple, su grupo, su pertenencia y sus tres artículos.

## Repetición

Seguir la [preparación local](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/`, como usuario normal y con los binarios de PostgreSQL 18 en `PATH`, ejecutar

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py live-backups
```

Para diagnóstico se puede ejecutar `bash recovery/rehearse.sh --live-backups`. El [control de CI](../setup/ci.md#recovery-checks) exige salida cero, catorce marcas en orden y siete ficheros de verificación. El recorrido de #54-AR por sí solo tiene que fallar como evidencia de #54-AS.

## Validación local

En macOS arm64 con Swift 6.4.4 pasaron los catorce controles con PostgreSQL 18.6 y 18.7, con siete restauraciones por versión. Pasaron 360 pruebas Python sin omisiones. La suite ordinaria de Swift informó de 229 pruebas en 14 suites con 18 omisiones condicionales. El ensayo dedicado se ejecutó por separado. Persiste el [aviso conocido de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571). Queda pendiente la CI remota.

En PostgreSQL 18.6 también pasaron diez regresiones. Se repitieron los ensayos de bajas durante la rotación, rotación con historial fijo, retención coordinada, recuperación puntual, rotación sin origen, promoción, rotación entre líneas temporales, vigilancia del WAL, capacidad del archivo y protección de escrituras.

## Límites

Un equipo, datos sintéticos, una línea temporal, dos copias nuevas sucesivas, cuatro cambios de control y un máximo de doce segmentos posteriores al corte. Los dos suscriptores y el directorio de control sobreviven al origen. Las interrupciones de entrega se inyectan después de verificar la copia y guardarla en A. No se cubren la pérdida de un flujo incompleto de `pg_basebackup`, una promoción durante la captura, la caducidad en la siguiente rotación ni la pérdida simultánea de otro registro.

La prueba usa memoria para el tar de este conjunto pequeño. Quedan fuera el dimensionamiento, la transferencia entre máquinas y la retención física del proveedor. Sin cambios en Railway, Sandbox ni el servicio desplegado.
