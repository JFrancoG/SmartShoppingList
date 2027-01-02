# Recuperación local de Smart List · #54-A, #54-G, #54-H, #54-I, #54-J, #54-K, #54-L, #54-M, #54-N, #54-O, #54-P, #54-Q, #54-R, #54-S, #54-T, #54-U, #54-V, #54-W, #54-X, #54-Y, #54-Z, #54-AA, #54-AB, #54-AC, #54-AD, #54-AE, #54-AF, #54-AG, #54-AH, #54-AI, #54-AJ, #54-AK, #54-AL, #54-AM, #54-AN, #54-AO, #54-AP, #54-AQ, #54-AR, #54-AS, #54-AT, #54-AU, #54-AV, #54-AW, #54-AX, #54-AY, #54-AZ, #54-BA, #54-BB, #54-BC, #54-BD, #54-BE, #54-BF, #54-BG, #54-BH, #54-BI, #54-BJ, #54-BK, #54-BL, #54-BM, #54-BN, #54-BO, #54-BP, #54-BQ, #54-BR, #54-BS, #54-BT, #54-BU y #54-BV

Este laboratorio usa datos ficticios y clústeres desechables de PostgreSQL 18. Solo el origen acepta TCP en loopback. El destino y el testigo de #54-G solo escuchan en sockets Unix privados. El cliente de recuperación exige un socket local incluso para el origen. No se llama al proveedor de identidad ni se habilita tráfico. En #54-K, #54-L, #54-M, #54-N, #54-O, #54-P, #54-Q, #54-R, #54-S, #54-T, #54-U, #54-V, #54-AB, #54-AC, #54-AD, #54-AE, #54-AF, #54-AG, #54-AH, #54-AI, #54-AJ, #54-AK, #54-AL, #54-AM, #54-AN, #54-AO, #54-AQ, #54-AR, #54-AS, #54-AT, #54-AU, #54-AV, #54-AW, #54-AX, #54-AY, #54-BA, #54-BB, #54-BC, #54-BD, #54-BE, #54-BF, #54-BG, #54-BH, #54-BI, #54-BJ, #54-BM, #54-BO, #54-BP, #54-BQ, #54-BR, #54-BS, #54-BT, #54-BU y #54-BV todos los clústeres usan exclusivamente sockets privados y la aplicación se ejecuta en modo de pruebas. #54-R, #54-S, #54-T, #54-U, #54-V, #54-AW, #54-AX, #54-AY, #54-BA, #54-BB, #54-BC, #54-BD, #54-BE, #54-BF, #54-BG, #54-BH, #54-BI, #54-BJ, #54-BM, #54-BO, #54-BP, #54-BQ, #54-BR, #54-BS, #54-BT, #54-BU y #54-BV también utilizan HTTP sobre sockets Unix privados.

## Repetir el ensayo

Desde `server/`, con Swift 6.4, Python 3.11 o posterior y los binarios de PostgreSQL 18 en `PATH`, ejecutar como usuario normal.

```bash
python3 -m venv recovery/.venv
source recovery/.venv/bin/activate
python3 -m pip install --only-binary=:all: -r recovery/requirements.txt
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
./recovery/rehearse.sh
./recovery/rehearse.sh --loss
python3 recovery/ci_rehearsals.py pitr
python3 recovery/ci_rehearsals.py wal-capacity
python3 recovery/ci_rehearsals.py wal-coverage
python3 recovery/ci_rehearsals.py wal-rotation
python3 recovery/ci_rehearsals.py wal-promotion
python3 recovery/ci_rehearsals.py wal-writes
python3 recovery/ci_rehearsals.py timeline-rotation
python3 recovery/ci_rehearsals.py witness-handoff
python3 recovery/ci_rehearsals.py witness-recovery
python3 recovery/ci_rehearsals.py receipt-continuity
python3 recovery/ci_rehearsals.py interrupted-deletion
python3 recovery/ci_rehearsals.py receipt-recovery
python3 recovery/ci_rehearsals.py joint-handoff
python3 recovery/ci_rehearsals.py pending-handoff
python3 recovery/ci_rehearsals.py dual-loss
python3 recovery/ci_rehearsals.py evidence-retention
python3 recovery/ci_rehearsals.py retained-recovery
python3 recovery/ci_rehearsals.py coordinated-retention
python3 recovery/ci_rehearsals.py live-rotation
python3 recovery/ci_rehearsals.py live-deletions
python3 recovery/ci_rehearsals.py live-backups
python3 recovery/ci_rehearsals.py live-promotion
python3 recovery/ci_rehearsals.py interrupted-backup
python3 recovery/ci_rehearsals.py promotion-deletions
python3 recovery/ci_rehearsals.py http-deletions
python3 recovery/ci_rehearsals.py client-restart
python3 recovery/ci_rehearsals.py inflight-coverage
python3 recovery/ci_rehearsals.py registry-load
python3 recovery/ci_rehearsals.py bounded-admission
python3 recovery/ci_rehearsals.py traffic-readiness
python3 recovery/ci_rehearsals.py mixed-load
python3 recovery/ci_rehearsals.py selective-admission
./recovery/rehearse.sh --reconcile
./recovery/rehearse.sh --monitor
python3 recovery/ci_rehearsals.py integrated
python3 recovery/ci_rehearsals.py capacity
python3 recovery/ci_rehearsals.py cutover
python3 recovery/ci_rehearsals.py origin-loss
python3 recovery/ci_rehearsals.py partition
python3 recovery/ci_rehearsals.py redundancy
python3 recovery/ci_rehearsals.py outcomes
python3 recovery/ci_rehearsals.py availability
python3 recovery/ci_rehearsals.py traffic
python3 recovery/ci_rehearsals.py workers
python3 recovery/ci_rehearsals.py identity
python3 recovery/ci_rehearsals.py domains
```

