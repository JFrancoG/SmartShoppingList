# Smart List · Latencia entre servidores · #54-BN

31 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#127](https://github.com/JFrancoG/SmartShoppingList/pull/127) en `540a4ea`. Trabajo independiente de la [#58](https://github.com/JFrancoG/SmartShoppingList/issues/58).

## Qué se puede decidir

La [#54-BM](issue-54-crossed-rearm.md) encontró más respuestas de estado en punta con la reapertura rápida y dejó pendiente repetir las cancelaciones bajo presión con latencia entre máquinas. Aquí se preparan dos mediciones distintas.

- **Entre servidores.** Desde cada registro, observar cuánto cuesta abrir una conexión TLS al escritor y ejecutar una consulta mínima en una conexión caliente. Pendiente de tres máquinas de pruebas independientes y autorizadas.
- **En el laboratorio local.** Medir el efecto de retrasar una suscripción real sobre la escritura síncrona y el tráfico HTTP de prueba. Se usan datos ficticios y sockets Unix en una sola máquina. El retardo es una hipótesis de ensayo. No procede de un proveedor.

## Resultados locales

**Mantener la referencia periódica y aplazar la elección de política.** Al añadir 10 ms a una sola ruta, la reapertura rápida atendió las 24 consultas de estado en punta, pero solo 6 de las 24 cancelaciones bajo presión. Cada ventana breve ofrece seis peticiones de cada tipo en su fase respectiva. Son insuficientes para evaluar el objetivo de servicio de la [#54-BH](issue-54-service-objectives.md).

| Ruta intervenida | Retardo añadido | Consulta directa p95 | Consulta por intermediario p95 | Transacción directa p95 | Transacción por intermediario p95 | Transacción por intermediario p99 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Testigo | 0 ms | 0,037 | 0,040 | 0,286 | 0,396 | 0,508 |
| Comprobantes | 0 ms | 0,028 | 0,052 | 0,258 | 0,227 | 0,266 |
| Testigo | 10 ms | 0,092 | 15,198 | 0,171 | 15,552 | 15,609 |
| Comprobantes | 10 ms | 0,451 | 15,661 | 0,557 | 17,203 | 18,409 |

Tiempos en ms, 100 muestras por distribución. Con 10 ms configurados la propia consulta por el intermediario ya supera los 15 ms en p95. Atribuir toda la diferencia a PostgreSQL o extrapolarla a un alojamiento real introduciría un error. Cada fila procede de un laboratorio distinto.

| Retardo | Sondeo | Estado en punta | Cancelaciones bajo presión | Sondeos | Ventanas con éxito de todas las operaciones al retirar presión |
| --- | --- | ---: | ---: | ---: | ---: |
| 0 ms | Periódico | 24/24 | 18/24 | 258 | 4/4 |
| 0 ms | Rápido | 24/24 | 13/24 | 265 | 4/4 |
| 10 ms | Periódico | 18/24 | 6/24 | 211 | 0/4 |
| 10 ms | Rápido | 24/24 | 6/24 | 242 | 0/4 |

Con retardo, en **cada estrategia** la admisión selectiva atendió 0/12 cancelaciones bajo presión. Vapor rechazó las doce por cola ocupada. FIFO atendió 6/12 y el proxy rechazó las otras seis por mutación activa o solapada con el sondeo. Se consulta la cancelación de bajas ya aceptadas que conservan su estado. Las seis consultas de estado rechazadas en punta con la estrategia periódica también se debieron al proxy. Véanse las [causas de rechazo](issue-54-service-diagnostics.md).

Las 16 ventanas ofrecieron 3.520 peticiones sin llegadas perdidas. Con retardo, durante el único segundo de recuperación faltó al menos un éxito de cancelación en las cuatro ventanas periódicas y de estado en las cuatro rápidas. El CSV conserva las operaciones sin éxito en `recovery_missing` y deja vacío `recovery_all_ms`. Un cierre del proxy seguía abierto al terminar la ventana periódica con testigo y FIFO. La reapertura posterior, fuera de la ventana, se verificó antes de continuar. Este perfil breve no permite evaluar el límite de recuperación de dos segundos.

## Cómo se aísla el coste

El [laboratorio](../../server/recovery/link_delay.py) mantiene al escritor promovido y a ambos suscriptores en procesos PostgreSQL distintos. Un intermediario privado reenvía los bytes de una sola suscripción, primero en el laboratorio del testigo y después en el de comprobantes. Se programa la entrega desde la llegada de cada bloque con cola acotada en ambos sentidos. El control de 0 ms conserva el intermediario. El segundo perfil añade 5 ms por sentido. La planificación del sistema, el trabajo SQL y el número de intercambios pueden aumentar la duración observada.

1. Se alterna el orden de dos consultas `SELECT 1` al mismo escritor, por socket directo y por el intermediario. Se descartan diez por camino y se miden 100 por camino.
2. Se cronometran 100 transacciones directas que actualizan el cursor y el comprobante sin generar bajas adicionales. Se desconecta el registro elegido, se exige el bloqueo de la tarea, se cambia la ruta de su suscripción y se revalida el emisor y la historia antes de readmitir. Se repiten las 100 transacciones y se exige avance de los dos orígenes.
3. En cada ventana se mide también la escritura síncrona bajo carga y se concilian los resultados HTTP, los artículos y las bajas. Se restituye la ruta directa con las mismas comprobaciones antes de seguir con el resto del ensayo. El otro registro permanece conectado. Se conserva `remote_apply` con los dos registros obligatorios.
4. El [exportador](../../server/recovery/rearm_comparison.py) exige el perfil solicitado y todas las ventanas. Rechaza muestras incompletas, columnas ajenas, calibraciones contradictorias y tiempos inferiores al retardo inyectado en el camino afectado.

En el [CSV](issue-54-host-latency.csv), `direct` y `link` miden consultas, `baseline` y `paired` miden transacciones antes y después del cambio de ruta. Estas cuatro distribuciones se repiten en las cuatro filas del mismo laboratorio. Contarlas una sola vez. `writes` mide las transacciones propias de cada ventana desde el inicio de la ejecución hasta el retorno del commit. Incluye las dos actualizaciones y excluye la espera en la cola del ejecutor. Los tiempos se toman con reloj monotónico en el cliente y se expresan en milisegundos. Una consulta incluye el servidor y el cliente. No permite deducir la latencia unidireccional ni aislar el tiempo de commit.

## Reproducción local

Preparar el [entorno de recuperación](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/`, ejecutar en serie. Los dos perfiles funcionan sin configuración de red ni de los observadores.

```bash
set -eu
out=$(mktemp -d)
for ms in 0 10; do
  python3 recovery/ci_rehearsals.py selective-admission --link-ms "$ms" > "$out/$ms.log"
  python3 recovery/rearm_comparison.py --link-ms "$ms" < "$out/$ms.log" > "$out/$ms.csv"
done
awk 'FNR > 1 || NR == 1' "$out/0.csv" "$out/10.csv" > "$out/latencia.csv"
```

Para comparar estrategias con 120 consultas de estado en punta por ventana, repetir el cruce completo de la #54-BM por perfil. Mantener el orden de las cuatro series y el mismo retardo en las cuatro. Este paso es independiente del ensayo breve y queda fuera de la CI.

```bash
set -eu
out=$(mktemp -d)
for ms in 0 10; do
  for leg in 1 2 3 4; do
    python3 recovery/ci_rehearsals.py selective-admission --leg "$leg" --link-ms "$ms" > "$out/$ms-$leg.log"
  done
  cat "$out/$ms-"[1234].log | python3 recovery/rearm_comparison.py --crossed --link-ms "$ms" > "$out/$ms.csv"
done
```

## Medición pendiente en tres máquinas

El [observador](../../server/recovery/host_latency.py) se ejecuta en cada suscriptor hacia el escritor, en la dirección en que se inicia la conexión de replicación. Usar solo máquinas de ensayo autorizadas, con la misma red privada y clases de alojamiento que se pretendan evaluar. Verificar por inventario privado que escritor, testigo y comprobantes pertenecen a máquinas y dominios de fallo independientes. Direcciones distintas por sí solas no prueban esa separación.

- Requisito previo en el escritor desechable de PostgreSQL 18 con TLS y SCRAM. Debe estar identificado como `sl54bn_writer` en `cluster_name`, con base vacía `sl54bn_testing` y dos usuarios de ensayo `sl54bn_witness` y `sl54bn_receipts` sin acceso a datos, objetos de aplicación ni replicación. Solo necesitan conectarse y ejecutar las consultas constantes de la sonda. Usar el alias privado `writer.sl54bn.test` en el certificado y puerto 5432. Limitar la conexión a los dos clientes de ensayo.
- En cada registro, usar el mismo código y las [dependencias fijadas](../../server/recovery/requirements.txt). Configurar fuera de Git y de Actions el directorio privado `~/.sl54bn` con modo 0700. Dentro, `ca.crt` y `pgpass` deben ser archivos propios con modo 0600. Usar una única entrada de libpq específica del alias, puerto, base y usuario de ese registro. No reutilizar credenciales de otro entorno. Ejecutar sin variables `PG*`.
- La sonda requiere TLS con verificación completa, vinculación del canal y transacciones de solo lectura. Comprueba rol, base, clúster y direcciones distintas. Cada conexión tiene un límite de conexión de 5 s y cada sentencia uno de 2 s. Ante un fallo se descarta la serie, se registra el intento fallido en privado y se investiga antes de repetir. No contabilizar únicamente las ejecuciones satisfactorias para inferir disponibilidad.

Ejecutar el comando correspondiente en cada máquina desde `server/` únicamente cuando se cumplan esos requisitos.

```bash
# En el testigo
python3 recovery/host_latency.py --from-test-host witness > witness.json
# En el servidor de comprobantes
python3 recovery/host_latency.py --from-test-host receipts > receipts.json
```

Reunir únicamente los dos agregados de la misma ronda en un lugar privado. La combinación se ejecuta sin conexión.

```bash
cat witness.json receipts.json | python3 recovery/host_latency.py --combine > observaciones.csv
```

Cada ruta aporta cinco aperturas con autenticación y 500 consultas medidas, 100 por conexión tras diez de calentamiento. En las cinco aperturas p95 y p99 coinciden con el máximo. Conservar por separado las rondas en reposo, en punta y bajo presión, con el contexto de la carga en el registro privado. No añadir direcciones, secretos, instantes individuales ni identificadores al informe. La sonda no crea infraestructura, usuarios, datos ni suscripciones.

Antes de elegir política, repetir el cruce en infraestructura de ensayo independiente con replicación, medir ambas confirmaciones y comprobar estado en punta, cancelaciones por política, coste de sondeos y recuperación. Verificar también el bloqueo ante pérdida de cualquiera de los registros. La sonda de lectura sola no cubre esa prueba.

## Validación

- Pasaron 663 pruebas Python en el árbol de trabajo y en la copia preparada con las revisiones fijadas de #65 y #66. Las [19 pruebas nuevas](../../server/recovery/test_host_latency.py) cubren el retardo bidireccional, los perfiles, el observador y la validación de resultados. El ensayo breve habitual sin intermediario conservó las 86 marcas y los doce informes.
- Se ejecutaron los perfiles locales de 0 y 10 ms con PostgreSQL 18.6 y Vapor. Ambos pasaron 86 marcas ordenadas y doce informes. Se cotejaron las 16 ventanas, las causas de rechazo y las distribuciones del CSV con los informes originales y se reprodujo el archivo byte a byte. Se descartó un arranque preliminar por un error de indentación ya corregido.
- Se comprobó TLS y una consulta de solo lectura contra un PostgreSQL efímero de loopback, con certificado de ensayo y puerto temporal. El observador rechazó la coincidencia entre la dirección de origen y la de destino. Las pruebas de observaciones completas entre máquinas usan respuestas simuladas.
- Se ejecutó la compilación Swift de pruebas con el [aviso conocido de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571). Pasaron contrato, diseño, reparto de 21 y 29 ensayos, `actionlint`, sintaxis Bash y `git diff --check`.
- Quedan pendientes el cruce sostenido con retardo y las mediciones en máquinas independientes. No se ejecutó la suite general Swift ni la CI remota. Sin cambios en Railway ni contratación.
