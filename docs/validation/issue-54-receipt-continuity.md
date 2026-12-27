# Continuidad entre la aceptación de una baja y su comprobante independiente · #54-AG

27 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#92](https://github.com/JFrancoG/SmartShoppingList/pull/92) en `7627121`.

## Qué cambia respecto a la recuperación del testigo

En [#54-AF](issue-54-witness-recovery.md) el laboratorio guardaba una huella externa después de que el servicio devolviera la aceptación y antes de provocar la caída. En este ensayo la transacción que acepta la baja también genera su comprobante. Se exige que dos suscriptores síncronos hayan aplicado los cambios antes de devolver el resultado al cliente. Es una propuesta para el laboratorio, pendiente de valorar en el alojamiento real. La [#54-AH](issue-54-interrupted-deletion.md) demuestra que, si se cancela la espera de replicación, puede llegar una aceptación local antes del comprobante externo. Este ensayo mantiene la espera hasta que el suscriptor vuelve a aplicar cambios.

| Proceso | Datos que conserva | Para qué sirve |
| --- | --- | --- |
| Escritor | Trabajo de baja, posición, cuenta, fecha y comprobante en la misma transacción | Impedir que una aceptación sin comprobante válido llegue a confirmarse |
| Testigo `loss_witness` | Origen, cursor, posiciones, cuentas y fechas originales | Identificar las bajas que deben reaplicarse a una copia anterior |
| Registro `loss_receipts` | Origen, posición y huella de cada evento | Contrastar el historial cuando el escritor ya no está disponible |

El comprobante externo es distinto del recibo privado de la API. El cliente sigue consultando su operación con el identificador y el secreto originales. El nuevo registro recibe únicamente la tabla de comprobantes. La huella vincula el origen, la posición, la cuenta y la fecha UTC con microsegundos. No se envían a ese registro el secreto de consulta, tokens de Apple ni el identificador de cuenta en claro. Tratar las huellas como información sensible.

El [control SQL](../../server/recovery/receipt_guard.sql) se instala después de la copia inicial. La transacción se revierte si falta el comprobante o si difiere del evento. El [controlador](../../server/recovery/receipt_continuity.py) utiliza `FIRST 2 (loss_witness, loss_receipts)` y `remote_apply` según el [modelo de replicación síncrona de PostgreSQL 18](https://www.postgresql.org/docs/18/warm-standby.html#SYNCHRONOUS-REPLICATION). La autorización queda vinculada a las dos conexiones. Al cambiar una conexión se comprueban de nuevo el proceso, la suscripción y el historial antes de aceptar otra baja.

## Repetición y criterios de aceptación

Seguir la [preparación local](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/`, como usuario normal, con PostgreSQL 18 en el PATH, el entorno Python activo y sin archivos de entorno de la aplicación, ejecutar

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py receipt-continuity
```

La [prueba Swift](../../server/Tests/SmartShoppingListServerTests/DeletionReceiptContinuity.swift) utiliza el servicio de bajas y simula Apple. El [ejecutor](../../server/recovery/ci_rehearsals.py) exige siete resultados en orden.

1. Preparar cuatro cuentas sintéticas y dos copias cifradas anteriores a las bajas. Borrar y alterar comprobantes dentro de sendas transacciones. Comprobar la reversión de los trabajos, el cursor y las dos tablas.
2. Bloquear la escritura en el registro de comprobantes. Observar la primera baja en el testigo, la espera del suscriptor por el bloqueo y la del escritor en `SyncRep`. El historial incompleto debe impedir la recuperación y el servicio todavía no debe haber devuelto la aceptación.
3. Detener de inmediato el registro con la escritura pendiente. Comprobar que el escritor sigue esperando. Reiniciar el mismo clúster, verificar la suscripción y contrastar el evento aplicado con el testigo.
4. Descartar la respuesta del servicio, consultar dos veces el recibo original y comprobar que el intento repetido no vuelve a intercambiar credenciales. Mientras siga vigente la autorización de la conexión anterior, la siguiente baja debe fallar antes del intercambio.
5. Renovar la autorización. Mantener dos solicitudes solapadas en el intercambio simulado y verificar sus resultados. Detener el escritor inmediatamente después, sin consultarlo ni guardar un comprobante final. Retirar el escritor, la clave activa y el primer depósito.
6. Rechazar por separado un último comprobante ausente, un hueco interior y una huella alterada. Verificar el origen esperado, la continuidad, las cuentas distintas y las huellas de todas las posiciones con los dos registros supervivientes. Las tres aceptaciones esperadas son una comprobación adicional del ensayo.
7. Recuperar la clave bajo custodia. Rechazar el diario antiguo y otro con huecos antes de aplicar el historial verificado. Solo deben sobrevivir la cuenta de control, su sesión, autorización, grupo, pertenencia y tres artículos.

## Resultado local

En macOS arm64, PostgreSQL 18.6 y 18.7 completaron las siete fases. El primer registro quedó pendiente con el testigo adelantado. Detener el receptor del comprobante mantuvo la espera. Al volver, el servicio completó la operación con un solo intercambio simulado y los dos reintentos de consulta dieron el mismo resultado. Después de las dos solicitudes concurrentes y la pérdida del escritor, los dos registros coincidieron en tres bajas. La restauración conservó únicamente la cuenta de control con sus tres artículos.

Pasaron las 227 pruebas Python y la suite ordinaria de Swift informó de 222 pruebas en 14 suites con once omisiones condicionales. La prueba Swift de continuidad se ejecutó en el ensayo dedicado. También pasaron la recuperación y transferencia del testigo, la conciliación de respuestas perdidas, la promoción, la protección de escrituras, la pérdida total y la monitorización. La compilación mantuvo el [aviso conocido de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571).

## Límites y decisión de reapertura

Si falta uno de los registros, el último corte es incierto o existe una divergencia, mantener la restauración en cuarentena. Una huella sin el historial no permite reconstruir la baja. No reducir el número de confirmaciones exigidas para que una petición termine. Si el cliente desconoce el resultado, consultar la operación antes de reintentar efectos externos como en [#54-Q](issue-54-uncertain-outcomes.md).

- El fallo durante la espera se inyecta en el registro de comprobantes. El escritor se pierde después de las respuestas de las dos solicitudes concurrentes. Quedan fuera la pérdida simultánea de varios clústeres, la cancelación de una confirmación en curso y la reversión coordinada de ambos registros a un mismo corte antiguo.
- La pérdida de respuesta se simula descartando el resultado del servicio. No se comprueba un corte de red en un dispositivo físico. Las peticiones se solapan y el servicio conserva su exclusión para la transacción final.
- Tres procesos PostgreSQL comparten un equipo y usan sockets Unix privados. Antes de plantear un despliegue habría que separar los dominios de fallo, verificar accesos y retención, y medir disponibilidad, latencia y coste del nuevo registro. La espera síncrona también puede afectar a otras escrituras. El [presupuesto de #54-X](issue-54-hosting-capacity.md) no incluye este proceso adicional como servidor independiente.
- El ensayo no cambia el servicio desplegado, las migraciones, Railway ni el comportamiento de los clientes instalados.
