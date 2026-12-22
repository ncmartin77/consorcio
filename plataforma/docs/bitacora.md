# Bitácora de la plataforma nueva (carril B)

Qué se hizo, qué se decidió y por qué, por fecha. Lo más nuevo va primero.

Documentos relacionados:
- `docs/decisiones-liquidaciones.md`: reglas de cálculo acordadas para la etapa 3.
- `PENDIENTES.md`: lo que quedó para después.
- `~/Descargas/resumen_sistema_consorcios_v0_1.md` (fuera del repo): diseño original v0.1.
- `plan-consorcio.html` (raíz de `~/consorcio`, sin versionar: está solo en esta PC): plan con los carriles A y B.

---

## 21/12/2026

### Fase 5 — intento autorizado de migración 00007 y carga B5

**Alcance:** sólo la migración `00007_libro_fondo.sql` sobre
`consorcios-plataforma-db-1` (puerto 55433) y, si aquélla resultaba correcta,
una única corrida del cargador aditivo para `28693516` / Perú 376. Brasil y las
migraciones de caja/facturas `00005`/`00006` quedaron fuera de alcance.

| Paso | Evidencia literal / resultado | Estado |
|---|---|---|
| Respaldo | `b140a5f04115fb95f7788df2f2dea6e550eab48066a80ead4b8c79464262056d  /home/20258944020/openclaw-wt/backups/consorcios-pre-fase5-20261221.sql` | CUMPLE |
| D — herramienta | `go version go1.24.13 linux/amd64`; `goose version: v3.24.1` (instalado fijado en `github.com/pressly/goose/v3/cmd/goose@v3.24.1`, fuera del módulo) | CUMPLE |
| E — fotografía previa | Goose: `0:true,1:true,2:true,3:true,4:true,5:true,6:true`; hash Brasil: `0ea537dc50592dc1b9221b458ceb3479`; Perú: 3 liquidaciones, 75 partidas, fondo `0.00:2026-09-01` | CUMPLE |
| F — aplicar sólo 00007 | `2026/12/21 16:39:03 goose run: failed to connect to \`user=consorcios_owner database=consorcios\`: 172.17.0.1:55433 (host.docker.internal): dial error: dial tcp 172.17.0.1:55433: connect: connection refused` | NO CUMPLE |
| G — cargador Perú y segunda corrida | No ejecutado: el paso F falló y la autorización prohíbe reintentar o continuar la carga. | NO EJECUTADO |
| H — verificación posterior | No ejecutado: no hubo migración ni carga que verificar. | NO EJECUTADO |

No se modificó `go.mod`. El fallo ocurrió al conectar Goose antes de iniciar una
transacción en PostgreSQL; por la regla del intento único no se reintentó.

---

## 18/12/2026

### Carril B: libro del fondo de reserva

**Qué se hizo**
- Migración `00007_libro_fondo.sql`: saldo inicial y fecha de corte por consorcio, sin
  cambios a las políticas RLS existentes.
- Endpoint de consulta del libro y cálculo puro, con saldo acumulado y filtros de fecha.
  Los aportes provienen de aplicaciones vigentes a partidas de fondo (pagos y créditos);
  los egresos, de gastos financiados con el fondo. Las anulaciones no cuentan.
- Pruebas unitarias del cálculo y una prueba HTTP con aportes, crédito, gastos, corte,
  anulaciones y aislamiento entre administraciones.

**Decisiones**
- «Otros ingresos» queda fuera hasta que exista una fuente de datos; no se inventó una
  tabla de movimientos.

### Carga aditiva B5 en la base compartida

- Antes de escribir se generó y verificó el respaldo completo externo
  `../backups/consorcios-pre-b5-20261218.sql` (285220 bytes).
- Goose tenía registrada la versión 5, pero faltaban las columnas del libro de
  fondo. Se aplicó únicamente su DDL equivalente e idempotente: las columnas
  `fondo_saldo_inicial`, `fondo_saldo_inicial_fecha` y su constraint de fecha.
