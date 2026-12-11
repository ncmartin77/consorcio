"""Verifica recuperación de estado de backup sin abrir conexión a PostgreSQL.

Un proceso escribe el JSON privado y termina; otro proceso independiente lo
consulta. Así se cubre el caso real de que el worker que inició el dump muera.
"""
import json
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path


RAIZ = Path(__file__).resolve().parents[1]
JOB_MUERTO = "estado_backup_pid_muerto_01"
JOB_LISTO = "estado_backup_listo_01"
JOB_PID_REUTILIZADO = "estado_backup_pid_reutilizado_01"
JOB_DUMP_FINALIZADO = "estado_backup_dump_finalizado_01"
JOB_TIMEOUT = "estado_backup_timeout_01"

_ESCRIBIR = r"""
import os
import sys
from pathlib import Path

import app

ruta_base = Path(sys.argv[1])
job_id = sys.argv[2]
estado = sys.argv[3]
artefacto = sys.argv[4]
pid = int(sys.argv[5]) if sys.argv[5] else os.getpid()
pid_identidad = sys.argv[6] or app._identidad_proceso(pid)
app._BACKUPS_BD_DIR = ruta_base
ruta_base.mkdir(mode=0o700, parents=True, exist_ok=True)
ruta = ruta_base / (job_id + ".dump")
if artefacto == "dump":
    ruta.write_bytes(b"dump de prueba")
elif artefacto == "part":
    ruta.with_suffix(".part").write_bytes(b"parcial de prueba")
app._guardar_job_backup_bd(job_id, {
    "estado": estado,
    "consorcio_id": "prueba",
    "archivo": ruta.name,
    "bytes": 0,
    "pid": pid,
    "pid_identidad": pid_identidad,
})
"""

_CONSULTAR = r"""
import json
import sys
from pathlib import Path

import app

app._BACKUPS_BD_DIR = Path(sys.argv[1])
job = app._job_backup_bd(sys.argv[2])
print(json.dumps({"estado": job.get("estado"), "bytes": job.get("bytes")}))
"""

_PROBAR_TIMEOUT = r"""
import json
import os
import subprocess
import sys
from pathlib import Path

import app

ruta_base = Path(sys.argv[1])
job_id = sys.argv[2]
app._BACKUPS_BD_DIR = ruta_base
ruta_base.mkdir(mode=0o700, parents=True, exist_ok=True)
ruta = ruta_base / (job_id + ".dump")
app._guardar_job_backup_bd(job_id, {
    "estado": "EN_PROCESO",
    "consorcio_id": "prueba",
    "archivo": ruta.name,
    "bytes": 0,
    "pid": os.getpid(),
    "pid_identidad": app._identidad_proceso(os.getpid()),
})
app._version_pg_dump = lambda: (17, "pg_dump de prueba")
app.subprocess.run = lambda *args, **kwargs: (_ for _ in ()).throw(
    subprocess.TimeoutExpired(args[0], kwargs["timeout"])
)
app._ejecutar_backup_bd(
    job_id,
    ("base_prueba", "127.0.0.1", "5432", "usuario", {"PGPASSWORD": "sentinela"}),
    ruta,
)
job = app._leer_job_backup_bd(job_id)
print(json.dumps({"estado": job.get("estado"), "part_existe": ruta.with_suffix(".part").exists()}))
"""


def _entorno_sin_base():
    """La prueba no necesita ni permite una URL de base de datos."""
    entorno = os.environ.copy()
    entorno.pop("DATABASE_URL", None)
    return entorno


def _correr(codigo, *argumentos):
    return subprocess.run(
        [sys.executable, "-c", codigo, *map(str, argumentos)],
        cwd=RAIZ,
        env=_entorno_sin_base(),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )


def _afirmar(etiqueta, condicion):
    if not condicion:
        raise AssertionError(etiqueta)
    print(f"OK  {etiqueta}")


