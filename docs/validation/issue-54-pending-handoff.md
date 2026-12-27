# Recuperación de una baja interrumpida durante una promoción · #54-AK

27 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#96](https://github.com/JFrancoG/SmartShoppingList/pull/96) en `a48a063`.

## Cuándo se puede continuar

La [#54-AH](issue-54-interrupted-deletion.md) termina en cuarentena al perder el escritor con un comprobante pendiente. La [#54-AJ](issue-54-joint-handoff.md) transfiere dos registros ya concordantes. En este ensayo el testigo ha recibido dos bajas y el registro de comprobantes solo ha aplicado la primera. El cliente de la segunda operación pierde la conexión mientras el escritor espera la confirmación síncrona.

**Se permite promover en aislamiento para recuperar el comprobante original.** La réplica debe contener ya la transacción completa y cubrir las dos posiciones de replicación. La llegada del comprobante mantiene la cuarentena hasta una conciliación explícita. Si falta la transacción, hay un hueco anterior o cambia la identidad de la operación, detener el procedimiento. Nunca fabricar el comprobante a partir del testigo ni repetir el intercambio con Apple para averiguar qué ocurrió.

| Momento | Evidencia necesaria | Decisión |
| --- | --- | --- |
| Antes de la caída | Primera baja completada. Segunda petición preparada con dos sesiones distintas | Conservar fuera del escritor una huella conjunta del identificador de operación, la cuenta y los hashes del secreto de consulta y de ambas sesiones |
| Durante la confirmación | El testigo tiene la segunda baja. El registro espera el bloqueo de la tabla. Una única conexión del servicio espera en `SyncRep` durante `COMMIT` | Destruir el origen y dejar constancia de la cuarentena. Detener la aplicación pendiente antes de liberar el bloqueo |
| Antes de promover | Origen ausente. Réplica identificada y al día. Ambas ranuras válidas. Primera baja y primer comprobante intactos. Segunda baja idéntica en la réplica y el testigo, con trabajo pendiente, dos sesiones revocadas y comprobante local válido | Promover sin abrir tráfico |
| Tras reconectar | Las suscripciones originales conservan su identidad. Avanza la posición duradera del registro y aparece el segundo comprobante | Mantener ocultas las señales de aceptación e impedir nuevas bajas, adquisición del trabajo y restauración |
| Conciliación | Coinciden origen, posición, cuenta, fecha, huellas, operación y sesiones. Ambos suscriptores demuestran aplicación síncrona | Autorizar los emisores comprobados y el trabajo concreto en la misma transacción de PostgreSQL. Registrar la conciliación y permitir el reintento de la consulta |

## Evidencia exigida

La [prueba Swift](../../server/Tests/SmartShoppingListServerTests/InterruptedDeletion.swift) usa el servicio y el trabajador de bajas con un doble local de Apple. El [coordinador](../../server/recovery/pending_handoff.py) maneja cuatro clústeres desechables en sockets Unix privados. El [ejecutor de CI](../../server/recovery/ci_rehearsals.py) requiere salida cero y nueve resultados en orden.

1. Preparar una copia cifrada anterior a ambas bajas, la réplica física y dos ranuras lógicas sincronizadas.
2. Contrastar la primera baja con los dos registros independientes. Completarla antes de interrumpir la segunda.
3. Perder el origen durante la espera. Desactivar la suscripción de comprobantes y, si sigue bloqueado, detener solo el proceso de aplicación que espera el bloqueo de esta prueba. Verificar que continúa faltando el segundo comprobante.
4. Comprobar la cobertura física, la primera confirmación y la identidad de la segunda operación antes de la promoción aislada.
5. Renovar las credenciales de los lectores y redirigir las suscripciones existentes. Exigir que el segundo comprobante llegue por replicación desde el promovido. Un proceso nuevo sigue rechazando la restauración. El filtro del ensayo retiene el resultado de la consulta privada y la señal de la segunda sesión. La cuenta sigue presente y no se ha revocado ningún token de Apple de la segunda baja.
6. Rechazar la autorización heredada, un comprobante ausente y una huella divergente. Los dos últimos fallos se inyectan en transacciones que se revierten.
7. Bloquear por turno la aplicación en cada suscriptor y verificar la espera del escritor y el avance posterior. Rechazar una huella de operación ajena y un emisor diferente. Revalidar y autorizar exclusivamente la operación original con los emisores verificados.
8. Consultar con el identificador y secreto originales. La segunda sesión recibe su señal sin conocer ese secreto. La repetición de la petición con la sesión revocada devuelve `invalid_session`. El trabajador completa la baja y no encuentra un segundo trabajo. Comprobar un intercambio y dos revocaciones simuladas distintas para esa cuenta.
9. Perder también el promovido, un depósito y la clave activa. Restaurar la copia inicial con la clave en custodia, reaplicar ambas bajas y comprobar que solo quedan la cuenta de control, su sesión, autorización, grupo y tres artículos.

## Repetición

Seguir la [preparación local](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/`, como usuario normal, con PostgreSQL 18, `pg_basebackup`, `pg_verifybackup`, Python 3.11 o posterior y Swift 6.4, sin archivos de entorno de la aplicación, ejecutar

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py pending-handoff
```

## Validación local

En macOS arm64 con Swift 6.4.4 pasaron los nueve controles en PostgreSQL 18.6 y 18.7. En 18.6 también pasaron los ensayos de continuidad de comprobantes, confirmación interrumpida, pérdida del registro y transferencia conjunta (#54-AG a #54-AJ). Las 262 pruebas Python pasaron sin omisiones. La suite ordinaria de Swift informó de 226 pruebas en 14 suites con 15 omisiones condicionales. La prueba nueva se ejecutó por separado en ambas versiones de PostgreSQL.

Se comprobaron la sintaxis de Bash, el workflow con `actionlint` y los enlaces locales. Persiste el [aviso conocido de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571). Queda pendiente la ejecución de la [CI remota](../setup/ci.md#recovery-checks).

## Límites

- El origen se destruye antes de promover. Se conservan la réplica, los dos suscriptores y el directorio de control. Solo falta el último comprobante. Una partición con dos servidores vivos o la pérdida de otra fuente requieren una decisión independiente.
- El laboratorio serializa las fases y mantiene aislado el servidor. La escritura de la marca de conciliación en disco es posterior a la transacción de autorización. Quedan fuera una nueva caída entre ambas, las solicitudes concurrentes y la apertura general del tráfico.
- Los filtros de respuesta y los controles SQL son exclusivos de la prueba. El corte afecta a la conexión entre el servicio y PostgreSQL. La prueba no valida HTTP en un dispositivo, Apple real, custodia externa ni la disponibilidad de un proveedor. No modifica la API, migraciones, clientes, Sandbox ni Railway.