- Se preservó la carga previa y, en una transacción, se agregaron sólo los
  movimientos B5 ausentes: 5 liquidaciones, 5 cálculos, 108 partidas, 6 pagos
  y 6 aplicaciones. No se insertaron ni modificaron maestros existentes.
- Conteos finales: 2 consorcios, 42 unidades, 47 personas, 68 vínculos, 42
  coeficientes, 29 gastos, 5 liquidaciones, 121 partidas, 6 pagos y 6
  aplicaciones. Los coeficientes `GENERAL` de Edificio Brasil suman 100.000000.
- Perú 376 quedó con saldo inicial de fondo `0.00` al `2026-09-01`; el libro no
  tiene movimientos en esta fase. O2 siguió fuera de la carga.

---

## 12/11/2026

### Carril B: etapa 3 en la base (liquidaciones y cuenta corriente)

**Qué se hizo**
- **Migración `00004_liquidaciones.sql`**, con 10 tablas nuevas y la misma protección que las anteriores (cada administración ve solo lo suyo, sin borrar: todo se anula):
  - parámetros del consorcio y tasas de mora, con vigencia;
  - gastos y cargos particulares;
  - liquidaciones, sus cálculos y las condonaciones;
  - partidas, pagos y aplicaciones.
- **Paquetes nuevos:**
  - `internal/liquidaciones`: carga de lo anterior y el ciclo completo de una liquidación;
  - `internal/cuentas`: cuenta corriente, pagos, imputación y saldo a favor.
- **Prueba `TestLiquidaciones`:** recorre todo por la API con importes calculados a mano:
  - prorrateo con mayor resto, línea de extraordinarios, gastos pagados con el fondo (no se cobran), bonificación;
  - deuda inicial sin interés, interés simple del 3 % al mes siguiente, imputación y saldo a favor;
  - reabrir y volver a emitir;
  - aislamiento entre administraciones.
- **Resultado:** todas las pruebas de la plataforma dan OK. La primera corrida encontró un error: al volver a emitir una liquidación reabierta, el ajuste a favor repetía su referencia. Quedó corregido.

**Decisiones**
- Varias reglas de detalle las fijé yo para poder avanzar. Están en "Reglas de implementación" de `docs/decisiones-liquidaciones.md`, para que el usuario las revise.

### Carril A: borrar comprobantes y archivos (v11.1)

**Qué se hizo**
- El usuario pidió que los comprobantes y los archivos de un consorcio eliminado se puedan borrar.
- Rama `feat/borrar-archivos`, sacada de `master` (v11.0) y subida a GitHub, sin merge.
- Qué cambia:
  - En Facturas hay un botón para quitar el comprobante.
  - Al reemplazar un comprobante o eliminar la factura, se borra el archivo.
  - Al eliminar un consorcio, se borran todos sus archivos.
- La prueba `probar_storage.py` pasó a 37 controles: OK en disco, en el S3 local y en `consorcio-tst`. Las 17 pruebas dan OK. También se probó en el navegador.
- **Deploy:** merge directo a `master` el mismo día. El usuario confirmó en Render la v11.1-1211 y el botón nuevo en Facturas.

**Decisiones**
- **Borrado definitivo, con confirmación**, en lugar de una papelera: es lo que pidió el usuario.
  - Consecuencia: si se revierte la operación en el Log de Movimientos, la factura vuelve a mostrar el comprobante, pero el archivo ya no existe y la app pide volver a adjuntarlo.
- **No se borra un archivo que otra factura todavía usa.**
- **Se corrigió el aviso al eliminar un consorcio.** Decía "Los datos NO se borran", pero siempre se borraron.

### Carril A: contraseña de producción y deploy de la v11.0

