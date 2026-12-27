# Pérdida simultánea del escritor y de un registro independiente · #54-AL

27 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#97](https://github.com/JFrancoG/SmartShoppingList/pull/97) en `125d458`.

## Decisión de recuperación

El [ensayo de transferencia conjunta](issue-54-joint-handoff.md) conserva ambos registros. Aquí desaparece también uno de ellos tras una baja confirmada y antes de que el trabajador la procese. La [confirmación interrumpida](issue-54-pending-handoff.md) cubre otro supuesto que necesita su propia conciliación.

**Solo se permite reconstruir en aislamiento si la réplica contiene la transacción completa y coincide con el registro superviviente y con el punto de control anterior al incidente.** La autorización para aceptar nuevas bajas y ejecutar las pendientes llega después de validar los dos registros.

| Pérdida junto al escritor | Evidencia conservada | Reconstrucción en un clúster nuevo |
| --- | --- | --- |
| Testigo de bajas | El comprobante externo conserva origen, posición y huella. La réplica conserva la cuenta y la fecha originales | Verificar la huella contra el evento de la réplica. Copiar el cursor y los eventos mediante la ranura `loss_witness` |
| Registro de comprobantes | El testigo conserva el historial ordenado. La réplica conserva los comprobantes originales | Contrastar el historial con la réplica y la huella previa. Copiar la tabla de comprobantes mediante la ranura `loss_receipts` |

La huella de un comprobante por sí sola no identifica las cuentas que deben purgarse. Si falta la réplica, una ranura, el punto de control o la concordancia con el registro superviviente, detener el procedimiento. La indisponibilidad no justifica rebajar las confirmaciones ni inventar un registro a partir del otro.

## Secuencia y controles

El [coordinador](../../server/recovery/dual_loss.py) utiliza cuatro clústeres PostgreSQL desechables por caso. El [servicio y el trabajador Swift](../../server/Tests/SmartShoppingListServerTests/DeletionWitnessHandoff.swift) usan datos sintéticos y un doble local de Apple. El [ejecutor de CI](../../server/recovery/ci_rehearsals.py) exige ocho resultados por caso, primero la pérdida del testigo y después la del registro de comprobantes. Se rechazan resultados omitidos, duplicados o desordenados.

1. Preparar una copia cifrada en dos depósitos, una réplica física y dos suscriptores lógicos. Confirmar la primera baja con `remote_apply` en los tres destinos. Guardar fuera del escritor la huella del historial, la de la operación pendiente y las posiciones duraderas de ambos suscriptores.
2. Marcar la cuarentena. Lanzar las dos paradas inmediatas en paralelo, sin consultas ni recuperación entre ellas. Comprobar que ambos procesos han terminado, eliminar sus directorios y desactivar la suscripción superviviente. Exigir que la réplica conocida cubra las dos ranuras, la última posición del registro destruido y el avance actual del superviviente. Rechazar un comprobante ausente o un evento alterado antes de promover.
3. Promover en aislamiento, rotar las credenciales de los dos lectores y reconectar la suscripción superviviente. Con un solo registro, comprobar que el servicio rechaza otra baja antes de intercambiar credenciales con Apple y que el trabajador no obtiene la baja pendiente.
4. Crear un clúster con identidad distinta de los dos anteriores. Usar la ranura conservada del promovido, sin crear otra. Verificar los datos copiados y la identidad de la nueva suscripción. Con ambos registros ya conectados, comprobar que todavía se rechazan la restauración, las nuevas bajas y la adquisición del trabajo.
5. Inyectar una divergencia en el sustituto y exigir su rechazo. Bloquear por turno la aplicación en cada suscriptor, observar al escritor esperando en `SyncRep` y comprobar el avance tras soltar cada bloqueo. Rechazar una autorización con un emisor incorrecto. Verificar de nuevo las identidades y el historial antes de admitir los dos emisores y cerrar la cuarentena.
6. Aceptar una segunda baja una sola vez. Consultar ambas operaciones con sus identificadores y secretos originales. Contrastar el orden y las fechas con ambos registros.
7. Procesar la primera baja y comprobar dos revocaciones simuladas distintas. La segunda cuenta debe continuar pendiente y los dos historiales deben conservarse.
8. Destruir el promovido, retirar un depósito y la clave activa. Restaurar la copia anterior desde el otro depósito con la clave en custodia. Reaplicar las dos bajas y comprobar que solo quedan la cuenta de control, su sesión, autorización, grupo y tres artículos.

## Repetición

Seguir la [preparación local](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/`, como usuario normal, con PostgreSQL 18, `pg_basebackup`, `pg_verifybackup`, Python 3.11 o posterior y Swift 6.4, sin archivos de entorno de la aplicación, ejecutar

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py dual-loss
```

Para diagnosticar una sola variante se puede ejecutar `bash recovery/rehearse.sh --dual-witness` o `bash recovery/rehearse.sh --dual-receipts`. La CI exige las dos en laboratorios separados.

## Validación local

En macOS arm64 con Swift 6.4.4 pasaron los 16 controles en PostgreSQL 18.6 y 18.7. En 18.6 también pasaron los cinco ensayos relacionados de transferencia y recuperación del testigo (#54-AE y #54-AF), recuperación de comprobantes (#54-AI), transferencia conjunta (#54-AJ) y confirmación interrumpida durante la promoción (#54-AK).

Pasaron las 272 pruebas Python sin omisiones. La suite ordinaria de Swift informó de 227 pruebas en 14 suites con 16 omisiones condicionales. La prueba de pérdida doble se ejecutó por separado para cada registro en ambas versiones de PostgreSQL. Se verificaron la sintaxis de Bash, el workflow con `actionlint` y los enlaces locales. Persiste el [aviso conocido de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571). Queda pendiente la [CI remota](../setup/ci.md#recovery-checks).

## Límites

- Las paradas se solicitan concurrentemente dentro de un incidente. El sistema operativo puede finalizar un proceso antes que el otro. Todos los componentes comparten equipo y usan sockets Unix privados. No se simula la pérdida física del equipo completo ni una partición con el escritor aún vivo.
- Se conserva el directorio de control y la primera aceptación ya está acreditada antes del incidente. No se cubren la pérdida de ambos registros, una confirmación en curso, la pérdida de la réplica ni el retroceso simultáneo de todas las evidencias.
- Las fases se ejecutan en serie tras la caída. No se prueba otro fallo durante el cambio de identidad del sustituto, la autorización en PostgreSQL o la actualización de la marca en disco. La reposición de la réplica física, el tráfico general, la latencia entre proveedores y la custodia externa quedan fuera.
- Los controles se instalan en bases desechables. No se cambian el servicio desplegado, las migraciones, los clientes, Sandbox ni Railway.