Los [dos trabajos de recuperación](../../docs/setup/ci.md#recovery-checks) de Linux amd64 se ejecutan en paralelo. Los 21 ensayos de `recovery-backups` incluyen copias, archivado WAL y promociones en plena rotación. En este trabajo se ejecuta `bounded-admission` entre `registry-load` y `traffic-readiness`. Los 29 ensayos de `recovery-continuity` incluyen bajas, carga mixta, comparación de políticas de admisión, continuidad del servicio, monitorización y migraciones. Cada uno prepara su propio entorno y ejecuta los [controles de recuperación](check_archive_tests.py) antes de compilar. El ejecutor exige un mínimo por módulo y rechaza omisiones y fallos esperados. Para reproducir los ensayos en local, usa los binarios de PostgreSQL indicados. El instalador de PostgreSQL de CI se reserva para un entorno desechable.

El ensayo original de #54-A requiere que pase la prueba Swift `localRecoverySource` y que al final aparezca `PASS isolated restore`. El script elimina su directorio temporal al salir. Los tests ordinarios omiten esta prueba, el ensayo anterior de Docker, la prueba integral de #54-K y el escritor de #54-M. La herramienta Python queda fuera del contexto Docker y la ruta Swift de reaplicación solo se compila en Debug.

1. Preparar las migraciones reales, tres cuentas y tres grupos con tres productos cada uno. Una baja ya está aceptada pero pendiente de purga. Otra cuenta prepara su baja sin aceptarla todavía.
2. Instalar el registro en el origen de prueba. Verificar que la reversión de una aceptación no deja un hueco. Generar la primera copia y comprobarla.
3. Ejecutar el trabajador de la baja pendiente. Aceptar la segunda baja y purgarla con el servicio y trabajador reales y un doble de Apple. Detectar el desfase del historial y exportarlo. Guardar el corte observado directamente en el origen.
4. Simular la desactivación del disparador, la caducidad de registros y la pérdida de una posición. Apagar el origen y eliminar la clave activa.
5. Con credenciales nuevas, rechazar la clave ausente y la errónea. Recuperar la clave de custodia antes de probar el corte de otro origen, la ruta inválida, los archivos alterados y el historial anterior al corte. Exigir el motivo previsto para cada rechazo y comprobar que el destino sigue vacío. Restaurar en la segunda instancia.
6. Comprobar que solo quedan la cuenta de control, su sesión, su autorización, su pertenencia al grupo, el grupo que administra y sus tres productos. Solo entonces se genera la marca temporal de éxito. La tabla `rehearsal_control` identifica al superviviente exclusivamente en la prueba. El purgador obtiene las bajas de la instantánea y del historial.

## Pérdida completa del servidor de origen · #54-G

El modo `--loss` exige `PASS total loss`. Crea otra instancia para recibir el registro de bajas. Usa replicación lógica nativa mediante el socket privado con un usuario temporal. Solo modifica la configuración de los clústeres recién creados en el laboratorio. Requiere que PostgreSQL 18 incluya soporte de replicación lógica.

1. Preparar la misma instantánea en la posición cero. Guardar dos versiones idénticas cifradas en depósitos distintos y comprobar ambas por lectura. Envolver la clave activa con AES Key Wrap de `cryptography` y una clave aleatoria de 256 bits. Guardar el sobre y la clave de envoltura por separado.
2. Replicar solo `local_history.cursor_state` y `local_history.acceptances`. Esperar a que ambas tablas estén listas y el suscriptor sea síncrono. Desconectarlo y observar una escritura sin cambio de valor en espera `SyncRep`. Volver a conectarlo y exigir que la escritura termine.
3. Purgar la primera cuenta. Aceptar la baja de la segunda y terminar el caso Swift antes de la segunda purga, sin exportar ni consultar el corte final del origen. Después de la limpieza habitual del marco de pruebas se detiene el clúster en modo inmediato y se eliminan sus datos, credenciales, archivos de trabajo, clave activa y primer depósito.
4. Crear un destino vacío con contraseña nueva. Rechazar un testigo distinto y comprobar la identidad y el arranque del testigo original. Desactivar la suscripción y leer su contador y sus filas en una misma transacción de solo lectura. El escenario conoce de forma independiente que hubo exactamente una aceptación posterior.
5. Recuperar la clave con ambos elementos de custodia. Exigir el rechazo del historial original válido pero atrasado y de otro con una posición ausente. Comprobar que no se ha creado ninguna base de restauración. Cifrar el historial recuperado del testigo y restaurar desde el segundo depósito. Exigir las mismas comprobaciones de supervivencia que en #54-A.

Consultar el [procedimiento de custodia y recuperación](../../docs/validation/issue-54-independent-recovery.md) para interpretar los resultados, la pérdida simultánea de componentes y las condiciones pendientes de operación.

## Recuperación a un instante concreto · #54-Y

Con `pg_basebackup`, `pg_verifybackup`, `pg_waldump` y `pg_isready` de PostgreSQL 18 en el mismo PATH, ejecutar `python3 recovery/ci_rehearsals.py pitr`. Usar Python con soporte de `tarfile` para el filtro `data` (3.11.4 o posterior). La [guía del ensayo](../../docs/validation/issue-54-point-in-time-recovery.md) explica los dos cortes, las bajas y el informe `PITR`. Se empieza con un clúster nuevo, sin argumentos de red ni rutas de copias externas. La copia física y sus segmentos cifrados se descartan al finalizar.

## Capacidad y coste del archivo WAL · #54-AP

Ejecutar `python3 recovery/ci_rehearsals.py wal-capacity` con los requisitos de #54-Y. El [ensayo](../../docs/validation/issue-54-wal-capacity.md) mide tres perfiles y restaura dos puntos de una cadena real de más de 16 segmentos. Proyecta los 5.040 intervalos de 14 días, contrasta sus nombres con PostgreSQL y calcula capacidad y coste de almacenamiento. Para cambiar el tamaño de la base diaria, la cuota de cada depósito o la tarifa sin repetir el ensayo, pasar el informe `WAL_CAPACITY` por la entrada estándar de `python3 recovery/wal_capacity.py --base-bytes 1000000000 --gb 150 --eur-gb-month 0.02`.

## Vigilancia del archivo WAL · #54-Z

Con los requisitos de #54-Y, ejecutar `python3 recovery/ci_rehearsals.py wal-coverage` sin privilegios de administrador. El [ensayo](../../docs/validation/issue-54-wal-coverage.md) cambia temporalmente los permisos de escritura de los dos depósitos desechables, comprueba los avisos locales y bloquea operaciones de prueba mediante disparadores instalados exclusivamente en el origen sintético. Se exigen las dos restauraciones de #54-Y, las diez marcas y los dos informes. Los plazos de aviso y bloqueo se simulan sin cambiar el reloj del sistema.

## Rotación de copias físicas y WAL · #54-AA

Con los requisitos de #54-Y, ejecutar `python3 recovery/ci_rehearsals.py wal-rotation`. El [ensayo de rotación](../../docs/validation/issue-54-wal-rotation.md) crea tres generaciones, restaura dos veces antes de retirar la primera y dos veces después. Interrumpe el proceso de limpieza entre los dos depósitos y comprueba la reanudación. Los plazos de conservación se simulan. Los archivos, la eliminación en directorios privados y las recuperaciones de PostgreSQL son reales. El programa solo admite el laboratorio desechable.

## Archivado tras promover la réplica · #54-AB

Con los requisitos de #54-Y, ejecutar `python3 recovery/ci_rehearsals.py wal-promotion`. El [ensayo de continuidad](../../docs/validation/issue-54-wal-promotion.md) pierde el origen y promueve una réplica física. Archiva la segunda línea temporal en ambos depósitos. Tras perder también el nuevo escritor y un depósito, recupera dos cortes desde la misma copia inicial. La limpieza de #54-AA se bloquea para esta cadena. Se exigen las dos bajas en ambas restauraciones.

## Protección de escrituras y tareas en segundo plano · #54-AC

Con los requisitos de #54-Y, ejecutar `python3 recovery/ci_rehearsals.py wal-writes`. El [ensayo de admisión](../../docs/validation/issue-54-wal-writes.md) retira un segmento necesario de una de las copias mientras se confirma una operación y queda pendiente una revocación simulada. Comprueba las tablas públicas, las respuestas HTTP, las bajas y la reanudación tras verificar una nueva marca en ambos destinos. Los disparadores se instalan únicamente en el origen desechable.

## Rotación después de una promoción · #54-AD

Con los requisitos de #54-Y, ejecutar `python3 recovery/ci_rehearsals.py timeline-rotation`. El [ensayo entre líneas temporales](../../docs/validation/issue-54-timeline-rotation.md) incorpora dos bases de la réplica promovida. Conserva el historial de la bifurcación y todo el WAL que necesita la base vigente más antigua. Condiciona la limpieza a restauraciones comprobadas, interrumpe el proceso entre depósitos y recupera ambas bases tras perder un depósito. El limpiador de #54-AA sigue rechazando por defecto los archivos con varias líneas.

## Transferencia del testigo de bajas · #54-AE

Con `pg_basebackup` y `pg_verifybackup` de PostgreSQL 18, ejecutar `python3 recovery/ci_rehearsals.py witness-handoff`. El [ensayo](../../docs/validation/issue-54-witness-handoff.md) registra una baja en el origen y otra tras promover la réplica con la misma suscripción lógica. Bloquea la aceptación hasta comprobar la continuidad del testigo. Tras perder ambos escritores restaura una copia anterior a las dos bajas y comprueba que solo permanece la cuenta de control.

## Reinicio y pérdida del testigo de bajas · #54-AF

Ejecutar `python3 recovery/ci_rehearsals.py witness-recovery`. El [ensayo](../../docs/validation/issue-54-witness-recovery.md) detiene el testigo después de la primera baja y elimina su clúster después de la segunda. El escritor debe conservar la ranura de replicación y un historial que coincida con la última confirmación independiente. El testigo reconstruido recibe una tercera baja. Tras perder el escritor, la restauración desde una copia anterior a las tres bajas conserva solo la cuenta de control.

## Comprobante independiente de cada baja · #54-AG

Ejecutar `python3 recovery/ci_rehearsals.py receipt-continuity`. El [ensayo](../../docs/validation/issue-54-receipt-continuity.md) añade al escritor y al testigo un tercer PostgreSQL que conserva una huella por baja. Interrumpe la aplicación del primer comprobante, comprueba la espera del servicio, descarta la respuesta y concilia la operación. Tras dos bajas concurrentes se pierde el escritor sin guardar un corte final. El diario del testigo debe coincidir con los comprobantes antes de restaurar.

## Interrupción de la confirmación de una baja · #54-AH

Ejecutar `python3 recovery/ci_rehearsals.py interrupted-deletion`. El [ensayo](../../docs/validation/issue-54-interrupted-deletion.md) cancela la espera de replicación, corta una conexión del servicio y pierde el escritor mientras el comprobante sigue pendiente. Contrasta la señal local con la evidencia externa, prueba el bloqueo del trabajador y exige que un segundo intento de recuperación respete la cuarentena. Tanto el filtro de respuestas como la autorización del trabajador solo existen en este laboratorio.

## Pérdida completa del registro de comprobantes · #54-AI

Ejecutar `python3 recovery/ci_rehearsals.py receipt-recovery`. El [ensayo](../../docs/validation/issue-54-receipt-recovery.md) destruye el registro tras dos bajas. Reconstruye el suscriptor desde el escritor original y contrasta sus comprobantes con el testigo y la huella previa. La aceptación y el trabajador permanecen bloqueados hasta verificar la nueva conexión. Tras una tercera baja se pierde el escritor y se comprueba la restauración de la copia anterior.

## Transferencia conjunta del testigo y los comprobantes · #54-AJ

Con `pg_basebackup` y `pg_verifybackup` de PostgreSQL 18, ejecutar `python3 recovery/ci_rehearsals.py joint-handoff`. El [ensayo](../../docs/validation/issue-54-joint-handoff.md) conserva ambas suscripciones al promover la réplica. Bloquea la aceptación y el inicio de la purga mientras se restablecen las conexiones. Tras perder el segundo escritor exige que el testigo y los comprobantes permitan reaplicar las bajas de ambos servidores sobre la copia inicial.

## Confirmación interrumpida durante una promoción · #54-AK

Con los mismos requisitos de PostgreSQL 18, ejecutar `python3 recovery/ci_rehearsals.py pending-handoff`. El [ensayo](../../docs/validation/issue-54-pending-handoff.md) pierde el origen mientras espera el comprobante de la segunda baja. La réplica se promueve en aislamiento. El registro independiente recibe el comprobante original y la baja permanece en cuarentena hasta conciliar la operación y las dos sesiones. Se exige una única ejecución de la purga y una restauración posterior que conserve las dos bajas.

## Pérdida del escritor y de uno de los dos registros · #54-AL

Ejecutar `python3 recovery/ci_rehearsals.py dual-loss` con las herramientas de PostgreSQL 18 indicadas arriba. El [ensayo](../../docs/validation/issue-54-dual-loss.md) usa un laboratorio nuevo para cada pérdida. Primero desaparecen el escritor y el testigo. En el segundo caso desaparecen el escritor y el registro de comprobantes. Se exige que la réplica conserve la transacción completa y que el registro superviviente concuerde con el punto de control anterior. Solo se permite reanudar las bajas tras reconstruir el registro perdido y verificar ambas suscripciones.

## Retención de testigos, comprobantes y evidencias · #54-AM

Ejecutar `python3 recovery/ci_rehearsals.py evidence-retention`. El [ensayo](../../docs/validation/issue-54-evidence-retention.md) usa el trabajador de bajas, dos registros independientes, una réplica física y dos depósitos cifrados. A los 14 días simulados desde la aceptación, solo se puede retirar el tramo inicial ya purgado y cubierto por todas las copias que se conservarán. El ensayo interrumpe la limpieza después de la transacción, comprueba los bloqueos, depura los historiales cifrados y restaura las bajas restantes sin reiniciar la numeración. La caducidad de los comprobantes de seguimiento y la de las huellas de sesión siguen sus propios plazos.

## Reconstrucción de registros tras la caducidad · #54-AN

Ejecutar `python3 recovery/ci_rehearsals.py retained-recovery`. El [ensayo](../../docs/validation/issue-54-retained-recovery.md) repite #54-AM en dos laboratorios independientes. Tras retirar la posición 1 destruye el testigo en uno y el registro de comprobantes en el otro. Conserva el escritor y la réplica mientras reconstruye el registro perdido mediante su ranura original. La restauración, la aceptación de bajas y la asignación del trabajo pendiente quedan bloqueadas hasta verificar identidades, posiciones, fechas y aplicación síncrona. La restauración final desde el segundo depósito solo reaplica las posiciones 2 y 3.

## Retención coordinada de bajas, copias físicas y WAL · #54-AO

Ejecutar `python3 recovery/ci_rehearsals.py coordinated-retention`. El [ensayo](../../docs/validation/issue-54-coordinated-retention.md) restaura una copia anterior a dos bajas y dos copias posteriores a la primera purga. Mantiene el testigo y el comprobante de la primera baja hasta verificar ambas sustitutas y retirar la copia antigua y su WAL exclusivo en los dos depósitos. Interrumpe y reanuda ambas limpiezas. Tras perder un depósito, las dos copias restantes deben recuperar solo la cuenta de control al reaplicar la segunda baja.

## Rotación con el archivador WAL en marcha · #54-AQ

Ejecutar `python3 recovery/ci_rehearsals.py live-rotation`. El [ensayo](../../docs/validation/issue-54-live-rotation.md) verifica las tres bases con el escritor activo. Solo permite retirar el prefijo caducado del catálogo inicial. Interrumpe la publicación entre depósitos y la limpieza mientras se archivan cuatro cambios posteriores al corte. Tras perder el origen, la clave activa y un depósito, recupera las dos copias supervivientes, comprueba los cuatro cambios en el último punto y completa la baja pendiente.

## Nuevas bajas durante la rotación · #54-AR

Ejecutar `python3 recovery/ci_rehearsals.py live-deletions`. El [ensayo](../../docs/validation/issue-54-live-deletions.md) acepta dos bajas mientras se retiran los archivos antiguos y el comprobante caducado. Una decisión desactualizada debe detener la retirada del testigo. Tras perder el origen, la clave activa y un depósito, las dos restauraciones finales deben aplicar las tres bajas pendientes sin perder los cambios de la cuenta de control.

## Copias físicas durante la rotación · #54-AS

Ejecutar `python3 recovery/ci_rehearsals.py live-backups`. El [ensayo](../../docs/validation/issue-54-live-backups.md) crea una copia con `pg_basebackup` mientras se eliminan archivos antiguos de cada depósito. Mide el avance del envío entre dos borrados, comprueba los historiales y el WAL archivado, interrumpe ambas entregas y recupera las cuatro copias conservadas desde un único depósito. Se mantienen los ensayos independientes de #54-AQ y #54-AR.

## Promoción durante la rotación · #54-AT

Ejecutar `python3 recovery/ci_rehearsals.py live-promotion`. El [ensayo](../../docs/validation/issue-54-live-promotion.md) pierde el escritor después de retirar la copia caducada en un solo depósito. Promueve la réplica, vuelve a conectar los dos registros de bajas y verifica el WAL de ambas líneas temporales antes de continuar. Publica WAL durante el borrado en cada depósito e interrumpe la retirada de evidencias. Al perder también el servidor promovido, la clave activa y un depósito, restaura un punto anterior y otro posterior a la promoción.

## Promoción durante una copia física en curso · #54-AU

Ejecutar `python3 recovery/ci_rehearsals.py interrupted-backup`. El [ensayo](../../docs/validation/issue-54-interrupted-backup.md) pierde el origen mientras `pg_basebackup` envía datos. Descarta la transferencia incompleta y promueve la réplica con las dos suscripciones originales. Crea y verifica otra copia desde cero antes de liberar las evidencias caducadas. Tras perder el segundo escritor, la clave activa y un depósito, recupera un punto anterior y comprueba el mismo cambio posterior a la nueva copia desde dos bases de líneas temporales distintas.

## Nuevas bajas durante una promoción · #54-AV

Ejecutar `python3 recovery/ci_rehearsals.py promotion-deletions`. El [ensayo](../../docs/validation/issue-54-promotion-deletions.md) acepta una baja antes de perder el origen y aplaza su confirmación hasta verificar los dos registros en el servidor promovido. Reintenta otra solicitud durante la reconexión y retiene su comprobante para observar la espera del `COMMIT`. Comprueba las dos sesiones de cada cuenta, la retirada de evidencias y tres bajas pendientes en cada una de las tres restauraciones finales. Las reglas de visibilidad y admisión se instalan solo en el laboratorio.

## Respuestas HTTP de bajas durante una promoción · #54-AW

Ejecutar `python3 recovery/ci_rehearsals.py http-deletions`. El [ensayo](../../docs/validation/issue-54-http-deletions.md) envía solicitudes del contrato 0.6 a dos servidores Vapor por sockets Unix privados. Pierde una respuesta tras la aceptación local e interrumpe otra confirmación mientras el comprobante se retrasa. Comprueba qué ve cada sesión, cuándo se puede consultar el estado privado y qué ocurre al reintentar. El filtro de respuestas solo se instala en los servidores de prueba. Se mantienen las seis restauraciones de la #54-AV.

## Reinicio del cliente durante la promoción · #54-AX

Ejecutar `python3 recovery/ci_rehearsals.py client-restart`. El [ensayo](../../docs/validation/issue-54-client-restart.md) termina dos procesos cliente y recupera cada baja desde un comprobante privado cifrado. Los procesos nuevos consultan el estado sin volver a enviar la baja. Comprueba los datos locales de prueba, las cuatro sesiones, las dos operaciones originales y las seis restauraciones. El cliente de laboratorio y el filtro HTTP experimental se limitan a datos sintéticos.

## Pérdida de cobertura durante peticiones HTTP · #54-AY

Ejecutar `python3 recovery/ci_rehearsals.py inflight-coverage`. El [ensayo](../../docs/validation/issue-54-inflight-coverage.md) desconecta los comprobantes antes de tramitar una baja y el testigo con cuatro respuestas preparadas o durante la espera del `COMMIT`. Comprueba que se conserva el desafío sin consumir, que las peticiones antiguas reciben `503` incluso después de renovar la admisión y que el cliente solo ve la aceptación tras confirmar la operación. El filtro y las pausas solo existen en los servidores de prueba.

## Latencia y disponibilidad de los registros de bajas · #54-BA

Ejecutar `python3 recovery/ci_rehearsals.py registry-load`. El [ensayo](../../docs/validation/issue-54-registry-load.md) retrasa primero el testigo y después los comprobantes en dos laboratorios independientes. Comprueba el acuse de la réplica física antes de promoverla. Tras la promoción desconecta el registro, verifica la readmisión y compara 20 consultas por fase con cero, una y dos conexiones ocupadas. Los dos informes `REGISTRY_LOAD` expresan tiempos en milisegundos. La pausa mínima de 250 ms fuerza la cola. Las 64 comprobaciones incluyen las restauraciones y la conciliación de ambas bajas.

## Admisión de bajas, espera limitada y capacidad reservada · #54-BB

Ejecutar `python3 recovery/ci_rehearsals.py bounded-admission`. Este [ensayo](../../docs/validation/issue-54-bounded-admission.md) conserva las dos conexiones del promovido de #54-BA. Una atiende consultas de sesión y la otra se comparte entre las demás rutas de baja. Solo una consulta de estado privado puede esperar hasta un segundo. Se exigen 66 comprobaciones y dos informes `BOUNDED_ADMISSION`. El límite se aplica antes de tramitar la petición. Una transacción en marcha sigue esperando los dos registros.

## Disponibilidad efectiva y retirada de tráfico de bajas · #54-BC

Ejecutar `python3 recovery/ci_rehearsals.py traffic-readiness`. El [ensayo](../../docs/validation/issue-54-traffic-readiness.md) sitúa un proxy privado delante del servidor promovido de la #54-BB. Mantiene `/hello` disponible mientras retira el tráfico de bajas por pérdida de cobertura o por un envío bloqueado. Verifica que la recuperación de la replicación deja la ruta cerrada hasta confirmar la aceptación y obtener dos señales recientes de la misma generación. Repite el ejercicio para cada registro con 32 comprobaciones por escenario. La ruta `/ready` solo existe en el laboratorio.

## Carga mixta y coste de comprobar la disponibilidad · #54-BD

Ejecutar `python3 recovery/ci_rehearsals.py mixed-load`. El [ensayo](../../docs/validation/issue-54-mixed-load.md) compara la comprobación por petición con el sondeo periódico en cuatro laboratorios independientes. Cada uno mide 80 peticiones HTTP en ráfagas y 20 transacciones con confirmación síncrona. Distingue los rechazos del proxy de los de Vapor y comprueba la protección de la baja cuando la señal favorable es anterior a la pérdida de un registro. Exige cuatro informes agregados `MIXED_LOAD` y 128 comprobaciones ordenadas.

## Admisión selectiva y continuidad ante saturación · #54-BE

Ejecutar `python3 recovery/ci_rehearsals.py selective-admission`. El [ensayo](../../docs/validation/issue-54-selective-admission.md) separa los rechazos por capacidad de los fallos de cobertura. Comprueba la continuidad de las consultas independientes, el vencimiento y la reutilización de la cola, y la retirada del tráfico cuando desaparece un emisor durante una consulta de sesión. Repite la carga de la #54-BD con cada registro y produce dos informes `SELECTIVE_ADMISSION` con el diagnóstico de la #54-BF.

## Diagnóstico de rechazos y retirada de tráfico · #54-BF

El mismo comando de la #54-BE ejecuta el [diagnóstico](../../docs/validation/issue-54-admission-diagnostics.md). Retiene un rechazo real de capacidad hasta que el proxy retire el tráfico por pérdida del emisor. En las ráfagas separa el motivo del servidor de la decisión del proxy y mide el tiempo acumulado y el mayor intervalo de cierre. El informe solo admite contadores y tiempos agregados. No cambia la política de admisión ni añade otro paso de CI.

## Reparto de capacidad para bajas y cancelaciones · #54-BG

El mismo comando `python3 recovery/ci_rehearsals.py selective-admission` compara la referencia con una [cola por orden de llegada](../../docs/validation/issue-54-fair-admission.md). Conserva una plaza de espera por operación y una vía separada para las sesiones. Prueba la caducidad, la pérdida de cobertura y los dos órdenes de llegada de una baja y su cancelación. La #54-BG aporta 82 comprobaciones y dos informes `FAIR_ADMISSION` además de los dos de referencia. Se mantienen los dos laboratorios y el límite de siete minutos.

## Objetivos por operación y carga sostenida · #54-BH

El paso anterior añade las [pruebas de servicio](../../docs/validation/issue-54-service-objectives.md). La muestra breve de CI ofrece 880 peticiones de compra y baja por variante. Para medir 13.200 peticiones en cuatro ventanas de un minuto, desde `server/` con el entorno preparado, ejecutar

```bash
python3 recovery/ci_rehearsals.py selective-admission --sustained > /tmp/servicio.log
python3 recovery/service_objectives.py < /tmp/servicio.log > /tmp/servicio.csv
```

El CSV incluye los 96 resultados por escenario, política, fase y operación. La columna `target` distingue cumplimiento, incumplimiento, muestra insuficiente y observación bajo presión. Los objetivos son provisionales. El ensayo conserva la comprobación independiente de las bajas.

## Diagnóstico de rechazos por operación y fase · #54-BI

Los mismos comandos generan el [desglose de los HTTP 503](../../docs/validation/issue-54-service-diagnostics.md). Cada petición conserva la fase de llegada prevista aunque la respuesta se retrase. El CSV separa los rechazos del proxy (`proxy_503`) de los de Vapor (`vapor_503`) y enumera los motivos y recuentos en `reasons`. Las llegadas perdidas antes del envío siguen en `missed`.

El validador exige que cada rechazo tenga un único motivo admisible y que los recuentos coincidan con los del cliente, los reenvíos y los contadores de ambas capas. Se excluyen del informe el arranque, la reapertura final y los fallos provocados fuera de la carga. Los registros anteriores a la #54-BI carecen de este desglose y requieren repetir la medición para obtenerlo.

## Reapertura tras operaciones concurrentes · #54-BJ

La [comparación de reapertura](../../docs/validation/issue-54-fast-rearm.md) conserva el sondeo periódico como referencia. Si una operación coincide con el sondeo, la variante rápida permite adelantar dos comprobaciones al recibir la respuesta correcta de una operación potencialmente modificadora. Se exige la misma generación en ambas. En cada laboratorio se corta la conexión con uno de los registros entre comprobaciones.

El paso breve de CI exige 86 marcas y doce informes. Para comparar las dos series sostenidas se necesitan los comandos de la #54-BH y, a continuación, los siguientes desde `server/`. Cada ejecución sostenida exige 86 marcas y ocho informes.

```bash
python3 recovery/ci_rehearsals.py selective-admission --sustained --fast-rearm > /tmp/rapido.log
python3 recovery/service_objectives.py --fast-rearm < /tmp/rapido.log > /tmp/rapido.csv
cat /tmp/servicio.log /tmp/rapido.log | python3 recovery/rearm_comparison.py > /tmp/reapertura.csv
```

El CSV comparativo incluye los tiempos de cierre y reapertura, los sondeos, su coste y los resultados por fase. Los percentiles quedan vacíos cuando faltan muestras. Las dos exportaciones por operación conservan el desglose de rechazos.

## Reapertura sostenida en ambos órdenes · #54-BM

La [comparación ampliada](../../docs/validation/issue-54-crossed-rearm.md) usa `selective-admission --leg 1` hasta `--leg 4`, por orden y en laboratorios desechables distintos. Secuencia de sondeos periódica, rápida, rápida y periódica. Cada fase dura 20 segundos y cada ventana ofrece 120 consultas de estado en punta. El exportador `rearm_comparison.py --crossed` exige las cuatro series y contabiliza también los cierres sin aviso aprovechable. Mantener los comandos de #54-BJ para reproducir el perfil de 15 segundos.

## Latencia entre servidores · #54-BN

La [guía de medición](../../docs/validation/issue-54-host-latency.md) separa las observaciones entre máquinas de la simulación local. En el laboratorio, `selective-admission --link-ms 0` intercala un socket Unix privado en una suscripción por turno. Con `--link-ms 10` añade 5 ms por sentido. El informe compara consultas, escrituras síncronas y servicio HTTP. Repetir el mismo perfil al exportar con `rearm_comparison.py`. Se puede combinar con las cuatro series de #54-BM.

Solo `host_latency.py --from-test-host` inicia conexiones TLS hacia el escritor de ensayo. Está fuera de la CI y de los ensayos locales. Requiere autorización y configuración previa en los dos servidores independientes. La opción `--combine` valida sus informes sin abrir conexiones.

## Latencia sostenida y cancelaciones bajo presión · #54-BO

El [procedimiento local](../../docs/validation/issue-54-sustained-latency.md) compara cuatro series de 0 ms y cuatro de 10 ms con `cancel_pressure.py`. Cada ventana ofrece 120 cancelaciones sobre bajas aceptadas durante la fase de presión. El informe separa denegaciones del proxy, respuestas de Vapor y llegadas perdidas. También mide la primera cancelación atendida tras retirar la presión.

El control complementario `selective-admission --link-ms 0 --prepared-cancel` y su variante de 10 ms usan bajas todavía preparadas. Comprobar ambos registros, las dos políticas y dos niveles de ocupación con `cancel_pressure.py --prepared`. Los controles se ejecutan fuera de las ventanas cronometradas y no activan el observador TLS.

## Capacidad del generador y latencia HTTP · #54-BP

El [ensayo por parejas](../../docs/validation/issue-54-load-generator.md) mantiene las llegadas programadas y compara ocho trabajadores compartidos con 24 repartidos por operación. Añadir `--generator shared` o `--generator reserved` a una serie con `--leg` y `--link-ms`. El ensayo ordinario conserva el grupo compartido y su formato.

Usar `generator_report.py --link-ms 10` para conciliar las ocho series y añadir `--operations` para separar la espera del cliente, la duración HTTP y el tiempo total por operación y fase. Los descartes anteriores al envío carecen de duración HTTP. Los objetivos siguen incluyendo la espera y la validación del resultado.

## Espera de las lecturas y conexiones PostgreSQL · #54-BQ

El [ensayo por fases](../../docs/validation/issue-54-read-wait.md) usa `--read-wait` con `--generator reserved`, `--leg` y `--link-ms`. El servidor de pruebas mide cuatro tramos de la lectura de tiendas. Una sonda independiente obtiene y devuelve una conexión sin ejecutar SQL. Otra conexión privada de solo lectura observa los estados de las dos sesiones de la aplicación en el escritor promovido.

Ejecutar las ocho series en el orden indicado antes de usar `read_wait_report.py`. El informe distingue los tiempos de las lecturas, la espera de la sonda y las muestras de PostgreSQL. Evitar otras cargas simultáneas. Ejecutar aparte `selective-admission --read-control` para comprobar el comportamiento de la sonda ante una y dos lecturas bloqueadas. El ensayo habitual conserva el formato anterior.

## Dos y cuatro conexiones PostgreSQL bajo saturación · #54-BR

La [comparación local](../../docs/validation/issue-54-pool-size.md) añade `--pool-size 2` o `--pool-size 4` a una serie numerada con `--generator reserved --read-wait` y retardo explícito. Solo cambia el límite por bucle en el escritor promovido de pruebas. Antes de medir se comprueba la última plaza libre, el bloqueo al ocuparlas todas y la recuperación tras liberar las filas.

Ejecutar las 16 series en el orden indicado. Usar `read_wait_report.py --compare-pools` para conciliar capacidad, lecturas, bloqueos y resultados de las operaciones de cuenta. Sin el parámetro de tamaño se mantienen el límite y los informes anteriores.

## Contención entre grupos de compra · #54-BS

El [ensayo de reparto](../../docs/validation/issue-54-group-contention.md) añade `--group-profile clustered` o `--group-profile spread` a una serie numerada con `--link-ms 10 --generator reserved --read-wait --pool-size 2` o `--pool-size 4`. Compara las 14 lecturas del ciclo en el grupo de escritura con su reparto entre cinco grupos. Se conserva el mismo número de lecturas ofrecidas por grupo y fase, la confirmación síncrona y el patrón de escrituras y reintentos.

Ejecutar en serie las 16 combinaciones en el orden documentado y validar la salida con `read_wait_report.py --compare-groups`. Las muestras de bloqueo se desglosan por evento de espera. Sin perfil se mantienen el reparto y el formato de la #54-BR.

## Concentración de lecturas y recuperación · #54-BT

En el [ensayo de concentración](../../docs/validation/issue-54-read-concentration.md), `--group-profile writer-N` dirige N de las 14 lecturas del ciclo al grupo de escritura. Se mantienen los requisitos de la #54-BS. Los valores `writer-2` y `writer-14` reproducen los destinos de `spread` y `clustered`, con etiquetas independientes para evitar mezclar informes.

Obtener el orden con `python3 recovery/read_concentration.py`. Ejecutar las dos rondas completas y en serie. Sobre la misma salida, `read_wait_report.py --concentration phases` exporta los datos por fase y `--concentration summary` resume el p99 de recuperación y las cancelaciones bajo presión por límite y política. Se comprueba la evidencia antes de emitir ninguna fila.

## Orden de las lecturas en ráfagas · #54-BU

El [ensayo de orden de llegada](../../docs/validation/issue-54-burst-order.md) compara seis órdenes de programación con 11, 12 y 13 lecturas de 14 dirigidas al grupo de escritura. Solo cambia el destino de cada posición de lectura en presión. Se conservan cuatro conexiones, 10 ms de retardo, el generador reservado y las comprobaciones de la #54-BT. El servidor de pruebas mide la entrada real al middleware. El informe conserva recuentos por ráfaga y descarta las marcas individuales.

Obtener el orden de las dos rondas con `python3 recovery/burst_report.py`. Ejecutar en serie con `--burst-order` y validar las 36 series con `read_wait_report.py --bursts phases`, `--bursts arrivals` y `--bursts summary`. Sin la opción se conservan los ensayos anteriores.

## Recuperación con órdenes de llegada desfavorables · #54-BV

El [ensayo](../../docs/validation/issue-54-adverse-order.md) compara `--burst-order reference`, `early` y `late` con 1 a 11 lecturas de 14 dirigidas al grupo de escritura. Las demás lecturas ocupan sus posiciones originales, el principio o el final del ciclo de compra, respectivamente. Con cero lecturas dirigidas al grupo de escritura solo se ejecuta la referencia.

Desde `server/`, obtener el plan con `python3 recovery/adverse_report.py`. Ejecutar las dos rondas en serie. Exportar las 68 series completas con `read_wait_report.py --adverse phases`, `--adverse arrivals` y `--adverse summary`. El resumen separa el primer incumplimiento, la primera mayoría y la mayoría mantenida hasta 11/14 por orden y política.

## Conciliación en cuarentena · #54-J

El modo `--reconcile` parte de una copia previa a un cierre de sesión y una cesión de administración. Conserva un corte cifrado con el origen disponible, restaura en otra instancia y compara cada tabla pública. Exige una baja completada y otra con dos revocaciones pendientes sin duplicar operaciones. Una evidencia ausente, una diferencia comercial o la pérdida de contenido compartido bloquean el ensayo. La repetición debe volver a pasar antes de emitir `PASS isolated reconciliation`.

Véanse el [procedimiento y los límites de #54-J](../../docs/validation/issue-54-restore-reconciliation.md). El destino sigue aislado.

## Recuperación y migración integral · #54-K

El modo `--integrated` parte de una copia cifrada con tres migraciones y repite el recorrido con ocho. Tras interrumpir una actualización se restaura en otra base, se migra a doce, se reaplican las bajas y se concilian los cambios. La prueba exige que las peticiones con los tokens originales den el resultado previsto después de dos arranques aislados.

El [procedimiento](../../docs/validation/issue-54-integrated-recovery.md) explica la captura previa a las bajas y los límites de la recuperación. El [ejecutor de CI](ci_rehearsals.py) comprueba las dos marcas de éxito.

## Escritor único y cambio de servidor · #54-M

El modo `--cutover` cierra la base de origen antes del corte de tres a doce migraciones. La vuelve a arrancar sin permitir conexiones, comprueba los datos restaurados y enfrenta a dos candidatos a escritor. Solo uno puede arrancar Vapor con el rol temporal del destino. Se exige una escritura, la resolución de un borrado pendiente con Apple simulado y el rechazo de una nueva admisión.

Consultar el [ensayo y los límites del control](../../docs/validation/issue-54-single-writer.md). La prueba de CI exige `PASS cutover checks` y `PASS cutover, single writer` en orden. El control opera únicamente en estos clústeres desechables.

## Pérdida inesperada sin corte final · #54-N

El modo `--origin-loss` prepara una réplica física síncrona desde tres migraciones. Necesita también `pg_basebackup`, `pg_verifybackup` y `pg_waldump` de PostgreSQL 18. Tras la actualización, las bajas y la última alta de un artículo, el laboratorio destruye su origen temporal con una transacción abierta. Se comprueban los cambios confirmados, el rechazo de la escritura sin confirmar y la idempotencia tras reiniciar.

El [procedimiento](../../docs/validation/issue-54-origin-loss.md) delimita la prueba frente a las copias independientes y al cambio planificado de servidor. La CI exige las dos marcas `PASS origin loss` en orden.

## Partición y aislamiento del origen · #54-O

El modo `--partition` utiliza las herramientas de #54-N y mantiene vivo el origen. Interrumpe la replicación y comprueba que la réplica rechaza escrituras. Un segundo socket permite verificar la exclusión de clientes en el origen. La promoción requiere recuperar los cambios de la partición y volver a verificar el aislamiento. Tras el regreso del origen, únicamente el destino debe permitir la nueva escritura de prueba.

El [procedimiento](../../docs/validation/issue-54-network-partition.md) explica los tres marcadores que exige la CI y los límites de esta simulación local. No requiere permisos de red ni modifica el cortafuegos.

## Reconstrucción de la redundancia · #54-P

El modo `--redundancy` repite la partición de #54-O y crea un tercer clúster temporal desde el escritor promovido. Mantiene aislado el servidor original. Exige una copia física verificada, sincronía efectiva tras interrumpir la nueva réplica y la conservación de un alta posterior a la promoción cuando cae el escritor. Antes de finalizar, comprueba los dos recibos y la replicación tras reiniciar.

El [procedimiento](../../docs/validation/issue-54-redundancy.md) detalla las comprobaciones y los límites del ensayo. La CI exige las dos primeras marcas de la partición y las tres de redundancia en orden.

## Respuestas perdidas y efectos externos pendientes · #54-Q

El modo `--outcomes` prolonga #54-P con dos altas sin respuesta para el cliente, una revocación pendiente y una recuperación de suscripción con resultado incierto. Reinicia el escritor, conserva la réplica en solo lectura y exige que repetir la conciliación mantenga los mismos artículos, recibos, titular y efectos confirmados. Los proveedores son dobles locales.

El [procedimiento](../../docs/validation/issue-54-uncertain-outcomes.md) distingue qué se puede reintentar y cuándo detenerse. La CI exige las dos marcas iniciales de partición, las dos de reconstrucción y las tres de conciliación en orden.

## Disponibilidad ante pérdida de réplica · #54-R

El modo `--availability` parte del escritor protegido de #54-P. Detiene su réplica y comprueba que `/hello` y una consulta SQL sencilla siguen respondiendo aunque se bloqueen un alta y la consulta de la misma cuenta. Una política exclusiva del ensayo limita las peticiones en curso y rechaza el exceso con HTTP 503. Tras recuperar la sincronía se verifican los recibos, los reintentos y las alertas.

El [procedimiento](../../docs/validation/issue-54-replica-availability.md) detalla la política ensayada y sus límites. La CI exige siete marcas en orden y una línea `AVAILABILITY` con los tiempos de detección, reanudación y nueva escritura.

## Cambio de tráfico y reversión segura · #54-S

El modo `--traffic` cambia una entrada HTTP privada entre dos instancias de Vapor que comparten el escritor protegido de #54-P. Exige terminar las solicitudes en curso y verificar la cuenta en el destino. Permite volver al servidor inicial mientras el destino solo ha atendido lecturas. Antes de enviarle la primera escritura registra en PostgreSQL que ya no se permite el retorno automático, incluso si se pierde la respuesta o se reinicia el intermediario.

El [procedimiento](../../docs/validation/issue-54-traffic-cutover.md) explica los controles y las mediciones del cliente. La CI exige ocho marcas en orden y un único informe `TRAFFIC`.

## Relevo de tareas durante el cambio de servidor · #54-T

El modo `--workers` usa el control de tráfico de #54-S para adjudicar las bajas al trabajador de la instancia activa. Una revocación queda en curso al pausar el origen. El destino procesa una baja nueva y después recupera la anterior cuando vence su reserva. Se comprueba que la respuesta tardía del origen no modifica los datos, que su reinicio no recupera el control y que la notificación de App Store se registra una sola vez.

El [procedimiento](../../docs/validation/issue-54-worker-handoff.md) distingue la reserva de cada trabajo del permiso de la instancia. La CI exige nueve marcas ordenadas. El disparador de admisión pertenece solo a la base de pruebas.

## Identidad y renovación entre procesos · #54-U

El modo `--identity` arranca dos procesos de Vapor con sockets Unix privados y comparte un PostgreSQL desechable. El doble de Apple permite detener una renovación, simular una caída del proveedor y devolver una respuesta tardía. El origen se interrumpe durante una llamada y se vuelve a iniciar en un proceso nuevo. El coordinador exige ocho marcas ordenadas y verifica la identidad de los procesos y el estado de cada concesión.

El [procedimiento](../../docs/validation/issue-54-identity-handoff.md) explica el fallo deliberado y los criterios de aceptación. Ejecutar el ensayo con la compilación ya terminada y sin otros comandos SwiftPM sobre ese árbol.

## Dominios, HTTPS e invitaciones · #54-V

El modo `--domains` usa una autoridad temporal y HTTPS sobre pares de sockets Unix. Dos instancias de Vapor comparten el mismo escritor. Se exige que una invitación emitida antes del relevo siga siendo válida en destino, que se conserven las restricciones de acceso y que el reintento produzca una única pertenencia. El origen candidato solo sirve contenido público.

El [procedimiento](../../docs/validation/issue-54-domain-continuity.md) incluye las pruebas de iOS que se ejecutan por separado y las condiciones para mantener o retirar un dominio.

## Aprovisionamiento y reconstrucción · #54-W

En un equipo con Docker y Compose, el [ensayo de reconstrucción](../../docs/validation/issue-54-server-provisioning.md) arranca la imagen Release en dos proyectos privados. Requiere el entorno Python indicado arriba. La imagen de PostgreSQL incluye las herramientas de base de datos. El trabajo de imagen de la CI ejecuta este ensayo por separado del laboratorio nativo.

```bash
docker build --tag smartshoppinglistserver:ci .
bash ../scripts/check_server_image.sh smartshoppinglistserver:ci
python3 recovery/ci_rehearsals.py provision
```

El ejecutor crea y elimina sus propios proyectos, incluidas sus copias y volúmenes. Solo usa cuentas simuladas y no admite nombres de proyectos ni copias aportados por el operador. No ejecutar el Compose de laboratorio como despliegue. El procedimiento documenta los siete resultados necesarios y sus límites.

## Cobertura de copias de producción y Sandbox · #54-BL

Desde `server/`, ejecutar `python3 -B -m unittest discover -s recovery -p test_backup_coverage.py` para probar ambos entornos con datos sintéticos. El [procedimiento](../../docs/validation/issue-54-backup-coverage.md) distingue inventario de volumen, vigencia de la copia diaria y evidencia independiente de recuperación. Solo la opción explícita `--railway` del verificador consulta metadatos del proveedor. No se instala ningún supervisor.

## Monitorización, alertas y retención · #54-H

El modo `--monitor` exige `PASS local monitoring`. Arranca el servidor Debug en loopback sobre una base temporal recién migrada. Ejecuta las comprobaciones en otro proceso, provoca fallos en los componentes de prueba y verifica los avisos y la limpieza efectiva de registros vencidos. Los mensajes quedan en buzones locales desechables.

El [procedimiento de monitorización](../../docs/validation/issue-54-monitoring-retention.md) detalla las señales, el escalado y cómo validar un inventario agregado sin conectarse a ningún proveedor. El ensayo no programa tareas.

## Migraciones y resistencia del borrado en CI · #54-I

La suite Swift ordinaria omite estos casos porque necesitan un coordinador externo. La CI les dedica dos pasos en `recovery-continuity`. Si la compilación ha terminado correctamente y el trabajo no se ha cancelado, se intenta cada ensayo aunque haya fallado el otro.

- **Migración**. El [ensayo de #66](https://github.com/JFrancoG/SmartShoppingList/blob/29f4218468ca0247999d85bd6302a283448ccf95/docs/validation/issue-54-migration-rehearsal.md) arranca desde los historiales de tres y ocho migraciones. Exige las marcas de 3 → 12 y 8 → 12, además del resumen de arranque interrumpido, restauración, compatibilidad y reinicio.
- **Borrado**. El [ensayo de #65](https://github.com/JFrancoG/SmartShoppingList/blob/c717d99673164daa042d0cb572ca089ade816c54/docs/validation/issue-54-deletion-resilience.md) exige cuatro fases. Comprueba el envío concurrente con pérdida de respuesta tras la aceptación, la caída durante la purga con reversión, la recuperación automática con el proveedor simulado caído y la finalización con revocación y limpieza. Las dos interrupciones intencionadas ocurren dentro del coordinador.

El [ejecutor](ci_rehearsals.py) exige que cada coordinador termine con código cero y entregue sus marcas una sola vez en orden. Los comandos se ejecutan sin credenciales externas. PostgreSQL solo escucha en sockets privados. Para el borrado se crea además un servidor HTTP en loopback. No se publica el directorio de trabajo.

### Reproducción local mientras las ramas estén separadas

Desde la raíz de la rama de #54-I, con las dependencias del laboratorio activas y ambos commits disponibles en Git, ejecutar este bloque en Bash. Usa una copia temporal del servidor actual. Si un ensayo ya está completo en la rama, el preparador da prioridad a esa versión. Una integración parcial detiene la preparación. Actualizar los SHA junto con los del flujo si cambia una dependencia.

```bash
(
  set -euo pipefail
  umask 077
  lab=$(mktemp -d /tmp/sl54i-check.XXXXXXXX)
  trap 'rm -rf "$lab"' EXIT
  mkdir -p "$lab"/{workspace/.drills/65,workspace/.drills/66,server}
  git archive HEAD server | tar -xf - -C "$lab/workspace"
  cp server/recovery/{ci_rehearsals,check_archive_tests,test_ci_rehearsals}.py "$lab/workspace/server/recovery/"
  git archive c717d99673164daa042d0cb572ca089ade816c54 \
    server/rehearse-deletion.py server/Tests/SmartShoppingListServerTests/Resilience \
    | tar -xf - -C "$lab/workspace/.drills/65"
  git archive 29f4218468ca0247999d85bd6302a283448ccf95 \
    server/rehearse-migration.sh server/Tests/SmartShoppingListServerTests/Migration \
    | tar -xf - -C "$lab/workspace/.drills/66"
  python3 "$lab/workspace/server/recovery/ci_rehearsals.py" stage "$lab/server"
  cd "$lab/server"
  python3 recovery/check_archive_tests.py
  swift build --build-tests --force-resolved-versions --jobs 4
  python3 recovery/ci_rehearsals.py migration
  python3 recovery/ci_rehearsals.py deletion
)
```

El bloque usa el servidor de `HEAD` y los tres archivos Python de #54-I del directorio de trabajo. Solo se copian al laboratorio los archivos de los ensayos incluidos en la lista de [preparación](ci_rehearsals.py).

## Contrato de la herramienta

Para un laboratorio persistente, utilizar únicamente un clúster local de prueba de confianza. La cuenta `vapor_test` necesita permisos para instalar el esquema auxiliar en origen y crear bases en destino. Los permisos amplios del laboratorio se limitan a esos clústeres. Los comandos se ejecutan mediante `python3 recovery/local.py` desde `server/`.

| Configuración | Valor requerido |
| --- | --- |
| `SL_SOCKET_DIR`, `SL_PORT`, `SL_PASSWORD` | Directorio privado del socket, puerto y contraseña de la instancia local correspondiente. Inyectar la contraseña fuera del repositorio. |
| `SL_SOURCE` | Base ya migrada con nombre `sl54a_<nombre>_testing`. Usar de 1 a 24 letras minúsculas o dígitos en el nombre. Se omite al restaurar. |
| `SL_KEYS`, `SL_BACKUPS`, `SL_HISTORY` | Tres directorios preexistentes y distintos fuera de Git, sin anidamiento, propiedad del operador y con permisos 0700. Una raíz de origen por conjunto de directorios. |

- `keygen` genera una clave de 256 bits en `recovery.key` con permisos 0600. No sobrescribe la existente. Guardar una copia separada y verificar su recuperación. Ante una pérdida, recuperar la clave original.
- `install` se ejecuta una vez antes de la primera copia. Crea un identificador de origen, un contador transaccional y un disparador sobre la aceptación de bajas. No reconstruye bajas históricas ni modifica las migraciones normales.
- `daily` crea una copia PostgreSQL en formato personalizado. El contador y `pg_dump` comparten la misma instantánea exportada. Excluye los datos del registro de bajas. Actualiza el historial antes y después, verifica la cobertura y devuelve el nombre de la copia.
- `checkpoint` exporta el historial cifrado a `history.enc`. El registro guarda posición, UUID de cuenta y hora de captura. El fichero exportado contiene las posiciones y UUID necesarios, origen, límites y hora de exportación. Se valida la continuidad antes de reemplazarlo.
- `monitor` comprueba la integridad y cobertura de todas las copias retenidas frente al origen. Falla si hay desfase, si la última copia cumple 25 horas o si el historial cumple dos horas. Un desfase exige repetir `checkpoint` y verificar de nuevo.
- `cutoff` lee el origen y su última posición. Tras detener escritores, exportar un último `checkpoint`, ejecutar `monitor` y registrar el resultado de `cutoff` en un control independiente y protegido. Si falta una referencia fiable hasta el último cambio aceptado, detener la recuperación. Un historial antiguo y su propio contador no demuestran cobertura.
- `restore <archivo.snapshot> <origen:posición>` usa el socket y la contraseña de **destino**. Autentica ambos archivos y exige un historial de menos de 24 horas que alcance exactamente el corte. Crea una base aleatoria `slrestore_…_testing` desde `template0`, restaura en una transacción y aplica las bajas pendientes y posteriores mediante `AccountDataPurger` bajo bloqueo exclusivo. Devuelve el nombre de la base aislada. Ante un fallo intenta eliminar únicamente la base que acaba de crear. Comprobar y retirar los restos tras interrupciones. No usar volcados de terceros.

## Frecuencia, alertas y retención

Ejemplo de cron para un laboratorio con rutas absolutas y variables inyectadas por su supervisor. Los horarios de ejemplo son UTC. No se instala ninguna tarea. Redirigir el estado de salida y el error estándar al canal de alertas del operador, omitiendo los secretos y la salida estándar.

```cron
10 2 * * * /opt/lab/venv/bin/python /opt/lab/server/recovery/local.py daily >/dev/null
0 * * * * /opt/lab/venv/bin/python /opt/lab/server/recovery/local.py checkpoint >/dev/null
5 * * * * /opt/lab/venv/bin/python /opt/lab/server/recovery/local.py monitor >/dev/null
```

Un fallo devuelve código distinto de cero. Los errores operativos llevan la marca `ALERT local-recovery` y una categoría sin datos del usuario. El supervisor externo debe detectar también la ausencia de ejecuciones. Comprobar entrega y escalado antes de confiar en las alertas. El bloqueo local evita dos escrituras simultáneas sobre el mismo historial.

Las copias usan AES-256-GCM con nonce aleatorio y nombre y versión autenticados. Las escrituras se publican de forma atómica. Se rechazan copias de 14 días o más. En cada exportación se retiran los archivos gestionados que hayan caducado y el prefijo contiguo de bajas de esa antigüedad. La retención de 14 días es una decisión del laboratorio dentro del máximo de 30 días. Si caduca parte del historial necesario se bloquea la recuperación. Si se detienen los trabajos, la eliminación física también se detiene. Medir aparte la eliminación efectiva en réplicas, versiones, instantáneas y registros.

## Límites de la evidencia

El proceso mantiene el volcado en memoria y está dimensionado para datos sintéticos pequeños. Las carpetas del ensayo comparten máquina. Una exportación horaria deja una ventana de pérdida. #54-G cubre una aceptación en esa ventana con un suscriptor de confianza. Quedan pendientes el almacenamiento y la custodia físicamente independientes, la protección contra retrocesos del propio testigo, la supervisión real y la medición de tiempos y pérdida máxima en el proveedor elegido.

La base restaurada sigue en cuarentena. La #54-J cubre un corte sintético con el origen disponible. Sigue pendiente demostrar la conciliación en el alojamiento, incluidos cambios posteriores al último corte y la verificación externa de compras y revocaciones. Seguir el [procedimiento de validación](../../docs/validation/issue-54-backend-recovery.md) antes de cualquier decisión de reapertura.

## Capacidad, rendimiento y recuperación · #54-L

El perfil de CI `--capacity-small` añade 10 hogares y 1.500 artículos antes de la copia de tres migraciones. Para repetir con 100 hogares y 15.000 artículos, ejecutar `./recovery/rehearse.sh --capacity-standard`. Ambos miden hasta el segundo arranque verificado y ejercitan uno y cuatro clientes en un clon. La línea `CAPACITY` resume tiempos, bytes, CPU y latencias. Comprobar también la salida cero y la marca `PASS capacity` del perfil.

La [guía de medición](../../docs/validation/issue-54-capacity-recovery.md) recoge los resultados locales y los límites para estimar la capacidad del alojamiento.

## Arquitectura y presupuesto del piloto · #54-AZ y #54-BK

Con el entorno Python de recuperación activo, ejecutar `python3 recovery/hosting_budget.py --compare-terms` desde `server/` para comparar los tres plazos. Por defecto se calcula solo la tarifa mensual. `--term-months 12` aplica el prepago anual a los nodos permanentes. El sustituto de un mes tiene precio propio en `--temporary-node`. Revisar las [condiciones de los proveedores](../../docs/legal/hosting-providers.md) antes de usar las cifras. El [presupuesto actualizado](../../docs/validation/issue-54-hosting-budget.md) incluye ambos registros de bajas, dos depósitos, las restauraciones y el tiempo del operador. Usa la muestra sintética de la #112. Para comprobar un límite, `python3 recovery/hosting_budget.py --profile high --quota-gb 150` debe rechazar la cuota antes de escribir ninguna fila. Los importes de #54-X se conservan como referencia histórica.

## Dimensionamiento y costes del alojamiento · #54-X

Desde `server/`, ejecutar `python3 recovery/hosting_costs.py` para recalcular los escenarios sin conexión. Tras preparar las imágenes según la [guía del alojamiento](../../docs/validation/issue-54-hosting-capacity.md), ejecutar `python3 recovery/ci_rehearsals.py hosting` para el perfil corto o `python3 recovery/hosting.py smartshoppinglistserver:ci` para los cuatro perfiles completos. Cada uno reconstruye el último volumen en un clúster nuevo. La CI exige medidas y comprobaciones funcionales, sin imponer tiempos del equipo local.