**Qué se hizo**
- **Contraseña de la base de producción:** la cambió el usuario en Supabase y en `DATABASE_URL` de Render. Antes revisé todo el historial de GitHub (el repo es público): no hay contraseñas reales, solo ejemplos (`<CLAVE>`, `CONTRASEÑA`). La rama `supabase-storage` de GitHub no tiene el commit con claves; ese está solo en la PC original.
- **`SECRET_KEY`:** el usuario confirmó que está en Render (la v9.8 no arranca sin ella).
- **Deploy:** merge directo (fast-forward) de `feat/storage-v10` a `master`: de la v9.7 a la **v11.0-1211**, 7 versiones (v9.8 seguridad, v10.0 a v10.4, v11.0 Storage). Después del deploy, Render responde normal: login 200, y sin sesión redirige al login.

- **Storage activado en producción:**
  - el usuario creó el bucket privado `comprobantes` y una clave S3 en el Supabase de producción;
  - cargó las cinco variables `STORAGE_S3_*` en Render;
  - adjuntó un comprobante y se pudo ver;
  - después de un deploy manual el comprobante **siguió ahí**: los archivos ya no se pierden con cada deploy.

**Decisiones**
- El bucket de producción se creó a mano, como privado, en lugar de dejar que lo cree la app: así se ve en el panel que no es público.
- El repo tiene además una rama `main` vieja (la de Google Drive) y es la rama por defecto de GitHub. Render despliega desde `master`. No se tocó.

### Carril A: archivos del sistema actual en Supabase Storage (v11.0)

**Qué se hizo**
- Rama nueva **`feat/storage-v10`**, sacada de la v10.4 (`feat/lineamientos-v10`) y subida a GitHub. No tiene merge a `master`, así que Render no cambia.
- Los comprobantes de facturas y los adjuntos de notificaciones ahora van a un bucket privado de Supabase Storage. Hasta ahora iban al disco del servidor, y en Render ese disco se borra con cada deploy.
- Sin las variables `STORAGE_S3_*`, la app sigue guardando en el disco como antes. Por eso hacer el merge no rompe nada aunque Render todavía no tenga las variables.
- Los archivos viejos que están en el disco se siguen viendo.
- Prueba nueva `probar_storage.py`, con 26 controles. Dio OK en disco, en el S3 local y en Supabase Storage de `consorcio-tst`.
- Las 17 pruebas del sistema actual dan OK.
- También se probó en el navegador: se adjuntó un PDF a una factura de Perú 376 y se pudo ver.

**Decisiones**
- **Se rehizo en lugar de arreglar la rama vieja `supabase-storage`** (v6.0): había quedado muy atrás. Se mantuvo su diseño:
  - la app sirve los archivos, el navegador nunca entra al bucket;
  - cada consorcio tiene su carpeta;
  - si un archivo no está en Storage, se busca en el disco.
- **Conexión S3 (`boto3`) en lugar de la API propia de Supabase:** se usan las mismas claves S3 que la plataforma nueva y se puede probar con el S3 local.
- **Bucket `comprobantes`, privado.** Se comprobó que no se puede bajar un archivo por URL sin clave.

**Un error mío al limpiar**
- Después de la prueba en el navegador borré la carpeta `28693516/` del bucket en `consorcio-tst`.
- Ahí también había un archivo de la prueba del 04/11 (v6.0), que se borró.
- Era del proyecto de prueba, no de producción. Desde ahora, la limpieza borra solo los archivos que crea cada prueba.

---

## 11/11/2026

### Pruebas del sistema actual (v10.1) en la base local

