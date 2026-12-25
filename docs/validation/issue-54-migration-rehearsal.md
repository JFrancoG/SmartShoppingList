# Smart List · Ensayo local de migración y recuperación · #54-B y #54-F

25 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54). La #54-F amplía la [PR #63](https://github.com/JFrancoG/SmartShoppingList/pull/63) desde `75c2977`. El servidor de destino es el de `fd4fed7`. Los datos del ensayo son ficticios.

## Historial comprobado en Railway

El 25 de diciembre se ejecutó exclusivamente esta consulta de lectura en el editor de cada base. La versión procede de PostgreSQL y el historial de Fluent. Se omite el prefijo del módulo al presentar los nombres. No se consultaron filas de la aplicación ni se exportaron bases de datos.

```sql
SELECT current_setting('server_version') AS pg, batch, count(*) AS n,
       string_agg(replace(name, 'SmartShoppingListServer.', ''), ', ' ORDER BY created_at, name) AS migrations
FROM public._fluent_migrations
GROUP BY batch
ORDER BY batch
```

| Entorno | PostgreSQL | Revisión de API indicada por Railway | Lote | Migraciones en orden |
|---|---|---|---|---|
| Producción | 18.7 | `dde27b7` | 1 · 3 | CreateTodo, CreateSharedShopping, CreateAppleAuthentication |
| Sandbox | 18.7 | `4e823cb` | 1 · 8 | CreateTodo, CreateSharedShopping, CreateAppleAuthentication, AddGroupAdministration, AddGroupMemberships, AddStoreArchiving, AddAccountPremiumAccess, AddAppStoreSubscriptions |
| Sandbox | 18.7 | `4e823cb` | 2 · 4 | AddContentProvenance, AddAccountDeletion, AddAccountDeletionJobs, AddSubscriptionRecovery |

Producción requiere nueve migraciones adicionales para alcanzar las doce de esta revisión. Las definiciones Swift de las tres primeras coinciden con las de `dde27b7`. El recorrido local desde producción acaba con lotes de 3 y 9. El de la #54-B reproduce los lotes de 8 y 4 observados en Sandbox. El historial por sí solo no demuestra la igualdad del esquema físico ni de los datos.

## Reproducción

Desde la raíz, con Swift 6.4 y PostgreSQL 18 en el `PATH` de un usuario normal, ejecutar el [script](../../server/rehearse-migration.sh).

```bash
cd server
./rehearse-migration.sh
```

El script compila con las dependencias fijadas y necesita `initdb`, `pg_ctl`, `createdb`, `pg_dump` y `pg_restore`. Requiere un directorio sin archivos `.env`, `.env.testing` ni `.env.development`. Crea un clúster nuevo sin escucha TCP y cuatro bases, un origen y un destino independientes por recorrido. La autenticación local de confianza se limita al socket del directorio privado temporal con permisos 0700. Los procesos de volcado y restauración reciben el destino local explícito y un entorno sin parámetros heredados de libpq. La copia de este conjunto pequeño se conserva en memoria. Al salir se detiene el clúster y se retira el directorio temporal.

El resultado válido exige salida cero, una prueba Swift ejecutada, dos marcadores nuevos y estas tres líneas finales.

```text
PASS 3 -> 12 migrations
PASS 8 -> 12 migrations
PASS migration, interrupted boot, isolated restore, client compatibility and restart
```

Se provocan dos errores PostgreSQL `42P07`, uno por recorrido. El ensayo comprueba el historial y las columnas después de cada fallo. Un arranque inesperado, una reversión parcial o la ausencia de pruebas impiden darlo por bueno.

La suite ordinaria omite este ensayo. El [caso específico](../../server/Tests/SmartShoppingListServerTests/Migration/MigrationRehearsalTests.swift) se ejecuta fuera de la preparación habitual, que migraría la base vacía antes de insertar los datos históricos.

## Desde producción · 3 → 12

