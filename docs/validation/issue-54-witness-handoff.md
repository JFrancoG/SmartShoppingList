# Transferencia del testigo de bajas durante la promoción · #54-AE

27 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#90](https://github.com/JFrancoG/SmartShoppingList/pull/90) en `b0fc751`.

## Qué debe sobrevivir al cambio

En [#54-AB](issue-54-wal-promotion.md) la primera baja ya está en la copia física y el testigo se conecta después de la promoción. Aquí la copia cifrada de [#54-G](issue-54-independent-recovery.md) contiene las tres cuentas originales. El mismo proceso de PostgreSQL debe conservar la suscripción que recibe las dos bajas, una de cada escritor. El destino de recuperación solo puede conservar la tercera cuenta.

El [ensayo Swift](../../server/Tests/SmartShoppingListServerTests/DeletionWitnessHandoff.swift) usa el servicio de bajas y simula la respuesta de Apple. El [controlador](../../server/recovery/witness_handoff.py) prepara tres clústeres locales con sockets Unix privados. La publicación se limita a `local_history.cursor_state` y `local_history.acceptances`. El testigo conserva el identificador de origen, el cursor y las posiciones con el identificador de cuenta. El laboratorio mantiene en un directorio de control la identidad del testigo, el OID de la suscripción y huellas del historial para detectar sustituciones. Las huellas por sí solas no permiten reconstruir las bajas.

## Cómo repetirlo

Seguir la [preparación del laboratorio](../../server/recovery/README.md#repetir-el-ensayo) como usuario normal. Tener disponibles `pg_basebackup` y `pg_verifybackup` de PostgreSQL 18. Desde `server/` y sin archivos de entorno locales, ejecutar

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py witness-handoff
```

El [ejecutor de CI](../../server/recovery/ci_rehearsals.py) exige siete resultados en orden. Cada ejecución crea sus propios datos, claves y directorios temporales.

| Fase | Comprobación exigida |
| --- | --- |
| 1. Preparar | Actualizar el esquema de tres a doce migraciones, guardar la copia anterior a ambas bajas en dos depósitos y verificar la réplica física. Confirmar que el testigo y ambos servidores parten del mismo origen con cursor cero. |
| 2. Promover | Aceptar la primera baja. Comparar los tres historiales y rechazar la promoción con el origen vivo. Detener y retirar el origen, desactivar la suscripción, esperar el fin de la recepción y verificar el avance de la réplica antes de promoverla. |
| 3. Proteger el intervalo | Consultar el recibo anterior. Rechazar la segunda aceptación antes de intercambiar la prueba con Apple. Rechazar también la actualización directa al confirmar la transacción. Cambiar una cuenta en el testigo manteniendo la posición, comprobar el rechazo y deshacer esa inyección. |
| 4. Reconectar | Rotar la credencial de lectura y cambiar la conexión de la suscripción existente. Rechazar la autorización heredada y la confirmación solo local. Interrumpir de nuevo la suscripción, observar una transacción en `SyncRep` y comprobar que termina al volver el testigo. Exigir nueva autorización para la conexión nueva. |
| 5. Reintentar | Reutilizar la segunda petición y verificar un único intercambio simulado. Comprobar dos posiciones consecutivas, su orden, las dos cuentas aceptadas y la huella de la primera baja. |
| 6. Perder el destino | Retirar el escritor promovido, la primera copia, los archivos de trabajo y la clave activa. Recuperar la clave bajo custodia. Rechazar tanto el diario antiguo como uno al que le falta la primera baja. |
| 7. Restaurar | Aplicar el diario completo leído del testigo a la copia restante en un clúster nuevo. Comprobar que solo quedan la cuenta de control, su sesión, autorización de Apple, pertenencia, grupo y tres artículos. Verificar que la base restaurada carece del esquema del testigo. |

## Condiciones para volver a aceptar bajas

La [conmutación de la replicación lógica de PostgreSQL 18](https://www.postgresql.org/docs/18/logical-replication-failover.html) requiere comprobar la sincronización de la ranura antes de promover. El ensayo activa `failover` en la suscripción, configura `synchronized_standby_slots` en el origen y utiliza una ranura física, `hot_standby_feedback` y `sync_replication_slots` en la réplica. Exige una ranura lógica sincronizada, persistente y válida. El WAL reproducido debe cubrir la posición confirmada de la ranura, el progreso duradero del suscriptor y todo el WAL recibido al retirar el origen.

El origen espera a la réplica y al testigo mediante `FIRST 2` y `remote_apply`. Antes de aceptar la primera baja se interrumpe la suscripción y se comprueba que una escritura de prueba queda en `SyncRep` incluso con la réplica física conectada. Tras promover, se cambia la conexión con `ALTER SUBSCRIPTION`. Se conservan el OID, la publicación, la ranura lógica y las dos relaciones listas. Se compara el historial completo antes de autorizar al nuevo escritor. El [control SQL](../../server/recovery/witness_guard.sql) vincula la autorización al arranque del escritor, al proceso emisor, a su hora de conexión y a la política síncrona. Se comprueba al reclamar el desafío y de nuevo al confirmar la baja. El error `P5401` identifica el bloqueo en este laboratorio.

Si cambia el testigo, falta una posición, hay un desfase de reproducción o se pierde la autorización, detener el cambio y conservar las copias y el historial para conciliación. No reiniciar el cursor ni crear una suscripción vacía para reabrir las bajas.

## Resultado local

En macOS arm64 se completaron las siete fases con PostgreSQL 18.6 y 18.7. En ambos casos se conservó el primer recibo, se registraron dos bajas y solo se recuperó la cuenta de control con sus tres artículos. El intercambio simulado para la segunda baja se ejecutó cero veces durante el bloqueo y una al reintentar.

Pasaron las 202 pruebas Python. La suite ordinaria de Swift informó de 220 pruebas en 14 suites, con nueve omisiones condicionales. El ensayo dedicado ejecutó la prueba Swift de transferencia por separado. También pasaron los ensayos locales de pérdida total, pérdida del origen, promoción con archivo WAL, rotación entre líneas temporales, protección de escrituras y cobertura WAL.

## Alcance

Solo se ensaya una promoción con retirada definitiva del origen. Después de la promoción, el escritor espera únicamente al testigo. La reconstrucción de una segunda réplica física y la continuidad del archivo WAL se ensayan por separado. El bloqueo probado afecta a la aceptación de bajas. Una caída tras la última comprobación puede dejar al cliente esperando confirmación y requiere consultar el recibo antes de reintentar.

El testigo, los depósitos y la custodia comparten equipo. Quedan fuera el reinicio o pérdida del propio testigo, las particiones con dos servidores vivos, las promociones sucesivas y las garantías de disponibilidad de un proveedor. Los controles se instalan solo en la base desechable. El ensayo no cambia las migraciones, el servicio desplegado ni Railway.