**Qué se hizo**
- **Carpeta aparte para la v10:** `~/consorcio-v10` (`git worktree`), así la carpeta de la plataforma no se toca.
- **`entorno_prueba.py`** acepta una base local además de `consorcio-tst`, y sigue rechazando producción (probado).
- **`pruebas/correr_en_docker.sh`:** corre las pruebas en Python 3.12 dentro de Docker, sin instalar nada en la PC.
- **La app v10.1 arrancó contra `consorcio_pruebas`:** la copia del 03/11 se puso al día sola (de 21 a 25 tablas). Se guardó la foto limpia `consorcio_pruebas_inicial`.
- **Corrida completa, de a una:**
  - ✅ v10 53/53, cobranzas 44/44, seguridad 24/24, facturas 14/14 y 16/16, planilla 15/15, fondo y estados sin fallas.
  - ✅ libre deuda, con un escenario preparado: liquidación de octubre cerrada y un pago.
  - ⚠️ 6 pruebas quedaron viejas por cambios de la v9.x. Ninguna falla es del código.
- **Página de error:** la prueba decía que un usuario no administrador veía el detalle técnico. Se verificó con un usuario no administrador real: **no lo ve**. La prueba está desactualizada desde la v9.8.
- **`probar_anular_pagos`** termina "sin errores" pero no anula nada: usa una ruta que la v9.0 movió a Cobranzas. La anulación sí está probada en `probar_cobranzas`.
- **Subido** a `feat/lineamientos-v10` como **v10.2** (solo pruebas y documentos; sin cambios en la app). No toca `master` ni Render.

### Las 6 pruebas viejas, actualizadas (v10.3)

**Qué se hizo**
- **`pruebas/escenario.py`:** cada prueba crea un **consorcio temporal** (2 UF al 50 %, expensa de $100.000, tasa 3 %), arma lo que necesita y lo borra al terminar. Las pruebas ya no dependen de los datos de la base.
- **Reescritas con la lógica actual:**
  - página de error, con un usuario no administrador real
  - anular pagos, por Cobranzas
  - libre deuda
  - fecha del sistema
  - interés al cerrar, que reemplaza al switch viejo
  - saldo a favor
- **Resultado:** 65 controles, todos OK.
- **Corrida completa:** las **16 pruebas** (no 17, como se dijo antes) dan OK contra la base local limpia, sin dejar restos.
- **Subido** como **v10.3** a `feat/lineamientos-v10`. Sin cambios en la app; no toca `master` ni Render.

### La app vieja corriendo en esta PC (v10.4)

- **`pruebas/servidor_local.py`** (rama `feat/lineamientos-v10`): levanta la app en `http://127.0.0.1:5000` contra `consorcio_pruebas`.
- **Ingreso de prueba `/__login_local`:** el login con Google no funciona en local. Esta ruta solo responde desde esta PC y sin proxy.
- **No es parte de la app:** Render nunca carga ese archivo.
- **Probado en el navegador:** se eligió Peru 376 y se abrió Liquidación, con la franja "MODO PRUEBAS".
- **Para usarla:** desde `~/consorcio-v10`, correr `pruebas/correr_en_docker.sh pruebas/servidor_local.py` y abrir `http://127.0.0.1:5000/__login_local`.

## 10/11/2026

### Base local para probar el sistema actual (v10.1)

**Por qué:** las pruebas del sistema actual (`pruebas/probar_*.py`) solo corren contra Supabase `consorcio-tst`, y desde la red del Senado no se llega a esa base. Varias pruebas de la v10 se cortaron por eso.

**Qué se hizo**
- **`scripts/restaurar_legado.sh` acepta `BASE=` y `DUENO=`:** restaura la copia cifrada en cualquier base local, con un usuario dueño que no es superusuario. Nunca toca `consorcios` (la base de la plataforma) ni Supabase.
- **Base `consorcio_pruebas` creada** en el Postgres local (`127.0.0.1:55433`), con la copia del 03/11: 21 tablas y las mismas filas que `legado`.
  - Usuario `consorcio_pruebas`: dueño de su base y de sus 21 tablas, sin superusuario, sin crear bases ni saltear RLS.
  - Desde ese usuario se ve su base, pero no las tablas de `legado` (permiso denegado).
  - Conexión probada por TCP, como lo haría la app Flask. La clave es `pruebas-local`, solo para desarrollo.

