# Smart List · Ensayo local de migración y recuperación · #54-B

24 de diciembre de 2026. Base de trabajo `fd4fed7`. Evidencia local para la [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54). El ensayo utiliza datos ficticios. No identifica qué versión utiliza un servicio desplegado.

## Reproducción

Desde la raíz, con Swift 6.4 y PostgreSQL 18 en el `PATH` de un usuario normal, ejecutar el [script](../../server/rehearse-migration.sh).

```bash
cd server
./rehearse-migration.sh
```

El script compila con las dependencias fijadas y necesita `initdb`, `pg_ctl`, `createdb`, `pg_dump` y `pg_restore`. Crea un clúster nuevo sin escucha TCP y dos bases en ese clúster. La autenticación local de confianza se limita al socket del directorio privado temporal con permisos 0700. Los procesos de volcado y restauración reciben el destino local explícito y un entorno sin parámetros heredados de libpq. La copia de este conjunto pequeño se conserva en memoria. Al salir se detiene el clúster y se retira el directorio temporal.

El resultado válido incluye una prueba Swift ejecutada, salida cero y la línea final `PASS migration, interrupted boot, isolated restore, client compatibility and restart`. Durante la prueba **debe** aparecer un error de PostgreSQL `42P07` al preparar `AddAccountDeletionJobs`. Se provoca deliberadamente sobre la base de prueba. Otra causa de fallo, un arranque inesperado o la ausencia de pruebas impiden el resultado satisfactorio.

La suite ordinaria omite este ensayo. El [caso específico](../../server/Tests/SmartShoppingListServerTests/Migration/MigrationRehearsalTests.swift) se ejecuta fuera de la preparación habitual, que migraría la base vacía antes de insertar los datos históricos.

## Recorrido y criterios

| Paso | Evidencia exigida |
| --- | --- |
| Reconstruir el punto de partida | El orden de registro de `4596c2f`, anterior a la baja de cuentas, contiene ocho migraciones. Se ejecutan las ocho con el gestor de migraciones del servidor. Se verifica el primer lote de Fluent. |
| Cargar y guardar | Tres usuarios con sesiones, un administrador, un miembro y una cuenta externa. Un grupo, una cesión pendiente, una invitación, una tienda activa y otra archivada, un producto pendiente y uno comprado, un recibo previo y registros sintéticos de acceso y compra. Comparación de las columnas anteriores de las 13 tablas pobladas y copia PostgreSQL antes de introducir el fallo. |
| Interrumpir la actualización | Crear después de la copia una tabla que colisiona con `account_deletion_tokens`. El arranque falla. `AddContentProvenance` y `AddAccountDeletion` quedan registradas. La migración de trabajos revierte su propia transacción. No se aplica `AddSubscriptionRecovery`. Los datos históricos siguen intactos. |
| Recuperar | Dejar intacta la base interrumpida. Restaurar en la otra base vacía con `pg_restore --single-transaction --exit-on-error`. Antes del arranque, comprobar las ocho entradas, la ausencia del conflicto y de la columna de baja, y la igualdad de las filas históricas. Volver a ejecutar el registro anterior. |
| Actualizar y reiniciar | Arrancar dos veces desde cero el ciclo de vida actual sobre la base recuperada. Se esperan doce entradas en dos lotes. La autoría histórica desconocida sigue sin asignarse. No se inician bajas ni recuperaciones y se mantienen las relaciones y permisos. |
| Probar clientes | Sin cabecera y con `X-SmartList-Contract: 0.5`, tanto la lectura de cuenta como la creación de grupo reciben `426 client_update_required`. Las filas y los recibos permanecen sin cambios. Con `0.6` se conservan las sesiones y el acceso de cada titular. El miembro ve el producto pendiente y recibe 403 al consultar invitaciones. El administrador recibe 200 y el usuario ajeno recibe 404 al consultar los productos. |
| Reintentar | Una solicitud ya completada devuelve el recibo histórico. Una creación que el cliente conservó durante el rechazo se envía tras el reinicio. Dos intentos con la misma operación producen la misma respuesta y un único grupo nuevo. |

Las etiquetas `Production` y `Sandbox` son valores sintéticos de dos filas en PostgreSQL local. Solo el titular del registro correspondiente recibe acceso Premium. Las rutas se ejercitan en memoria mediante Vapor en modo de pruebas, con el middleware real de contrato añadido explícitamente. No se ejecutan el cliente iOS, el binario histórico ni proveedores externos.

## Evidencia del 24 de diciembre

En macOS con PostgreSQL 18.6 pasó el ensayo completo. En una segunda ejecución se cambió deliberadamente la cantidad de un producto de 2 a 7 en la base recién restaurada, antes de arrancar la aplicación. La comparación detectó el cambio en `items` y detuvo el ensayo. Se retiró esa alteración externa y se repitió el recorrido completo con éxito. La suite ordinaria del servidor informó de 213 pruebas en 14 suites, con los dos ensayos opcionales omitidos. Se observó el aviso del manifiesto de JWTKit recogido en [EXC-001](../dependency-exceptions.md).

## Procedimiento para una futura ventana autorizada

1. **Antes de la ventana**, identificar la versión efectiva, el historial de Fluent, el esquema y el cliente compatible. Comparar con el punto de partida ensayado. Si difieren, preparar otro ensayo representativo. Acordar responsables, tiempo de corte y condiciones para abortar.
2. **Antes de migrar**, detener escritores, tareas y notificaciones. Registrar el corte y los trabajos pendientes. Verificar una copia recuperable, su clave y la cobertura independiente de bajas hasta el corte. Confirmar que se puede restaurar en un destino vacío aislado. Mantener el servicio cerrado si falta evidencia.
3. **Durante la actualización**, usar una sola instancia para aplicar migraciones. Contrastar el historial y los datos con el estado anterior. Comprobar el rechazo de clientes incompatibles, los permisos, las invitaciones, los recibos y los reintentos antes de abrir tráfico.
4. **Si falla el arranque**, mantener detenidos los escritores y conservar la base fallida para diagnóstico. Revisar qué migraciones finalizaron. La transacción de una migración no deshace las anteriores. Evitar el arranque del servidor antiguo sobre un esquema parcial y la reversión destructiva de tablas.
5. **Si se decide volver atrás**, restaurar la copia verificada en otra base vacía. Comprobar versión, filas y compatibilidad con el binario previsto. Si hubo escrituras posteriores al corte, reconciliar cambios y bajas aceptadas, revocaciones, compras y trabajos pendientes. Si el esquema anterior no puede representar el estado resultante, mantener el aislamiento y preparar una corrección hacia delante.
6. **Antes de reabrir**, verificar que existe un único destino de escritura, revisar el resultado y obtener autorización expresa. Mantener bloqueado el acceso si faltan bajas, hay permisos incoherentes o no se pueden explicar las diferencias.

## Límites

El ensayo no mide tiempos de recuperación a escala real, ni demuestra custodia independiente de claves, continuidad entre proveedores o sustitución física de clientes. El control de bajas posteriores a una copia corresponde al [ensayo de recuperación #54-A](https://github.com/JFrancoG/SmartShoppingList/pull/62). Ambas pruebas son independientes. La validación en el proveedor y la decisión de despliegue siguen pendientes.
