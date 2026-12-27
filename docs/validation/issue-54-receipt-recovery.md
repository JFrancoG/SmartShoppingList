# Pérdida completa del registro de comprobantes · #54-AI

27 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#94](https://github.com/JFrancoG/SmartShoppingList/pull/94) en `717ee68`.

## Cuándo se puede reconstruir

Se pierde el suscriptor `loss_receipts`, incluido su directorio de datos, su identidad de clúster y sus credenciales locales. Sobreviven el escritor original, el testigo de bajas, la ranura de replicación lógica del escritor y una huella tomada fuera del registro antes de perderlo. La copia cifrada para la restauración final es anterior a las tres bajas.

El [coordinador](../../server/recovery/receipt_recovery.py) reconstruye el registro copiando los comprobantes originales del escritor. El testigo conserva los eventos que permiten contrastarlos. La huella independiente fija el origen, el orden, las cuentas y las fechas del último corte verificado. Recalcular los comprobantes a partir de un solo historial y darlo por bueno eliminaría esta comprobación independiente.

| Situación | Decisión del laboratorio |
| --- | --- |
| Falta el escritor original, el testigo, una huella previa o una ranura válida e inactiva | Detener la reconstrucción y mantener bloqueadas las bajas |
| Hay una confirmación incierta o existe una decisión de cuarentena de [#54-AH](issue-54-interrupted-deletion.md) | Conciliar primero. El ensayo parte de dos bajas acreditadas y no resuelve ese intervalo |
| El sustituto recibe datos pero su identidad, conexión o historial siguen pendientes de validación | Rechazar la siguiente baja antes del intercambio con Apple e impedir que el trabajador tome el trabajo |
| Coinciden los historiales, se ha probado la aplicación síncrona y la autorización corresponde a los mismos dos emisores | Admitir el sustituto para la siguiente baja y reanudar el trabajador en el laboratorio |

## Secuencia y pruebas

La [prueba Swift](../../server/Tests/SmartShoppingListServerTests/DeletionWitnessRecovery.swift) usa el servicio de bajas y el trabajador reales con un doble local de Apple. Prepara tres cuentas que se eliminarán y una cuenta de control con tres artículos. El [ejecutor](../../server/recovery/ci_rehearsals.py) requiere salida cero y siete resultados en orden.

1. Preparar la copia cifrada, el testigo y el registro como en [#54-AG](issue-54-receipt-continuity.md). Comprobar la reversión de la transacción si el comprobante falta o resulta incorrecto.
2. Acreditar dos bajas y guardar sus huellas sucesivas fuera del suscriptor. Detenerlo de inmediato y borrar su directorio. La aceptación directa, el inicio de la tercera baja y la adquisición del primer trabajo deben fallar. La cuenta sigue presente y se observan cero intercambios para la tercera baja y cero revocaciones para la primera.
3. Rechazar el corte antiguo y la ausencia de un comprobante en el escritor. Arrancar un clúster nuevo. Copiar solo la tabla de comprobantes con la ranura existente y cotejar cada fila con el testigo. Eliminar o alterar una fila del sustituto en transacciones reversibles y comprobar que la validación falla.
4. Cambiar la credencial de lectura y reconectar la suscripción. El acceso temporal de reconstrucción se prepara antes del incidente, queda fuera de la vista de admisión y se desactiva tras el cambio. Volver a probar los bloqueos del servicio y el trabajador aun con el sustituto conectado.
5. Bloquear la aplicación de una actualización que conserva el valor del segundo comprobante. Observar al suscriptor esperando el bloqueo y al escritor en `SyncRep`. Al liberarlo, exigir el avance de la posición de replicación del nuevo suscriptor. Comprobar que una autorización para un emisor diferente revierte. Volver a contrastar los registros antes de autorizar los procesos y conexiones verificados.
6. Aceptar la tercera baja una sola vez. Consultar las tres operaciones con sus identificadores y secretos originales. El trabajador procesa la primera cuenta con dos revocaciones simuladas distintas y conserva las otras dos hasta la recuperación. Perder el escritor, un depósito y la clave activa.
7. Verificar los tres comprobantes con el testigo y la huella final. Restaurar desde el depósito superviviente con la clave en custodia y reaplicar las tres bajas. Deben quedar únicamente la cuenta de control, su sesión, su autorización, su grupo y sus tres artículos.

## Repetición

Seguir la [preparación local](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/`, como usuario normal, con PostgreSQL 18, Swift 6.4 y el entorno Python activo, sin archivos de entorno de la aplicación, ejecutar

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py receipt-recovery
```

Para comprobar también los componentes compartidos, repetir los modos `witness-recovery`, `receipt-continuity` e `interrupted-deletion` con el mismo ejecutor.

## Validación local

En macOS arm64 con Swift 6.4.4 pasaron los siete controles con PostgreSQL 18.6 y 18.7. Pasaron 244 pruebas Python sin omisiones. La suite ordinaria de Swift informó de 224 pruebas en 14 suites con 13 omisiones condicionales. La prueba dedicada se ejecutó por separado en ambas versiones. Con PostgreSQL 18.6 pasaron también los ensayos de [recuperación del testigo](issue-54-witness-recovery.md), [continuidad de los comprobantes](issue-54-receipt-continuity.md) e [interrupción de la confirmación](issue-54-interrupted-deletion.md). Persiste el [aviso conocido de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571). Queda pendiente la [CI remota](../setup/ci.md#recovery-checks).

## Límites

- Es una pérdida secuencial. El escritor y el testigo permanecen disponibles durante toda la reconstrucción. Si se pierde otra fuente antes de verificar el sustituto, no se autoriza continuar. Quedan fuera las promociones y el retroceso simultáneo de los historiales y su huella.
- El laboratorio guarda las huellas y el acceso de reconstrucción en un directorio de control local. Los clústeres usan sockets Unix privados en un mismo equipo. No se acredita aislamiento físico, custodia externa, disponibilidad del proveedor ni recuperación de credenciales reales.
- La política permanece en `FIRST 2 (loss_witness, loss_receipts)` con `remote_apply`. Mientras falta el suscriptor, otras transacciones pueden esperar. El ensayo mide el rechazo de nuevas aceptaciones y del inicio de la purga, sin evaluar el tiempo máximo de espera de toda la API ni los trabajos ya iniciados.
- Los controles se instalan únicamente en bases desechables. No se cambian las migraciones, el servicio desplegado, los clientes, los datos de Sandbox ni Railway.
