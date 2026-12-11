"""
Entorno común de las pruebas: SOLO contra una base de PRUEBA.

- Lee `.env.local` (no versionado) y carga sus variables, salvo `ORIGEN_*` (producción).
- Acepta sólo una base LOCAL (host 127.0.0.1 / localhost / ::1), por ejemplo la
  `consorcio_pruebas` del Postgres de Docker de `plataforma/` (copia restaurada con
  `scripts/restaurar_legado.sh`).
- Aborta con cualquier host de Supabase o pooler remoto, y siempre si aparece alguno de los
  IDs de proyectos de producción conocidos.
- Lo mismo con el almacenamiento de archivos (STORAGE_S3_ENDPOINT, v11.0): sólo un S3 local;
  sin esa variable los archivos van al disco.
- Devuelve la app Flask, el módulo de datos y un cliente de pruebas con sesión de admin
  (no hace falta el login de Google).

Uso desde la raíz del repo (venv de Windows):
    C:\\Users\\Maria\\.venvs\\consorcio\\Scripts\\python.exe pruebas\\probar_libre_deuda.py
"""
import os
import sys
from urllib.parse import urlsplit

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROYECTOS_PRODUCCION = {"eboskmenitazzwfobwkiq", "eboskxnitazzwfobwkiq"}
CID = os.environ.get("PRUEBA_CID", "28693516")  # Edificio Perú 376


def _host_supabase_remoto(host: str) -> bool:
    """Incluye db.<proyecto>.supabase.co y los poolers *.supabase.com."""
    return host == "supabase.co" or host.endswith(".supabase.co") or host.endswith(".supabase.com")


def _es_destino_prohibido(url: str) -> bool:
    texto = (url or "").lower()
    if any(proyecto in texto for proyecto in PROYECTOS_PRODUCCION):
        return True
    try:
        host = (urlsplit(url).hostname or "").lower()
    except ValueError:
        return False
    return _host_supabase_remoto(host)


def _cargar_env():
    ruta = os.path.join(RAIZ, ".env.local")
    if os.path.exists(ruta):
        for linea in open(ruta, encoding="utf-8"):
            linea = linea.strip()
            if not linea or linea.startswith("#") or "=" not in linea:
                continue
            k, v = linea.split("=", 1)
            if not k.startswith("ORIGEN_"):
                os.environ[k] = v
    elif not os.environ.get("DATABASE_URL"):
        sys.exit("Falta .env.local (ver .env.local.ejemplo) o DATABASE_URL: las pruebas necesitan la base de PRUEBA.")
    url = os.environ.get("DATABASE_URL", "")
    if _es_destino_prohibido(url):
        sys.exit("DATABASE_URL apunta a Supabase o PRODUCCIÓN: no se corre nada.")
    try:
        host = (urlsplit(url).hostname or "").lower()
    except ValueError:
        host = ""
    if host not in ("127.0.0.1", "localhost", "::1"):
        sys.exit("DATABASE_URL no apunta a una base local de PRUEBA: no se corre nada.")
    # Archivos (v11.0): el almacenamiento también tiene que ser de prueba o local.
    s3 = os.environ.get("STORAGE_S3_ENDPOINT", "")
    if _es_destino_prohibido(s3):
        sys.exit("STORAGE_S3_ENDPOINT apunta a Supabase o PRODUCCIÓN: no se corre nada.")
    if s3:
        try:
            host_s3 = (urlsplit(s3).hostname or "").lower()
        except ValueError:
            host_s3 = ""
        if host_s3 not in ("127.0.0.1", "localhost", "::1"):
            sys.exit("STORAGE_S3_ENDPOINT no es un S3 local de PRUEBA: no se corre nada.")


def preparar(cid: str = CID):
    """Devuelve (app, db, cliente) con el consorcio `cid` activo y sesión de admin."""
    _cargar_env()
    sys.path.insert(0, RAIZ)
    os.chdir(RAIZ)
    from app import app
    import pg_db as db

    c = db.get_consorcio(cid)
    if not c:
        sys.exit(f"No existe el consorcio {cid} en la base de prueba.")
    db.set_active_consorcio(c["data_dir_abs"], c["db_path_abs"])
    admin = db.get_usuario(1)
    cliente = app.test_client()
    with cliente.session_transaction() as s:
        s.update(usuario_id=admin["id"], usuario_email=admin["email"], usuario_nombre="Pruebas",
                 es_admin=True, consorcio_id=cid)
    return app, db, cliente
