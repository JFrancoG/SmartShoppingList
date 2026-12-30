# Smart List · Arquitectura y presupuesto de alojamiento · #54-BK

30 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#124](https://github.com/JFrancoG/SmartShoppingList/pull/124) en `2df1b02` · [Condiciones y límites de los proveedores](../legal/hosting-providers.md) · [CSV de los nueve escenarios](issue-54-hosting-budget.csv)

## Decisión propuesta

**Mantener B como piloto sintético y presupuestarlo mes a mes.** El perfil mixto requiere **53,25 €/mes** y **661,19 € el primer año** con tres recuperaciones, o 1.761,19 € al valorar el tiempo propio. Pasar al prepago anual de los dos VPS ahorraría unos 19,75 € en doce meses. Conviene conservar flexibilidad mientras se comprueba la independencia de los registros y depósitos, la retención de datos y la capacidad de conseguir un sustituto. Ningún proveedor está aprobado ni se propone cambiar el servicio durante la [#58](https://github.com/JFrancoG/SmartShoppingList/issues/58).

### Qué se paga al elegir plazo

La respuesta de OVHcloud España del 29/12 para dos VPS-1 en Francia aclara que el [precio desde 3,81 €](https://www.ovhcloud.com/es-es/vps/cheap-vps/) exige doce meses. Se estima un mes independiente a 4,49 € netos por sustituto, incluso con prepago en los permanentes. En la [#54-AZ](https://github.com/JFrancoG/SmartShoppingList/blob/2df1b02ce955df3d4a43fc37ee8eaa31177a523b/docs/validation/issue-54-hosting-budget.md) se aplicó el descuento también al sustituto. Corregirlo lleva la variante anual de 638,97 € a 641,44 €.

| Plazo de los VPS | Neto por VPS y mes | Pago por dos VPS al inicio del periodo, con IVA | B completo al mes, equivalente | B completo año 1 | Año 1 con tiempo |
| --- | ---: | ---: | ---: | ---: | ---: |
| Mensual | 4,49 € | 10,87 € | 53,25 € | 661,19 € | 1.761,19 € |
| 6 meses | 4,26 € | 61,86 € | 52,69 € | 654,51 € | 1.754,51 € |
| 12 meses | 3,81 € | 110,64 € | 51,60 € | 641,44 € | 1.741,44 € |

El pago por periodo (`nodes_due_gross`) incluye solo los nodos permanentes. Ya está prorrateado en el mes equivalente. No volver a sumarlo al año. Se suponen dos periodos iguales para seis meses y doce para la opción mensual. Los totales son estimaciones, sin reproducir el redondeo de cada factura ni garantizar el precio de renovación.

## Arquitectura y objetivos

A permite probar el aprovisionamiento barato. Carece de los registros externos necesarios para asegurar las bajas. C añade 17,53 €/mes a B con tarifa mensual. Solo lo priorizaría si hace falta recuperar el servicio en una hora, evitar perder cambios ordinarios ya confirmados ante la caída del escritor o sobrevivir a la pérdida conjunta de escritor y un registro con las condiciones de la [#54-AL](issue-54-dual-loss.md). Exigir antes una prueba conjunta de réplica, registros, aislamiento y cambio de tráfico.

| Escenario | Protección presupuestada para producción | Pérdida máxima propuesta de cambios ordinarios | Tiempo de recuperación propuesto |
| --- | --- | --- | --- |
| A · referencia sintética | Dos copias lógicas diarias, dos depósitos | 24 h | 8 h |
| B · piloto | Base física diaria, WAL continuo, testigo y comprobantes | 15 min | 4 h |
| C · réplica | B más réplica física síncrona y coordinación externa | Cero confirmados si solo se pierde el escritor y la réplica está al día | 1 h |

**Bajas aceptadas.** Objetivo de pérdida cero en B y C. Mantener el servicio en cuarentena si falta evidencia para reaplicar una baja o acreditar el último corte. En B la pérdida conjunta del escritor y un registro puede impedir la reapertura incluso después de cuatro horas. En C una réplica desactualizada tampoco acredita el objetivo. La protección HTTP de la [#54-AY](issue-54-inflight-coverage.md) y la conciliación pertenecen al laboratorio.

## Máquinas y aislamiento

| Función | Dimensionamiento inicial | Qué se puede compartir |
| --- | --- | --- |
| Producción | 2 vCPU, 4 GB, 40 GB SSD | API, trabajador y PostgreSQL locales con un solo escritor. Limitar recursos y vigilar la cola WAL. |
| Sandbox | Otro nodo de 2 vCPU, 4 GB y 40 GB | Misma imagen por digest y automatización. Separar datos, claves, identidades, redes y dominios. |
| Testigo y comprobantes en B y C | Dos nodos adicionales, cada uno de 2 vCPU, 2 GB y 20 GB como hipótesis | Cada registro debe sobrevivir a la caída del otro y del escritor. Evitar el mismo equipo, volumen, cuenta privilegiada o dependencia de recuperación. |
| Dos depósitos | 150 GB **cada uno** en el piloto mixto | Cada uno debe poder restaurar por separado. Separar operadores, permisos de borrado y custodia. Una copia semanal del VPS no sustituye ninguno. |
| Réplica en C | Un nodo equivalente a producción | Dominio de fallo independiente, aislamiento del origen y coordinación fuera de ambos nodos. Reponer redundancia tras promover. |
| Recuperación | Un sustituto y una máquina aislada durante 24 h con 40 GB más la cuota de un depósito | Separar el archivo de trabajo del disco activo. Verificar, restaurar, conciliar, comprobar purgas y retirar material temporal. |

El presupuesto protege una producción y mantiene un Sandbox separado y reconstruible con datos sintéticos. Los 5 GB adicionales por depósito son una provisión para catálogos, evidencias y material auxiliar. **No cubren una segunda cadena completa de WAL de Sandbox.** Si debe conservar datos reales de TestFlight o replicar las garantías de producción, medir y presupuestar esa cadena y sus registros por separado antes de migrar. Tampoco se presupone que los usuarios actuales puedan borrarse.

### Cómo comprobar la independencia

| Fallo que se debe simular | Condición para seguir o reabrir |
| --- | --- |
| Escritor o cuenta del alojamiento inaccesibles | Aislar el origen desde fuera. Recuperar en otro dominio con claves y credenciales custodiadas fuera del VPS. Sandbox nunca se promueve a producción. |
| Pérdida del testigo o del registro de comprobantes | Retirar las operaciones que requieren cobertura y conservar las pendientes. Restaurar el registro, conciliar el último corte y exigir dos comprobaciones favorables antes de admitir de nuevo. |
| Suspensión de un operador de almacenamiento | Restaurar desde el otro depósito con su propio catálogo y claves recuperables. Ninguna identidad de administración debe poder destruir ambos. Probar en ambos sentidos. |
| Un fallo alcanza al escritor y a un registro | Mantener cuarentena en B si falta prueba. Para exigir servicio en ese caso, evaluar C con réplica y evidencia independiente superviviente. |

Asignar el escritor, el testigo y los comprobantes a tres dominios de fallo diferentes. Para cada uno inventariar proveedor, cuenta, región, red, permisos y recuperación de acceso. Cruzar ese inventario con los dos depósitos, DNS, alertas y custodia. Si un fallo común impide recuperar el último corte, separar la dependencia y recalcular. Dos proveedores para almacenamiento y dos máquinas para los registros son hipótesis presupuestarias hasta que exista esa prueba.

La [#54-BJ](issue-54-fast-rearm.md) obtuvo 360/360 consultas de estado en punta con comprobación adelantada frente a 327/360 con sondeo periódico. Cada ventana rápida tuvo 90 éxitos, por debajo del mínimo de 100 de la [#54-BH](issue-54-service-objectives.md). Hubo 270 respuestas 503 bajo presión en la variante rápida. Mantener el comportamiento de producción. Repetir con más de 100 consultas por ventana, orden inverso y señales tardías o ausentes. Medir CPU, tráfico, latencia entre alojamientos y espera de confirmación antes de reducir máquinas o elegir política.

### Capacidad de partida

La [medición de #54-X](issue-54-hosting-capacity.csv) con 1.000 hogares sintéticos y cuatro clientes en 2 vCPU y 4 GiB registró 12,7 ms de p95 para el alta compartida y 11,57 s de reconstrucción local. Ni 4 GB comerciales equivalen a 4 GiB ni aquel ensayo incluyó dos confirmaciones externas por red. Validar de nuevo con las cuotas exactas del proveedor. Los tamaños de los registros son puntos de partida sin medición remota.

Como presupuesto de disco local de 40 GB, reservar 10 GB para sistema e imágenes, 6 para datos e índices, 8 para WAL y ranuras atrasadas, 4 para temporales y 12 libres. Con 8 GB de WAL a la velocidad media mixta del ensayo habría unas 27 h de margen y unas 16 h en alta. No usar esos promedios como plazo de reacción. Las ráfagas y las ranuras bloqueadas pueden llenar el disco antes. Aplicar los [umbrales de vigilancia](issue-54-wal-coverage.md) y medir espacio, retraso y crecimiento por registro.

## De 100 a 150 GB por depósito

La [muestra](../../server/recovery/hosting_sample.json) es el objeto `measured` de `WAL_CAPACITY` del [trabajo Linux de la #112](https://github.com/JFrancoG/SmartShoppingList/actions/runs/52385236775/job/162035677725). El [modelo de #54-AP](issue-54-wal-capacity.md) proyecta seis intervalos por perfil sobre 14 días, con un cierre cada cuatro minutos. No son dos semanas de producción observada.

| Perfil | Pico por depósito con relevo y 5 GB extra | Mínimo con 20 % libre | Reserva por depósito | B mensual | C mensual |
| --- | ---: | ---: | ---: | ---: | ---: |
| Bajo | 104,81 GB | 132 GB | 140 GB | 52,86 € | 70,39 € |
| Mixto | 118,90 GB | 149 GB | 150 GB | 53,25 € | 70,78 € |
| Alto | 189,37 GB | 237 GB | 240 GB | 56,74 € | 74,28 € |

Con la base de laboratorio de 4.763.388 bytes, el perfil mixto ocupa 98,95 GB antes del relevo. Los 124 GB iniciales con reserva suben a 143 GB al suponer una base diaria cifrada de 1 GB. El pico mixto del piloto incluye 5.895 segmentos sellados, 15 bases con sus historiales y los 5 GB extra. Dividir el pico por 0,8 y redondear hacia arriba a GB enteros da el mínimo. El modelo reserva múltiplos de 10 GB por comodidad. Con bases de 5 GB, el mismo perfil requiere reservar 230 GB por depósito. En A se cuentan 28 copias lógicas de 1 GB, una entrante y el espacio auxiliar, sin WAL continuo.

La [retención coordinada](issue-54-coordinated-retention.md) impide purgar evidencias requeridas por copias todavía restaurables. Si un bloqueo, versiones antiguas o una promoción prolongan el solapamiento, volver a dimensionar y alertar. No reducir la retención ni eliminar la última copia válida para ajustarse a la cuota.

## Coste total estimado

[CSV reproducible](issue-54-hosting-budget.csv) · euros con el [tipo general del 21 %](https://sede.agenciatributaria.gob.es/Sede/iva/calculo-iva-repercutido-clientes/tipos-impositivos-iva.html) como supuesto. La tabla usa la tarifa mensual sin compromiso y el perfil mixto. El mes incluye la parte proporcional del dominio. Cada año incluye tres restauraciones en meses distintos. La renovación base supone las mismas tarifas. Se redondea al final de cada cálculo.

| Escenario | Mes ordinario | Una recuperación | Año 1 | Año 2 | Año 1 con tiempo | Año 2 con tiempo |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 20,07 | 6,50 | 260,34 | 260,34 | 960,34 | 860,34 |
| B | 53,25 | 7,41 | 661,19 | 661,19 | 1.761,19 | 1.561,19 |
| C | 70,78 | 7,41 | 871,58 | 871,58 | 2.771,58 | 2.371,58 |

### Tarifas y supuestos

- Se aplica la referencia de VPS-1 a los dos nodos principales. La [respuesta sobre Francia](../legal/hosting-providers.md) incluye IPv4 y alta gratuita. El precio de la réplica en C es una extrapolación. Cotizar un dominio de fallo distinto y confirmar stock del sustituto.
- Para cada registro se usa como referencia [Scaleway DEV1-S en París](https://www.scaleway.com/en/pricing/virtual-instances/) a 0,00898 €/h, [IPv4](https://www.scaleway.com/en/pricing/network/) a 0,005 €/h y [bloque 5K](https://www.scaleway.com/en/pricing/storage/) a 0,000130 €/GB/h. Con 730 h y 20 GB son 12,1034 € netos por registro. Hay que cotizar por separado el segundo dominio de fallo.
- [Object Storage Multi-AZ en París](https://www.scaleway.com/en/pricing/storage/) a 0,01606 €/GB/mes como referencia para cada depósito, con solicitudes y entrada incluidas. Se presupuesta la cuota completa, aunque se facture por ocupación. Los 150 GB en cada uno suman 4,818 € netos. La misma referencia para ambos no acredita dos operadores. Como sensibilidad, [IONOS](https://cloud.ionos.es/storage/object-storage) publica 0,007 €/GB por 30 días más transferencia. Aplicar 0,00709722 €/GB por mes medio solo al segundo depósito bajaría B a 51,62 €/mes antes de añadir diferencias de tráfico y mínimos.
- B suma 8,98 € de nodos, 24,2068 € de registros, 4,818 € de depósitos y 6 € de provisiones propias para monitorización externa y dominio. Total neto de 44,0048 €/mes. C añade 4,49 € de réplica y 10 € estimados para coordinación y tráfico. Los 35,01 € de [#54-X](issue-54-hosting-capacity.md) omitían el segundo registro y reservaban solo 100 GB por destino.
- Una recuperación de B presupuesta un mes del sustituto, una descarga completa de un depósito al pico y 24 h de preparación en DEV1-M a 0,0202 €/h más IPv4 y 190 GB de bloque. Para una transferencia facturable, la salida se estima a 0,01 €/GB por encima de 75 GB disponibles ese mes. Usar `--free-gb 0` si ya se consumió o `--egress 0` si el trayecto es gratuito dentro de la misma región. No incluye reconstruir simultáneamente toda la flota. La preparación aislada añade 1,1976 € netos y evita descargar 119 GB en el VPS de 40 GB.
- Dedicación valorada a 25 €/h, con 4, 8 y 16 h de puesta en marcha y 1, 2 y 4 h mensuales en A, B y C respectivamente. Añadir 4 h por ensayo. En B son 44 h el primer año. Esta valoración no se suma a la factura del proveedor.
- Presupuestar aparte si se requieren soporte profesional, guardias, claves gestionadas, coexistencia con Railway, tráfico de réplica de pago, versiones, correo o mínimos de facturación. En el caso adverso de B con alta de 20 €, 5 € netos adicionales al mes, salida sin franquicia y renovación del nodo a 5,81 €, se estiman 59,30 €/mes iniciales y 62,49 €/mes de renovación, 760,71 € el primer año y 774,84 € el segundo.

### Dónde buscar ahorro

Los dos registros suponen cerca del 55 % del mes neto de B. Si se quisiera bajar de 40 €/mes, manteniendo el resto de supuestos, dos ofertas independientes de 6,62 € netos por registro dejarían el mes en 39,98 €. Es un umbral de negociación. Unificar ambos registros en una máquina permitiría perderlos juntos y anularía la protección buscada. Cambiar solo el segundo depósito al precio de IONOS ahorraría aproximadamente 1,63 €/mes antes de tráfico. En sentido contrario, valorar los dos nodos principales como DEV1-M a 22,192 € netos cada uno llevaría B a 96,08 €/mes.

## Antes de contratar o habilitar tráfico

1. Resolver las [condiciones por proveedor](../legal/hosting-providers.md) y conseguir importes independientes para ambos registros y depósitos. Confirmar el alcance de los datos técnicos que exceden 30 días y las fechas de expiración de las copias existentes. Mantener el servicio actual sin cambios durante la evaluación.
2. Probar los dos registros bajo latencia, saturación y pérdida de uno de ellos. Medir esperas del `COMMIT`, conexiones ocupadas, señales HTTP y trabajadores. Mantener bloqueo si la baja carece de confirmación independiente. Verificar en C que una confirmación de réplica física nunca sustituye a uno de los dos registros. La [#54-BA](issue-54-registry-load.md) reproduce estos casos en local. Queda medirlos entre alojamientos independientes.
3. Medir la recuperación desde el primer error externo hasta una lectura, escritura y repetición sin duplicar mediante HTTPS con cliente instalado. En B, transferir 118,90 GB en una hora exige al menos 264,23 Mbit/s útiles sin dejar tiempo para restaurar. Cronometrar la descarga selectiva de base y WAL necesarios, además de la prueba de descarga completa. Repetir con pérdida del escritor, del primer depósito y de la red. Exigir tres resultados dentro de objetivos antes de confiar en ellos.
4. Verificar rotación de claves, custodia externa, alertas, retención y eliminación efectiva en cada proveedor. Revisar la integración de la pila tras #58. La CI local no certifica el alojamiento ni el comportamiento de clientes instalados.

## Reproducción sin red

Con el [entorno de recuperación](../../server/recovery/README.md#repetir-el-ensayo) preparado, desde `server/` ejecutar

```bash
python3 recovery/hosting_budget.py --compare-terms | diff -u ../docs/validation/issue-54-hosting-budget.csv -
python3 recovery/hosting_budget.py --term-months 12 --temporary-node 4.49
python3 recovery/hosting_budget.py --profile high
python3 recovery/hosting_budget.py --extra-gb 0 --quota-gb 143
python3 recovery/hosting_budget.py --renewal 5.81 --setup 20 --monthly-extra 5 --free-gb 0
python3 recovery/hosting_budget.py --vault-b 0.00709722
python3 recovery/hosting_budget.py --witness 6.62 --receipts 6.62
python3 recovery/check_archive_tests.py
```

El [calculador](../../server/recovery/hosting_budget.py) acepta otra muestra `measured` mediante `--sample` y precios netos independientes para los dos registros y los depósitos. La cuota fija se aplica a los tres planes. `--profile high --quota-gb 150` debe terminar con error sin emitir un presupuesto parcial. Sin opciones se generan los tres planes mensuales. `--node` cambia el precio neto de cada nodo permanente y `--renewal` su precio mensual desde el segundo año. Reservar estas opciones para un solo plazo. `--temporary-node` se aplica a cada ensayo de los dos años, sin descuentos por permanencia.

Las [17 pruebas del calculador](../../server/recovery/test_hosting_budget.py) comprueban capacidad, tarifas, anticipos, sustitución, renovación, redondeo y rechazo de combinaciones ambiguas. Pasaron 609 pruebas Python en el árbol y en la copia preparada con las revisiones fijadas de #65 y #66. La validación es local y no conecta con servicios de alojamiento.