1. Ejecutar las tres migraciones de `dde27b7`. Preparar tres usuarios con sesiones y concesiones, un grupo con creador y miembro mediante `users.group_id`, una tienda, una invitación, un pendiente, una compra y un recibo de creación con el formato original. La tercera cuenta queda fuera del grupo. Guardar las filas originales de las ocho tablas pobladas y un volcado en memoria.
2. Provocar un conflicto en `account_premium_access` después del volcado. Al fallar `AddAccountPremiumAccess` deben quedar seis entradas. El creador es administrador, se conservan exactamente las dos pertenencias y la tienda sigue activa. La transacción fallida revierte las dos columnas de selección de grupo gratuito. No se crean suscripciones.
3. Mantener intacta la base interrumpida. Restaurar en una base vacía, verificar las tres entradas, los datos iniciales y la ausencia de las nuevas tablas y columnas comprobadas. Arrancar con el registro histórico y luego dos veces con el actual.
4. Verificar los doce nombres en orden y su lote, todas las columnas originales y las comprobaciones HTTP de ambos recorridos. El grupo se ofrece como gratuito a sus dos miembros sin fingir una elección previa. Nadie adquiere Premium. El recibo antiguo no incluye administrador ni capacidades y se reproduce sin cambiarlo.

## Desde la versión anterior a las bajas · 8 → 12

| Paso | Evidencia exigida |
| --- | --- |
| Reconstruir el punto de partida | El orden de registro de `4596c2f`, anterior a la baja de cuentas, contiene ocho migraciones. Se ejecutan las ocho con el gestor de migraciones del servidor. Se verifica el primer lote de Fluent. |
| Cargar y guardar | Tres usuarios con sesiones, un administrador, un miembro y una cuenta externa. Un grupo, una cesión pendiente, una invitación, una tienda activa y otra archivada, un producto pendiente y uno comprado, un recibo previo y registros sintéticos de acceso y compra. Comparación de las columnas anteriores de las 13 tablas pobladas y copia PostgreSQL antes de introducir el fallo. |
| Interrumpir la actualización | Crear después de la copia una tabla que colisiona con `account_deletion_tokens`. El arranque falla. `AddContentProvenance` y `AddAccountDeletion` quedan registradas. La migración de trabajos revierte su propia transacción. No se aplica `AddSubscriptionRecovery`. Los datos históricos siguen intactos. |
| Recuperar | Dejar intacta la base interrumpida. Restaurar en la otra base vacía con `pg_restore --single-transaction --exit-on-error`. Antes del arranque, comprobar las ocho entradas, la ausencia del conflicto y de la columna de baja, y la igualdad de las filas históricas. Volver a ejecutar el registro anterior. |
| Actualizar y reiniciar | Arrancar dos veces desde cero el ciclo de vida actual sobre la base recuperada. Se esperan doce entradas en dos lotes. La autoría histórica desconocida sigue sin asignarse. No se inician bajas ni recuperaciones y se mantienen las relaciones y permisos. |

## Comprobaciones comunes tras la actualización

| Paso | Evidencia exigida |
| --- | --- |
| Probar clientes | Sin cabecera y con `X-SmartList-Contract: 0.5`, tanto la lectura de cuenta como la creación de grupo reciben `426 client_update_required`. Las filas y los recibos permanecen sin cambios. Con `0.6` se conservan las sesiones y el acceso de cada titular. El miembro ve el producto pendiente y recibe 403 al consultar invitaciones. El administrador recibe 200 y el usuario ajeno recibe 404 al consultar los productos. |
| Reintentar | Una solicitud ya completada devuelve el recibo histórico. Una creación que el cliente conservó durante el rechazo se envía tras el reinicio. Dos intentos con la misma operación producen la misma respuesta y un único grupo nuevo. |

En el recorrido de ocho migraciones, las etiquetas `Production` y `Sandbox` son valores sintéticos de dos filas en PostgreSQL local. Solo el titular del registro correspondiente recibe acceso Premium. Las rutas se ejercitan en memoria mediante Vapor en modo de pruebas, con el middleware real de contrato añadido explícitamente. No se ejecutan el cliente iOS, el binario histórico ni proveedores externos.

## Evidencia del 25 de diciembre

El ensayo pasó en macOS con Swift 6.4.4 y PostgreSQL 18.7 compilado localmente desde el archivo oficial tras verificar su SHA-256. En una ejecución de control independiente se retiró la pertenencia del miembro en una sola fila de `users` del destino sintético de tres migraciones, justo después de restaurar. La comparación detectó el cambio antes de arrancar y el script terminó con error sin emitir ninguna línea de éxito. La alteración se hizo desde una herramienta temporal ajena al repositorio.

Tras retirar el control negativo, ambos recorridos pasaron con una sola ejecución Swift y dos marcadores independientes. La suite ordinaria sobre otro clúster temporal 18.7 informó de 213 pruebas en 14 suites sin fallos, con el ensayo de migración y el de recuperación cifrada omitidos. La migración se ejecutó por separado. El único aviso de compilación observado fue el de JWTKit documentado en [EXC-001](../dependency-exceptions.md).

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
