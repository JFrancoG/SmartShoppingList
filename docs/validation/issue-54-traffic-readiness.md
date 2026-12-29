# Disponibilidad efectiva y retirada de tráfico de bajas · #54-BC

29 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#115](https://github.com/JFrancoG/SmartShoppingList/pull/115) en `20d802b`.

## Qué decide cada señal

El [contenedor](../../server/Dockerfile) comprueba `/hello`. Durante una espera de replicación síncrona, el proceso puede seguir contestando a esa petición y a una consulta de sesión gracias a la capacidad reservada de la [#54-BB](issue-54-bounded-admission.md). La plaza que necesita una nueva baja puede seguir ocupada.

El [servidor promovido del laboratorio](../../server/Tests/SmartShoppingListServerTests/DeletionPromotionHTTP.swift) reproduce la respuesta estática de `/hello` y añade una consulta privada `GET /ready`. Esta devuelve `204` y un identificador opaco cuando las dos plazas están libres, no hay una consulta esperando, la pareja de emisores conserva su autorización y cada aceptación local tiene confirmación asociada al trabajo y a la cuenta. Comprueba la generación antes y después de consultar las confirmaciones y descarta la muestra si admitió una operación general entre tanto.

| Situación | Decisión del [proxy local](../../server/recovery/readiness_proxy.py) |
| --- | --- |
| Arranque, última muestra caducada o cambio de generación | Mantener la ruta cerrada hasta obtener dos muestras consecutivas de la misma generación. |
| Ruta abierta | Comprobar de nuevo antes de reenviar cada petición. Cada muestra debe tardar menos de 500 ms y caduca un segundo después de iniciarse. |
| Señal ausente, errónea o tardía | Retirar el tráfico. Solo el coordinador puede iniciar la reapertura. Una petición que coincida con otra comprobación se rechaza sin hacer cola. |
| Petición ya enviada | Dejar que termine. Si se pierde la respuesta, retirar la ruta y conservar el comprobante original para conciliar el resultado. El proxy nunca repite el envío. |

El proxy aplica esta política a cuatro operaciones de `/v1/account` en el contrato 0.6. Son la consulta de sesión, la aceptación, el estado y la cancelación. Con la ruta cerrada devuelve `503`, `service_unavailable` y `Retry-After: 1` sin pasar la operación a Vapor. Un error después del envío deja el resultado pendiente de conciliación.

## Qué debe ocurrir

El [coordinador](../../server/recovery/traffic_readiness.py) ejecuta un escenario con el testigo y otro con el registro de comprobantes. Ambos usan PostgreSQL 18, dos conexiones de servicio, un bucle NIO y sockets Unix privados.

1. Probar el cierre inicial, abrir con dos comprobaciones, dejar caducar la última señal y verificar que una sola muestra reciente sigue siendo insuficiente.
2. Desconectar el registro elegido. Exigir `200` en `/hello` y `503` en `/ready`. Tras reconectar, el trabajador sigue bloqueado con `P5401`. Verificar los emisores y sus historiales, autorizar la nueva pareja y exigir una generación distinta para reabrir. Comprobar que el desafío sigue intacto.
3. Enviar la baja 4 por el proxy. Frenar la aplicación de cambios en un suscriptor y comprobar que el otro avanza y el escritor espera en `SyncRep`. Con la señal anterior aún vigente, rechazar las cuatro operaciones nuevas. Una consulta directa de la sesión de la baja 3 debe seguir funcionando y el envío inicial debe seguir pendiente.
4. Liberar el suscriptor. El envío recibe `503` y existe una aceptación local. La replicación se recupera, pero la ruta sigue cerrada y el trabajador recibe `P5403` hasta confirmar el trabajo. Solo entonces pueden dos señales nuevas devolver el tráfico al servidor.
5. Conciliar ambos comprobantes y las cuatro sesiones. Exigir un intercambio simulado por cuenta y seis restauraciones físicas por escenario. La [#54-S](issue-54-traffic-cutover.md) cubre el cambio de destino y las condiciones para volver al origen. Aquí el proxy solo tiene un destino y nunca busca un escritor alternativo.

## Reproducción

Desde `server/`, con el [entorno de recuperación](../../server/recovery/README.md) y un usuario sin privilegios, ejecutar lo siguiente.

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py traffic-readiness
```

Para diagnóstico se puede ejecutar `bash recovery/rehearse.sh --traffic-readiness`. La [CI](../setup/ci.md#deletion-traffic-readiness--54-bc) exige 64 marcas ordenadas y dos informes agregados `TRAFFIC_READINESS`. Las [pruebas negativas](../../server/recovery/test_traffic_readiness.py) incluyen pérdida de la respuesta tras recibir el cuerpo, ausencia de señal, generación inválida y rechazo de mediciones incoherentes.

## Mediciones locales

Los tiempos se expresan en milisegundos. La retirada mide el lote de cuatro rechazos una vez verificada la espera. El envío incluye la pausa provocada y termina con el `503`. La reapertura comienza después de confirmar el trabajo e incluye ambas comprobaciones, cuatro rechazos intermedios y la lectura de sesión y estado de la primera baja. Los límites respectivos son 1000, 5000 y 1000 ms, todos estrictos. La retirada debe completarse antes de recibir la respuesta del envío.

| PostgreSQL | Registro afectado | Retirada | Envío | Reapertura |
| --- | --- | ---: | ---: | ---: |
| 18.6 | Testigo | 1,54 | 114,88 | 24,76 |
| 18.6 | Comprobantes | 1,43 | 112,13 | 23,35 |
| 18.7 | Testigo | 1,75 | 118,24 | 22,90 |
| 18.7 | Comprobantes | 1,59 | 116,02 | 25,10 |

Cada fila representa una ejecución local con datos sintéticos. El laboratorio con PostgreSQL 18.6 incluye las pruebas fijadas de las #65 y #66. En ambos entornos pasaron las 64 comprobaciones del ensayo y las 503 pruebas de recuperación. Con 18.7 también pasaron las regresiones de la #54-AY (32 comprobaciones), la #54-BA (64) y la #54-BB (66). La suite Swift del laboratorio preparado con 18.6 informó de 231 pruebas en 14 suites y 20 omisiones condicionales. Persiste la advertencia conocida de [JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571).

Pasaron los validadores locales de contrato, diseño y reparto de ensayos, además de `actionlint` y `git diff --check`. La ejecución remota queda pendiente de publicación.

## Qué queda por medir

La retirada se comprueba al llegar la siguiente petición. Las mediciones excluyen el tiempo hasta que un balanceador real observa el fallo, la reparación de los registros y la confirmación independiente. La reapertura requiere dos consultas sucesivas que aquí lanza el coordinador. La [#54-BD](issue-54-mixed-load.md) compara dos políticas de sondeo bajo carga local. La frecuencia real y el coste de consultar PostgreSQL antes de reenviar cada petición siguen pendientes de evaluación entre máquinas.

La comprobación de disponibilidad no reserva una plaza durante el reenvío. El filtro de admisión y los controles de cobertura de cada operación siguen siendo necesarios si el estado cambia después de la consulta. Este ensayo se limita al servidor de pruebas. El contenedor distribuible, los clientes y el alojamiento permanecen sin cambios.
