# Smart List · Monitorización, alertas y retención · #54-H

25 de diciembre de 2026 · Laboratorio local con datos sintéticos, sobre la [recuperación independiente de #54-G](issue-54-independent-recovery.md). El objetivo es detectar fallos aunque el servidor deje de responder y exigir evidencia del borrado efectivo. No hay programación, destinos de mensajería ni conexiones a proveedores.

## Reproducir el ensayo

Desde `server/`, completar la [preparación de PostgreSQL, Swift y el entorno Python](../../server/recovery/README.md#repetir-el-ensayo). Ejecutar como usuario normal.

```bash
python3 recovery/check_archive_tests.py
./recovery/rehearse.sh --monitor
```

El segundo comando levanta un servidor Debug nuevo en loopback, un PostgreSQL de pruebas y un suscriptor por socket privado. Activa exclusivamente en este clúster el registro de bajas de #54-A y la réplica de #54-G. Las escrituras de preparación, inyección de fallos y limpieza corresponden al ensayo. El [monitor](../../server/recovery/monitor.py) utiliza transacciones de solo lectura y los [indicadores SQL](../../server/recovery/observations.sql) devuelven booleanos. Para comprobar la continuidad compara además los contadores e identidad de las instancias en memoria.

El resultado exigido es `PASS local monitoring`. El ensayo elimina sus archivos, claves y bases al salir. No inicia una aplicación contra datos restaurados.

## Señales y respuesta

| Señal | Condición de aviso en el laboratorio | Primera actuación |
| --- | --- | --- |
| HTTP | `/hello` no devuelve 200 y el texto esperado, tarda al menos 1 s o falla la conexión | Comprobar proceso, red y dependencias. El endpoint solo demuestra respuesta HTTP. |
| Base de datos | Acceso fallido, origen inesperado o consulta incompleta | Revisar conexión, migraciones y disparador. Mantener activos los avisos cuya resolución no se pueda medir. |
| Trabajo de baja | Trabajo ejecutable con al menos 10 minutos de retraso sin concesión vigente o purga pendiente a las 24 horas | Revisar el trabajador, bloqueos y reintentos. Mantener el bloqueo de acceso y el comprobante. No borrar el trabajo por antigüedad. |
| Identidad y revocación | Preparación de 30 minutos, desafío vencido, material de revocación o trabajo pendiente tras 7 días, identidad presente 5 minutos después del resultado | Revisar el trabajador y el resultado de Apple. La retirada del token no demuestra revocación confirmada. |
| Comprobantes | Seguimiento terminal vencido o de 7 días, huella de sesión vencida o con más de 30 días por delante | Verificar purga y reloj. La huella puede renovarse al purgar. Sin hora de creación, su plazo original necesita una prueba de ciclo completo. |
| Copias e historial | Fallo explícito, ausencia o antigüedad de 25 h para copia diaria y 2 h para exportación horaria. Versión ausente, dañada o de 14 días. Registro de baja de 14 días | Verificar ambos depósitos, caducidad y cobertura desde la instantánea. Una ejecución correcta no oculta un archivo dañado. |
| Testigo | Se pierde sincronía, cambia la instancia o difieren origen, posición o límite inferior. Hueco en el registro | Aislar la restauración. Repetir la muestra sin escritores para descartar una carrera entre lecturas. No dar por cubiertas las bajas pendientes. |
| Capacidad | Menos de 1 GiB libre en el volumen local, ranura perdida o al menos 512 MiB de WAL retenido por la ranura del ensayo | Revisar ritmo de escritura, consumidor y espacio. No retirar la ranura sin preservar la continuidad. |
| Supervisor | No hay muestra, se recibió hace 10 minutos o está en el futuro. Entrega pendiente o fallida | Intervenir desde fuera del servidor y comprobar servicio, reloj y los dos destinos. |
| Retención externa | Una fuente del inventario carece de evidencia válida | Ejecutar el verificador de abajo. Mantener abierta la decisión de alojamiento. |

Los [plazos de producto](../architecture/account-deletion.md) se distinguen de los umbrales propuestos para latencia, cola, espacio, vigilancia y escalado. Calibrar estos últimos con el tráfico y volumen elegidos. La comprobación de vencimientos es estricta y puede coincidir con el intervalo de cinco segundos del trabajador. Repetir la muestra y conservar la primera señal. El registro de 14 días corresponde al laboratorio.

## Ejecución y avisos

El script proporciona las rutas privadas y credenciales efímeras. Los comandos siguientes describen la interfaz dentro del laboratorio. El operador externo debe ejecutar el control de ausencia aunque falle el proceso de muestreo.

| Comando desde `server/` | Ejecución propuesta |
| --- | --- |
| `python3 recovery/monitor.py record daily ok` o `failed` | Tras la copia diaria. Usar `ok` solo después de comprobar ambos depósitos. |
| `python3 recovery/monitor.py record checkpoint ok` o `failed` | Tras cada exportación horaria y su verificación. |
| `python3 recovery/monitor.py check` | Cada 5 minutos y tras un incidente. Usa los parámetros de #54-G, `SL_HTTP_PORT` y la base local fija del ensayo. |
| `python3 recovery/monitor.py watch` | Cada minuto desde otro proceso. Solo requiere `SL_LAB` y acceso a los directorios del supervisor y sus buzones. |

Una tarea fallida registra el aviso de inmediato. Ni un reintento ni el vigilante renuevan el latido de `check`. Los controles devuelven estado distinto de cero ante incidencias. El estado de salida y la marca fija `ALERT monitor_failed` deben vigilarse también desde fuera si falla el propio supervisor.

El [registro local de avisos](../../server/recovery/alerts.py) persiste las transiciones en SQLite antes del envío. Una incidencia abre un aviso en `primary`. Los sondeos repetidos no duplican avisos. A los 15 minutos sin resolución se escala a `secondary` incluso si falta el primer buzón. Comprobar la recuperación cierra la incidencia y avisa también al suplente si hubo escalado. Una lectura fallida no resuelve los incidentes sin medición. La cola reintenta entregas y comprueba los bytes del recibo. Los eventos y archivos gestionados se retiran a los 14 días durante un sondeo. El estado de incidencias abiertas permanece hasta su resolución. No se garantiza borrado físico del almacenamiento subyacente.

Solo viajan código de señal, transición y hora. No enviar identificadores, direcciones IP, rutas de usuario, textos, tokens, contenido de solicitudes ni excepciones. En el ensayo la entrega equivale a verificar un archivo privado. No acredita recepción humana.

## Verificar la retención fuera de línea

Generar una plantilla vacía por entorno fuera del repositorio. Reemplazar `sandbox` por `production` para el inventario correspondiente. La plantilla vacía debe bloquear la validación.

```bash
umask 077
inventory=$(mktemp)
python3 recovery/retention.py sandbox --template > "$inventory"
python3 recovery/retention.py sandbox "$inventory"
```

El [verificador](../../server/recovery/retention.py) no consulta al proveedor. Lee un JSON de hasta 64 KiB. Requiere 15 fuentes en `surfaces` que abarcan aplicación, HTTP, compilación, despliegue, DNS, red, base de datos, borde, monitorización, copias, versiones, réplicas, WAL, historial de bajas y soporte. En cada fuente consolidar el peor caso de todas las ubicaciones. En el laboratorio solo se admite el inventario ficticio `lab` en `supervisor/retention.json`.

| Campo | Evidencia necesaria |
| --- | --- |
| `observed` | Instante UTC del inventario completo. Todos los tiempos son segundos enteros Unix. Actualizar antes de 24 horas. |
| `complete` | Verdadero solo con cobertura del almacenamiento real, incluidas versiones ocultas, réplicas y copias del proveedor. Una ventana de búsqueda parcial es insuficiente. |
| `limit` | Plazo efectivo máximo en días, hasta 30. Para `support`, meses naturales desde el cierre, hasta 12. Se exige el plazo declarado si es más corto. |
| `count`, `oldest` | Recuento de elementos retenidos y origen temporal del más antiguo. Usar cero y `null` únicamente tras verificar ausencia. Para soporte, contar los casos cerrados. No reiniciar el reloj al copiar o restaurar. |
| `marker`, `removed` | Hora de alta de una marca sintética y evidencia de retirada efectiva de la última ubicación. Para soporte contar desde el cierre. Exigir una retirada verificada en los últimos 30 días. |

1. En un ensayo autorizado, introducir una marca sintética por tipo de dato y verificar su presencia. Guardar la evidencia privada fuera del repositorio. El inventario agregado solo incluye las fechas.
2. Seguir la marca en origen, registros, exportaciones, versiones, réplicas, restauraciones aisladas y almacenamiento del proveedor. Comprobar que la política automática actúa dentro del plazo. Si solo se pierde visibilidad o se desconoce el instante de eliminación, dejar `removed` en `null`. No declarar completa una fuente sin verificarla.
3. Ejecutar el verificador. Solo el resultado `ok` en todas las fuentes permite salida cero. Una política excesiva devuelve `policy`, datos vencidos `overdue` y una eliminación tardía `late`. La falta de pruebas, su antigüedad o un formato o entorno incorrectos devuelven `unknown`, `stale` o `invalid`. Un resultado favorable depende de la veracidad del inventario y requiere revisar sus justificantes.
4. Si el proveedor no ofrece evidencia suficiente, mantener la limitación abierta. El [inventario previo de alojamiento](../legal/railway-cloudflare.md) documenta la diferencia entre visibilidad y conservación. No se ha actualizado mediante consultas nuevas. Los marcadores de idempotencia, derechos comerciales y excepciones de soporte requieren revisión específica.

## Evidencia y límites de puesta en servicio

En macOS arm64 con Swift 6.4.4 y PostgreSQL 18.7 se ensayaron caída HTTP, credenciales incorrectas, suscriptor desconectado, copia ausente, versión vencida detrás de una reciente y fallo de tarea. Se sembraron seis trabajos ficticios con el servidor parado. El monitor detectó la cola y los vencimientos sin alterar los trabajos. Al reiniciar, el trabajador real dejó cinco trabajos, una preparación vigente y la huella de control. Eliminó los desafíos y tokens vencidos. Se verificaron aperturas y resoluciones sin valores de las filas.

Antes de habilitarlo en un alojamiento hacen falta identidades de mínimo privilegio, separación física y de entornos, sondas externas de HTTPS y certificado, métricas agregadas de tráfico y errores 5xx, capacidad por volumen, programador y vigilante fuera del dominio de fallo. Acordar responsable, suplente, confirmación y tiempo de respuesta. Probar pérdida del servidor y del primer canal, entrega real, limpieza del sistema de avisos y verificación del borrado con cada proveedor. No autorizar despliegue ni reapertura a partir de este laboratorio.