**Para volver a crearla** (borra y recrea solo `consorcio_pruebas`):
```
BASE=consorcio_pruebas DUENO=consorcio_pruebas scripts/restaurar_legado.sh ../backups/consorcio_20261103_1504/
```

**Falta para correr las pruebas de la v10.1 acá:** ver `PENDIENTES.md`, carril A.

### Volver a descargar y tomar la última versión como referencia

**Qué se hizo**
- **Copia local actualizada sin borrar nada.** Las claves (`.env`, `deploy/.env.supabase`), el backup cifrado, `plan-consorcio.html` y las ramas locales siguen donde estaban.
- **Trabajo sin subir del 06/11:** el motor y la bitácora se subieron a `feat/plataforma`.
- **`master` local actualizado a la v9.7:** en GitHub tenía 25 commits nuevos (del 06 al 08/11, de la 5.5 a la 9.7).
- **`master` traído a `feat/plataforma`:** sin conflictos y con las pruebas en verde.
- **La última versión no estaba en `master`:** es la **v10.1, en la rama `feat/lineamientos-v10`** (09/11), que todavía no se mergeó. Se descargó como rama local.
- **Revisión de reglas:** se leyeron el historial y el código de la v10.1 (`pg_db.py`: interés, tasas, cierre, clasificación de gastos y fondo) y se compararon con las decisiones del 06/11.

**Decisiones del usuario**
1. **Trabajar sobre la última versión disponible (v10.1).** Para la mora del mes, eso significa **sin mora del mes**, como el sistema actual desde la v9.0. Reemplaza la decisión del 06/11.
2. **Interés simple, sobre el capital:** se confirma. Coincide con el "interés sin capitalizar" de la v10.
3. **Reabrir una liquidación cerrada:** se permite si no tiene pagos, la siguiente no está cerrada y lo hace un administrador. Reemplaza "emitida = inmutable".

**Se adopta de la v10.1**
- tasa de mora con vigencia y fundamento, congelada al cerrar
- clasificación de gastos: naturaleza, habitualidad, financiación y respaldo
- extraordinarios a cobrar en una línea aparte
- los gastos pagados con el fondo no se cobran
- libro del fondo de reserva

**Cambios en el motor**
- Sin mora del mes.
- Línea `Extraordinaria`.
- La base del interés queda documentada como "capital impago a la fecha de cierre".
- 10 pruebas en verde.

**Para tener en cuenta**
- La memoria de la v10 avisa que, en la PC original, la rama `supabase-storage` tiene un commit (`6495413`) con `.env.local` y claves. **Esa rama no se sube ni se mergea.** El commit local de esta PC (`b231ea9`) no tiene claves, pero tampoco se sube.
- La v10.1 dejó pruebas para repetir antes de mergearla a `master`. Están en su `docs/memoria_sesion_claude.md` ("DONDE QUEDAMOS"); son del carril A.

---

## 06/11/2026

### Etapa 3: motor de expensas (sin base de datos todavía)

**Qué se hizo**
- Nuevo paquete `internal/expensas`, de código puro: recibe gastos, coeficientes, deudas, tasas y fechas, y devuelve los cargos de cada unidad. No toca la base ni HTTP, así cada regla se prueba con números exactos.
  - `motor.go`:
    - Prorrateo por grupo con redondeo por **mayor resto**.
    - Fondo de reserva y cargos particulares.
    - Interés **simple** sobre el capital vencido.
    - **Mora del mes** con fecha de cálculo fija.
    - Condonación.
    - Saldo anterior con signo (positivo es deuda, negativo es saldo a favor).
  - `imputacion.go`: reparte un pago **primero a intereses** y después al capital, siempre del más viejo al más nuevo. Lo que sobra queda **a favor**.
