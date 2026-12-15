"""Prueba aislada de la retención de backups, sin conexión a PostgreSQL."""
import os
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]

# No se importa .env.local ni se entrega DATABASE_URL a app.
os.environ.pop("DATABASE_URL", None)
sys.path.insert(0, str(RAIZ))
import app


def afirmar(etiqueta, condicion):
    if not condicion:
        raise AssertionError(etiqueta)
    print(f"OK  {etiqueta}")


def guardar(job_id, estado, nombre, **extras):
    job = {
        "estado": estado,
        "consorcio_id": "prueba",
        "archivo": nombre,
        "bytes": 7,
        **extras,
    }
    app._guardar_job_backup_bd(job_id, job)


with tempfile.TemporaryDirectory(prefix="consorcio-retencion-backup-", dir="/tmp") as temporal:
    carpeta = Path(temporal)
    app._BACKUPS_BD_DIR = carpeta
    ahora = 2_000_000_000

    # La vista real no requiere base: se sustituye sólo el control de
    # administrador dentro de esta prueba aislada.
    require_admin_original = app._require_admin
    app._require_admin = lambda: None
    try:
        # El contexto invoca la vista real sin los before_request que autentican
        # contra PostgreSQL; no se abre ninguna conexión.
        descargado = "retencion_descarga_001"
        archivo_descargado = "descarga.dump"
        contenido_descargado = b"prueba"
        (carpeta / archivo_descargado).write_bytes(contenido_descargado)
        guardar(descargado, "LISTO", archivo_descargado, listo_en=ahora)
        with app.app.test_request_context(f"/backup-bd/descargar/{descargado}"):
            app.session["consorcio_id"] = "prueba"
            respuesta = app.descargar_backup_bd(descargado)
            afirmar(f"descarga autorizada responde correctamente ({respuesta.status_code})",
                    respuesta.status_code == 200)
            afirmar("descarga conserva Cache-Control no-store",
                    respuesta.headers.get("Cache-Control") == "no-store")
            afirmar("descarga completa entrega el dump", b"".join(respuesta.response) == contenido_descargado)
            respuesta.close()
        afirmar("descarga exitosa elimina el dump", not (carpeta / archivo_descargado).exists())
        afirmar("descarga exitosa elimina su JSON", not (carpeta / f"{descargado}.json").exists())

        cierre_temprano = "retencion_cierre_temprano_001"
        archivo_cierre_temprano = "cierre_temprano.dump"
        (carpeta / archivo_cierre_temprano).write_bytes(b"prueba")
        guardar(cierre_temprano, "LISTO", archivo_cierre_temprano, listo_en=ahora)
        with app.app.test_request_context(f"/backup-bd/descargar/{cierre_temprano}"):
            app.session["consorcio_id"] = "prueba"
            respuesta = app.descargar_backup_bd(cierre_temprano)
            respuesta.close()
        afirmar("cierre sin consumir conserva el dump", (carpeta / archivo_cierre_temprano).exists())
        afirmar("cierre sin consumir conserva su JSON", (carpeta / f"{cierre_temprano}.json").exists())

        abortado = "retencion_descarga_abortada_001"
        archivo_abortado = "descarga_abortada.dump"
        (carpeta / archivo_abortado).write_bytes(b"x" * 20_000)
        guardar(abortado, "LISTO", archivo_abortado, listo_en=ahora)
        with app.app.test_request_context(f"/backup-bd/descargar/{abortado}"):
            app.session["consorcio_id"] = "prueba"
            respuesta = app.descargar_backup_bd(abortado)
            siguiente = iter(respuesta.response)
            next(siguiente)
            respuesta.close()
        afirmar("descarga abortada conserva el dump", (carpeta / archivo_abortado).exists())
        afirmar("descarga abortada conserva su JSON", (carpeta / f"{abortado}.json").exists())

        parcial = "retencion_rango_0001"
        archivo_parcial = "rango.dump"
        contenido_parcial = b"x" * 100_000
        (carpeta / archivo_parcial).write_bytes(contenido_parcial)
        guardar(parcial, "LISTO", archivo_parcial, listo_en=ahora)
        with app.app.test_request_context(
                f"/backup-bd/descargar/{parcial}", headers={"Range": "bytes=0-99"}):
            app.session["consorcio_id"] = "prueba"
            respuesta = app.descargar_backup_bd(parcial)
            afirmar("Range responde 206", respuesta.status_code == 206)
            afirmar("Range entrega sólo el tramo pedido", b"".join(respuesta.response) == contenido_parcial[:100])
            respuesta.close()
        afirmar("Range no elimina el dump", (carpeta / archivo_parcial).exists())
        afirmar("Range no elimina su JSON", (carpeta / f"{parcial}.json").exists())

        head = "retencion_head_00001"
        archivo_head = "head.dump"
        (carpeta / archivo_head).write_bytes(b"head")
        guardar(head, "LISTO", archivo_head, listo_en=ahora)
        with app.app.test_request_context(f"/backup-bd/descargar/{head}", method="HEAD"):
            app.session["consorcio_id"] = "prueba"
            respuesta = app.descargar_backup_bd(head)
            afirmar("HEAD responde correctamente (200)", respuesta.status_code == 200)
            respuesta.close()
        afirmar("HEAD no elimina el dump", (carpeta / archivo_head).exists())
        afirmar("HEAD no elimina su JSON", (carpeta / f"{head}.json").exists())

        no_modificado = "retencion_304_000001"
        archivo_no_modificado = "no_modificado.dump"
        (carpeta / archivo_no_modificado).write_bytes(b"etag")
        guardar(no_modificado, "LISTO", archivo_no_modificado, listo_en=ahora)
        with app.app.test_request_context(f"/backup-bd/descargar/{no_modificado}"):
            app.session["consorcio_id"] = "prueba"
            respuesta = app.descargar_backup_bd(no_modificado)
            etag = respuesta.headers.get("ETag")
            respuesta.close()
        afirmar("descarga condicional incluye ETag", bool(etag))
        with app.app.test_request_context(
                f"/backup-bd/descargar/{no_modificado}", headers={"If-None-Match": etag}):
            app.session["consorcio_id"] = "prueba"
            respuesta = app.descargar_backup_bd(no_modificado)
            afirmar("If-None-Match responde 304", respuesta.status_code == 304)
            respuesta.close()
        afirmar("304 no elimina el dump", (carpeta / archivo_no_modificado).exists())
        afirmar("304 no elimina su JSON", (carpeta / f"{no_modificado}.json").exists())
    finally:
        app._require_admin = require_admin_original

    vencido = "retencion_vencido_001"
    archivo_vencido = "vencido.dump"
    (carpeta / archivo_vencido).write_bytes(b"prueba")
    guardar(vencido, "LISTO", archivo_vencido,
            listo_en=ahora - app._RETENCION_BACKUP_BD_SEGUNDOS)
    app._limpiar_backups_bd(ahora=ahora)
    afirmar("24 horas elimina el dump LISTO", not (carpeta / archivo_vencido).exists())
    afirmar("24 horas elimina el JSON LISTO", not (carpeta / f"{vencido}.json").exists())

    en_curso = "retencion_en_curso_01"
    archivo_curso = "en_curso.dump"
    (carpeta / archivo_curso).write_bytes(b"prueba")
    (carpeta / "en_curso.part").write_bytes(b"prueba")
    guardar(en_curso, "EN_PROCESO", archivo_curso,
            pid=os.getpid(), pid_identidad=app._identidad_proceso(os.getpid()))

    error = "retencion_error_0001"
    archivo_error = "error.dump"
    (carpeta / archivo_error).write_bytes(b"prueba")
    guardar(error, "ERROR", archivo_error)
    (carpeta / "huerfano.dump").write_bytes(b"prueba")
    (carpeta / "huerfano.part").write_bytes(b"prueba")
    app._limpiar_backups_bd(ahora=ahora)

    afirmar("no borra dump EN_PROCESO", (carpeta / archivo_curso).exists())
    afirmar("no borra .part EN_PROCESO", (carpeta / "en_curso.part").exists())
    afirmar("estado ERROR elimina dump", not (carpeta / archivo_error).exists())
    afirmar("estado ERROR elimina JSON", not (carpeta / f"{error}.json").exists())
    afirmar("dump sin JSON asociado se elimina", not (carpeta / "huerfano.dump").exists())
    afirmar(".part sin trabajo en curso se elimina", not (carpeta / "huerfano.part").exists())

plantilla = (RAIZ / "templates" / "backup_bd.html").read_text(encoding="utf-8").lower()
afirmar("aviso indica todos los consorcios", "todos los consorcios" in plantilla)
afirmar("aviso indica datos personales", "datos personales" in plantilla)
afirmar("aviso indica retención de 24 horas", "24 horas" in plantilla)

print("31 OK, 0 con falla")
