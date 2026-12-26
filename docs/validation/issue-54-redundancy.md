# Smart List · Recuperar la redundancia después de una promoción · #54-P

26 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#75](https://github.com/JFrancoG/SmartShoppingList/pull/75) en `b163dc3`.

## Cuándo considerar recuperada la redundancia

Después de la [partición de #54-O](issue-54-network-partition.md), el servidor promovido acepta escrituras de prueba, pero todavía carece de réplica. Este ensayo comprueba que una **réplica nueva construida desde ese servidor** conserva tanto el artículo anterior a la promoción como otro confirmado después. Durante una nueva caída del escritor, la réplica debe seguir en modo de solo lectura y conservar ambos recibos. Al finalizar, los dos servidores deben volver a estar sincronizados.

| Clúster temporal | Función y comprobación |
|---|---|
| `source` | Origen antiguo. Se mantiene aislado tras reiniciar. El canal de administración confirma el rechazo de clientes y la ausencia de sesiones y transacciones preparadas en la base de la aplicación. |
| `target` | Réplica promovida por #54-O y único escritor de la aplicación. Proporciona la copia física inicial y los cambios posteriores. |
| `replacement` | Tercer clúster en un directorio nuevo. Debe seguir al escritor promovido y rechazar escrituras incluso cuando este deja de responder. |

## Repetir el ensayo

Desde `server/`, como usuario normal, preparar los [requisitos del laboratorio](../../server/recovery/README.md#repetir-el-ensayo). Incluir `pg_basebackup`, `pg_verifybackup` y `pg_waldump` de PostgreSQL 18 en `PATH`. Los tres clústeres y sus credenciales se crean en un directorio privado temporal.

```bash
swift build --build-tests --force-resolved-versions --jobs 3
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py redundancy
```

Para ver la salida de Swift se puede ejecutar `./recovery/rehearse.sh --redundancy`. El [ejecutor de CI](../../server/recovery/ci_rehearsals.py) requiere salida cero y estas cinco líneas en orden, una sola vez cada una.

```text
PASS partition, live primary, lingering session and stale standby blocked
PASS partition, replay through fence and old primary rejected after restart
PASS redundancy, verified rebuild from promoted writer and synchronous replay
PASS redundancy, both receipts on read-only replacement after writer outage
PASS redundancy, synchronized restart and idempotent retries
```

## Qué se comprueba

1. La [prueba Swift](../../server/Tests/SmartShoppingListServerTests/IntegratedRecovery.swift) ejecuta la partición, la promoción, el retorno del origen y el reinicio del destino de #54-O. El [coordinador](../../server/recovery/redundancy.py) verifica las marcas de finalización, la identidad del escritor, el inventario de las tablas públicas y el aislamiento del origen antes de iniciar la copia.
2. El laboratorio rechaza un directorio ocupado o enlazado y exige una copia física verificada. Utiliza una credencial nueva de replicación. Comprueba que el rol anterior sigue inhabilitado en el escritor, que existe un único emisor síncrono y que el receptor sigue el socket, puerto, sistema y línea temporal previstos. Se rechazan tanto la ausencia de réplica como una sesión con confirmación exclusivamente local.
3. Al parar la réplica, una escritura de control debe quedar esperando en `SyncRep`. Solo se acepta su confirmación al recuperar la conexión y observar el cambio en la nueva instancia. Se descarta la identidad del arranque anterior. A continuación se pausa la aplicación del WAL. El escritor debe seguir esperando aunque la réplica ya haya recibido los bytes. Al reanudar, el inventario inicial debe quedar intacto.
4. Vapor añade «Avena» al mismo grupo que «Arroz» con otro identificador de operación. Tras recibir el nuevo HTTP 201, el cliente conserva el cuerpo y se detiene inmediatamente el PostgreSQL promovido con Vapor aún en ejecución. No se hace una consulta final al escritor. Si falta el recibo o ha cambiado el proceso previsto se cancela la parada.
5. Con el escritor detenido y el origen antiguo aislado, la réplica debe conservar los cinco artículos de la lista, los dos recibos vinculados a los artículos correctos, las doce migraciones, las sesiones, los permisos y las bajas. Se comprueba que rechaza una escritura real. Se registra la huella de las tablas públicas para contrastarla tras el reinicio.
6. Vuelve a arrancar el mismo escritor con sus datos. Se exige un proceso nuevo, la misma réplica, sincronía efectiva y una segunda comprobación con el WAL pausado. El cliente reintenta ambas altas con los identificadores originales. Cada respuesta debe repetir su HTTP 201 y su cuerpo exacto. Los dos inventarios deben permanecer iguales al observado durante la caída.

## Evidencia local

En macOS arm64 con Swift 6.4.4 y PostgreSQL 18.7 pasaron dos ejecuciones consecutivas del coordinador con los cinco marcadores. Las 61 pruebas Python pasaron sin omisiones. La suite ordinaria de Swift registró 215 pruebas en 14 suites con cuatro omisiones previstas. Pasaron por separado los ensayos de partición, pérdida del origen, cambio planificado, recuperación integral desde tres y ocho migraciones y capacidad pequeña. La [CI remota](../setup/ci.md#recovery-checks) queda pendiente.

## Alcance operativo

El ensayo utiliza tres clústeres desechables en una sola máquina, sockets Unix privados y datos sintéticos. La copia física temporal carece de cifrado propio. Se mantienen las [copias cifradas independientes](issue-54-independent-recovery.md). El tramo entre la promoción y la sincronización de la nueva réplica sigue expuesto a la pérdida del nuevo escritor. Las operaciones de control prueban dos conexiones concretas y la configuración del laboratorio. El ensayo no impone una política a todos los escritores de un despliegue.

En un alojamiento real habría que mantener el origen excluido, verificar dominios de fallo independientes, custodiar y rotar credenciales, supervisar espacio y retraso del WAL y medir cuánto tiempo se trabaja sin redundancia. La confirmación síncrona puede bloquear la aplicación si la réplica falla. Queda acordar cómo gestionar esa interrupción antes de abrir tráfico. La segunda caída conserva el disco del escritor y se resuelve mediante reinicio. La tercera instancia se mantiene en solo lectura. El laboratorio no cambia el tráfico ni contacta con Railway o Apple.
