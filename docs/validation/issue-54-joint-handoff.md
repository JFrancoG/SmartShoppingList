# Continuidad del testigo y los comprobantes durante una promoción · #54-AJ

27 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#95](https://github.com/JFrancoG/SmartShoppingList/pull/95) en `750cdf2`.

## Decisión de apertura

Una baja se acepta en el origen y otra tras promover la réplica física. Los dos suscriptores conservan sus clústeres y suscripciones originales. El testigo guarda el historial necesario para reaplicar las bajas. El registro independiente guarda la posición, el origen y la huella de cada evento. La promoción solo puede continuar si la réplica cubre el último punto duradero de cada uno y ambos registros concuerdan con la baja anterior al cambio.

La [#54-AE](issue-54-witness-handoff.md) transfiere el testigo por separado. La [#54-AI](issue-54-receipt-recovery.md) reconstruye el registro si el escritor sobrevive. Aquí se pierde el escritor y se mantienen las dos suscripciones sin volver a copiar las tablas. La [#54-AH](issue-54-interrupted-deletion.md) sigue siendo relevante si el resultado de una baja es incierto. Una cuarentena pendiente impide la readmisión automática.

| Momento | Condición comprobada | Decisión |
| --- | --- | --- |
| Antes de perder el origen | Réplica física y dos suscriptores síncronos. La primera baja figura en el escritor, la réplica, el testigo y el registro | Conservar una huella externa y comprobar las dos ranuras de replicación lógica |
| Tras destruir el origen | La réplica fijada ha aplicado todo lo recibido. Cubre las dos ranuras y las dos posiciones duraderas. El historial conserva origen, cuenta, orden y fecha | Promover solo con todas las comprobaciones favorables |
| Con ninguno, uno solo o ambos suscriptores conectados sin verificar | Falta una autorización válida del escritor promovido | Rechazar la siguiente baja antes del intercambio con Apple e impedir que el trabajador adquiera la primera |
| Con ambas suscripciones verificadas | Se acredita la aplicación síncrona de cada una y se vincula la autorización a los dos procesos emisores y sus instantes de conexión | Aceptar la siguiente baja y reanudar el trabajador. Una reconexión invalida el permiso |
| Tras perder el promovido | El testigo, los comprobantes y la huella final acreditan los dos eventos | Restaurar en aislamiento la copia inicial y reaplicar las dos bajas |

## Cómo se comprueba

La [prueba Swift](../../server/Tests/SmartShoppingListServerTests/DeletionWitnessHandoff.swift) utiliza el servicio y el trabajador de bajas con un doble local de Apple. El [coordinador](../../server/recovery/joint_handoff.py) usa cuatro clústeres PostgreSQL desechables con sockets Unix privados. La copia cifrada se toma antes de las bajas. Las comprobaciones de identidad incluyen el clúster, el arranque, el identificador de cada suscripción, sus publicaciones y sus tablas.

El [ejecutor de CI](../../server/recovery/ci_rehearsals.py) requiere ocho resultados en orden y salida cero.

1. Preparar la réplica con copia física verificada y sincronización de ranuras. Exigir `remote_apply` y `FIRST 3 (handoff_replica, loss_witness, loss_receipts)` para la primera aceptación.
2. Rechazar la promoción con el origen vivo. Comparar el historial y la cobertura antes y después de destruirlo. Comprobar por separado la posición confirmada de cada ranura y el avance duradero registrado en su suscriptor. Una ranura sincronizada puede ir por detrás del suscriptor.
3. Promover y cambiar las credenciales de los dos lectores. Redirigir las suscripciones existentes mediante `ALTER SUBSCRIPTION`. Probar los cuatro estados de conexión de la tabla. El permiso copiado del origen no habilita ninguna operación de baja.
4. Inyectar cambios reversibles en el testigo y el registro. Rechazar una cuenta alterada, un comprobante ausente y una huella divergente.
5. Con `FIRST 2 (loss_witness, loss_receipts)`, bloquear por turnos la aplicación de una actualización que conserva los valores de cada registro. Observar al suscriptor bloqueado y al escritor en `SyncRep`. Exigir avance del suscriptor tras liberar el bloqueo. Reconectar por separado cada uno, rechazar la autorización anterior y verificar otra vez ambos caminos antes de renovar el permiso. Rechazar también una confirmación degradada a local.
6. Aceptar la segunda baja una sola vez. Consultar las dos operaciones con sus identificadores y secretos originales y verificar el orden, la cuenta y la fecha de cada evento contra los comprobantes.
7. Ejecutar el trabajador sobre la primera baja. Verificar el estado completado, las dos revocaciones simuladas distintas, la permanencia de la segunda cuenta pendiente y la conservación del historial.
8. Destruir el escritor promovido, retirar un depósito y la clave activa. Contrastar ambos registros con la huella final. Restaurar desde el depósito superviviente con la clave en custodia. Solo pueden quedar la cuenta de control, su sesión, su autorización, su grupo y sus tres artículos.

## Repetición

Seguir la [preparación local](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/`, como usuario normal, con Swift 6.4, Python 3.11 o posterior y PostgreSQL 18 en el PATH, incluidos `pg_basebackup` y `pg_verifybackup`, sin archivos de entorno de la aplicación, ejecutar

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py joint-handoff
```

Para comprobar los componentes compartidos, repetir con `witness-handoff`, `witness-recovery`, `receipt-continuity`, `interrupted-deletion` y `receipt-recovery`.

## Validación local

En macOS arm64 con Swift 6.4.4 pasaron los ocho controles con PostgreSQL 18.6 y 18.7. Con PostgreSQL 18.6 pasaron también los cinco ensayos relacionados, de #54-AE a #54-AI. Se completaron 253 pruebas Python sin omisiones. La suite ordinaria de Swift informó de 225 pruebas en 14 suites con 14 omisiones condicionales. La prueba dedicada se ejecutó por separado en ambas versiones de PostgreSQL. Persiste el [aviso conocido de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571). Queda pendiente la [CI remota](../setup/ci.md#recovery-checks).

## Límites

- El origen se elimina antes de promover. El ensayo no mide una partición con dos servidores vivos ni la pérdida simultánea de un suscriptor. Se conserva el directorio de control y solo se realiza una promoción.
- El laboratorio permite preparar la petición y configurar los lectores mientras el destino permanece aislado. Los controles comprobados cubren la aceptación y la adquisición inicial del trabajo. No autorizan abrir el tráfico general, ni prueban las tareas ya iniciadas o una cancelación durante la confirmación.
- Los procesos, las copias y la custodia comparten equipo. Quedan fuera las latencias entre proveedores, la disponibilidad global, la reposición de la réplica física y la continuidad simultánea del archivado WAL.
- Todos los datos son sintéticos. Los controles se instalan en bases desechables. No se modifican las migraciones, el servicio desplegado, los clientes, Sandbox ni Railway.