- 8 pruebas del motor (17 casos):
  - el ejemplo del documento v0.1 (1.000.000 con 15/20/25/40 %)
  - tercios con centavos
  - empates de redondeo
  - notas de crédito
  - varios grupos
  - interés simple contra compuesto (500 contra 530)
  - deuda inicial sin interés
  - mora antes y después del vencimiento
  - saldo a favor
  - imputación en orden y sobrante
  - errores de entrada, entre ellos coeficientes que suman 100,001 %

**Qué falta de la etapa 3:** guardar gastos, liquidaciones y cuenta corriente en la base; la API (borrador → calculada → aprobada → emitida); el snapshot; el PDF; y comparar contra el sistema actual. Ver `PENDIENTES.md`.

### Decisiones de liquidación (sección 11 del documento v0.1)

Se repasó cómo liquida hoy el sistema actual (`pg_db.py`) y la configuración real de la copia del 03/11:
- Perú 376: mora del 5 %, fondo de reserva de 150.000.
- Brasil: mora del 7 %, fondo de reserva de 85.000.
- En los dos, el vencimiento es el último día del mes.

**Decidido por el usuario:**
1. **Interés simple** sobre el capital, no compuesto como hoy.
2. **Mora del mes como hoy**, pero con la fecha de cálculo guardada en la liquidación.
3. **Imputación: primero intereses, después lo más viejo** (art. 903 CCyC).
4. **Saldo a favor** cuando alguien paga de más. Hoy el excedente se pierde.

**Propuestas aceptadas:**
- mes vencido
- prorrateo por grupo
- mayor resto
- tasa y vencimiento por consorcio con vigencia
- condonación y bonificación auditadas
- cuenta corriente como única fuente del saldo
- sin facturación electrónica en el MVP

El detalle está en `docs/decisiones-liquidaciones.md`.

**Consecuencia:** al comparar con el sistema actual, los números no van a coincidir donde haya intereses arrastrados, pagos de más o redondeo. Está previsto así. Cada diferencia tiene que explicarse con una decisión; si no se explica, es un error.

### Etapa 2: inmuebles y personas

**Qué se hizo**
- **Migración `00003`:**
  - Tablas: `unidades`, `personas`, `unidad_personas` (vínculos), `grupos_prorrateo` y `unidad_coeficientes`.
  - Todas con `administracion_id`, RLS forzado y claves foráneas compuestas: nada puede quedar asociado a otro consorcio ni a otra administración.
- **API** bajo `/api/v1/administraciones/{id}/`: unidades, personas, vínculos (vigentes a una fecha o historial), grupos y tablas de coeficientes.
- **`internal/platform/api`:** ayudante común que verifica permisos por rol, abre la transacción con RLS, registra la auditoría en la misma transacción y traduce los errores de la base (409, 404, 400).
- **Tipo `fecha.Fecha`:** las fechas viajan como `"2026-11-01"`.
- **Porcentajes:** con `decimal.Decimal`, nunca `float`.
- **Pruebas por HTTP:**
  - validaciones
  - historia de vínculos (Ana vende a Juan el 01/07)
  - vigencias de coeficientes
  - el rol consulta no puede escribir
  - **14 intentos de la administración B de leer o escribir datos de A**: todos dan 404

**Decisiones**
- **Personas separadas de los usuarios:** un propietario no necesita iniciar sesión. Las personas pertenecen a la administración, así que una persona puede tener unidades en varios consorcios.
- **Vínculos con fechas `[desde, hasta)`:** no se borran, se cierran. La base no permite dos vínculos iguales con fechas superpuestas.
- **Tablas de coeficientes:** una tabla nueva rige desde una fecha y cierra la anterior, que queda guardada. Tiene que sumar **exactamente 100 %**.
- **Sin DELETE en vínculos ni coeficientes:** la historia no se pierde.
- **Hallazgo:** en el sistema actual, el grupo GENERAL de Edificio Brasil suma **100,001 %**. Va a haber que ajustarlo al migrar (anotado en `PENDIENTES.md`).

