# Smart List · Escritor único y cambio de servidor · #54-M

26 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#72](https://github.com/JFrancoG/SmartShoppingList/pull/72) en `3cc6f6d`.

## Alcance de la garantía

El laboratorio admite una sola instancia de escritura de la aplicación entre dos candidatas que usan el mismo coordinador y el mismo destino. Durante la transición solo se permiten las operaciones internas de recuperación y sus comprobaciones. Si el origen anterior vuelve a arrancar, su base debe seguir rechazando las conexiones. Un origen inaccesible deja la comprobación pendiente y bloquea la apertura.

El control se limita a dos clústeres PostgreSQL desechables en una máquina. Usa sockets Unix privados y datos sintéticos. No se instala ningún control en el servidor desplegado ni se modifica Railway. El requisito de evitar versiones que escriban simultáneamente está documentado en el [README del servidor](../../server/README.md).

## Repetir la prueba

Desde `server/`, con los [requisitos del laboratorio](../../server/recovery/README.md#repetir-el-ensayo), como usuario normal y sin archivos de entorno locales.

```bash
swift build --build-tests --force-resolved-versions --jobs 3
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py cutover
```

Para ver los pasos de Swift, ejecutar `./recovery/rehearse.sh --cutover`. El comando de CI exige salida cero y estas dos líneas en orden y una sola vez.

```text
PASS cutover checks, drained source, rejected reconnect and rolled back interrupted admission
PASS cutover, single writer, resumed deletion and rejected readmission
```

El directorio privado, las bases, los archivos y las claves de prueba se eliminan al salir. Los dos filtros Swift tienen marcas independientes. Una salida cero de Swift sin ejecutar el caso esperado no permite completar el ensayo.

## Cambio de servidor

1. **Preparar el corte.** Se usa el [recorrido integral de #54-K](issue-54-integrated-recovery.md). Se toma una copia cifrada de tres migraciones. El origen se actualiza a doce y procesa una cesión, un cierre de sesión y dos bajas. Una revocación queda pendiente de reintento. Vapor termina antes de capturar el corte. El modo de pruebas controla explícitamente el trabajador.
2. **Cerrar el origen.** El [coordinador](../../server/recovery/cutover.py) impide nuevas conexiones a esa base mediante `ALLOW_CONNECTIONS false`. Las conexiones abiertas pueden seguir escribiendo. Se exige que solo quede la sesión de captura y que no haya transacciones preparadas, trabajos aceptados sin procesar, purgas en ejecución ni reservas de trabajo. El reintento ya conciliable se conserva. El ensayo revierte únicamente las transacciones ficticias que creó para probar el bloqueo.
3. **Comprobar el reinicio inesperado.** Tras guardar el corte se detiene PostgreSQL y se retira la clave activa. Se arranca de nuevo el mismo origen antes del primer intento de migración del destino. La conexión administrativa a la base de mantenimiento debe identificar el clúster y la base originales. La conexión a la base de la aplicación debe recibir el rechazo de PostgreSQL por cierre de esa base. Se repite la comprobación durante la recuperación, antes de conceder permisos y después de las escrituras.
4. **Recuperar en aislamiento.** Tras una migración interrumpida se restaura en otra base vacía, se migra a doce, se reaplican las bajas y se concilia dos veces. Ambos arranques de comprobación deben identificar el mismo destino, historial de migraciones y corte. Se verifican los clientes y el inventario de las tablas públicas en UTC. El destino aún carece del rol de escritura de la prueba.
5. **Admitir una instancia.** Dos candidatos con conexiones independientes compiten por un bloqueo transaccional de PostgreSQL en la base de mantenimiento del destino. Dos barreras hacen que ambos intentos ocurran antes de liberar el bloqueo. El ganador comprueba que no existe una admisión anterior, descarta sesiones y transacciones pendientes, bloquea las tablas durante el cotejo y vuelve a comprobar el origen. Una transacción crea el rol y concede los permisos. Su existencia impide otra admisión incluso cuando ya se ha liberado el bloqueo.
6. **Comprobar el servicio.** Solo el ganador inicia [Vapor en memoria](../../server/Tests/SmartShoppingListServerTests/IntegratedRecovery.swift) con la identidad temporal sin privilegios de superusuario. Crea un grupo y un artículo por la API. Se adelanta el reintento sintético y se ejecuta el trabajador real con el simulador de Apple. Deben completarse exactamente dos revocaciones, quedar dos bajas completas, ningún token pendiente y ningún trabajo adicional listo. Se desactiva el inicio de sesión, se borra la contraseña del rol y se comprueba que tampoco se admite un sustituto automático.

## Fallos ejercitados

| Incidente provocado | Resultado exigido |
|---|---|
| Transacción abierta, transacción preparada o reserva de trabajo en el origen | Detectar cada condición por separado antes del corte. |
| Reinicio del origen con la configuración persistente | Rechazar toda reconexión a su base de aplicación. Una caída de red o una contraseña incorrecta no acreditan el cierre. |
| Sesión ajena o modificación de artículos tras verificar el destino | Impedir la admisión hasta retirar la sesión o restituir los datos sintéticos y cotejarlos. |
| Falta la marca de los clientes, cambia la huella del destino o la del origen | Rechazar cada caso por el motivo esperado. |
| El proceso coordinador termina tras conceder permisos y antes de confirmar la transacción | PostgreSQL revierte la creación del rol y los permisos. Se valida de nuevo el destino antes del siguiente intento. |
| Dos candidatos simultáneos y otro intento tras la confirmación | Solo uno obtiene la credencial. Se rechazan nuevas admisiones antes de la escritura y después de desactivar el rol. |

## Resultado local

El 26 de diciembre de 2026, con Swift 6.4.4 Debug y PostgreSQL 18.7 en macOS arm64, se obtuvieron las dos marcas del cambio de servidor. La suite ordinaria registró 215 pruebas en 14 suites con cuatro omisiones previstas para escenarios dedicados. Pasaron las 46 pruebas Python, la conciliación aislada, la recuperación integral desde tres y ocho migraciones y el perfil pequeño de capacidad. La validación del flujo de CI se hizo localmente con el coordinador y `actionlint`.

## Límites y operación futura

- La exclusión depende del coordinador, un único destino identificado y administradores de confianza. El bloqueo no abarca otros clústeres. La prueba no impide que alguien con privilegios administrativos reactive el origen, copie una credencial o arranque un escritor fuera del procedimiento.
- La contraseña temporal caduca en tres minutos. Las sesiones ya establecidas deben cerrarse y comprobarse por separado. Fluent solicita permiso de creación en el esquema público al arrancar incluso con las doce migraciones aplicadas. El laboratorio lo concede y retira al escritor la modificación del historial y de la tabla de control. Revisar la separación de permisos de migración y aplicación antes de alojarlo.
- Ante una confirmación incierta se debe mantener el aislamiento, comprobar sesiones, rol y escrituras efectivas y decidir explícitamente cómo continuar. Si el destino ha aceptado actividad, volver a apuntar al origen antiguo perdería cambios. Requiere una nueva conciliación.
- Antes de una ventana real hay que detener entradas, trabajadores, notificaciones y reinicios automáticos, verificar el aislamiento del origen por una vía independiente y validar el destino y sus copias. Quedan pendientes el cambio de tráfico, la comprobación externa con clientes, los resultados reales de Apple, la autorización de reapertura y la [medición en infraestructura representativa](issue-54-capacity-recovery.md). La pérdida del origen sin corte final corresponde a un escenario distinto.
