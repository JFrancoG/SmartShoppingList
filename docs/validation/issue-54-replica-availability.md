# Smart List · Disponibilidad ante pérdida de réplica y bloqueo de escrituras · #54-R

26 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#77](https://github.com/JFrancoG/SmartShoppingList/pull/77) en `78a85a1`.

## Qué puede seguir respondiendo

El ensayo parte del escritor promovido y la réplica síncrona de [#54-P](issue-54-redundancy.md). Detiene la réplica con el escritor activo y el origen anterior aislado. Demuestra que **una respuesta correcta de `/hello` y de una consulta SQL sencilla puede coincidir con una escritura y una lectura de la aplicación bloqueadas**.

| Señal durante la caída | Resultado exigido |
|---|---|
| Proceso HTTP | `GET /hello` responde 200 y devuelve el texto esperado. |
| Conexión independiente al escritor | Un recuento en la tabla de control sigue dando el resultado esperado. |
| Alta de «Lentejas» | El cliente conserva el identificador de operación. PostgreSQL muestra una espera `SyncRep` y el cliente aún no recibe respuesta. |
| `GET /v1/me` de la misma cuenta | La [consulta de usuario](../../server/Sources/SmartShoppingListServer/Shopping/ShoppingDTO.swift) toma un bloqueo de fila. PostgreSQL identifica como bloqueante la sesión que espera a la réplica. |
| Otra lectura y alta de «Garbanzos» | El límite de admisión del laboratorio devuelve HTTP 503 con `Retry-After: 1` antes de ocupar más conexiones. |

## Repetir el ensayo

Desde `server/`, como usuario normal, preparar los [requisitos locales](../../server/recovery/README.md#repetir-el-ensayo). Incluir `pg_basebackup`, `pg_verifybackup` y `pg_waldump` de PostgreSQL 18 en `PATH`.

```bash
swift build --build-tests --force-resolved-versions --jobs 3
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py availability
```

Para diagnóstico se puede ejecutar `./recovery/rehearse.sh --availability`. El [ejecutor de CI](../../server/recovery/ci_rehearsals.py) exige salida correcta, dos marcas iniciales de partición, dos de reconstrucción y tres de disponibilidad, una sola vez y en orden. También exige un único informe `AVAILABILITY` con tres tiempos positivos, finitos y crecientes.

## Política ensayada

1. El [servidor de prueba](../../server/Tests/SmartShoppingListServerTests/ReplicaAvailability.swift) arranca Vapor en un socket Unix privado. El cliente recibe el grupo y la credencial sintética por una tubería. Se conserva el contrato 0.6. Sin autorización del coordinador, las rutas de la API responden 503 aunque el proceso esté vivo.
2. El [coordinador](../../server/recovery/availability.py) comprueba las identidades, el aislamiento del origen y la réplica de solo lectura. Verifica `remote_apply`, la sincronía y la ausencia de confirmaciones bloqueadas antes de admitir peticiones. Solo en este escenario se permiten dos conexiones por bucle de eventos y una petición en curso de cada clase, lectura y escritura.
3. Se detiene la réplica justo después de una observación favorable. En esa ventana se admiten las dos peticiones que quedan bloqueadas. Se comprueba la dependencia entre sesiones y se rechaza el exceso. Dos observaciones de 250 ms exigen que ambas conexiones sigan abiertas y sin respuesta. El ensayo conserva las solicitudes originales para comprobar su resultado. El límite de lectura del cliente HTTP es de cinco segundos por operación de socket y las comprobaciones de estado de PostgreSQL esperan hasta 30 segundos cada una.
4. Al detectar pérdida de sincronía se retira el permiso y se abre una alerta local. Una segunda muestra no debe duplicarla. Un error de consulta retira el permiso sin dar por resuelto el incidente. El coordinador arranca de nuevo la réplica incluso si falla una comprobación durante el corte.
5. Con la sincronía recuperada, la primera alta obtiene HTTP 201 y la lectura devuelve la misma cuenta. Se exige un proceso nuevo de réplica, la conexión original al escritor de esta fase, el origen antiguo aislado, la misma línea temporal y los mismos datos en ambos lados. Aun con las dos plazas libres, la segunda alta debe recibir 503 hasta verificar la recuperación. El buzón local debe registrar una apertura y una resolución.
6. Tras la reapertura se vuelve a leer la cuenta y se completa «Garbanzos». Se repiten las dos altas con las claves originales y se comparan los cuerpos exactos de los recibos. Deben quedar siete artículos y cuatro recibos de alta contando «Arroz» y «Avena» de #54-P. Se comprueban todas las tablas públicas, el acceso de los clientes y el rechazo de sesiones revocadas.

## Mediciones locales

Cada columna muestra milisegundos acumulados desde que el coordinador ordena detener la réplica. Se usa el reloj monotónico del mismo proceso.

| Hito | Ejecución 1 | Ejecución 2 |
|---|---:|---:|
| Primera espera de confirmación observada (`detected_ms`) | 215,680 | 215,532 |
| Alta y consulta originales respondidas (`resumed_ms`) | 955,773 | 967,288 |
| HTTP 201 de la segunda alta tras verificar la réplica (`verified_write_ms`) | 1.000,407 | 1.011,873 |

Los tiempos incluyen las dos pausas deliberadas de 250 ms y el reinicio local. Miden esta secuencia concreta. El primer hito no mide el intervalo de sondeo de un monitor en un alojamiento real. El trabajo de CI admite diferencias de velocidad entre máquinas y rechaza mediciones ausentes, duplicadas o fuera de orden.

En macOS arm64 con Swift 6.4.4 y PostgreSQL 18.7 pasaron dos ejecuciones consecutivas del coordinador con las siete marcas, las 75 pruebas Python sin omisiones y la suite ordinaria de Swift con 215 pruebas registradas en 14 suites y cuatro omisiones previstas. También pasaron los siete ensayos de regresión de conciliación de respuestas perdidas, redundancia, partición, pérdida del origen, cambio de escritor, recuperación integral desde tres y ocho migraciones y capacidad pequeña. La [CI remota](../setup/ci.md#recovery-checks) queda pendiente.

## Alcance operativo

La política de admisión, los tamaños y los tiempos son exclusivos del laboratorio. El ejercicio mantiene la confirmación síncrona durante todo el corte. Un cliente que deje de esperar debe [conciliar con la clave original](issue-54-uncertain-outcomes.md). Una espera agotada por sí sola no determina si se guardó el cambio.

La prueba utiliza tres clústeres temporales en una máquina y un coordinador local que provoca y revierte la caída. No mide indisponibilidad entre regiones, saturación sostenida ni entrega a operadores externos. La señal local de admisión carece de caducidad autónoma. Antes de activar una política real hay que acordar qué operaciones se pueden admitir, los plazos del cliente y del servidor, la supervisión independiente, la caducidad del permiso y los objetivos de recuperación. El ensayo no modifica el servidor distribuido, el enrutamiento, Railway ni los servicios de Apple.
