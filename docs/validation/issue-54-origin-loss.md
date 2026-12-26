# Smart List · Recuperación sin corte final · #54-N

26 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#73](https://github.com/JFrancoG/SmartShoppingList/pull/73) en `5b6bc24`.

## Qué se recupera

El último artículo confirmado por la API debe sobrevivir a la desaparición del origen. Al repetir la misma operación, el cliente debe recibir el mismo HTTP 201 y los mismos bytes, con una sola alta. Otra escritura que estaba dentro de una transacción abierta debe desaparecer. El ensayo comprueba también las sesiones, los permisos y las bajas que cambiaron desde la copia inicial.

La [recuperación integral](issue-54-integrated-recovery.md) y el [cambio de servidor](issue-54-single-writer.md) cuentan con un origen disponible para cerrar la escritura. Aquí una réplica física síncrona recibe los cambios mientras Vapor sigue activo. Tras el último 201 se destruye el origen de prueba sin consultar su base, exportar cambios ni pedir un corte final. El recibo guardado por el cliente sirve solo para comparar resultados.

## Repetir el ensayo

Desde `server/`, como usuario normal, preparar el entorno de los [ensayos locales](../../server/recovery/README.md#repetir-el-ensayo). Incluir `pg_basebackup`, `pg_verifybackup` y `pg_waldump` de PostgreSQL 18 en `PATH`.

```bash
swift build --build-tests --force-resolved-versions --jobs 3
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py origin-loss
```

Para ver el recorrido directamente se puede ejecutar `./recovery/rehearse.sh --origin-loss`. El [coordinador de CI](../../server/recovery/ci_rehearsals.py) exige salida cero y estas dos líneas en orden, una sola vez cada una.

```text
PASS origin loss, synchronous replay, destroyed primary and verified standby
PASS origin loss, committed changes, idempotent retry and verified restart
```

## Secuencia y motivos de bloqueo

1. [Swift](../../server/Tests/SmartShoppingListServerTests/IntegratedRecovery.swift) crea cuentas sintéticas con tres migraciones. El [coordinador PostgreSQL](../../server/recovery/origin_loss.py) verifica la copia física inicial, arranca la réplica con otro socket Unix y exige un solo emisor conectado a la réplica prevista en estado síncrono con `synchronous_commit=remote_apply`.
2. El laboratorio pausa la aplicación del registro de cambios (WAL). Comprueba que la réplica ya ha recibido más de lo que ha aplicado, que todavía no ve el cambio de control y que el escritor espera en `SyncRep`. Solo después de reanudar la aplicación acepta la confirmación y comprueba el valor en la réplica.
3. El servidor migra de 3 a 12, transfiere la administración, cierra una sesión y tramita dos bajas. Una queda completada y otra conserva dos tokens para reintentar la revocación simulada. Una conexión deja abierto un cambio en el valor de control. Otra añade «Arroz» mediante la API con contrato 0.6.
4. Tras recibir el 201, el cliente guarda la respuesta en el directorio privado. Si falta el recibo o ha cambiado la identidad local del proceso de origen, se cancela la inyección del fallo. El coordinador ejecuta `pg_ctl stop -m immediate` y solo elimina el directorio del origen temporal si desaparece su archivo de PID.
5. Se bloquea la promoción si aún existe el origen, cambia la identidad de la réplica, sigue activo el receptor, la reproducción está pausada o queda WAL recibido por aplicar. Se comprueban las migraciones, las sesiones, la administración y las dos bajas. Deben quedar cuatro artículos, el recibo correspondiente a «Arroz» y el valor de control anterior a la transacción abierta. Un recibo falso debe rechazarse.
6. La promoción ocurre en aislamiento. Se desactiva la cuenta de replicación, se retiran la conexión al origen y su fichero de contraseña y se comprueba que se conserva el inventario de las tablas públicas. Vapor exige actualizar el contrato antiguo (426), admite la sesión válida (200), deniega la administración al anterior responsable (403) y rechaza las sesiones cerradas o eliminadas (401).
7. Se repite la petición con el mismo identificador de operación antes y después de reiniciar PostgreSQL y volver a arrancar Vapor. El proceso de PostgreSQL debe ser nuevo y pertenecer al mismo clúster. La respuesta y el inventario deben permanecer idénticos. Sin las dos marcas internas de finalización falla el ensayo, incluso si el filtro Swift no ejecuta la prueba.

## Evidencia local y límites

En macOS con Swift 6.4.4 y PostgreSQL 18.7 pasaron las 50 pruebas Python y el ensayo con los dos marcadores. También pasaron los recorridos integrales desde 3 y 8, capacidad pequeña, cambio de servidor, conciliación y pérdida total. La ejecución remota de [CI](../setup/ci.md#recovery-checks) queda pendiente.

Los dos clústeres comparten máquina, usan sockets Unix privados y datos ficticios. La copia física temporal carece de cifrado propio y se elimina al salir. No se contacta con Apple ni con Railway. La réplica puede propagar borrados o corrupción y una caída del equipo puede perder ambos clústeres. Se mantienen las [copias cifradas independientes, la custodia de claves y el testigo de bajas](issue-54-independent-recovery.md).

## Antes de abrir un destino real

- Exigir una prueba independiente de que el origen ya no puede escribir, incluso si vuelve a arrancar. Una falta de conectividad puede ser una partición de red. Ante la duda mantener el destino aislado.
- Validar con el proveedor dos dominios de fallo, cifrado, custodia, restauración y la política síncrona efectiva de todos los escritores, incluidas posibles excepciones por sesión. Medir latencia, coste, espacio para WAL, alertas y tiempos de recuperación. La caída de la réplica puede bloquear confirmaciones.
- Conciliar operaciones cuya respuesta se perdió y efectos externos pendientes, incluida la revocación de Apple. El ensayo conserva ese reintento sin ejecutarlo en el destino. Restablecer redundancia y verificar el escritor único antes de autorizar tráfico.

Este resultado local no establece objetivos de pérdida de datos o tiempo de recuperación ni activa una conmutación automática.
