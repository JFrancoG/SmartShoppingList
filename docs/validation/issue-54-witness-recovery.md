# Reinicio y pérdida del testigo independiente de bajas · #54-AF

27 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#91](https://github.com/JFrancoG/SmartShoppingList/pull/91) en `dd84db3`.

## Cuándo se puede recuperar el servicio

En [#54-AE](issue-54-witness-handoff.md) el testigo permanecía activo mientras cambiaba el escritor. Aquí el escritor original debe sobrevivir a los dos fallos del testigo. Durante cada interrupción se bloquea la aceptación de bajas. Un proceso conectado por sí solo no acredita continuidad.

| Situación | Condición para continuar |
| --- | --- |
| Reinicio con disco intacto | Mismo identificador del clúster y de la suscripción, arranque distinto y todas las bajas confirmadas. |
| Pérdida del clúster | Instancia anterior retirada, clúster nuevo, escritor de origen identificado, ranura lógica válida y libre, historial completo contrastado con el último comprobante externo. |
| Origen y testigo perdidos antes de reconstruir, ranura inválida, comprobante ausente o divergencia | Mantener el bloqueo y conservar las evidencias disponibles para conciliación. Una huella no permite reconstruir cuentas ni determinar por sí sola cuál fue la última baja. |

El [controlador](../../server/recovery/witness_recovery.py) registra en un directorio de control fuera de ambos clústeres una huella por cada corte confirmado. Compara el historial del suscriptor con el del escritor y las cuentas de los trabajos aceptados. Exige posiciones consecutivas desde la primera baja y cuentas distintas. La huella incluye el origen, las posiciones, las cuentas y las fechas originales expresadas en UTC con precisión de microsegundos. Cada nuevo corte debe conservar íntegro el anterior. Se rechazan tanto una fecha alterada como una cuenta sustituida con el mismo cursor.

## Repetición local

Seguir la [preparación del laboratorio](../../server/recovery/README.md#repetir-el-ensayo) con PostgreSQL 18, Swift 6.4 y el entorno Python de recuperación. Desde `server/`, como usuario normal y sin archivos locales de entorno, ejecutar

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py witness-recovery
```

La [prueba Swift](../../server/Tests/SmartShoppingListServerTests/DeletionWitnessRecovery.swift) usa el servicio de bajas y simula la respuesta de Apple. El [ejecutor de CI](../../server/recovery/ci_rehearsals.py) comprueba siete resultados en orden y rechaza omisiones y duplicados.

1. Preparar cuatro cuentas sintéticas con tres artículos cada una. Guardar la copia cifrada en dos depósitos antes de la primera aceptación. Comprobar la espera de confirmación síncrona.
2. Aceptar la primera baja, preparar la segunda y detener de inmediato el testigo. Rechazar la confirmación SQL directa y la aceptación del servicio antes del intercambio de credenciales.
3. Reiniciar PostgreSQL con el mismo directorio. Verificar que el monitor y la autorización previa siguen rechazando el nuevo arranque. Contrastar el historial y probar una escritura antes de autorizar y reintentar la segunda baja.
4. Guardar el segundo comprobante, detener el testigo y retirar su directorio completo. Volver a comprobar el bloqueo antes del intercambio para la tercera baja.
5. Rechazar el comprobante antiguo. Verificar el escritor con el segundo comprobante y crear un clúster vacío. Volver a copiar las dos tablas publicadas mediante [CREATE SUBSCRIPTION de PostgreSQL 18](https://www.postgresql.org/docs/18/sql-createsubscription.html) con `create_slot=false` y `copy_data=true`. La ranura original se conserva. Rotar la credencial de lectura y exigir que la nueva conexión aplique la prueba síncrona.
6. Reintentar la tercera petición, consultar los tres recibos y verificar las tres bajas en el testigo reconstruido. Cada petición debe completar exactamente un intercambio simulado contando los reintentos.
7. Perder el escritor, la clave activa y el primer depósito. Recuperar la clave bajo custodia. Rechazar el diario de la copia y otro con un hueco. Reaplicar las tres bajas a partir del testigo reconstruido y comprobar que permanecen solo la cuenta de control, su sesión, autorización, grupo, pertenencia y tres artículos.

En ambas recuperaciones se introduce una cuenta distinta en una transacción que se revierte. Se exige el rechazo de la huella alterada. La prueba síncrona interrumpe la suscripción, observa una actualización esperando en `SyncRep` y comprueba el avance duradero del suscriptor al reconectar. Después se vuelven a verificar las identidades y el historial, se actualizan las referencias de confianza y se comprueba el monitor antes de conceder una autorización vinculada a la conexión actual.

## Resultado local

En macOS arm64, PostgreSQL 18.6 y 18.7 completaron las siete fases. El primer intento descubrió que el mismo instante leído con dos zonas horarias producía huellas distintas. La regresión reproduce la diferencia entre UTC y UTC+1 y exige que un cambio real de un microsegundo siga alterando la huella.

Pasaron las 215 pruebas Python y la suite ordinaria de Swift informó de 221 pruebas en 14 suites con diez omisiones condicionales. La prueba Swift de recuperación del testigo se ejecutó por separado. También pasaron los ensayos de transferencia del testigo, pérdida total, monitorización, promoción, cobertura WAL, bloqueo de escrituras y rotación entre líneas temporales. La compilación conservó el [aviso conocido de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571).

## Límites operativos

- El ensayo controla el orden de las operaciones y registra cada comprobante antes de provocar el fallo. No cubre una caída entre el acuse al cliente y el registro de esa evidencia, ni solicitudes de baja concurrentes durante la recuperación. Si el último corte es incierto, el procedimiento debe detenerse.
- Los procesos y depósitos comparten equipo. La separación de directorios no acredita custodia externa ni resistencia a la pérdida de ese equipo. El testigo anterior se destruye en el laboratorio. En otro alojamiento habría que acreditar su aislamiento antes de admitir un sustituto.
- Se conserva la confirmación síncrona. Otras operaciones que escriban pueden quedar esperando mientras el testigo esté caído. El ensayo no mide tiempos de servicio, no recupera una ranura perdida y no sustituye las pruebas de [disponibilidad](issue-54-replica-availability.md), [retención](issue-54-monitoring-retention.md) o [archivo WAL](issue-54-wal-coverage.md).
- Los controles y las inyecciones de fallos se limitan a clústeres desechables en sockets Unix privados. No se modifican las migraciones, la aplicación desplegada ni Railway.
