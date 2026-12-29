# Reparto de capacidad para bajas y cancelaciones · #54-BG

29 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#119](https://github.com/JFrancoG/SmartShoppingList/pull/119) en `39e97d3`.

## Hipótesis

En la [CI de la #54-BF](https://github.com/JFrancoG/SmartShoppingList/issues/54#issuecomment-8186293190) se atendieron 14 de 40 solicitudes de cancelación sobre bajas ya aceptadas. De las 26 restantes, nueve encontraron la plaza ocupada, ocho la cola llena y nueve la ruta cerrada. Se ensaya si reservar espacio a cada clase de petición permite que las bajas y cancelaciones avancen sin desplazar a una lectura que ya estuviera esperando.

## Política del laboratorio

El [proxy privado](../../server/recovery/fair_admission.py) deja pasar una operación a la vez hacia Vapor y admite hasta tres en espera. Reserva una plaza para consultar el estado, otra para solicitar una baja y otra para cancelarla. El orden de llegada se determina al entrar en la sección protegida de la cola. Las solicitudes nuevas no pueden adelantar a las ya admitidas. La consulta de sesión conserva su vía independiente, limitada por Vapor. El servidor mantiene las dos conexiones de la [#54-BB](issue-54-bounded-admission.md).

- La espera en el proxy dura como máximo un segundo. Ninguna petición en cola ocupa una conexión de PostgreSQL. Un segundo aspirante a la misma plaza de espera recibe `503` con `Retry-After: 1`.
- El vencimiento de la autorización, un cambio de generación o la retirada del tráfico invalidan a quienes esperaban. Una reapertura posterior, incluso inmediata, no los reactiva. Vapor sigue comprobando la cobertura de cada operación.
- El proxy procesa los fallos del servidor antes de liberar la plaza. Si se pierde la respuesta, cierra la ruta y no reenvía la petición. La pérdida de transporte invalida la medición.
- La reserva distribuye oportunidades entre tipos de operación. No ofrece turnos por cuenta ni garantiza la aceptación cuando la ruta está cerrada. El límite de espera tampoco acota la duración del procesamiento posterior.

## Controles con efecto observable

Cada laboratorio tiene tres clústeres activos tras la promoción. Se interrumpe por separado el testigo y el registro de comprobantes. Se usan cuentas sintéticas y un proveedor de identidad simulado.

1. **Agotar la espera.** El coordinador bloquea mediante SQL la fila que necesita una consulta HTTP de estado y comprueba el bloqueo con `pg_blocking_pids`. La solicitud de baja y la cancelación deben vencer sin ser enviadas, con la ruta sana. Se verifica el desafío original sin consumir y la liberación de ambas plazas.
2. **Cancelar antes de enviar.** Tras otra lectura bloqueada se encolan una consulta de estado, una cancelación y el envío de la misma baja. Se rechazan tres excesos y se atiende una consulta de sesión. Al liberar la fila se exigen, en orden, `prepared`, `cancelled` y `409 deletion_in_progress`. La repetición de la cancelación y la consulta posterior siguen dando `cancelled`. PostgreSQL debe conservar el marcador de cancelación sin cuenta, aceptación, concesión al trabajador ni desafío. Las dos sesiones de la cuenta continúan activas.
3. **Perder un registro.** Se prepara una operación nueva. El coordinador reserva directamente la plaza activa del proxy para mantener en espera las dos peticiones HTTP mientras se desconecta el emisor. El sondeo debe retirar la ruta. Ninguna de las dos se reenvía. Se comprueba de nuevo el desafío y se exige verificar la nueva pareja de emisores antes de reabrir.
4. **Enviar antes de cancelar.** Detrás de una lectura bloqueada se encola la baja nueva y después su cancelación. La baja avanza una sola vez. Al bloquear su confirmación síncrona se retira la ruta y se rechaza la cancelación pendiente. Se comprueban la espera del único `COMMIT`, el bloqueo del trabajador y la ausencia de aceptación visible hasta la confirmación independiente. La conciliación final exige los dos comprobantes correctos, las cuatro sesiones, un único intercambio simulado por cuenta y seis restauraciones físicas por escenario. La operación cancelada anteriormente sigue cancelada.

## Comparación y reproducción

Desde `server/`, con el [entorno de recuperación](../../server/recovery/README.md#repetir-el-ensayo) preparado, ejecutar lo siguiente.

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py selective-admission
```

La [CI](../setup/ci.md#fair-deletion-admission--54-bg) mantiene el paso de siete minutos y los dos laboratorios de la #54-BF. Esta revisión aporta 82 marcas ordenadas, dos informes `SELECTIVE_ADMISSION` y dos `FAIR_ADMISSION`. La [#54-BH](issue-54-service-objectives.md) añade al mismo paso la comparación con tráfico de compras y eleva el total a 84 marcas y ocho informes. El [validador](../../server/recovery/mixed_reports.py) comprueba las capas de rechazo, los tiempos, los turnos ocupados y el destino de cada espera. Las [pruebas negativas](../../server/recovery/test_fair_admission.py) incluyen pérdida de respuesta, vencimiento, reapertura inmediata, sustitución de generación e informes incoherentes.

Con los dos registros disponibles se ejecuta primero la referencia selectiva y después la variante con cola en otro proxy, contra el mismo servidor. Cada ventana incluye 20 ráfagas con cuatro peticiones y 20 escrituras síncronas de fondo. Cada ráfaga consulta una sesión, dos estados y solicita cancelar una baja **ya aceptada**. Una respuesta correcta a esta última conserva la aceptación. Las bajas nuevas y las cancelaciones que sí cambian el estado se comprueban fuera de estas ventanas.

Los campos `waited`, `resumed`, `peak` y `max_wait_ms` corresponden solo a las ráfagas. La espera máxima se mide hasta la admisión de quienes lograron reanudar. Los campos `expiry_ms`, `cycle_ms` y `submission_wait_ms` corresponden a los controles de vencimiento, secuencia de cancelación y espera del envío nuevo. Los tiempos de fallo posteriores a la carga (`offline_ms`, `busy_ms`, `reopen_ms`) se conservan en el informe selectivo por compatibilidad y proceden de la fase común de recuperación con la cola activa.

## Mediciones locales

Se agrupan las dos ventanas por versión y política. Todas las cifras de peticiones son respuestas HTTP 200 salvo las dos últimas columnas.

| PostgreSQL | Política | Total / 160 | Sesión / 40 | Estado / 80 | Cancelación / 40 | 503 proxy | 503 Vapor |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 18.6 | Selectiva | 99 | 33 | 45 | 21 | 28 | 33 |
| 18.6 | Cola por operación | 102 | 30 | 42 | 30 | 58 | 0 |
| 18.7 | Selectiva | 108 | 36 | 59 | 13 | 16 | 36 |
| 18.7 | Cola por operación | 104 | 33 | 38 | 33 | 56 | 0 |

Los siguientes tiempos están en milisegundos. La cabecera de registro identifica el emisor cuya pérdida se provoca fuera de las ráfagas. La última columna mide la espera del envío que llega primero y termina confirmado.

| PostgreSQL | Registro | Reanudadas / en cola en ráfagas | Espera máxima reanudada | Vencimiento más lento | Ciclo de cancelación | Espera del envío nuevo |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 18.6 | Testigo | 22 / 24 | 21,37 | 1007,39 | 33,33 | 2,82 |
| 18.6 | Comprobantes | 20 / 22 | 18,24 | 1006,15 | 23,55 | 2,79 |
| 18.7 | Testigo | 19 / 24 | 15,59 | 1010,19 | 29,72 | 2,52 |
| 18.7 | Comprobantes | 19 / 22 | 12,36 | 1006,92 | 26,52 | 2,28 |

En las dos ejecuciones finales, la cola atendió más peticiones de cancelación (de 21 a 30 en 18.6 y de 13 a 33 en 18.7). A cambio se atendieron menos consultas de estado (de 45 a 42 y de 59 a 38). Todos los rechazos de la variante se produjeron en el proxy. El total de respuestas correctas subió en tres en 18.6 y bajó en cuatro en 18.7.

Las cifras varían entre repeticiones por la concurrencia y el momento de los sondeos. Estas muestras locales respaldan mantener la reserva como experimento. Para elegir una política de alojamiento habría que fijar el mínimo aceptable por operación y repetir la comparación con tráfico representativo y latencias entre servidores.

## Validación local

PostgreSQL 18.6 y 18.7 superaron cada uno las 82 comprobaciones con cuatro informes y 12 restauraciones físicas. En el árbol de trabajo y en la copia preparada con las revisiones fijadas de las #65 y #66 pasaron las 564 pruebas Python sin omisiones, incluidas las 15 nuevas de admisión por orden de llegada. En 18.6 también pasaron las regresiones de carga mixta (128 comprobaciones) y disponibilidad (64).

La suite local de Swift informó de 229 pruebas en 14 suites y 18 omisiones condicionales. Persiste la advertencia conocida de [JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571). Pasaron los validadores locales de contrato, diseño y reparto de ensayos, además de `actionlint`, sintaxis Bash y `git diff --check`. Queda pendiente la CI remota al publicar la rama. El ensayo no modifica el servidor distribuible, los clientes ni el alojamiento.
