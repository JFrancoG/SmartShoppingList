# Smart List · Vigilancia del archivado WAL y protección de escrituras · #54-Z

27 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#85](https://github.com/JFrancoG/SmartShoppingList/pull/85) en `68d3ff5`.

## Qué se comprueba

Con un único origen PostgreSQL 18 y los dos depósitos de [#54-Y](issue-54-point-in-time-recovery.md), el ensayo deja de admitir cambios de compra antes de agotar los 15 minutos de pérdida propuestos en [#54-X](issue-54-hosting-capacity.md). También verifica que la pérdida del testigo síncrono impide aceptar una baja. El escenario termina destruyendo el origen y recuperando dos estados distintos de compra.

Se limita al laboratorio. La aplicación en producción conserva su comportamiento actual.

## Repetición

Seguir los [requisitos locales](../../server/recovery/README.md#repetir-el-ensayo) con PostgreSQL 18, Swift 6.4 y Python 3.11.4 o posterior. Ejecutar como usuario normal desde `server/` en un sistema de archivos que respete permisos Unix.

```bash
python3 -m venv recovery/.venv
source recovery/.venv/bin/activate
python3 -m pip install --only-binary=:all: -r recovery/requirements.txt
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py wal-coverage
```

Para diagnóstico local, `bash recovery/rehearse.sh --wal-coverage` conserva la salida de Swift en la consola. No se admiten direcciones de bases remotas ni depósitos del usuario. La prueba genera identidades y datos sintéticos, usa loopback para el cliente de prueba y sockets Unix para los procesos de recuperación. Los permisos se cambian solo en depósitos recién creados en el directorio temporal. El ejecutor elimina el laboratorio al terminar.

## Decisión por observación

El [observador](../../server/recovery/wal_coverage.py) mantiene el último punto acreditado durante la ejecución. El origen inserta una marca de control y fuerza el cierre del segmento. El observador comprueba el identificador de sistema, la base física, la continuidad y autenticidad de los segmentos en los dos depósitos, los fallos del archivador, la cola de archivos pendientes, el espacio libre y la continuidad del testigo. La edad se cuenta desde la generación de la marca. Ni la fecha del fichero ni un reintento tardío rejuvenecen el punto.

| Condición del laboratorio | Respuesta |
| --- | --- |
| Inicio o cobertura desconocida | Denegar hasta comprobar un punto reciente en ambos depósitos |
| Vigilancia normal | Muestrear cada minuto y generar una marca cada cuatro minutos en la secuencia de poco tráfico |
| Fallo de archivado | Avisar en cuanto se observe el fallo. Conservar como referencia el último punto íntegro |
| 5 minutos desde ese punto | Abrir aviso de retraso en el buzón principal |
| 10 minutos | Escalar al segundo buzón, incluso si la primera observación ya llega tarde |
| 14 minutos | Dejar de renovar el permiso de escritura. Reservar un minuto frente al límite propuesto de 15 |
| Silencio del observador durante 2 minutos | El permiso caduca por reloj de PostgreSQL. Otro proceso comprueba la ausencia de señales sin credenciales de base |
| Inconsistencia de un punto ya acreditado, espacio desconocido o inferior a 1 GiB, o 32 archivos pendientes | Revocar el permiso en la observación. Avisar de presión desde dos pendientes o 512 MiB de WAL |
| Pérdida del testigo | Rechazar la aceptación de una baja al confirmar la transacción. El observador también cierra la admisión al detectar la pérdida |

Los plazos por minutos usan un reloj de prueba que avanza sin alterar el sistema. Las operaciones de PostgreSQL, las esperas del archivador, los cambios de permisos y la caducidad durante una transacción son reales. El ensayo acorta ese permiso a 500 ms y mantiene la transacción abierta 600 ms. La vigencia ordinaria se limita al menor de 120 segundos y el margen que queda hasta el minuto 14.

Los [disparadores diferidos](../../server/recovery/wal_guard.sql) se instalan solo en la base desechable y comprueban la vigencia al confirmar cambios en `items` y en la transición de `account_deletion_jobs.accepted_at`. La autorización se vincula al arranque del origen. Para una baja se comprueba además la réplica lógica síncrona esperada y `remote_apply`. No se reduce el nivel de confirmación. Las comprobaciones de identidad del suscriptor, huecos y posición se realizan también desde el observador.

## Fallos y recuperación

1. El [coordinador](../../server/recovery/rehearse_wal.py) intenta escribir antes del primer punto acreditado. Tras abrir el permiso, desactiva la suscripción del testigo, intenta aceptar una baja y comprueba el rechazo específico sin avance del cursor. Reactiva la suscripción y acredita otra marca.
2. Una transacción iniciada mientras el permiso estaba vigente intenta confirmar después de su vencimiento. Se verifica el rechazo y se comprueba que los tres artículos siguen siendo «Arroz». El supervisor detecta el silencio y se verifica su recuperación.
3. Se mantiene la lectura y se retira la escritura del segundo depósito. El primer destino recibe el segmento, PostgreSQL registra el fallo y la cobertura no avanza. Se interrumpe también la escritura del primer depósito. Se provocan nuevos segmentos sin compras, se miden la cola y el volumen de WAL y se verifican entrega, escalado y rechazo de escrituras. Los [avisos locales de #54-H](issue-54-monitoring-retention.md) conservan los recibos y evitan duplicar transiciones.
4. Al recuperar los permisos se espera a que PostgreSQL reintente las entregas. Vaciar la cola con las marcas atrasadas mantiene el bloqueo y el incidente abierto. Para reabrir se exige una marca posterior al bloqueo, de menos de cinco minutos, con ambas copias íntegras, cola vacía, espacio suficiente y testigo válido. Se comprueba el cierre en ambos buzones.
5. Con el último segmento intacto se oculta uno anterior en el segundo depósito. La pérdida de continuidad revoca el permiso de inmediato al muestrear. Reponer el archivo viejo por sí solo no permite escribir. Tras verificar otra marca se confirma «Avena» y se vuelve a archivar.
6. Se conserva el caso de pérdida de #54-Y. Se confirma «Sal» en el segmento abierto y se pierde junto con el origen, la clave activa y el primer depósito. La recuperación más reciente debe contener «Avena» y la última marca de control. La restauración por hora debe mostrar «Pan». En cuarentena se retiran los disparadores exclusivos del origen antes de ejecutar el purgador local. Ambos destinos deben respetar las dos bajas y conservar la cuenta de control.

## Resultados locales

En macOS arm64 con Swift 6.4.4 pasaron los 145 controles Python, el ensayo nuevo y las regresiones de monitorización y recuperación a un instante. La compilación mostró el [aviso conocido de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571). Se comprobó el flujo de CI localmente. La ejecución remota depende de publicar la rama.

| PostgreSQL | Fallos de archivado observados | Pendientes al bloquear / al terminar | WAL de la cadena | Desde la pérdida hasta verificar el último corte | Segundo corte con WAL preparado |
| --- | ---: | ---: | ---: | ---: | ---: |
| 18.6 | 1 | 5 / 0 | 15 segmentos, 240 MiB | 1,159 s | 0,652 s |
| 18.7 | 1 | 5 / 0 | 15 segmentos, 240 MiB | 1,177 s | 0,651 s |

El [control de CI](../../server/recovery/ci_rehearsals.py) requiere salida cero, cinco marcas WAL y cinco PITR en orden, sin repeticiones. El informe `WAL` recoge la cola y el tamaño de `pg_wal` al bloquear, fallos registrados, segundo de bloqueo y pendientes finales. `PITR` mide la cadena necesaria para restaurar y los tiempos de ambos recorridos. El volumen de la cadena refleja cierres forzados. No representa una tasa diaria.

## Antes de aplicar estos umbrales

- Los dos depósitos, testigo, observador y buzones comparten equipo. Validar fuera del proveedor la recepción de avisos, la guardia, los permisos, la persistencia del último punto acreditado y la resistencia a un retroceso del comprobante.
- El ejercicio prueba un intervalo corto de una línea temporal. Quedan la rotación de bases y segmentos, los cambios de línea temporal, la retención y la eliminación efectiva en cada destino. No retirar un segmento del que dependa una base vigente.
- Falta validar todas las rutas de escritura, tareas en segundo plano, concurrencia, transacciones con confirmación incierta y efectos externos. La política conservadora de este ensayo puede bloquear también acciones legítimas. Acordar cómo se informa y reintenta cada operación antes de adoptar la política.
- Medir con carga sostenida y latencia entre máquinas independientes. Los tiempos locales excluyen detección externa, provisión, tráfico público, clientes instalados y reapertura. Los objetivos de 15 minutos de pérdida ordinaria y cuatro horas de recuperación siguen pendientes de aprobación y validación.
