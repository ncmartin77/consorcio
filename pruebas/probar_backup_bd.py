"""Prueba del respaldo PostgreSQL exclusivamente contra 127.0.0.1:54322.

Requiere el cliente PostgreSQL 17 (pg_dump y pg_restore) instalado. Genera el
dump por la ruta real, lo restaura en una base temporal vacía y la elimina al
terminar. Nunca imprime la URL ni contraseñas.
"""
import os
import subprocess
import sys
import time
import uuid
from urllib.parse import parse_qs, urlsplit

import psycopg2
from psycopg2 import sql

from entorno_prueba import preparar

app, db, cliente = preparar()
url = os.environ.get("DATABASE_URL", "")
partes = urlsplit(url)
if partes.hostname != "127.0.0.1" or partes.port != 54322:
    sys.exit("Esta prueba sólo se ejecuta contra 127.0.0.1:54322.")

import app as modulo_app

ok_total, fallas = 0, []
dump_path = None
base_destino = f"prueba_backup_{uuid.uuid4().hex[:12]}"
uid_no_admin = None


def chk(caso, esperado, real):
    global ok_total
    if esperado == real:
        ok_total += 1
        print(f"  OK  {caso}: {real}")
    else:
        fallas.append(caso)
        print(f"  MAL {caso}: esperado {esperado!r}, real {real!r}")


def contar(conn, tabla):
    with conn.cursor() as cur:
        cur.execute(sql.SQL("SELECT count(*) FROM public.{}").format(sql.Identifier(tabla)))
        return cur.fetchone()[0]


try:
    # El rol se vuelve a consultar desde la base en cada request.
    tag = f"PRUEBA_BACKUP_{uuid.uuid4().hex[:12]}"
    usuario = db.get_or_create_usuario(tag, f"{tag.lower()}@example.com", tag)
    uid_no_admin = usuario["id"]
    db._exec("UPDATE usuarios SET activo=TRUE, es_admin=FALSE WHERE id=%s", (uid_no_admin,))
    db._exec("INSERT INTO permisos_consorcio (usuario_id, consorcio_id) VALUES (%s, %s)",
             (uid_no_admin, db._cid()))
    cliente_no_admin = app.test_client()
    with cliente_no_admin.session_transaction() as sesion:
        sesion.update(usuario_id=uid_no_admin, usuario_email=usuario["email"], es_admin=True,
                       consorcio_id=db._cid())
    respuesta = cliente_no_admin.get("/backup-bd")
    chk("Usuario no administrador rechazado", 302, respuesta.status_code)

    respuesta = cliente.get("/backup-bd")
    chk("Pantalla sólo-admin disponible", 200, respuesta.status_code)
    chk("Pantalla exige confirmación", True, b'name="confirmar" value="si"' in respuesta.data)

    respuesta = cliente.post("/backup-bd/generar", data={"confirmar": "no"})
    chk("Sin confirmación no inicia respaldo", 302, respuesta.status_code)

    respuesta = cliente.post("/backup-bd/generar", data={"confirmar": "si"})
    chk("Confirmación inicia trabajo en segundo plano", 302, respuesta.status_code)
    job_id = parse_qs(urlsplit(respuesta.headers["Location"]).query)["job"][0]

    for _ in range(120):
        job = modulo_app._job_backup_bd(job_id)
        if job.get("estado") != "EN_PROCESO":
            break
        time.sleep(0.5)
    chk("pg_dump finaliza", "LISTO", job.get("estado"))
    dump_path = job.get("ruta")
    chk("Dump privado creado", True, bool(dump_path and dump_path.is_file()))

    respuesta = cliente.get(f"/backup-bd/descargar/{job_id}")
    chk("Administrador descarga el dump", 200, respuesta.status_code)
    respuesta_no_admin = cliente_no_admin.get(f"/backup-bd/descargar/{job_id}")
    chk("No administrador no descarga el dump", 302, respuesta_no_admin.status_code)
    # El cuerpo es el dump solicitado (puede contener datos de la propia base),
    # por eso se controla la interfaz HTTP y no el binario de datos.
    chk("Cabeceras de descarga no contienen contraseña", True,
        partes.password not in str(respuesta.headers))

    listado = subprocess.run(["pg_restore", "--list", str(dump_path)], check=False,
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, text=True)
    chk("pg_restore --list lee el dump", 0, listado.returncode)
    print(f"  --  pg_restore --list: {len(listado.stdout.splitlines())} entradas")

    # Se restaura en una base nueva sin tablas de la aplicación y se comparan
    # todas las tablas de public, no sólo una muestra.
    admin = psycopg2.connect(url)
    admin.autocommit = True
    with admin.cursor() as cur:
        cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(base_destino)))
    admin.close()
    base, host, puerto, usuario_pg, entorno_pg = modulo_app._conexion_pg_dump(url)
    destino_url = url.rsplit("/", 1)[0] + "/" + base_destino
    # Una base recién creada trae el schema public; el dump lo crea, por eso
    # se lo quita antes de restaurar la copia en una base realmente vacía.
    destino_preparar = psycopg2.connect(destino_url)
    destino_preparar.autocommit = True
    with destino_preparar.cursor() as cur:
        cur.execute("DROP SCHEMA public")
    destino_preparar.close()
    restaurar = subprocess.run([
        "pg_restore", "--exit-on-error", "--no-owner", "--no-acl",
        "--host", host, "--port", puerto, "--username", usuario_pg, "--dbname", base_destino,
        str(dump_path),
    ], env=entorno_pg, check=False, stdin=subprocess.DEVNULL,
       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    entorno_pg["PGPASSWORD"] = ""
    chk("pg_restore restaura en una base vacía", 0, restaurar.returncode)

    origen = db._fetchall("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")
    origen_conn = psycopg2.connect(url)
    destino = psycopg2.connect(destino_url)
    diferencias = []
    total_origen = 0
    for fila in origen:
        tabla = fila["tablename"]
        n_origen = contar(origen_conn, tabla)
        total_origen += n_origen
        n_destino = contar(destino, tabla)
        if n_origen != n_destino:
            diferencias.append(f"{tabla}: {n_origen}!={n_destino}")
    origen_conn.close()
    destino.close()
    chk("Conteos de todas las tablas public coinciden", [], diferencias)
    print(f"  --  Conteos comparados: {len(origen)} tablas, {total_origen} filas en origen")

    auditados = db._fetchone(
        "SELECT count(*) AS n FROM audit_log WHERE consorcio_id=%s AND tabla='backup_bd' "
        "AND accion='BACKUP_BD_SOLICITADO'", (db._cid(),)
    )["n"]
    chk("Solicitud queda auditada", True, auditados >= 1)
finally:
    if dump_path:
        dump_path.unlink(missing_ok=True)
    try:
        admin = psycopg2.connect(url)
        admin.autocommit = True
        with admin.cursor() as cur:
            cur.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(base_destino)))
        admin.close()
    except Exception:
        fallas.append("Limpieza de base temporal")
        print("  MAL Limpieza de base temporal: no se pudo eliminar la base creada por la prueba")
    if uid_no_admin:
        db._exec("DELETE FROM permisos_consorcio WHERE usuario_id=%s", (uid_no_admin,))
        db._exec("DELETE FROM usuarios WHERE id=%s", (uid_no_admin,))

print(f"\n{ok_total} OK, {len(fallas)} con falla" + (f": {fallas}" if fallas else ""))
if fallas:
    sys.exit(1)
