# Smart List · Pérdida del servidor y custodia de copias · #54-G

25 de diciembre de 2026 · Ensayo local con datos ficticios. El procedimiento operativo queda pendiente de validar en el alojamiento elegido. No hay tareas programadas, copias de usuarios, claves permanentes ni cambios de infraestructura.

## Resultado reproducible

Seguir la [preparación del laboratorio](../../server/recovery/README.md) y ejecutar desde `server/` con las dependencias activadas.

```bash
python3 recovery/check_archive_tests.py
./recovery/rehearse.sh
./recovery/rehearse.sh --loss
```

En macOS arm64 con Swift 6.4.4, Python 3.14 y PostgreSQL 18.7 pasaron las 15 pruebas de archivos y custodia y ambos ensayos. La suite ordinaria informó de 213 pruebas en 14 suites con dos omisiones optativas. Cada ensayo ejecutó una vez el caso Swift de origen. El caso nuevo midió 2 segundos entre la orden de parada inmediata y la comprobación del destino aislado, con tres cuentas y nueve productos iniciales. La medición excluye detección, acceso a las claves, provisión de equipos, decisiones humanas y reapertura. El tiempo de recuperación operativo y la pérdida admisible de datos siguen sin fijarse.

| Incidente simulado | Evidencia exigida |
| --- | --- |
| Se pierde el servidor tras aceptar una baja | Desaparecen directorio de datos, contraseña, clave activa, historial y copias de trabajo. No se realiza exportación final. El suscriptor conserva la posición 1 frente a la posición 0 de la copia. |
| Se pierde además el primer depósito | La segunda copia se autentica y se restaura con una clave recuperada y credenciales nuevas. |
| Falta uno de los dos elementos de custodia o se altera | No aparece una clave recuperada. La prueba también rechaza sobrescribir una clave existente. |
| El testigo se desconecta | Una actualización de control del registro queda esperando confirmación en PostgreSQL. Se reanuda al reconectar. |
| Cambia la identidad del testigo, falta una posición o solo queda el historial inicial válido | Se rechazan esas entradas antes de crear la base de destino. |
| Falla una escritura en el segundo depósito | No avanza el recibo de copia completa. El control local detecta también corrupción, ausencia y 25 horas sin copia nueva. |
| Una versión alcanza 14 días | Se retiran la instantánea y su historial de ambos directorios. La versión reciente sigue accesible. |
| La restauración termina | El purgador real elimina la cuenta pendiente y la aceptada después. Solo quedan la cuenta de control, su sesión, autorización de Apple, pertenencia, grupo y tres productos. No se sirve tráfico. |

El caso Swift termina al recibir la aceptación, antes del segundo trabajador. El marco de pruebas revierte sus migraciones antes de que el script retire el origen. La prueba cubre la falta de exportación final. No reproduce un corte eléctrico dentro de la transacción ni una interrupción de red durante la respuesta.

## Separación propuesta por entorno

Mantener inventarios, claves, cuentas de servicio, controles y destinos distintos para producción y Sandbox. Registrar responsable y suplente de cada función antes de incorporar datos reales.

| Función | Acceso necesario | Límite |
| --- | --- | --- |
| Productor de la copia | Leer la instantánea consistente y cifrar con la clave activa del entorno | Sin capacidad de borrar versiones remotas ni administrar la custodia |
| Dos depósitos | Recibir objetos cifrados con nombre único y política de caducidad verificable | Dominios de fallo y credenciales independientes del servidor y entre sí. Probar pérdida de la cuenta del proveedor principal. |
| Custodia del sobre | Conservar la clave de datos envuelta, versión y referencia al entorno | Sin clave de envoltura ni permiso de descifrado por sí sola |
| Custodia de la clave de envoltura | Autorizar la apertura en un gestor de claves externo recuperable y auditado | Sin acceso ordinario a los depósitos. Verificar acceso alternativo si se pierde el equipo o la cuenta principal. |
| Testigo de bajas | Recibir el contador transaccional y las bajas mínimas, conservar continuidad y origen | Proteger contra escritura ajena y retroceso, cifrar en tránsito y en reposo, limitar acceso a UUID y fecha |
| Control externo | Vigilar recibos, caducidad y disponibilidad del testigo fuera del servidor | Sin claves de datos. Alertar aunque no arranque el trabajo. |