with tempfile.TemporaryDirectory(prefix="consorcio-estado-backup-", dir="/tmp") as temporal:
    carpeta = Path(temporal)

    escritor = _correr(_ESCRIBIR, carpeta, JOB_MUERTO, "EN_PROCESO", "part", "", "")
    _afirmar("escritor de estado termina", escritor.returncode == 0)
    lector = _correr(_CONSULTAR, carpeta, JOB_MUERTO)
    _afirmar("lector de otro proceso termina", lector.returncode == 0)
    resultado = json.loads(lector.stdout)
    ruta_estado = carpeta / f"{JOB_MUERTO}.json"
    estado_disco = json.loads(ruta_estado.read_text(encoding="utf-8"))
    _afirmar("PID muerto pasa a ERROR desde otro proceso", resultado["estado"] == "ERROR")
    _afirmar("estado ERROR queda persistido", estado_disco["estado"] == "ERROR")
    _afirmar("se elimina el .part del trabajo interrumpido",
              not (carpeta / f"{JOB_MUERTO}.part").exists())
    _afirmar("JSON privado mantiene modo 0600", stat.S_IMODE(ruta_estado.stat().st_mode) == 0o600)

    # El PID del proceso de prueba sigue vivo, pero su identidad guardada es
    # distinta: simula la reutilización de PID tras la caída de un worker.
    escritor_reutilizado = _correr(
        _ESCRIBIR, carpeta, JOB_PID_REUTILIZADO, "EN_PROCESO", "part",
        os.getpid(), "identidad-distinta",
    )
    _afirmar("escritor de PID reutilizado termina", escritor_reutilizado.returncode == 0)
    lector_reutilizado = _correr(_CONSULTAR, carpeta, JOB_PID_REUTILIZADO)
    _afirmar("lector de PID reutilizado termina", lector_reutilizado.returncode == 0)
    resultado_reutilizado = json.loads(lector_reutilizado.stdout)
    _afirmar("PID reutilizado con identidad distinta pasa a ERROR",
              resultado_reutilizado["estado"] == "ERROR")
    _afirmar("PID reutilizado elimina su .part",
              not (carpeta / f"{JOB_PID_REUTILIZADO}.part").exists())

    timeout = _correr(_PROBAR_TIMEOUT, carpeta, JOB_TIMEOUT)
    _afirmar("simulación de timeout termina", timeout.returncode == 0)
    resultado_timeout = json.loads(timeout.stdout)
    _afirmar("timeout de pg_dump pasa a ERROR", resultado_timeout["estado"] == "ERROR")
    _afirmar("timeout de pg_dump elimina el .part", not resultado_timeout["part_existe"])

    escritor_finalizado = _correr(
        _ESCRIBIR, carpeta, JOB_DUMP_FINALIZADO, "EN_PROCESO", "dump", "", "",
    )
    _afirmar("escritor de dump finalizado termina", escritor_finalizado.returncode == 0)
    lector_finalizado = _correr(_CONSULTAR, carpeta, JOB_DUMP_FINALIZADO)
    _afirmar("lector de dump finalizado termina", lector_finalizado.returncode == 0)
    resultado_finalizado = json.loads(lector_finalizado.stdout)
    estado_finalizado = json.loads((carpeta / f"{JOB_DUMP_FINALIZADO}.json").read_text(encoding="utf-8"))
    _afirmar("dump terminado con JSON viejo pasa a LISTO", resultado_finalizado["estado"] == "LISTO")
    _afirmar("dump terminado conserva el archivo", (carpeta / f"{JOB_DUMP_FINALIZADO}.dump").is_file())
    _afirmar("LISTO recuperado queda persistido", estado_finalizado["estado"] == "LISTO")

    escritor_listo = _correr(_ESCRIBIR, carpeta, JOB_LISTO, "LISTO", "dump", "", "")
    _afirmar("escritor de estado LISTO termina", escritor_listo.returncode == 0)
    lector_listo = _correr(_CONSULTAR, carpeta, JOB_LISTO)
    _afirmar("lector de LISTO termina", lector_listo.returncode == 0)
    resultado_listo = json.loads(lector_listo.stdout)
    _afirmar("dump ya LISTO no se altera", resultado_listo["estado"] == "LISTO")
    _afirmar("dump LISTO se conserva", (carpeta / f"{JOB_LISTO}.dump").is_file())

print("22 OK, 0 con falla")
