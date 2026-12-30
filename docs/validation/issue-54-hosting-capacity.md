# Smart List · Dimensionamiento, costes y recuperación del alojamiento · #54-X

27 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#83](https://github.com/JFrancoG/SmartShoppingList/pull/83) en `5b0d560`. Trabajo aislado de [#58](https://github.com/JFrancoG/SmartShoppingList/issues/58).

> Para dimensionar el piloto, usar la [revisión de #54-BK](issue-54-hosting-budget.md). Incorpora el segundo registro de bajas y la ventana WAL medida. Las cifras originales se conservan para comparar.

## Propuesta para decidir

Empezaría la validación del **escenario B** con 2 vCPU, 4 GB y 40 GB SSD por entorno, producción y Sandbox en máquinas distintas, una API activa por entorno y PostgreSQL local. Reservaría un tercer servidor independiente para acreditar las bajas y dos destinos externos para copias. Para el piloto, probaría primero datos sintéticos. Quedan por aprobar el presupuesto, las pérdidas tolerables y la guardia. Ningún proveedor está elegido.

| Escenario | Infraestructura adicional a los dos servidores, copias y vigilancia | Pérdida máxima propuesta de cambios ordinarios (RPO) | Interrupción máxima propuesta (RTO) |
| --- | --- | --- | --- |
| A · económico | Copia lógica verificada cada 12 h, sin testigo continuo | 24 h | 8 h para Sandbox o pruebas. Producción bloqueada si faltan bajas |
| B · reforzado | Testigo síncrono de bajas, base física diaria y archivo continuo del registro de cambios de PostgreSQL (WAL) | 15 min | 4 h |
| C · réplica | B más una réplica física síncrona de producción en otro dominio de fallo y coordinación independiente del cambio de tráfico | 0 cambios confirmados ante pérdida de un solo escritor con réplica al día | 1 h |

La fila A sirve de referencia de coste. No la usaría para abrir producción a usuarios. Sandbox puede reconstruirse con datos sintéticos y seguir el objetivo A. C conserva el objetivo B para pérdida simultánea de los dos nodos solo si sobreviven las copias, las claves y el testigo con cobertura suficiente. En C una réplica caída puede bloquear escrituras y hasta lecturas que actualizan la sesión, como en [#54-R](issue-54-replica-availability.md). El coste extra solo compensa si se necesita ese objetivo y hay capacidad de respuesta.

**Bajas aceptadas**. Exigir pérdida cero en todos los escenarios que admitan usuarios. Verificar el último punto aceptado fuera del servidor perdido, continuidad del testigo y reproducción de cada baja antes de reabrir. Ante un hueco, mantener cuarentena aunque venza el RTO. Aislar el escritor anterior, conciliar [operaciones sin respuesta y efectos externos](issue-54-uncertain-outcomes.md), revocaciones, compras, permisos y sesiones. Validar un solo trabajador autorizado y una sola aplicación activa. No degradar la confirmación en silencio ni usar Sandbox como réplica.

### Cómo aceptar o rechazar los objetivos

- Medir desde el primer fallo observable de un cliente hasta completar lectura autenticada, escritura y reintento sin duplicado por HTTPS desde un cliente instalado. Registrar la última confirmación durable externa, la última operación restaurada y el primer cambio perdido. Contar las respuestas inciertas por separado. Un desfase de reloj o evidencia incompleta impide certificar el RPO.
- Para B repartir 240 minutos entre detección y aviso (10), aislamiento y decisión (20), máquina y claves (60), descarga, restauración y WAL (60), conciliación (60) y tráfico y prueba externa (30). Para C reservar 5, 15, 5, 5, 15 y 15 minutos respectivamente con el destino ya preparado. Asignar titular y suplente, verificar recepción fuera del proveedor y medir también fuera de horario. Sin cobertura humana, revisar el objetivo.
- En B y C verificar cada minuto la continuidad de la cadena y un cambio de control recuperable. Buscar puntos externos cada 5 minutos como máximo, avisar a los 5 y escalar a los 10. Antes de 15 minutos sin cobertura, bloquear nuevas confirmaciones y declarar el incidente. El tiempo sin actividad de los usuarios no acredita retraso. En A avisar al perder una copia o superar 12 h desde el último corte válido. Rotar las copias a los 14 días. Verificar el máximo de 30 días desde el hecho original en todas las versiones, réplicas, WAL y registros, incluso si se pierde el productor. Mantener los [controles de retención](issue-54-monitoring-retention.md) y alertar de inmediato ante pérdida del testigo.
- Repetir tres veces con volumen previsto, incluyendo pérdida sin aviso, ausencia del primer depósito y fallo de red. En C demostrar también aislamiento independiente, promoción y [reposición de la réplica](issue-54-redundancy.md). Exigir todos los plazos, todas las bajas, un solo escritor y ninguna operación duplicada en cada pasada. La recuperación de la redundancia se mide aparte. Una conexión sana o un promedio favorable no bastan.
- El laboratorio de esta entrega usa `pg_dump` con pausa. La base física y el archivo continuo de B, su cifrado, su compatibilidad con la versión de PostgreSQL y la restauración a un instante concreto quedan por implementar y probar. La réplica de C tampoco sustituye a las copias ante borrado o corrupción.

## Coste mensual y anual

Estimación para España en euros. Cada pareja indica mes y primer año con [IVA general del 21 %](https://sede.agenciatributaria.gob.es/Sede/iva/calculo-iva-repercutido-clientes/tipos-impositivos-iva.html) como supuesto de cálculo. Los importes se redondean al final. No hay presupuesto vinculante, pago ni renovación verificada.

| Hipótesis para los nodos principales | A | B | C |
| --- | ---: | ---: | ---: |
| OVHcloud VPS-1, precio desde | 20,37 / 244,40 | **35,01 / 420,14** | 51,72 / 620,66 |
| Scaleway DEV1-M, 730 h/mes | 64,85 / 778,21 | 79,50 / 953,96 | 118,45 / 1.421,38 |

### Desglose reproducible

- [OVHcloud VPS-1](https://www.ovhcloud.com/es-es/vps/) anuncia desde 3,81 €/mes antes de IVA por 2 vCores, 4 GB y 40 GB. Los dos nodos suman 7,62 €. Se supone IPv4 incluida, sin alta, mismo precio doce meses y sin suplemento por ubicación. Confirmar Francia, compromiso, IPv4, renovación y borrado de la copia semanal incluida. Esa copia queda fuera de las dos independientes.
- [Scaleway París](https://www.scaleway.com/en/pricing/virtual-instances/) publica DEV1-M de 3 vCPU y 4 GB a 0,0202 €/h y DEV1-S de 2 vCPU y 2 GB a 0,00898 €/h. Añadir [IPv4](https://www.scaleway.com/en/pricing/network/) a 0,005 €/h y [bloque 5K](https://www.scaleway.com/en/pricing/storage/) a 0,000130 €/GB/h. Con 40 GB en M y 20 GB en S resultan 22,192 y 12,1034 €/mes. Usar S como referencia del testigo de B y C. C añade otro nodo principal y una provisión de 10 €/mes para coordinación y tráfico.
- [Hetzner CX23](https://www.hetzner.com/cloud/cost-optimized/) de 2 vCPU, 4 GB y 40 GB sigue pendiente de precio y disponibilidad en Alemania. Con [IPv4 primaria a 0,50 €/mes](https://docs.hetzner.com/general/infrastructure-and-availability/ipv4-pricing/) igualaría la hipótesis de VPS-1 a **3,31 € netos sin IP**. Verificar existencias incluso para reemplazo. El modelo admite el precio confirmado con `--cx23`.
- Todos incluyen dos depósitos de 100 GB cada uno como reserva común de comparación. A [0,01606 €/GB/mes](https://www.scaleway.com/en/pricing/storage/) suman 3,212 € netos. Se presupuesta ese precio por referencia en ambos destinos. Buscar operadores, cuentas y permisos independientes entre sí y del origen, también para el testigo. Usar el mismo catálogo para estimar dos partidas no acredita esa separación. Confirmar mínimos, versiones, solicitudes, transferencia entre regiones y salida al recuperar. Añadir el exceso de salida aplicable (la ficha de París indica 75 GB incluidos y después 0,01 €/GB). El modelo supone que no se supera.
- Reservas propias sin oferta asociada de 5 €/mes para monitorización externa y 12 €/año para dominio. Se asumen DNS y certificados sin recargo, administración propia y custodia existente. Cotizar aparte guardia profesional, soporte, custodia externa, tráfico adicional, coexistencia con Railway, ensayos y migración antes de aprobar el gasto.
- Valorar el tiempo propio a 25 €/h como sensibilidad. Para A, B y C se suponen 4, 8 y 16 h iniciales más 1, 2 y 4 h/mes respectivamente. Con el precio de partida de OVHcloud, el primer año incluyendo tiempo supondría 644,40 €, 1.220,14 € y 2.220,66 €. El dinero a desembolsar por infraestructura figura en la tabla. Si B necesitase 200 GB por depósito, alta total de 20 € y renovación de cada nodo a 5,81 €, serían 490,98 € el primer año y 524,86 € el segundo sin valorar tiempo.
- [Railway Hobby](https://railway.com/pricing) se compara aparte en USD antes de impuestos. Para un espacio, tomar el mayor entre 5 USD y el uso de contenedores en ambos entornos. Con 730 h, 5 GB de volumen total y 10 GB de salida, un promedio total de 1 GB de RAM y 0,1 vCPU da 13,46 USD/mes o 161,54 USD/año. Con 2 GB y 0,25 vCPU da 26,65 USD/mes o 319,78 USD/año. Son ejemplos de consumo, sin extras de A/B/C ni consulta al proyecto. No convertir picos del laboratorio en consumo medio.

Antes de contratar, actualizar la [comparativa de la #54](https://github.com/JFrancoG/SmartShoppingList/issues/54#issuecomment-7748885866). Revisar contrato individual, menores, encargados y ubicaciones, soporte, plazos y eliminación efectiva. Siguen requiriendo decisión los 90 días comunicados para registros de Railway frente al objetivo de 30, y la excepción por abuso de Hetzner frente a los siete días de flujos ordinarios. Verificar también los dominios de [clientes ya instalados](issue-54-domain-continuity.md), invitaciones, HTTPS y continuidad de enlaces antes de retirar un origen.

## Qué se ha medido

[Resultados de las 32 rondas](issue-54-hosting-capacity.csv) del [ejecutor](../../server/recovery/hosting.py) en Docker Desktop 4.103.0, Engine 29.10.2, Compose 5.8.1, Linux arm64 y cgroup v2. Release local `sha256:d7c6b2d805e9f5b6504827dd8e2d169ae48256af13b723e27ed3ee86d9b4ea07`, PostgreSQL 18.6, doce migraciones y datos sintéticos. Una ejecución completa con estas comprobaciones. El equipo tenía 16 CPU visibles en Docker y unos 7,75 GiB asignados.

Cada perfil limita la mitad de CPU por servicio, 25 % de RAM para Vapor y 50 % para PostgreSQL, sin ampliar la cuota con intercambio. El 25 % restante es una reserva teórica. Son cuotas por contenedor, sin aislamiento del disco ni limitación de toda la máquina. El perfil de 8 GiB limita la suma a 6 GiB. Comprobar la memoria efectiva del VPS en bytes, ya que las fichas comerciales indican GB. El cliente HTTP corre en otro contenedor de la misma red interna, sin puertos publicados.

Cada paso añade hogares hasta 10, 100, 500 y 1.000, con un usuario por hogar y tres tiendas de hasta 50 artículos. En cinco hogares nuevos se dejan 40 huecos en una tienda. Los cuatro clientes escriben primero en hogares separados y luego comparten una sesión y una lista del quinto hogar. Cada ronda incluye 40 altas, 40 reenvíos y 40 lecturas de `/v1/me`. Se exige HTTP 201 con el mismo recibo en ambos envíos, HTTP 200 con usuario y grupo correctos y el recuento final de artículos y recibos. Las 3.840 peticiones de carga terminaron sin errores, con 1.280 altas únicas. Cuatro conexiones no representan mil usuarios simultáneos.

| vCPU / GiB | Mayor p95 por paso en ms, 10 / 100 / 500 / 1.000 hogares | Lista compartida a 1.000, p95 alta / reenvío / lectura (ms) | CPU conjunta (ms por 120 peticiones compartidas a 1.000) | Picos API / BD (MiB) | Copia / reconstrucción (s) |
| --- | --- | --- | ---: | --- | --- |
| 1 / 1 | 48,5 / 32,8 / 56,0 / 40,0 | 31,2 / 11,2 / 34,0 | 310,9 | 110 / 326 | 2,84 / 13,92 |
| 2 / 2 | 13,7 / 17,9 / 15,7 / 13,0 | 13,0 / 10,9 / 8,2 | 310,8 | 103 / 324 | 1,41 / 11,54 |
| 2 / 4 | 14,1 / 13,1 / 16,3 / 13,9 | 12,7 / 10,8 / 8,0 | 303,7 | 109 / 329 | 1,42 / 11,57 |
| 4 / 8 | 11,8 / 12,6 / 14,3 / 13,0 | 12,8 / 13,0 / 8,5 | 330,2 | 128 / 331 | 1,33 / 11,42 |

- p95 por operación con 40 muestras, posición 38 en orden ascendente. La segunda columna toma el peor de los seis p95 por paso. El caudal del CSV se mide desde la barrera de clientes conectados. La ventana de CPU incluye el arranque y salida del cliente, sumando los incrementos de `usage_usec` de API y BD. Los picos `memory.peak` incluyen caché, son acumulados por contenedor y pueden ocurrir en momentos distintos. El laboratorio rechaza cuotas ausentes, reinicios inesperados o falta de memoria detectada por cgroup.
- En 2/4 la base creció de 10,02 a 62,29 MB con 149.520 artículos finales. El archivo cifrado ocupó 10,51 MB. Las últimas 240 peticiones generaron 165.880 bytes de WAL entre posiciones, incluyendo actividad interna. La columna de WAL se repite en las dos filas del paso. El volumen de archivo depende también de segmentos y rotación. Por ejemplo, un segmento de 16 MiB cada cinco minutos durante 14 días suma 67,65 GB por depósito antes de comprimir o añadir bases. Las escrituras pueden llenar más segmentos. Medir GB/día reales, bases retenidas, versiones y restauraciones antes de fijar la capacidad.
- La copia incluye parada de la API, inventario, volcado, cifrado y relectura. Tras destruir el origen, el reloj de reconstrucción empieza antes de crear el proyecto nuevo y termina tras verificar inventario, migraciones, cinco sesiones, una nueva alta y su reintento. El ejecutor externo conserva claves, imagen y volcado en la misma máquina y consume memoria fuera de las cuotas. Quedan fuera detección, pérdida física, instalación del sistema, descarga, testigo, cambios posteriores, conciliación, HTTPS, clientes reales y tráfico público. Los tiempos tampoco miden el RPO.
- **2/2 basta para repetir este ensayo**. Elegiría 2/4 para probar proxy TLS, vigilancia, mantenimiento y copias concurrentes con margen. La menor cuota mostró más latencia y menos holgura. Esta muestra breve no justifica duplicar a 4/8 ni demuestra una capacidad sostenida. Presupuestar 40 GB iniciales con 12 GB para sistema e imágenes, 8 para datos e índices, 8 para WAL y temporales y 12 libres. Son reservas de planificación, no particiones medidas.
- Para aceptar el tamaño, repetir 30 minutos con 4 y luego 8 clientes, datos representativos, TLS, testigo, copia en curso y latencia entre zonas. Proponer p95 externo menor de 300 ms por operación, errores inesperados por debajo del 0,5 % y cero pérdidas y duplicados. Revisar si durante 15 minutos la CPU supera el 70 %, el uso de memoria sin caché recuperable supera el 75 % o se incumple el p95. Con menos del 30 % de disco libre o menos de 14 días hasta agotarlo, revisar WAL y ampliar antes de agotar el volumen. Conservar también los avisos estrictos de #54-H.

## Repetición

Seguir la [preparación de #54-W](issue-54-server-provisioning.md) hasta la prueba de arranque incluida, con Docker local y cgroup v2. Desde `server/` y el entorno virtual activado, descargar la imagen del cliente y ejecutar lo siguiente.

```bash
docker pull python:3.12-alpine@sha256:3ed2b2d6f92e4b4fce1ae0ea0e6759f05799626387ec288962e947565ab7d3dc
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py hosting
python3 recovery/hosting.py smartshoppinglistserver:ci
python3 recovery/hosting_costs.py
python3 recovery/hosting_costs.py --ovh-renewal 5.81 --setup 20 --gb 200
```

El perfil de CI usa 1/1 y 10 hogares. Requiere salida cero, las dos marcas ordenadas de carga y limpieza y un informe `HOSTING` con medidas positivas. El ensayo completo produce cuatro informes con la misma estructura, uno por perfil. Los tiempos de la tabla son observaciones locales. El [modelo de costes](../../server/recovery/hosting_costs.py) calcula sin red los escenarios y permite sustituir importes netos cuando llegue la oferta.
