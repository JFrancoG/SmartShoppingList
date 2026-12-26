# Smart List · Relevo de tareas durante el cambio de servidor · #54-T

26 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#79](https://github.com/JFrancoG/SmartShoppingList/pull/79) en `e0b9bb9`.

## Qué protege el ensayo

Al cambiar el tráfico, el servidor anterior puede seguir esperando una respuesta de Apple. **El destino debe respetar la reserva vigente de cada baja.** Cuando recupera una tarea caducada, una respuesta tardía del origen ya no puede confirmar ni borrar la credencial que sigue pendiente.

| Momento | Condición de aceptación |
|---|---|
| Permiso de instancia caducado, tráfico pausado o destino en comprobación | Rechazar la adjudicación de una tarea disponible. El intento falla por la regla de admisión del laboratorio. Una cola vacía no sirve como prueba. |
| Destino verificado, con una baja nueva y otra reservada | Purgar la cuenta nueva una sola vez. Mantener intacta la reserva anterior. Bloquear la reversión automática en la misma transacción que adjudica el primer trabajo al destino. |
| Reserva vencida y respuesta del destino perdida | Guardar la misma credencial pendiente y programar su reintento. Comparar todas las tablas públicas antes y después de la respuesta tardía del origen. |
| Origen reiniciado o instancia distinta en el destino | Rechazar ambos intentos aunque haya trabajo listo. Solo la instancia admitida completa el reintento. |
| Notificación repetida | Observar HTTP 503 durante la pausa y la comprobación, y HTTP 204 en ambas entregas al destino activo. Exigir una sola recepción, una suscripción y un acceso para la cuenta esperada. |

## Reproducción local

Desde `server/`, seguir los [requisitos del laboratorio](../../server/recovery/README.md#repetir-el-ensayo). Incluir `pg_basebackup`, `pg_verifybackup` y `pg_waldump` de PostgreSQL 18 en `PATH`.

```bash
swift build --build-tests --force-resolved-versions --jobs 3
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py workers
```

Para diagnóstico, ejecutar `./recovery/rehearse.sh --workers`. El [ejecutor de CI](../../server/recovery/ci_rehearsals.py) requiere nueve marcas únicas y ordenadas. Dos corresponden a la [partición](issue-54-network-partition.md), dos a la [reconstrucción de la réplica](issue-54-redundancy.md) y cinco al relevo. La última requiere que Swift valide el recibo original y las sesiones después de recrear la aplicación.

## Secuencia y comprobaciones

1. El [coordinador](../../server/recovery/workers.py) verifica el escritor promovido y la réplica síncrona. Reutiliza la tabla de [cambio de tráfico](issue-54-traffic-cutover.md) y las comprobaciones HTTP de identidad sobre sockets Unix privados. En la base desechable añade un disparador para autorizar nuevas reservas y otro para registrar cada eliminación en `users`.
2. El [escenario Swift](../../server/Tests/SmartShoppingListServerTests/WorkerHandoff.swift) ejecuta el [trabajador real](../../server/Sources/SmartShoppingListServer/AccountDeletion/AccountDeletionWorker.swift) con conexiones separadas por instancia. El origen retoma la baja pendiente de la fase anterior. El doble de Apple confirma la primera revocación y retiene la respuesta de la segunda. Se acepta otra baja antes de pausar.
3. En la pausa y durante la verificación se prueban los rechazos con una tarea disponible. Tras abrir el destino, su trabajador procesa la segunda baja. Se contrasta el identificador de la cuenta eliminada con el de la tarea adjudicada y se verifica que sigue pendiente la revocación anterior.
4. Solo se adelantan los vencimientos ficticios de la prueba. Se fuerza la caducidad de la reserva de dos minutos y se pierde la respuesta al reintento. Tras recibir la respuesta tardía del origen, se exige el mismo inventario. Se adelanta el reintento diferido y se recrea el origen con su identificador anterior. También se ensaya otra instancia del destino sin autorización.
5. Se comprueban cuatro adjudicaciones y una sola purga durante el relevo. Quedan tres bajas confirmadas, incluida la ya completada antes de esta fase, sin reservas ni credenciales de revocación pendientes. La notificación de prueba pasa por la ruta HTTP de App Store. Repetirla debe conservar el inventario completo del escritor y la réplica. Se intenta y rechaza la vuelta al origen.

## Verificación local

En macOS arm64 con Swift 6.4.4 y PostgreSQL 18.7, dos ejecuciones consecutivas del [coordinador](../../server/recovery/ci_rehearsals.py) completaron las nueve marcas. Pasaron 90 pruebas Python sin omisiones. La suite ordinaria de Swift registró 215 pruebas en 14 suites con cuatro omisiones previstas para ensayos independientes.

También pasaron los nueve ensayos anteriores de tráfico, disponibilidad, respuestas perdidas, redundancia, partición, pérdida del origen, escritor único, recuperación integrada desde tres y ocho migraciones y capacidad pequeña. La preparación local del directorio de CI incluyó los archivos fijados de #65 y #66. La ejecución remota en Linux queda pendiente.

## Alcance operativo

El entorno `.testing` invoca `runNext()` de forma controlada. Las instancias de Vapor comparten proceso y máquina. La etiqueta de conexión identifica la instancia en la prueba y carece de valor como credencial. La regla de admisión y los registros de comprobación existen solo en la base temporal. Las solicitudes externas pueden repetirse aunque el resultado persistente sea único.

En el alojamiento quedan pendientes la exclusión entre procesos y máquinas, la identidad de cada instancia, el arranque y parada automáticos del trabajador, el mantenimiento periódico de la cola y la entrega real de notificaciones. Se mantiene la [restricción de una réplica de aplicación](../setup/shared-shopping.md#https-y-alojamiento). El ensayo utiliza datos ficticios y dobles de Apple. No despliega ni modifica Railway.
