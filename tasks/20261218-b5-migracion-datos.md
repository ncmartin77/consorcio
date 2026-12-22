# B5 — migración de datos (fase 1)

## Decisiones confirmadas

- El coeficiente `GENERAL` de Edificio Brasil se normaliza de `100,001 %` a
  `100,000 %` en el mapeo y el dry-run. Se ajusta la unidad `1`, de `7,721 %`
  a `7,720 %` (-`0,001` punto porcentual): tiene el coeficiente más alto, por
  lo que el ajuste fijo tiene la menor incidencia relativa. El dato legado no
  se modifica.
- Las vigencias históricas de personas, coeficientes y deuda se conservan como
  inferidas: primer período con datos del consorcio, o `deuda_inicial_fecha`
  cuando exista.
- El fundamento jurídico de las tasas lo debe aplicar el administrador. La
  migración deja esa referencia como pendiente y no intenta suplirla.
- La bonificación de emisión que salda cuota de fondo (O2) queda fuera del
  libro y no se incluye en esta fase.
- No se escribe en `consorcios-plataforma-db-1` antes de informar que Goose
  registra la versión 5 aplicada el 2026-12-09 y que `consorcios` no tiene
  columnas `fondo_*`.
