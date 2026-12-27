# Retención de testigos, comprobantes y evidencias de recuperación · #54-AM

27 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#98](https://github.com/JFrancoG/SmartShoppingList/pull/98) en `5118ea3`.

## Cuándo retirar una baja

La [recuperación ante pérdida doble](issue-54-dual-loss.md) exige que los dos registros independientes concuerden con el escritor y la réplica. Esa misma comprobación debe seguir funcionando después de retirar una baja vencida. **Solo se retira el tramo inicial consecutivo de bajas purgadas que ya cubren todas las copias que se conservarán.** Una copia que aún contiene la cuenta necesita su evento de baja para evitar que vuelva a aparecer.

| Material | Criterio del ensayo | Comprobación |
| --- | --- | --- |
| Seguimiento de la operación | 7 días desde el resultado terminal | El trabajador elimina el trabajo completado. Al eliminarlo se sustituye la confirmación auxiliar con cuenta, operación y huellas de sesión por la posición purgada |
| Huellas de sesiones retiradas | Plazo propio de 30 días según el [diseño de bajas](../architecture/account-deletion.md) | Las dos marcas siguen presentes tras retirar el seguimiento. El ensayo no adelanta su vencimiento |
| Evento del testigo y comprobante independiente | 14 días desde la aceptación original, según la ventana de [recuperación independiente](issue-54-independent-recovery.md) | Exigir la hora original, la huella correspondiente y la ausencia de la cuenta. Eliminar juntos evento, comprobante y posición auxiliar, conservando el cursor |
| Copias cifradas y diarios | 14 días desde cada copia y vencimiento independiente de los eventos | Retirar la versión antigua de los tres almacenes. Limpiar también el evento vencido de los diarios de la versión reciente sin cambiar su fecha |
| Evidencias de control | Mientras hagan falta para acreditar el corte | Retirar las dos huellas históricas y la referencia a la copia retirada. Comprobar el inventario exacto y conservar la prueba del tramo vigente |

Un trabajo sin resolver, un hueco, una divergencia o la falta de cobertura impiden avanzar. Si se alcanza el límite con un bloqueo, escalar la incidencia según [#54-H](issue-54-monitoring-retention.md), aislar las restauraciones afectadas y revisar las copias que aún dependen de la baja. Volver a exportar el historial no renueva el plazo. No declarar cumplida la retención mientras exista una ubicación pendiente.

## Ensayo reproducible

1. Crear cuatro clústeres PostgreSQL desechables en sockets privados, una cuenta de control y tres cuentas para dar de baja. Preparar una copia inicial cifrada en dos depósitos, con clave en custodia, réplica física y dos suscripciones lógicas síncronas.
2. Aceptar la baja 1. Comprobar que ni la rutina ordinaria de exportación ni el coordinador pueden purgar unilateralmente una baja pendiente. Completarla con el trabajador real y el proveedor Apple simulado. Adelantar solo el vencimiento del trabajo terminal sintético y ejecutar de nuevo el trabajador.
3. Probar que la copia inicial todavía necesita el evento 1. Crear y releer una segunda versión posterior a la purga, sin los datos de las tablas de captura. Aceptar la baja 2 y dejarla pendiente. Comparar el historial, los comprobantes, las copias y sus diarios. Rechazar un comprobante alterado y comprobar que un microsegundo antes del límite aún no se retira nada.
4. Evaluar el plan en la fecha de aceptación de la baja 1 más 14 días. Marcar la cuarentena, retirar la autorización para admitir bajas y asignar trabajos, y eliminar la versión vencida. En una transacción retirar la posición 1 y avanzar `floor_id` a 1 sin cambiar `last_id` de 2. Verificar los cuatro clústeres y salir del proceso antes de limpiar los diarios.
5. Con la limpieza interrumpida, comprobar que se rechazan la asignación del trabajo 2, la aceptación de la baja 3 antes del intercambio con Apple y la restauración ordinaria. Otro proceso verifica cuarentena, identidades, inventario y corte. Reescribe y relee ambos diarios cifrados y el local, elimina las evidencias caducadas y comprueba que una copia con corte 0 ya no tiene cobertura.
6. Reanudar el trabajador, completar la baja 2 y aceptar la 3 sin renumeración. Perder escritor, réplica, primer depósito, copia local y clave activa. Contrastar las posiciones 2 y 3 con los dos registros independientes y la evidencia de control. El verificador ordinario sigue exigiendo un historial desde cero salvo que reciba expresamente el límite confirmado.
7. Recuperar la clave y la segunda copia. Rechazar el diario desactualizado y otro con un hueco. Reaplicar las bajas 2 y 3 en aislamiento. Verificar que solo quedan la cuenta de control, su sesión, autorización Apple, pertenencia, grupo y tres artículos, sin esquema de captura.

## Repetición y resultados locales

Seguir la [preparación del laboratorio](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/` con Swift 6.4, Python 3.11 o posterior y las herramientas de PostgreSQL 18, incluidos `pg_basebackup` y `pg_verifybackup`, ejecutar como usuario normal

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py evidence-retention
```

En macOS arm64 con Swift 6.4.4 pasaron los nueve controles ordenados en PostgreSQL 18.6 y 18.7. En 18.6 pasaron también la restauración básica y los ensayos de transferencia del testigo, continuidad y recuperación de comprobantes, transferencia conjunta, confirmación interrumpida durante la promoción y pérdida doble.

Pasaron 286 pruebas Python sin omisiones. Swift informó de 228 pruebas en 14 suites con 17 omisiones condicionales. La prueba de retención se ejecutó por separado en ambas versiones. Persiste el [aviso de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571). Queda pendiente la [CI remota](../setup/ci.md#recovery-checks).

## Alcance y límites

- Se simulan las edades con datos y un instante de evaluación controlados. El reloj del equipo permanece intacto. La interrupción cubre el punto posterior a la confirmación SQL y a la comprobación de su réplica, antes de reescribir los diarios. Una caída en otra fase requiere conciliación aparte.
- Se verifica la retirada lógica de filas y archivos en un único equipo. Aún hay que verificar restos físicos de PostgreSQL, WAL, versiones ocultas, instantáneas y registros de proveedores frente al máximo aprobado de 30 días para copias y registros técnicos. Los 14 días son la ventana elegida para el laboratorio.
- El ensayo conserva el directorio de control y ambos registros independientes. No autoriza eliminar evidencias de una baja pendiente ni abrir tráfico en un destino restaurado. No instala tareas, migraciones ni servicios en Railway, producción o Sandbox.
