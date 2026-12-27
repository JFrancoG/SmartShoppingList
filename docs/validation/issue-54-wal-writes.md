# Escrituras y tareas ante pérdida de cobertura WAL · #54-AC

## Decisión de ensayo

Una pérdida de continuidad en cualquiera de los dos archivos bloquea las escrituras en cuanto el observador detecta el hueco. Para un retraso sin huecos se mantiene la [política de #54-Z](issue-54-wal-coverage.md). Una baja ya aceptada conserva su comprobante y su trabajo pendiente. El servidor solo puede confirmar una baja nueva con el testigo síncrono disponible.

Esta política se prueba sobre la rama de la [PR #88](https://github.com/JFrancoG/SmartShoppingList/pull/88). No se instala en el servidor desplegado ni se añade a sus migraciones.

## Cómo repetirlo

Seguir la [preparación local](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/`, con el entorno virtual activo, PostgreSQL 18 en `PATH` y la suite de pruebas compilada, ejecutar como usuario sin privilegios.

```bash
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py wal-writes
```

El lanzador descarta las variables externas salvo `HOME` y `PATH`, rechaza los ficheros de entorno del servidor y crea dos clústeres temporales con sockets Unix privados. Vapor arranca en modo de pruebas, primero con tres migraciones y después con doce. El [ensayo Swift](../../server/Tests/SmartShoppingListServerTests/WALWriteAdmission.swift) usa las rutas de la aplicación en memoria y llama al trabajador de bajas mediante `runNext()`. Las respuestas de Apple son simuladas.

## Qué se comprueba

1. **Permiso de escritura.** El [coordinador](../../server/recovery/rehearse_writes.py) prepara una copia física, dos depósitos cifrados y el testigo independiente de bajas en otro proceso. Los [disparadores](../../server/recovery/wal_writes.sql) comprueban el permiso al iniciar cada sentencia y por cada fila modificada al confirmar la transacción. Exigen el mismo arranque, una ventana vigente desde antes del inicio de la transacción y aislamiento `READ COMMITTED`. Se ensayan el arranque sin permiso, un vencimiento real, la desconexión del testigo y una transacción que intenta confirmar después de cerrar y volver a abrir la ventana.
2. **Pérdida de un segmento.** Se aparta de un depósito el primer segmento necesario mientras otra conexión modifica tres artículos. La marca más reciente sigue presente. El observador retira el permiso y PostgreSQL revierte los tres cambios. Se comprueba que todas las tablas públicas tienen ambos disparadores activos. Se intenta insertar, actualizar, borrar y truncar en cada una, incluidas las vacías. Se exige el código SQL `P5402`. El truncado está prohibido incluso con permiso.
3. **Trabajo pendiente.** La primera baja ya ha purgado los datos. Una revocación tiene confirmación persistida y otra sigue en vuelo. La segunda baja está aceptada y lista para ejecutarse. La tercera permanece preparada. El trabajador recibe la respuesta tardía durante el bloqueo y no puede anotarla ni tomar el siguiente trabajo. La tercera solicitud no llega al intercambio de credenciales. Se comparan las huellas de todas las tablas antes y después de estos intentos.
4. **Reanudación.** Devolver el segmento sin una prueba nueva mantiene el bloqueo. Se exige una marca posterior al incidente, la cadena completa en ambos depósitos, testigo al día y cola de archivado vacía. Se adelanta únicamente el vencimiento de la reserva del trabajador para recuperar la tarea. Solo se vuelve a solicitar la revocación sin confirmación persistida. Se completan las otras dos bajas y se cotejan las tres posiciones y cuentas en origen y testigo. Una última marca verifica que ambos depósitos cubren también el trabajo reanudado.
5. **Cierre.** La CI exige que la prueba termine correctamente, que exista el comprobante final y que aparezcan las cinco marcas `PASS writes` una sola vez y en orden. El lanzador detiene los clústeres y elimina el directorio temporal.

## Evidencia local · 27 de diciembre de 2026

El ensayo pasó con PostgreSQL 18.6 y 18.7. Se comprobaron 24 tablas públicas, incluidas las de migraciones y control del ensayo. Los intentos denegados dejaron intacto el inventario. Se verificaron tres bajas distintas y ningún token de revocación pendiente.

| Operación | Durante el bloqueo | Tras recuperar la cobertura |
|---|---|---|
| Añadir un lote | HTTP 503 | HTTP 201 en dos envíos del mismo identificador, respuesta idéntica y un único artículo nuevo |
| Confirmar una compra | HTTP 503 | HTTP 200 y un artículo comprado |
| Crear una invitación | HTTP 503 | HTTP 201 y una invitación |
| Cerrar la sesión | HTTP 503, la sesión sigue vigente | HTTP 204, sin sesiones activas |
| Consultar invitaciones | HTTP 200 | La lectura ya estaba disponible |
| Consultar el comprobante de la primera baja | Estado `data_deleted` | Baja completada y revocación confirmada en la base |

## Límites operativos

- Un cierre de sesión rechazado sigue pendiente. Los clientes deben advertirlo y conservar la posibilidad de reintentar. Antes de activar la política hay que acordar la respuesta ante revocaciones urgentes y el plazo máximo de pausa de las purgas, con alerta y escalado si se aproxima el límite de retención.
- El control cubre las tablas públicas existentes al instalarlo, con las transacciones habituales de la aplicación y las comprobaciones diferidas activas. No cubre cambios de esquema, secuencias, escrituras administrativas ni usuarios capaces de desactivar los disparadores. Los permisos, el coste bajo carga y el intervalo entre la última comprobación y la persistencia del commit requieren validación aparte.
- El ensayo permite repetir una petición externa sin confirmación local. No garantiza una única ejecución en el proveedor. Antes de reintentar efectos no idempotentes se necesita [conciliar el resultado](issue-54-uncertain-outcomes.md). No se ejercita cada ruta de Apple ni cada operación comercial.
- El testigo y los dos depósitos comparten equipo. Se comprueba la continuidad del archivo, sin restaurar en este ensayo. La [restauración tras promoción](issue-54-wal-promotion.md), la eliminación entre líneas temporales, la guardia externa y los objetivos reales de recuperación son comprobaciones separadas.
