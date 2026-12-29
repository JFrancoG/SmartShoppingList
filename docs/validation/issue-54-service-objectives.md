# Objetivos de servicio y carga sostenida · #54-BH

29 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#120](https://github.com/JFrancoG/SmartShoppingList/pull/120) en `f980f72`.

En la [prueba de la #54-BG](https://github.com/JFrancoG/SmartShoppingList/issues/54#issuecomment-8189124221) la cola atendió nueve cancelaciones más y trece lecturas menos. Aquellas ráfagas concentraban cuatro peticiones relacionadas con bajas. Aquí interesa comprobar si esa diferencia persiste cuando también hay compras y si el servicio vuelve a responder al bajar la presión.

## Objetivos provisionales del piloto

Para las fases normal, punta y vuelta a carga normal se propone un mínimo del 99 % de respuestas correctas **por operación y por ventana**. Es un presupuesto de una petición fallida por cada cien ofrecidas. Los umbrales de tiempo reservan más margen para operaciones con bloqueo o escritura. Se eligieron para comparar alternativas antes del piloto. Quedan por validar con uso representativo de los clientes y latencias entre máquinas.

| Operación | Resultado que se comprueba | p95 | p99 |
| --- | --- | ---: | ---: |
| Lectura compartida | Otro miembro ve la tienda y el recuento de pendientes | 250 ms | 500 ms |
| Alta de producto | HTTP 201, nombre correcto y una fila con su comprobante | 500 ms | 1.000 ms |
| Repetición de un alta | HTTP 201 y mismo resultado, sin duplicado | 500 ms | 1.000 ms |
| Señal de baja en sesión | HTTP 200 y aceptación conocida | 250 ms | 500 ms |
| Estado privado | HTTP 200 y operación correcta, preparada o aceptada | 500 ms | 1.000 ms |
| Solicitud de cancelación | HTTP 200 y conservación de la baja ya aceptada | 500 ms | 1.000 ms |

Al retirar la sobrecarga, cada operación debe registrar su primer éxito en dos segundos desde el comienzo de la última fase. Se incluye el tiempo hasta su primer envío previsto. Esta medida describe la salida de saturación, independiente del objetivo de cuatro horas para la pérdida completa del servidor en el [escenario B](issue-54-hosting-budget.md).

La baja nueva y la cancelación que modifica el estado tienen requisitos de corrección en todos los ensayos. La [#54-BG](issue-54-fair-admission.md) verifica fuera de la carga que una cancelación válida impide el envío posterior, que una baja aceptada solo se procesa una vez y que nunca se confirma sin ambas evidencias. No se asigna un percentil de aceptación a esos controles individuales.

## Diseño

El [generador](../../server/recovery/service_load.py) usa cuatro hogares nuevos por ventana. En cada uno, un miembro añade productos y otro lee la misma tienda. El servidor de pruebas registra las rutas de compra de Vapor en el socket privado del escritor promovido. Comparte las dos conexiones y la verificación de cobertura con las rutas de baja. Las compras acceden directamente al servidor y las bajas atraviesan el proxy privado de cada política.

Se ejecutan las políticas selectiva y FIFO en ese orden en el primer laboratorio y en orden inverso en el segundo. Ambos registros están disponibles durante las mediciones. La columna `registry` identifica el fallo que se ensaya aparte. Los cortes de red, la interrupción de la confirmación y las restauraciones quedan fuera de los tiempos.

| Fase | Duración | Peticiones/s ofrecidas | Total por ventana |
| --- | ---: | ---: | ---: |
| Normal | 15 s | 20 | 300 |
| Punta | 15 s | 60 | 900 |
| Presión en ráfagas de cuatro | 15 s | 120 | 1.800 |
| Vuelta a carga normal | 15 s | 20 | 300 |

Cada ciclo ofrece 14 lecturas de tiendas, un alta, una repetición del alta inicial, una señal de sesión, dos consultas de estado y una solicitud de cancelación. Además, el coordinador escribe en ambos registros con confirmación síncrona una vez por ciclo. El 80 % de las peticiones corresponde a compras. Se sobrerrepresentan las bajas para medir la contención en poco tiempo. Los pesos y las tasas son hipótesis sintéticas, sin telemetría de usuarios.

El reloj monotónico fija las llegadas sin esperar respuestas previas. Ocho clientes atienden las peticiones. El tiempo incluye desde la llegada prevista hasta la comprobación de la respuesta. A partir de un segundo de retraso antes del envío se registra una oportunidad perdida (`missed`). Los rechazos HTTP 503 válidos de las rutas de baja cuentan como `refused`. Ambos reducen la disponibilidad. Una respuesta inesperada, una desconexión o una escritura de resultado incierto invalidan el ensayo. Los percentiles usan el rango más próximo entre los éxitos, sin promediar percentiles entre escenarios.

Tras cada ventana se concilian los nombres y comprobantes en PostgreSQL, el recuento observado por el segundo miembro, los dos registros y el desafío pendiente. Se retiran solo los hogares sintéticos creados para la comparación. Las doce restauraciones conservan sus recuentos originales y verifican la continuidad de las bajas. No acreditan la recuperación de las compras temporales.

La [#54-BI](issue-54-service-diagnostics.md) repite esta comparación y registra la causa de cada rechazo por operación y fase. Los resultados históricos de esta página solo permiten identificar el código HTTP.

## Reproducción

Con el [entorno aislado](../../server/recovery/README.md#repetir-el-ensayo) preparado, desde `server/` ejecutar

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py selective-admission
python3 recovery/ci_rehearsals.py selective-admission --sustained > servicio.log
python3 recovery/service_objectives.py < servicio.log > servicio.csv
```

La [CI](../setup/ci.md#service-objectives-and-sustained-load--54-bh) ejecuta la variante corta con un segundo por fase. Mantiene el límite de siete minutos. El ensayo sostenido se ejecuta aparte con 13.200 peticiones ofrecidas y 660 escrituras de fondo. En ambos casos se exigen 84 marcas ordenadas y ocho informes, cuatro de ellos `SERVICE_LOAD`. El [validador](../../server/recovery/service_objectives.py) rechaza informes incompletos, claves duplicadas, campos ajenos, recuentos incompatibles, percentiles incoherentes y ventanas completas sin un solo éxito de alguna operación.

El CSV distingue `miss` cuando se incumple algún objetivo, `small` cuando se respetan los límites con menos de cien éxitos y `met` cuando se respetan con al menos cien. La fase de presión se etiqueta `observe`. Estos resultados permiten comparar políticas. En CI se exige la corrección del servicio y de la medición, sin condicionar el resultado a la velocidad del ejecutor.

## Medición local con PostgreSQL 18.6

El [CSV completo](issue-54-service-objectives.csv) conserva las 96 series de la ejecución sostenida. La tabla suma los aciertos y las peticiones previstas en las dos ventanas por política. Compras incluye lecturas, altas y repeticiones.

| Fase | Política | Compras | Sesión | Estado | Cancelación | Total |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Normal | Selectiva | 480 / 480 | 30 / 30 | 60 / 60 | 30 / 30 | 600 / 600 |
| Normal | FIFO | 480 / 480 | 30 / 30 | 60 / 60 | 30 / 30 | 600 / 600 |
| Punta | Selectiva | 1440 / 1440 | 90 / 90 | 169 / 180 | 90 / 90 | 1789 / 1800 |
| Punta | FIFO | 1440 / 1440 | 90 / 90 | 166 / 180 | 90 / 90 | 1786 / 1800 |
| Presión | Selectiva | 2880 / 2880 | 180 / 180 | 326 / 360 | 34 / 180 | 3420 / 3600 |
| Presión | FIFO | 2880 / 2880 | 180 / 180 | 294 / 360 | 180 / 180 | 3534 / 3600 |
| Vuelta a normal | Selectiva | 480 / 480 | 30 / 30 | 60 / 60 | 30 / 30 | 600 / 600 |
| Vuelta a normal | FIFO | 480 / 480 | 30 / 30 | 60 / 60 | 30 / 30 | 600 / 600 |

Las 10.560 peticiones de compra obtuvieron el resultado esperado. No se perdió ninguna llegada antes del envío. Al volver a 20 peticiones por segundo, el primer éxito de cada operación llegó en menos de 670 ms en las cuatro ventanas. Fuera de la fase de presión, el peor p99 de las lecturas compartidas fue de 24,51 ms.

**Ambas políticas incumplieron el objetivo de estado privado en punta.** La selectiva atendió 169 de 180 consultas (93,9 %) y la FIFO 166 (92,2 %). Los 25 rechazos fueron HTTP 503. Entre las cuatro series, el p99 de las consultas de estado que sí terminaron correctamente quedó por debajo de 16 ms. Medir solo la latencia habría ocultado el problema de disponibilidad.

Durante las ráfagas de presión la FIFO atendió 146 solicitudes de cancelación más y 32 consultas de estado menos. En total respondió correctamente a 114 peticiones adicionales en esa fase. La cancelación de una baja ya aceptada mantiene su estado. Las 180 respuestas correctas de la FIFO no representan 180 bajas revertidas.

**Decisión provisional.** Mantener ambas alternativas en el laboratorio. Antes de elegir una política, identificar qué rechazos en punta se deben a la ocupación local y cuáles a la retirada de tráfico, conservando el cierre inmediato si falla la cobertura. Solo las lecturas de tiendas alcanzaron cien éxitos por serie fuera de la fase de presión. Hace falta repetir con ventanas mayores, ajustar la mezcla a las previsiones de uso y medir la latencia entre alojamientos. Un equipo local compartido con otros ensayos, sockets Unix y cuentas sintéticas no permite fijar la capacidad del proveedor.

## Validación

- La variante breve con PostgreSQL 18.7 y la sostenida con 18.6 superaron cada una 84 comprobaciones, ocho informes y doce restauraciones físicas. En 18.6 se usó la copia con los ensayos fijados de las #65 y #66. Ambos registros de ejecución se comprobaron con el validador final.
- Pasaron 578 pruebas Python, incluidas las [14 nuevas](../../server/recovery/test_service_load.py), tanto en el árbol de trabajo como en la copia preparada. Swift informó de 229 pruebas en 14 suites con 18 omisiones condicionales. Persiste el aviso de [JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571).
- Pasaron los validadores de contrato, diseño y reparto de ensayos, además de `actionlint`, sintaxis Bash y `git diff --check`. La CI remota queda pendiente de publicación. Los cambios de Swift se limitan al servidor de pruebas.
