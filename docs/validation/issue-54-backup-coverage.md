# Smart List · Cobertura de copias de producción y Sandbox · #54-BL

30 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#125](https://github.com/JFrancoG/SmartShoppingList/pull/125) en `13c9d4d` · [Condiciones de alojamiento](../legal/hosting-providers.md)

## Resultado del inventario de solo lectura

**Cobertura sin acreditar en los dos entornos.** El 30/12/2026 a las 14:53 UTC el [verificador](../../server/recovery/backup_coverage.py) devolvió `ok=false` y código 1. La [consulta](../../server/recovery/railway_inventory.py) con Railway CLI 5.88.0 encontró los dos volúmenes PostgreSQL disponibles. Fechas UTC, truncadas al segundo.

| Entorno | Programaciones | Copias visibles / vigentes | Creación | Antigüedad aproximada | Última caducidad indicada |
| --- | ---: | ---: | --- | --- | --- |
| Producción | 0 | 1 / 1 | 12/12/2026 19:25:28 | 17 d 19 h | 11/01/2027 19:25:27 |
| Sandbox | 0 | 1 / 1 | 12/12/2026 14:51:19 | 18 d | 11/01/2027 14:51:19 |

Ambos informes muestran `no_schedule`, `old_copy` y `last_copy_expiring`. No se aportaron recibos independientes verificables (`unverified`). La ausencia de evidencia deja abierta la posibilidad de otras exportaciones o copias. El estado del volumen y la caducidad nominal tampoco demuestran que los datos se puedan restaurar o que se eliminen al vencer.

**Actuar antes del primer vencimiento, el 11 de enero a las 14:51 UTC.** Revisar ahora con el responsable de cada entorno la última copia válida, las claves recuperables y las pruebas de restauración. Si faltan, escalar la falta de cobertura y decidir por separado la creación y verificación de una nueva copia, su destino y su programación. Repetir el inventario tras cualquier intervención. Mantener pendientes migración y reapertura de un destino restaurado hasta completar la conciliación. Este control no interviene en el servicio activo.

## Repetición

