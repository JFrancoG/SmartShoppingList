# Rotación de copias y evidencias con el archivador WAL en marcha · #54-AQ

28 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#102](https://github.com/JFrancoG/SmartShoppingList/pull/102) en `d7a57f9`.

## Regla de retirada

**Solo pueden caducar los objetos identificados en el catálogo inicial.** El [ensayo](../../server/recovery/live_rotation.py) conserva el escritor PostgreSQL 18 y los dos suscriptores síncronos mientras verifica las copias y retira la generación más antigua. La [rotación con el origen perdido](issue-54-coordinated-retention.md) sigue rechazando un escritor activo.

Se parte de tres copias físicas, una baja purgada en la posición 1 y otra aceptada en la 2. La copia original necesita ambas bajas. Las dos sustitutas ya incorporan la primera purga. El testigo conserva el evento fechado de la primera baja y el otro registro conserva su comprobante hasta comprobar la retirada de la copia antigua en los dos depósitos.

- **Corte fijo.** El catálogo autenticado identifica el origen, las bases, sus historiales y los segmentos disponibles al comenzar. La decisión de limpieza guarda la huella del catálogo y los nombres exactos que se pueden eliminar. La antigüedad de 14 días y el límite de 30 días de los datos originales son simulados como en [#54-AA](issue-54-wal-rotation.md).
- **Publicación posterior.** El [archivador](../../server/recovery/pitr_archive.py) escribe cada segmento en los dos depósitos y guarda después un comprobante cifrado que vincula su nombre, contenido y catálogo. Una repetición con el mismo contenido puede completar una entrega parcial. Se rechazan un segmento anterior o igual al corte y un reintento divergente.
- **Exclusión.** Un bloqueo de fichero impide dos limpiezas simultáneas. Otro coordina la publicación, la comprobación de inventarios y la retirada de evidencias. La limpieza se detiene si el archivador está publicando. La publicación puede esperar mientras se verifican los depósitos. El bloqueo de publicación se suelta antes de eliminar los objetos caducados y sincronizar cada directorio.
- **Reanudación.** En cada depósito se vuelven a verificar el origen, los suscriptores, la baja pendiente, los comprobantes, el último WAL archivado, la ausencia de errores y de archivos pendientes, y la continuidad desde el corte. Solo se toleran ausencias de objetos caducados si ya existe la misma decisión sellada. Para retirar el testigo y el comprobante deben haber desaparecido todos esos objetos de ambos depósitos.

## Secuencia reproducible

1. Restaurar en cuarentena la copia original, la intermedia hasta el último segmento del corte y la última en un instante anterior. Los clústeres temporales usan directorios y sockets propios, con archivado desactivado. Verificar los tres artículos de control y las bajas correspondientes. La limpieza exige el resultado vinculado al catálogo.
2. Confirmar el cambio 1 y forzar el cierre del segmento. Pausar el proceso real de archivado entre los dos depósitos. Intentar la limpieza y comprobar que se rechaza. Completar la entrega, quitar temporalmente el segmento de un depósito y volver a comprobar el bloqueo antes de registrar la decisión.
3. Tras eliminar el primer objeto del depósito A, rechazar un segundo limpiador y confirmar el cambio 2. Esperar su archivado en ambos destinos antes de seguir eliminando. Terminar abruptamente el proceso de limpieza tras sincronizar A. Comprobar que B aún conserva la generación antigua y que la baja 1 sigue protegida.
4. Reanudar la misma decisión, terminar B e intentar republicar un segmento caducado. Rechazarlo. Simular una segunda interrupción después de retirar el comprobante de la baja 1 y antes de eliminar su testigo.
5. Confirmar el cambio 3. Alterar un byte de su WAL cifrado en B. La reanudación debe fallar y conservar el testigo y su huella. Reponer el segmento de prueba, completar la retirada y repetirla de forma idempotente.
6. Confirmar el cambio 4 después de la limpieza. Sellar el extremo final y su posición WAL. Destruir el origen, la clave activa y A. Recuperar la clave desde custodia y verificar el inventario de B.

| Restauración final desde B | Condición de aceptación |
| --- | --- |
| Copia intermedia hasta su instante temprano | Incorporar la baja 2 desde los registros independientes. Solo quedan la cuenta de control y sus datos |
| Última copia hasta el cambio 4 | Alcanzar la posición sellada. Verificar los cuatro cambios ordenados, los tres artículos con el último valor y la coincidencia del evento 2 y su comprobante con los suscriptores. Completar la purga local y verificar la cuenta de control |

## Repetición

Seguir la [preparación local](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/`, como usuario normal, con los binarios de PostgreSQL 18 en `PATH`, ejecutar

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py live-rotation
```

Para diagnóstico se puede ejecutar `bash recovery/rehearse.sh --live-rotation`. El [control de CI](../setup/ci.md#recovery-checks) exige las tres marcas iniciales de #54-AO, siete marcas específicas en orden y los cinco ficheros de verificación de restauraciones. El recorrido de archivo cerrado por sí solo debe fallar como evidencia de #54-AQ.

## Validación local

En macOS arm64 con Swift 6.4.4 pasaron los diez controles en PostgreSQL 18.6 y 18.7, con cinco restauraciones por versión. En 18.6 también pasaron las ocho regresiones de recuperación puntual, capacidad WAL, vigilancia del archivo, rotación con el origen perdido, promoción, rotación entre líneas temporales, protección de escrituras y retención coordinada.

Pasaron 334 pruebas Python sin omisiones. La suite ordinaria de Swift informó de 229 pruebas en 14 suites con 18 omisiones condicionales. El ensayo dedicado se ejecutó por separado. Persiste el [aviso conocido de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571). Queda pendiente la ejecución remota de la CI.

## Límites

Una sola línea temporal, tres bases conocidas, cuatro segmentos posteriores al corte y dos registros disponibles. La actividad concurrente son transacciones sintéticas de artículos y marcas de control. El ensayo mantiene estable el conjunto de bajas durante la limpieza. No incluye otra promoción, una base nueva durante la retirada ni nuevas solicitudes de baja después de sellar el catálogo.

El ensayo verifica la publicación durante los borrados y la recuperación posterior. No mide la latencia o la disponibilidad de un servicio bajo carga continua. La [proyección de catorce días](issue-54-wal-capacity.md) se valida por separado. Los bloqueos y la sincronización de directorios son locales. No acreditan la coordinación entre máquinas, el borrado físico de versiones del proveedor ni la retención del alojamiento real. Sin cambios en Railway, Sandbox o la aplicación desplegada.
