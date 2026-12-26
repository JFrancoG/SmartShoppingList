# Smart List · Respuestas perdidas y efectos externos pendientes · #54-Q

26 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#76](https://github.com/JFrancoG/SmartShoppingList/pull/76) en `adc0c65`.

## Decidir qué repetir

Tras [reconstruir la redundancia](issue-54-redundancy.md), el escritor y su réplica pueden coincidir aunque el cliente desconozca el resultado de una operación o falte la confirmación de Apple. El ensayo conserva la intención original, reinicia PostgreSQL y comprueba cada efecto con su propio comprobante.

| Operación incierta | Evidencia y actuación | Cuándo detenerse |
|---|---|---|
| Alta de artículos | Repetir el mismo usuario, grupo, identificador y contenido. Si se confirmó, exigir el mismo HTTP 201 y cuerpo del recibo. Si se revirtió, admitir una única alta. | Un contenido distinto con la misma clave debe dar HTTP 409 y `idempotency_key_reused`. Sin la intención original o fuera de la cobertura del recibo, revisar antes de crear otra operación. |
| Baja con revocación pendiente | Consultar la operación con su secreto. En `data_deleted` la purga ya terminó. Dejar que el trabajador reintente solo la credencial pendiente cuando le corresponda. | No repetir la baja ni dar por confirmada la revocación mientras falte respuesta. Si requiere intervención, mantener el caso abierto. |
| Recuperación de suscripción | Mantener la reserva de la cadena para la misma cuenta. Reintentar con su prueba válida, verificar el estado comercial y el titular, y volver a procesar la notificación diferida. | Bloquear a otro titular. Si falta la prueba o hay [cuarentena](../architecture/account-deletion.md#reserva-comercial-y-respuesta-externa-incierta), detener la reasignación. La cuarentena exige revisión operativa. |

## Repetir el ensayo

Desde `server/`, como usuario normal, preparar los [requisitos del laboratorio](../../server/recovery/README.md#repetir-el-ensayo). Incluir `pg_basebackup`, `pg_verifybackup` y `pg_waldump` de PostgreSQL 18 en `PATH`.

```bash
swift build --build-tests --force-resolved-versions --jobs 3
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py outcomes
```

Para diagnóstico local, `./recovery/rehearse.sh --outcomes` muestra el detalle del ensayo. El coordinador de CI exige salida correcta y siete marcas en orden sin duplicados. Las dos primeras acreditan la partición, las dos siguientes la reconstrucción y la caída del escritor, y las tres últimas el estado pendiente tras reiniciar, la conciliación y la repetición estable.

## Qué se comprueba

1. El [escenario Swift](../../server/Tests/SmartShoppingListServerTests/UncertainOutcomes.swift) usa la ruta de lotes del contrato 0.6 sobre el escritor promovido. El laboratorio verifica HTTP 201 para «Sal» y provoca HTTP 503 para «Pimienta» mediante una restricción temporal. El cliente descarta ambas respuestas. Solo «Sal» tiene recibo antes de reintentar.
2. El trabajador real retoma la segunda baja de la partición. El doble de Apple aplica dos revocaciones y pierde una respuesta. Queda una credencial pendiente, sin confirmación global ni reintento anticipado. A continuación, el doble de App Store aplica el cambio de `appAccountToken` y pierde su respuesta. La reserva persiste con `has_uncertain_update`, sin petición en vuelo, sin acceso Premium y con las dos transacciones desvinculadas.
3. El [coordinador](../../server/recovery/outcomes.py) comprueba el aislamiento del origen y la réplica síncrona de solo lectura. Compara las huellas de todas las tablas públicas en ambas bases antes y después de reiniciar el escritor. Exige el mismo clúster, un proceso nuevo y la misma réplica. Un cambio inesperado impide continuar.
4. Una instancia nueva de Vapor reintenta ambas altas con los identificadores originales y comprueba el rechazo del contenido distinto. Se conservan «Arroz» y «Avena» de #54-P. Al final hay siete artículos, cuatro recibos de alta y dos bajas completadas. Se adelanta únicamente el vencimiento del trabajo sintético para confirmar la revocación pendiente. El doble registra tres llamadas para dos credenciales y la base queda sin credenciales de baja.
5. Se rechaza al competidor con `transaction_already_bound`. Durante la reserva, la notificación devuelve `subscription_unavailable` (503) sin registrar recepción ni conceder Premium. El titular completa la recuperación con la misma prueba y la repite sin otra actualización externa. Las dos llamadas de asignación corresponden al mismo titular. El indicador de incertidumbre conserva el antecedente aun con el trabajo completado.
6. Tras completar la reserva se procesa la notificación. Con otra instancia de Vapor se repiten las altas, se consulta la baja, se comprueba que el trabajador carece de tareas y se entrega de nuevo la misma notificación. Deben mantenerse una sola recepción, un solo titular y un solo acceso Premium. Los contadores externos y las huellas de ambas bases deben permanecer iguales.

## Evidencia local

En macOS arm64 con Swift 6.4.4 y PostgreSQL 18.7, dos ejecuciones consecutivas del coordinador completaron las siete marcas. Pasaron 67 pruebas Python sin omisiones. La suite ordinaria de Swift registró 215 pruebas en 14 suites con cuatro omisiones previstas. Pasaron por separado los ensayos de redundancia, partición, pérdida del origen, cambio planificado, recuperación integral desde tres y ocho migraciones y capacidad pequeña. La [CI remota](../setup/ci.md#recovery-checks) queda pendiente.

## Límites

Los tres clústeres son locales y desechables, con sockets Unix privados. PostgreSQL se reinicia de verdad. Las respuestas HTTP se descartan en memoria y el proceso de prueba conserva las intenciones, los comprobantes y los dobles de proveedor. Se recrea Vapor. El fallo no reproduce la pérdida del dispositivo ni una interrupción de red real con Apple.

La etiqueta `Production` pertenece a datos ficticios. El ensayo no usa Railway, App Store, Sandbox ni credenciales reales. Repetir una llamada puede ser necesario. La prueba acota los efectos observados a estas operaciones y a estos dobles. Quedan fuera la entrega real de notificaciones, la atestación en dispositivo, los procedimientos de revisión manual y la autorización para reabrir tráfico.
