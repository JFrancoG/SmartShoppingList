# Carga mixta y coste de comprobar la disponibilidad · #54-BD

29 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#116](https://github.com/JFrancoG/SmartShoppingList/pull/116) en `c983a42`.

## Decisión

La [#54-BC](issue-54-traffic-readiness.md) retiraba el tráfico cuando el escritor dejaba de estar disponible para las bajas. En una ráfaga, el propio sondeo podía rechazar una petición válida aunque el escritor y los dos registros estuvieran sanos. Este [ensayo](../../server/recovery/mixed_load.py) mide cuántas respuestas útiles llegan a los clientes, dónde se originan los rechazos y qué coste tiene obtener la señal.

| Política del proxy | Ruta abierta | Ruta cerrada |
| --- | --- | --- |
| Por petición (`request`) | Comprobar `/ready` antes de reenviar. Rechazar sin cola las peticiones que coincidan con otra comprobación. | Durante la carga, el supervisor vuelve a comprobar mientras siga cerrada. |
| Periódica (`periodic`) | Consultar la última muestra. El supervisor comprueba `/ready` independientemente del tráfico, con una pausa de 50 ms entre sondeos. | El supervisor sigue comprobando con la misma pausa. |

Ambas políticas conservan el [filtro del servidor de pruebas](../../server/Tests/SmartShoppingListServerTests/DeletionPromotionHTTP.swift) de dos conexiones y un único bucle NIO. El [proxy](../../server/recovery/readiness_proxy.py) exige dos señales favorables de la misma generación, obtenidas en menos de 500 ms y vigentes durante un segundo desde el inicio de la consulta. En modo periódico, servir una petición conserva la caducidad original. Una respuesta favorable en vuelo que precede a una retirada explícita no puede reabrir el tráfico. Un error 5xx de Vapor también cierra la ruta.

## Carga y mediciones

Se reconstruye el laboratorio para cada combinación de política y registro afectado. Primero se prueban ambas políticas con el testigo y luego con los comprobantes. Se conserva la promoción de réplica de la [#54-BA](issue-54-registry-load.md). La fase de carga se ejecuta **antes** de inyectar fallos, con ambos registros disponibles.

Cada una de las 20 rondas libera a cuatro clientes HTTP y al coordinador con una barrera común. El intervalo mínimo entre rondas es de 80 ms. La ventana incluye la pausa de la última ronda.

- Los clientes consultan una sesión, el comprobante aceptado y el preparado, e intentan cancelar la baja ya aceptada. Cada `200` debe coincidir con la sesión o el comprobante esperado. El único rechazo admisible es el `503` reintentable del contrato 0.6. Una respuesta perdida invalida el ensayo.
- El coordinador actualiza en una transacción el cursor del testigo y la huella del comprobante sin cambiar su valor lógico. Son escrituras PostgreSQL con `remote_apply`. Se verifica el avance de ambos orígenes, la igualdad de los historiales y que el desafío sigue intacto. Estas transacciones usan la conexión del coordinador, fuera de las dos de Vapor.
- Al acabar cada escritura y mientras queden respuestas por recibir se muestrea `pg_stat_activity` con pausas de 2 ms. El máximo observado recoge conexiones activas de `deletion_lab`. Puede omitir actividad breve y excluye las conexiones del coordinador.
- Se registran cantidad, mínimo, mediana, p95 y máximo en ms para sondeos, respuestas útiles, rechazos y escrituras. La tasa total incluye rechazos. La tasa útil cuenta solo los `200`. El número de solicitudes que no llegaron a Vapor se obtiene restando a 80 los reenvíos efectivos.

Cada `204` válido de `/ready` implica tres consultas SQL del filtro, dos de cobertura y una de confirmaciones pendientes. Multiplicar los éxitos por tres da un límite inferior de las consultas de disponibilidad. Un sondeo fallido puede terminar antes de acceder a PostgreSQL o después de consultar la base. El recuento excluye el SQL de negocio y el muestreo de actividad.

## Pérdida de cobertura

1. **Desconexión.** Una vez verificada la ausencia del emisor, ejecutar la siguiente comprobación por petición o arrancar el supervisor con la pausa completa de 50 ms. Medir hasta que la ruta queda cerrada. `/hello` debe seguir vivo. La reserva del trabajador permanece bloqueada con `P5401` hasta verificar la nueva pareja y sus historiales.
2. **Señal favorable anterior al fallo.** Repetir la desconexión y presentar una baja antes del siguiente sondeo, con la última muestra aún vigente. La política por petición debe pararla en el proxy. La periódica debe llegar a Vapor exactamente una vez y detenerse en su comprobación de cobertura. Ambas deben devolver `503` y preservar el desafío.
3. **Escritura en curso.** Frenar un suscriptor durante la aceptación. Verificar el avance del otro, el bloqueo de la aplicación de cambios y la espera en `SyncRep`. Volver a medir la retirada. Rechazar las operaciones nuevas sin repetir el envío pendiente. Al liberar la replicación se observa una aceptación local y un `503`. La reserva del trabajador sigue bloqueada con `P5403` hasta la confirmación independiente.
4. **Reapertura.** Solo tras confirmar la baja, el coordinador comprueba dos muestras nuevas, cuatro rechazos entre ambas y dos lecturas correctas. Se concilian los dos comprobantes y las cuatro sesiones. Cada cuenta debe registrar un único intercambio simulado y cada escenario completa seis restauraciones físicas.

Los plazos de retirada y reapertura son inferiores a un segundo. Las respuestas HTTP deben llegar en menos de cinco segundos. La retirada se mide desde la comprobación de un fallo ya verificado. La reapertura parte de la confirmación y usa dos consultas explícitas. Se excluyen el tiempo de reparación, la espera de un cliente real y la latencia entre máquinas.

## Reproducción

Desde `server/`, con el [entorno de recuperación](../../server/recovery/README.md) y un usuario sin privilegios, ejecutar lo siguiente.

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py mixed-load
```

Para diagnóstico se puede ejecutar `bash recovery/rehearse.sh --mixed-load`. La [CI](../setup/ci.md#mixed-load-and-readiness-cost--54-bd) exige 128 marcas ordenadas y cuatro informes agregados `MIXED_LOAD`. El [validador](../../server/recovery/mixed_reports.py) y las [pruebas negativas](../../server/recovery/test_mixed_load.py) comprueban orden, campos admitidos, recuentos, tasas, distribuciones y plazos. La CI permite variación de rendimiento entre ejecuciones sin imponer una política ganadora.

## Mediciones locales

Se usaron las pruebas fijadas de las #65 y #66. Cada fila es una ejecución con 80 solicitudes HTTP y 20 escrituras síncronas. La columna de registro identifica el fallo inyectado después de la carga. Los tiempos se expresan en milisegundos. La latencia de las respuestas correctas se muestra por separado para que los rechazos rápidos no reduzcan artificialmente el p95.

| PostgreSQL | Registro | Política | 200 | 503 proxy | 503 Vapor | 200/s | 200 p50 | 200 p95 | 200 máx. | 503 p95 |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 18.6 | Testigo | Petición | 20 | 60 | 0 | 11,26 | 9,12 | 11,16 | 11,20 | 1,45 |
| 18.6 | Testigo | Periódica | 29 | 40 | 11 | 16,49 | 9,22 | 27,84 | 39,51 | 2,53 |
| 18.6 | Comprobantes | Petición | 20 | 60 | 0 | 11,48 | 9,86 | 19,41 | 20,20 | 2,78 |
| 18.6 | Comprobantes | Periódica | 29 | 40 | 11 | 16,44 | 7,03 | 22,00 | 22,13 | 2,03 |
| 18.7 | Testigo | Petición | 20 | 60 | 0 | 11,49 | 9,46 | 11,89 | 13,23 | 1,54 |
| 18.7 | Testigo | Periódica | 29 | 40 | 11 | 16,15 | 14,83 | 38,99 | 40,36 | 6,16 |
| 18.7 | Comprobantes | Petición | 20 | 60 | 0 | 11,20 | 15,64 | 22,71 | 24,17 | 4,25 |
| 18.7 | Comprobantes | Periódica | 31 | 36 | 13 | 17,63 | 15,24 | 29,35 | 38,06 | 5,43 |

| PostgreSQL | Registro | Política | Sondeos 204/total | SQL mín. | Sondeo p95 | Escritura p95 | Pico activo | Retirada por pérdida | Retirada por espera | Reapertura |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 18.6 | Testigo | Petición | 20/20 | 60 | 3,84 | 1,65 | 1 | 1,49 | 0,75 | 25,02 |
| 18.6 | Testigo | Periódica | 22/29 | 66 | 10,23 | 3,02 | 2 | 59,38 | 55,50 | 18,56 |
| 18.6 | Comprobantes | Petición | 20/20 | 60 | 7,57 | 2,83 | 1 | 1,51 | 0,74 | 22,48 |
| 18.6 | Comprobantes | Periódica | 24/28 | 72 | 4,13 | 1,71 | 2 | 62,04 | 62,44 | 16,75 |
| 18.7 | Testigo | Petición | 20/20 | 60 | 4,47 | 1,80 | 1 | 1,81 | 0,62 | 21,43 |
| 18.7 | Testigo | Periódica | 23/27 | 69 | 11,70 | 4,74 | 2 | 62,39 | 60,73 | 19,23 |
| 18.7 | Comprobantes | Petición | 20/20 | 60 | 9,96 | 5,13 | 1 | 1,70 | 0,85 | 23,71 |
| 18.7 | Comprobantes | Periódica | 22/27 | 66 | 10,83 | 4,10 | 2 | 60,61 | 53,43 | 19,14 |

## Interpretación y límites

Sumando las cuatro ejecuciones por política, la comprobación por petición obtuvo **80 respuestas correctas de 320 (25 %)**. En cada ráfaga una solicitud obtuvo el bloqueo de la comprobación y el proxy rechazó las otras tres. El sondeo periódico obtuvo **118 de 320 (36,9 %)**. El proxy rechazó 156 y Vapor otras 46. La reserva de capacidad del servidor y el cierre de la ruta tras un error 5xx siguen limitando el tráfico incluso con los dos registros disponibles.

En total, la política periódica hizo 111 comprobaciones de disponibilidad y la política por petición hizo 80. Los mínimos de SQL fueron 273 y 240 consultas, respectivamente. El p95 de las respuestas correctas fue mayor con el sondeo periódico en los cuatro casos. La pausa programada de 50 ms forma parte del tiempo de retirada de esa política y explica buena parte de la diferencia. En la prueba entre sondeos, Vapor impidió que la última señal favorable se usara para aceptar una baja sin cobertura.

**Mantener ambas políticas en el laboratorio.** La [#54-BE](issue-54-selective-admission.md) distingue la falta de una plaza para una petición de la pérdida de cobertura del escritor. Antes de plantear su uso deben conservarse el bloqueo de nuevas bajas sin cobertura, la protección de las operaciones en curso y la confirmación independiente. Un rechazo por capacidad local podría afectar solo a esa petición si se demuestra que la cobertura sigue vigente.

Estas ráfagas sincronizadas fuerzan contención. Las cifras corresponden a un equipo compartido, sockets Unix, PostgreSQL local y datos sintéticos. No representan la distribución de uso de las listas de compra, latencias entre proveedores, coste económico ni capacidad máxima. El efecto de la carga de otros procesos y la planificación de los hilos impide atribuir diferencias a la versión de PostgreSQL. Quedan pendientes la medición entre máquinas, el tráfico representativo y la decisión sobre la política de disponibilidad.

## Verificación local

- PostgreSQL 18.6 y 18.7 superaron cada uno las 128 comprobaciones del ensayo, con cuatro informes y 24 restauraciones físicas por versión. En ambos entornos pasaron las 519 pruebas Python de recuperación sin omisiones.
- Con PostgreSQL 18.7 también pasaron las regresiones de la #54-BA y la #54-BC, con 64 comprobaciones cada una.
- La suite Swift con las pruebas fijadas de las #65 y #66 informó de 231 pruebas en 14 suites, con 20 omisiones condicionales. Persiste la advertencia conocida de [JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571).
- Pasaron los validadores de contrato, diseño y reparto de ensayos, `actionlint`, la comprobación de sintaxis Bash y `git diff --check`. La CI remota queda pendiente de publicación. El servidor distribuible, los clientes y el alojamiento permanecen sin cambios.
