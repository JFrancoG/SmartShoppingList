# Promoción durante una copia física en curso · #54-AU

28 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#106](https://github.com/JFrancoG/SmartShoppingList/pull/106) en `7a06bed`.

## Criterio de aceptación

Una transferencia incompleta no puede convertirse en una copia recuperable ni justificar la retirada de evidencias de bajas. Tras perder el origen, la réplica debe poder generar una copia desde cero. Después de una segunda pérdida, esa copia y otra anterior a la promoción deben recuperar el mismo cambio posterior a la nueva captura y permitir completar la baja pendiente.

[La #54-AS](issue-54-live-backups.md) interrumpe la entrega entre depósitos una vez verificada la copia. [La #54-AT](issue-54-live-promotion.md) pierde el origen entre las retiradas de A y B. Este [ensayo](../../server/recovery/interrupted_backup.py) introduce el fallo en ese mismo punto, con `pg_basebackup` todavía transfiriendo datos del origen.

## Cómo se provoca el fallo

1. El servicio Swift de pruebas acepta dos bajas con Apple simulado. Las dos copias sustitutas ya incorporan la purga de la primera baja. La segunda queda confirmada y pendiente después del corte. Se prueban las tres copias iniciales antes de retirar archivos.
2. El primer cambio de control llega a ambos depósitos. Durante la retirada en A se confirma el segundo. El inicio de la copia física cierra ese segmento WAL. Se comprueba que el archivador lo ha publicado.
3. El cliente lee al menos 4 MiB del tar. Se observa el mismo PID en `pg_stat_progress_basebackup`, con incremento de `backup_streamed` y espera `ClientWrite`. Se deja de leer para mantener abierta la transferencia. La réplica física y ambos suscriptores confirman el tercer cambio mediante `remote_apply`.
4. Se comprueba de nuevo que ese emisor sigue activo y que el cliente no ha terminado. Se detiene el origen de inmediato y se elimina su directorio. Se exige que el cliente salga con error, que el lector de copias rechace los bytes recibidos y que ambos inventarios sigan conteniendo exactamente los objetos previstos. B aún conserva la generación caducada y siguen disponibles las dos evidencias de la primera baja.

## Promoción y nueva captura

Se comprueban la identidad y la posición reproducida de la réplica, los dos slots de conmutación y los orígenes de ambas suscripciones. Solo se promueve tras verificar la desaparición del origen. El nuevo escritor debe mantener las dos suscripciones, archivar el cuarto cambio y acreditar la continuidad de las dos líneas temporales. Se completa la retirada física en B con la decisión original. La liberación de evidencias debe seguir bloqueada.

La nueva solicitud queda vinculada a la rotación, la bifurcación y el último segmento verificado. Se ejecuta otro `pg_basebackup` completo contra el socket del escritor promovido. Después de que termine el cliente se crea la tabla de control `after_replacement` y se fuerza el archivado de ese cambio. Se comprueban la etiqueta, la línea 2, el identificador de sistema, las posiciones de inicio y fin y el manifiesto. `pg_verifybackup` usa segmentos recuperados del depósito B. Solo entonces se publica la base cifrada en ambos depósitos. Un reintento puede completar la misma entrega, pero no sustituir el historial por el de otra captura.

Ocultar por separado la nueva base en A, su historial en B o el segmento inicial en A debe impedir la retirada del comprobante y del testigo caducados. Se comprueban ambos registros tras cada fallo. Se mantiene la prueba de interrupción entre las dos eliminaciones y de rechazo de WAL dañado de la #54-AT.

## Seis restauraciones verificadas

| Momento | Base y WAL | Comprobación |
| --- | --- | --- |
| Con el origen activo | Tres bases iniciales en tres destinos sucesivos | Solo la primera requiere aplicar las dos bajas. |
| Tras perder el segundo escritor, la clave activa y A | Base intermedia, instante anterior a la promoción | La baja pendiente se recupera con el testigo y el comprobante independientes. |
| Misma pérdida | Nueva base, historial de la línea 2 y WAL desde el inicio de la nueva copia | Se observa el cambio posterior a la captura sin preparar segmentos de la línea 1. |
| Misma pérdida | Última base anterior a la promoción y ambas líneas | Se llega al mismo cambio a través de la bifurcación. |

En las dos últimas restauraciones se exigen los cuatro cambios, los valores finales de los artículos y la confirmación de la baja antes de purgarla. Cada restauración verifica que sobreviven la cuenta de control y sus datos.

## Repetición

Seguir la [preparación local](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/`, con un usuario normal y PostgreSQL 18 en `PATH`, ejecutar

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py interrupted-backup
```

Para diagnóstico, ejecutar `bash recovery/rehearse.sh --interrupted-backup`. El [control de CI](../setup/ci.md#recovery-checks) exige salida cero, quince marcas en orden y seis ficheros de verificación. Rechaza marcas omitidas, repetidas, desordenadas o procedentes solo de la #54-AT.

## Validación local

En macOS arm64 con Swift 6.4.4 pasaron los quince controles con PostgreSQL 18.6 y 18.7. Se verificaron seis restauraciones por versión. Pasaron 392 pruebas Python sin omisiones, incluidos catorce casos específicos y el control del orden de las marcas. La suite ordinaria de Swift informó de 229 pruebas en 14 suites con 18 omisiones condicionales. El ensayo dedicado se ejecutó por separado. Persiste el [aviso conocido de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571). La CI remota queda pendiente.

En PostgreSQL 18.6 también pasaron siete regresiones. Se repitieron la retención coordinada, la promoción con archivado, la rotación entre líneas temporales y los cuatro ensayos de rotación con archivado activo de #54-AQ a #54-AT.

## Límites

Un equipo, datos sintéticos, PostgreSQL 18, sockets Unix privados y una sola promoción. La copia interrumpida se mantiene en memoria y se descarta. El ensayo no mide tiempos de transferencia entre máquinas ni valida la purga de objetos parciales en un proveedor. Sobreviven los dos registros independientes, la custodia y el directorio de control. Quedan fuera nuevas bajas durante el cambio, otra pérdida durante la nueva captura y la reconstrucción de una segunda réplica. Sin cambios en Railway, Sandbox ni el servicio desplegado.