### Pendientes y memoria

- `PENDIENTES.md`, con todo lo que quedó para después, de los carriles A y B (pedido del usuario).
- La memoria de Claude tiene el estado del proyecto y las restricciones de red de esta PC.

---

## 05/11/2026

### Etapa 1: sesiones, auditoría y alta de usuarios

**Qué se hizo**
- **Migración `00002`:**
  - `sesiones`: solo guarda el SHA-256 del token.
  - `auditoria`: de solo agregado. La aplicación inserta, pero no lee, no cambia ni borra.
- **Login y logout** en `/api/v1/sesion`, y `GET /api/v1/me`:
  - Contraseñas con Argon2id, con los parámetros que recomienda OWASP; mínimo 12 caracteres.
  - Cookie HttpOnly y SameSite=Lax; además `Secure` fuera del entorno local.
  - La sesión vence a las 12 h, o a las 2 h sin uso.
- **Protección contra pedidos desde otros sitios (CSRF):** los cambios exigen el encabezado `X-Requested-With`.
- **Límite de intentos:** 10 fallos por IP en 15 minutos. Un email inexistente tarda lo mismo en responder que uno registrado.
- **Alta de usuarios:** `make usuario`. La contraseña se pide sin mostrarla y nunca va como argumento.
- **Worker:** borra las sesiones vencidas.

**Decisiones**
- **Sin `middleware.RealIP`:** confiaría en `X-Forwarded-For` de cualquiera. Se agrega cuando haya un proxy confiable.
- **El MFA queda para después**, para avanzar con la etapa 2.

### Archivos en S3 (SeaweedFS local o Supabase Storage)

**Qué se hizo**
- **Paquete `internal/platform/archivos`:** subir, bajar, consultar y borrar por la API S3.
  - Toda clave queda bajo `adm/<administracion_id>/`.
  - Se rechazan rutas con `..`, `/` o caracteres raros.
- **Comandos:** `make up-supabase` y `make test-supabase`. Usan `deploy/.env.supabase`, que está fuera de git.
- **Probado contra Supabase Storage** (`consorcio-tst`, bucket privado `plataforma`).

**Decisiones**
- **aws-sdk-go-v2 en lugar de minio-go:** Supabase pone la API S3 en una ruta (`/storage/v1/s3`), y minio-go no lo soporta.
- **Sin checksums CRC:** se desactivaron porque Supabase no los acepta.

### Docker local y copia de los datos

**Qué se hizo**
- El esqueleto de `plataforma/` corre en Docker: Postgres 17, migraciones, API y worker.
- Arreglos del esqueleto para que arranque:
  - faltaba `go.sum`
  - la API pasó al puerto **18080**, porque el 8080 lo usa `glpi-chat-app`
  - el caché de módulos de Go no tenía permisos de escritura
  - había una prueba que mandaba dos sentencias en una sola llamada
- **Copia del sistema actual:** la copia cifrada del 03/11 se restauró en la base local `legado` con `scripts/restaurar_legado.sh`. Trajo 21 tablas. El dump se descifra directo dentro del contenedor y nunca queda sin cifrar en disco.
- **Rama `feat/plataforma`:** sale de `master`, sin mezclarse con los cambios de Flask. Está en GitHub.

**Decisiones**
- **Base local en lugar de Supabase:** la red del Senado bloquea el pooler de Supabase (puertos 5432 y 6543) y no se puede abrir. Supabase Storage sí funciona, porque va por HTTPS.
- **Render no se toca por ahora.**
- **Rama `feat/docker-flask`:** el trabajo de Docker para la app Flask quedó ahí, local y sin push. Es del carril A.

### Carril A (sistema actual): lo que quedó hecho

- **Rama `supabase-storage`:** quedó en la versión 6.0-0511, con el commit **solo local, sin push**. No va a Render por ahora.
- **`master` y Render:** no se tocaron.