Desde `server/` con Python del [entorno de recuperación](../../server/recovery/README.md#repetir-el-ensayo). La consulta real es opcional, requiere la CLI ya autenticada y se ejecuta únicamente con `--railway`.

```bash
python3 -B recovery/backup_coverage.py --railway
```

El adaptador usa `railway list --json` para resolver un único proyecto llamado `SmartShoppingList` y dos consultas GraphQL de lectura por entorno. Comprueba proyecto y entorno, paginación completa, un volumen preparado y asociado a PostgreSQL, ausencia de baja pendiente e instancias distintas. Si cambia la topología, revisar la selección antes de aceptar el inventario. Relaciona cada copia con la programación diaria actual en memoria. Descarta los identificadores, nombres y mensajes de error del proveedor. No consulta registros de usuarios, descarga copias, enlaza proyectos ni ejecuta mutaciones. La muestra corresponde a lecturas sucesivas. Si hay una rotación durante la consulta, repetirla.

Para comprobar una captura privada sin conexión se puede sustituir `--railway` por `--inventory /ruta/privada/inventario.json`. El informe agregado de salida no sirve como inventario de entrada. El formato normalizado se ilustra con esta **muestra sintética incompleta**, que debe bloquear el control.

```json
{
  "production": {
    "observed": 1800000000,
    "schedules": [{"kind": "DAILY", "retention": 518400}],
    "backups": [{"created": 1799996400, "expires": 1800432000, "daily": true}]
  },
  "sandbox": {"observed": 1800000000, "schedules": [], "backups": []}
}
```

- Ambos archivos de entrada son objetos JSON de hasta 64 KiB con claves `production` y `sandbox`. Usar instantes UTC en segundos Unix enteros y duraciones en segundos. Mantenerlos fuera del repositorio. Rechazar claves duplicadas, campos ajenos, fechas de observación futuras y capturas de 24 horas o más.
- `kind` admite `DAILY`, `WEEKLY` o `MONTHLY`. `daily` solo es verdadero cuando la copia pertenece a una programación diaria del mismo volumen todavía presente. Una copia manual reciente puede enmascarar el fallo de la programada si solo se mira la fecha.
- Una copia se considera nominalmente vigente si ya existía al observarla y su vencimiento conocido sigue en el futuro. Las entradas caducadas o sin fecha se señalan y se excluyen del recuento vigente. Cualquier plazo de copia o programación superior a 30 días y cualquier retención desconocida requieren revisión.

## Evidencia independiente

El segundo archivo es opcional para la consulta y necesario para que el resultado conjunto sea favorable. El primer comando imprime una plantilla vacía. El segundo comprueba un inventario y un archivo de evidencias ya cumplimentado en un directorio privado.

```bash
python3 -B recovery/backup_coverage.py --template
python3 -B recovery/backup_coverage.py --inventory /ruta/privada/inventario.json --evidence /ruta/privada/evidencias.json
```

También se puede añadir `--evidence` a la consulta de solo lectura. Completar por entorno únicamente con pruebas satisfactorias contrastadas por el responsable. Usar `null` cuando falten. No incluir material de claves, rutas de objetos, datos de cuentas ni identificadores. Conservar en privado los recibos originales.

| Campo | Qué se debe acreditar |
| --- | --- |
| `observed` | Instante de la revisión del inventario independiente. |
| `copy` | Creación de la última copia común cuya integridad y lectura se verificaron en ambos depósitos. |
| `vault_a_until`, `vault_b_until` | Vencimiento comprobado de esa misma copia en cada depósito independiente del servidor y del otro depósito. |
| `history` | Último control satisfactorio del historial de bajas y su continuidad desde la copia. |
| `keys` | Recuperación de las claves necesarias mediante la custodia externa aplicable al entorno. |
| `restore`, `replay` | Últimas pruebas satisfactorias de restauración aislada y de reaplicación de bajas antes de abrir tráfico. |

Invalidar los comprobantes afectados al cambiar de clave, esquema, proveedor o procedimiento y tras cualquier fallo posterior. Los tiempos declarados permiten comprobar vigencia. El verificador no autentica los recibos, prueba independencia física ni sustituye los [ensayos de pérdida total](issue-54-independent-recovery.md), [conciliación](issue-54-restore-reconciliation.md) y [retención efectiva](issue-54-monitoring-retention.md).

## Criterios y respuesta

| Señal | Decisión operativa |
| --- | --- |
| `unavailable`, `invalid`, `stale_inventory` | Repetir desde un origen autorizado. Verificar reloj, permisos, entorno y lista completa. No interpretar un fallo de consulta como cero copias. |
| `no_schedule`, `no_daily_schedule`, `no_recent_daily_copy`, `old_copy` | Revisar ejecución y antigüedad. La copia diaria debe tener menos de 25 h según [#54-G](issue-54-independent-recovery.md). |
| `no_live_copy`, `expired`, `unknown_expiry` | Escalar al responsable del entorno y confirmar qué se puede restaurar. Verificar también el borrado de versiones caducadas. |
| `last_copy_expiring` | Revisar la fecha de la **última** copia vigente. Se distingue del vencimiento normal de la primera durante una rotación. |
| `unknown_retention`, `retention_exceeded` | Contrastar el límite aprobado de 30 días y las evidencias de eliminación. No extender ni purgar automáticamente. |
| `unverified`, prueba ausente, caducada o desactualizada | Verificar ambos depósitos, la custodia, el historial y la restauración. Conservar el bloqueo aunque Railway tenga una copia reciente. |

Se proponen para este control 14 días de preaviso sin copia diaria reciente y 48 horas con ella. Los dos depósitos deben conservar la copia verificada más allá de las siguientes 25 horas. El control de bajas debe tener menos de dos horas según #54-G y alcanzar al menos el instante de la copia verificada. Un control previo deja un intervalo sin acreditar (`history_before_copy`). Se propone revisar las pruebas de claves, restauración y reaplicación antes de los 30 días. Estos umbrales de aviso no cambian la política de retención ni acreditan el objetivo de pérdida máxima de 15 minutos del [piloto B](issue-54-hosting-budget.md).

El JSON da fechas, recuentos, edad de la copia vigente más reciente, segundos hasta la última caducidad y causas por entorno y origen. Código 0 solo cuando ambos entornos superan ambos controles, 1 si hay avisos o evidencia insuficiente y 2 por uso incorrecto de los argumentos. La falta de ejecución también requiere vigilancia externa. No se ha instalado ninguna tarea, alerta o canal de notificación.

## Validación reproducible

```bash
python3 -B -m unittest discover -s recovery -p test_backup_coverage.py
python3 -B recovery/check_archive_tests.py
```

Las [21 pruebas específicas](../../server/recovery/test_backup_coverage.py) simulan la CLI y cubren límites de antigüedad y vencimiento, rotación, última copia, copia manual, pérdida de evidencia, cruce de entornos, errores parciales y salida sin identificadores. Ambos trabajos de CI usan exclusivamente datos sintéticos para este control, sin acceso a Railway.

En la validación local pasaron 630 pruebas Python en el árbol de trabajo y otras 630 en la copia preparada con las revisiones fijadas de #65 y #66. Pasaron también contrato, diseño, reparto de 21 y 29 ensayos, sintaxis Bash, `actionlint` y `git diff --check`. Estos resultados validan el control. La alerta de ambos entornos permanece abierta.
