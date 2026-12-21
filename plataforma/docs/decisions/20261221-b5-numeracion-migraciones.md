# B5 — numeración de migraciones al integrar etapas posteriores

Fecha: 2026-12-21.

## Estado real comprobado

En la base compartida, Goose tiene aplicadas las versiones `00005` y `00006`:
corresponden respectivamente a `00005_proveedores_facturas_caja.sql` y
`00006_facturas_estado.sql` de la rama de caja/facturas. Allí ya existen las
tablas y columnas de esas migraciones.

Las columnas `consorcios.fondo_saldo_inicial` y
`consorcios.fondo_saldo_inicial_fecha` también existen en esa base, pero fueron
agregadas manualmente: no hay una versión de Goose del libro del fondo aplicada.

## Decisión de Norberto — opción 1

Se conservan `00005` y `00006` para caja/facturas. El libro del fondo se mueve,
mediante `git mv`, a `00007_libro_fondo.sql`.

La migración 7 es idempotente: agrega ambas columnas con `IF NOT EXISTS` y crea
el constraint de fecha sólo cuando su nombre aún no existe. Por eso puede correr
tanto en una instalación nueva, después de las migraciones 5 y 6, como en la
base que ya tiene las columnas del fondo agregadas manualmente.

No se modifica la base compartida ni se introducen en esta rama los archivos 5
y 6 de la rama caja/facturas. Al integrar ambas ramas, el orden completo queda
`00001` a `00007`, con la migración del libro como la última.

## Alcance operativo

Esta decisión corrige la documentación anterior, que afirmaba erróneamente que
el libro del fondo ya estaba registrado como versión 5. No requiere ni autoriza
una corrección retrospectiva de la base compartida: la idempotencia de la
migración 7 cubre su estado actual.
