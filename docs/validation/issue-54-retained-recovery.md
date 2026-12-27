# Reconstrucción de registros independientes tras la caducidad de bajas · #54-AN

27 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#99](https://github.com/JFrancoG/SmartShoppingList/pull/99) en `794e0d0`.

## Decisión de recuperación

Tras la [limpieza de #54-AM](issue-54-evidence-retention.md) ya no existe el evento 1. La copia conservada incorpora su purga. La baja 2 está aceptada y pendiente de procesamiento. **Una reconstrucción válida conserva la posición 2 y su fecha original sin recuperar la posición 1.** La primera fila que muestre el sustituto por sí sola no acredita qué se eliminó.

El [ensayo](../../server/recovery/retained_recovery.py) conoce el límite autorizado por el paso anterior (`floor_id = 1`) y la última posición confirmada (`last_id = 2`). Contrasta la prueba de #54-AM con el escritor, la réplica física y los dos registros. Antes de perder un registro guarda por separado una huella que incluye las fechas UTC con microsegundos y la última posición duradera de la suscripción. Los [verificadores existentes](../../server/recovery/witness_recovery.py) siguen exigiendo por defecto un historial desde cero.

| Pérdida completa | Evidencia previa a la reconstrucción | Sustitución |
| --- | --- | --- |
| [Testigo](issue-54-witness-recovery.md) | La huella independiente debe corresponder al origen, posición, cuenta y fecha del escritor y la réplica | Copiar el cursor y las aceptaciones vigentes por la ranura original `loss_witness`. Renovar la credencial y reconectar |
| [Registro de comprobantes](issue-54-receipt-recovery.md) | El testigo conserva los eventos fechados. Verificar los comprobantes originales del escritor y la réplica contra esos eventos | Copiar solo los comprobantes por `loss_receipts`. Usar un lector de recuperación sin autorización para admitir bajas, cambiar al lector ordinario con credencial nueva y desactivar el temporal |

## Secuencia y criterios de aceptación

1. Ejecutar dos veces la preparación de #54-AM en laboratorios separados. Verificar que la copia conservada cubre la baja 1, que los dos diarios cifrados se han limpiado y que al diario local solo le queda pendiente la 2.
2. Marcar la recuperación pendiente, detener inmediatamente un suscriptor y eliminar su directorio completo. Comprobar la identidad del superviviente y que la ranura original está inactiva, es válida y cubre la última posición duradera acreditada. Ante ausencia o retroceso de la ranura, detenerse.
3. Intentar tramitar la baja 2 y aceptar la 3 mediante el servicio Swift, primero con el registro ausente y después con el sustituto ya sincronizado pero pendiente de autorización. Deben fallar antes de revocar o intercambiar credenciales con Apple. La restauración ordinaria también debe rechazarse en ambas fases.
4. Reconstruir en un clúster nuevo, comprobar su identidad y ligar la verificación a la suscripción y las conexiones observadas. Inyectar fallos en transacciones reversibles. En ambos registros se prueba una fila adicional con la posición retirada y una renumeración. También se ensayan el retroceso del límite, una fecha alterada, un comprobante ausente y una huella divergente.
5. Bloquear por turno la aplicación de cambios en cada registro. Comprobar que la confirmación del escritor espera y que avanza la posición duradera al liberar el bloqueo. Mantener `remote_apply` con réplica física y ambos registros. Verificar el corte y las conexiones antes de renovar la autorización. Una confirmación solo local sigue prohibida.
6. Retirar las pruebas temporales de reconstrucción, terminar la baja 2 y aceptar la 3. Destruir escritor, réplica, primer depósito y clave activa. Contrastar ambos registros con el corte final, recuperar desde el segundo depósito y la clave en custodia, y reaplicar únicamente las posiciones 2 y 3. Verificar que solo quedan la cuenta de control y sus datos, incluidos sus tres artículos.

## Repetición

Seguir la [preparación local](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/`, con Swift 6.4, Python 3.11 o posterior y PostgreSQL 18, incluidos `pg_basebackup` y `pg_verifybackup`, ejecutar como usuario normal

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py retained-recovery
```

Para aislar un caso, ejecutar `bash recovery/rehearse.sh --retained-witness` o `bash recovery/rehearse.sh --retained-receipts`. La CI exige los dos grupos de 13 comprobaciones en ese orden. Repetir una sola variante, omitir una fase o ejecutar únicamente #54-AM debe fallar.

## Validación local

En macOS arm64 con Swift 6.4.4 pasaron los 26 controles en PostgreSQL 18.6 y 18.7. En 18.6 también pasaron los seis ensayos de regresión de recuperación del testigo (#54-AF), recuperación de comprobantes (#54-AI), transferencia conjunta (#54-AJ), confirmación interrumpida durante la promoción (#54-AK), pérdida doble (#54-AL) y caducidad de evidencias (#54-AM).

Pasaron las 297 pruebas Python sin omisiones, la comprobación de sintaxis de Bash, `actionlint`, la revisión de formato Swift y la verificación de enlaces locales. La suite ordinaria de Swift informó de 228 pruebas en 14 suites con 17 omisiones condicionales. El ensayo específico de retención se ejecutó por separado para cada pérdida en ambas versiones de PostgreSQL. Persiste el [aviso conocido de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571). Queda pendiente la [CI remota](../setup/ci.md#recovery-checks).

## Límites

- El incidente ocurre después de completar la limpieza. Sobreviven el escritor, la réplica, el directorio de control y un registro independiente durante la reconstrucción. La pérdida de los dos servidores ocurre después de recuperar la redundancia.
- Se conserva una ranura válida y se comprueba un límite conocido. Si falta la prueba de retirada, no se puede deducir el límite del sustituto ni dar por expirada una baja ausente. Quedan fuera una segunda caída durante la readmisión y la recuperación simultánea del escritor tras la caducidad.
- Datos sintéticos, edades simuladas, Apple simulado y clústeres desechables en sockets privados del mismo equipo. No acredita separación física, eliminación de restos en WAL o versiones del proveedor, ni disponibilidad en un alojamiento real. Sin cambios en la aplicación desplegada, Railway o Sandbox.
