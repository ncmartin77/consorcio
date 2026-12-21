# B5 — numeración de migraciones al integrar etapas posteriores

Fecha: 2026-12-21.

## Hecho

La rama del libro del fondo ya contiene `00005_libro_fondo.sql`. La rama de
proveedores, facturas y caja parte de `00004` y también asignó `00005` a
`00005_proveedores_facturas_caja.sql`, seguido de
`00006_facturas_estado.sql`.

`00005_libro_fondo.sql` ya fue registrado como aplicado en la base compartida;
por eso B5 no lo renombra, lo reescribe ni intenta corregir esa base.

## Decisión de integración

Se preserva `00005_libro_fondo.sql` con su contenido e identidad actuales. Al
integrar la otra rama, el cambio mínimo es renumerar **en esa rama, antes de
aplicarla**:

| Archivo actual | Archivo de integración |
| --- | --- |
| `00005_proveedores_facturas_caja.sql` | `00006_proveedores_facturas_caja.sql` |
| `00006_facturas_estado.sql` | `00007_facturas_estado.sql` |

No se edita ni se renombra una migración que haya quedado aplicada en la base
compartida. La inconsistencia histórica de dicha base (Goose registra la 5 y
faltan columnas `fondo_*`) se mantiene fuera de esta carga: requiere una
migración correctiva nueva y una ventana de operación separada, no una
renumeración retrospectiva.