En local todos comparten equipo, usuario y árbol temporal. El sobre usa AES Key Wrap y una clave de envoltura efímera. Los archivos usan AES-256-GCM. La separación de personas, permisos, regiones, inmutabilidad y borrado en el proveedor se deben demostrar aparte. El testigo es otra base de datos local con datos sintéticos legibles por el usuario del ensayo. Los directorios privados, la identidad de la instancia y su hora de arranque solo sirven en este ensayo de ejecución continua.

## Operación que debe validarse antes de desplegar

- Generar un juego de claves por entorno y versión. Verificar la apertura con ambos custodios en un destino vacío. Al rotar, comprobar la nueva envoltura y la lectura de la versión más antigua aún válida antes de retirar la anterior. Conservar las claves necesarias hasta comprobar la desaparición de las versiones dependientes. Ante exposición, bloquear accesos, investigar alcance y renovar las claves afectadas. Reenvolver por sí solo no resuelve la exposición de una clave de datos.
- Programar copia diaria y verificación de lectura en ambos depósitos. Avanzar el recibo externo solo si ambos confirman. Comprobar cada hora el historial e independientemente la continuidad del testigo. Alertar de inmediato ante errores, desfase o pérdida de confirmación, y por ausencia a las 25 horas de la copia o dos horas del último control horario. Validar entrega, suplencia y escalado con el servidor apagado.
- Aplicar 14 días a las versiones del laboratorio. El historial puede contener bajas anteriores a la copia. Contabilizar su antigüedad desde la aceptación y verificar el máximo acordado de 30 días en versiones, réplicas, copias del testigo, registros y WAL. Verificar eliminación incluso con el productor caído. Si se pierde cobertura, invalidar las copias afectadas.
- Evaluar permisos de replicación, latencia, desconexiones, acumulación de WAL, límites de disco y escrituras con resultado incierto. El modo síncrono del ensayo afecta al clúster de origen y puede bloquear otras escrituras. No degradar a confirmación asíncrona sin una garantía equivalente para cada baja. Verificar primero que todas las rutas de aceptación quedan cubiertas. Un contador dentro de una copia antigua no acredita la última aceptación.
- Repetir el ensayo con datos sintéticos representativos en el alojamiento candidato, tras rotaciones y cambios de esquema, y de forma periódica. Medir tiempos de provisión, recuperación y conciliación. Documentar la antigüedad máxima de los datos recuperados por tipo de operación.

## Respuesta a una pérdida real

1. Aislar el destino. Impedir que el origen reaparezca como escritor. Mantener detenidos trabajos, notificaciones y tráfico. Usar material de acceso nuevo y comprobar por separado las claves de aplicación y de Apple.
2. Obtener por vías independientes la versión aprobada, el origen, el entorno, el historial y la evidencia del último cambio aceptado. Verificar continuidad del testigo y ausencia de degradaciones. Si se pierden origen y testigo, si el último corte es incierto o si falta una clave, **mantener el bloqueo**. No inferir el corte a partir de la propia copia.
3. Recuperar la clave bajo custodia, autenticar archivos y comprobar retención, esquema y cobertura. Restaurar en una base vacía compatible. Reaplicar bajas pendientes y posteriores antes de iniciar la aplicación. Mantener el destino aislado ante cualquier error.
4. Seguir el [procedimiento de conciliación](issue-54-backend-recovery.md#procedimiento-pendiente-antes-de-habilitar-tráfico) para sesiones, revocaciones, compras, trabajos y cambios compartidos. Verificar la ruta de migración que corresponda a la versión realmente recuperada. El laboratorio parte del esquema actual de pruebas.
5. Registrar solo entorno, versión, tiempos, recuentos, resultado y autorizaciones. Retirar material temporal, renovar accesos y comprobar que el nuevo origen ya dispone de copias y de cobertura de bajas. Reabrir únicamente tras decisión explícita.
