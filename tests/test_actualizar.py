"""Actualizar desde la app: elige bien la versión, comprueba lo que baja y no toca nada del usuario."""
import hashlib
import http.server
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from analytics import actualizar as act  # noqa: E402

DEL_USUARIO = {"web/data/matches.json": "[1]", "web/data/cuaderno.json": "{}", "web/dataset/labels.json": "{}", "uploads/José 1.mp4": "vídeo",
               "output/p1/meta.json": "{}", "models/detector.pt": "pesos", "copias/2026-12-27.zip": "copia", ".venv/listo": "1"}


def crea(raiz: Path, archivos: dict) -> None:
    for f, t in archivos.items():
        (raiz / f).parent.mkdir(parents=True, exist_ok=True); (raiz / f).write_text(t, encoding="utf-8")


def instalada(raiz: Path) -> None:
    crea(raiz, {"VERSION": "0.12.0-win.4\n", "serve.py": "viejo", "Pizarra.exe": "exe viejo", "analytics/retirado.py": "viejo",
                "notas del entrenador.txt": "mías", ".archivos.json": json.dumps(["VERSION", "serve.py", "analytics/retirado.py", "web/data/matches.json"]), **DEL_USUARIO})


def pendiente(raiz: Path, version="0.12.0-win.5", **mas) -> None:
    crea(raiz / ".actualizacion/nueva/Pizarra", {"VERSION": version + "\n", "serve.py": "nuevo", "Pizarra.exe": "exe nuevo", "analytics/estrena.py": "nuevo",
                                                 "web/data/matches.json": "[]", **mas})
    crea(raiz, {".actualizacion/lista.json": json.dumps(dict(version="0.12.0-win.5", desde="0.12.0-win.4"))})


def foto(raiz: Path) -> dict:
    return {p.relative_to(raiz).as_posix(): p.read_text(encoding="utf-8") for p in raiz.rglob("*")
            if p.is_file() and not p.relative_to(raiz).as_posix().startswith((".actualizacion", "output/actualizacion"))}


def test_orden_de_versiones():
    v = ["0.9.3", "0.11.0", "0.12.0-win.3", "0.12.0-win.4", "0.12.0-win.10", "0.12.0", "v0.12.1", "1.0.0"]
    assert sorted(v, key=act.orden) == v
    try:
        act.orden("última"); raise SystemExit("aceptó una versión que no lo es")
    except ValueError:
        pass


def test_aplicar_solo_cambia_el_programa():
    with tempfile.TemporaryDirectory() as t:
        r = Path(t) / "José Coach" / "Pizarra"; instalada(r); pendiente(r)
        assert act.aplicar(r)
        f = foto(r)
        assert {k: f[k] for k in DEL_USUARIO} == DEL_USUARIO
        assert f["serve.py"] == "nuevo" and f["Pizarra.exe"] == "exe nuevo" and f["analytics/estrena.py"] == "nuevo" and f["VERSION"].strip() == "0.12.0-win.5"
        assert "analytics/retirado.py" not in f and f["notas del entrenador.txt"] == "mías"      # lo que no puso Pizarra, tampoco se borra
        assert json.loads((r / "output/actualizacion.json").read_text()) == dict(ok=True, version="0.12.0-win.5", desde="0.12.0-win.4")
        assert not (r / ".actualizacion").exists()


def test_si_falla_a_medias_vuelve_la_anterior():
    with tempfile.TemporaryDirectory() as t:
        r = Path(t); instalada(r); antes = foto(r); pendiente(r)
        bueno, veces = act._poner, []

        def poner(o, d, a):
            veces.append(d)
            if len(veces) == 3:
                raise OSError(28, "No space left on device")
            bueno(o, d, a)
        act._poner = poner
        try:
            assert not act.aplicar(r)
        finally:
            act._poner = bueno
        assert foto(r) == antes
        assert not (r / ".actualizacion/lista.json").exists()                                 # no se queda intentándolo en bucle
        assert json.loads((r / "output/actualizacion.json").read_text())["ok"] is False


def test_si_se_va_la_luz_se_termina_al_volver_a_abrir():
    with tempfile.TemporaryDirectory() as t:
        r = Path(t); instalada(r); pendiente(r)
        bueno, n = act._poner, []

        class Apagon(BaseException):
            pass

        def poner(o, d, a):
            if len(n) == 2:
                raise Apagon
            n.append(d); bueno(o, d, a)
        act._poner = poner
        try:
            act.aplicar(r); raise SystemExit("no se cortó")
        except Apagon:
            pass
        finally:
            act._poner = bueno
        assert (r / "VERSION").read_text().strip() == "0.12.0-win.4" and (r / ".actualizacion/lista.json").exists()
        # como lo hace el lanzador: el archivo suelto, sin importar el resto del programa
        crea(r, {"analytics/actualizar.py": (RAIZ / "analytics/actualizar.py").read_text(encoding="utf-8")})
        subprocess.run([sys.executable, "-I", str(r / "analytics/actualizar.py"), "--aplicar"], check=True, capture_output=True)
        f = foto(r)
        assert f["VERSION"].strip() == "0.12.0-win.5" and {k: f[k] for k in DEL_USUARIO} == DEL_USUARIO


def test_no_instala_otra_version():
    with tempfile.TemporaryDirectory() as t:
        r = Path(t); instalada(r); antes = foto(r); pendiente(r, version="0.0.1")
        assert not act.aplicar(r) and foto(r) == antes


def _descarga(mala: bool, tipo: str) -> tuple[dict, Path]:
    """Publica una versión en un servidor local y la descarga con el código de verdad."""
    t = Path(tempfile.mkdtemp())
    b = io.BytesIO()
    archivos = {"Pizarra/VERSION": b"9.0.0\n", "Pizarra/serve.py": b"nuevo"}
    if tipo == "zip":
        with zipfile.ZipFile(b, "w") as z:
            for k, v in archivos.items():
                z.writestr(k, v)
    else:
        with tarfile.open(fileobj=b, mode="w:gz") as z:
            for k, v in archivos.items():
                i = tarfile.TarInfo(k); i.size = len(v); z.addfile(i, io.BytesIO(v))
    datos, nombre = b.getvalue(), f"Pizarra.{tipo}"

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            url = f"http://127.0.0.1:{self.server.server_address[1]}/{nombre}"
            cuerpo = datos if self.path.endswith(nombre) else json.dumps(dict(tag_name="v9.0.0", body="- **Novedad**", assets=[
                dict(name=nombre, size=len(datos), browser_download_url=url, digest="sha256:" + ("0" * 64 if mala else hashlib.sha256(datos).hexdigest()))])).encode()
            self.send_response(200); self.send_header("Content-Length", str(len(cuerpo))); self.end_headers(); self.wfile.write(cuerpo)

        def log_message(self, *a):
            pass
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=s.serve_forever, daemon=True).start()
    antes = {k: getattr(act, k) for k in ("API", "ARCHIVO", "PLATAFORMA", "impedimento", "trabajo")}
    os.environ["PIZARRA_UPDATE_API"] = "1"
    act.API, act.ARCHIVO, act.PLATAFORMA = f"http://127.0.0.1:{s.server_address[1]}/latest", nombre, "linux"
    act.impedimento, act.trabajo = lambda: None, lambda: t
    act.JOB.update(estado="nada", error=None); act._ULTIMA.update(cuando=0.0, datos=None)
    try:
        assert act.estado(True)["nueva"]["version"] == "9.0.0"
        act.descargar()
        for _ in range(200):
            if act.JOB["estado"] in ("lista", "error"):
                break
            time.sleep(0.05)
        return dict(act.JOB), t
    finally:
        s.shutdown(); os.environ.pop("PIZARRA_UPDATE_API")
        for k, v in antes.items():
            setattr(act, k, v)


def test_descarga_y_comprueba():
    for tipo in ("zip", "tar.gz"):
        job, t = _descarga(False, tipo)
        assert job["estado"] == "lista", job
        assert (t / "nueva/Pizarra/serve.py").read_text() == "nuevo" and (t / "preparada").read_text() == "9.0.0"


def test_una_descarga_alterada_no_se_usa():
    import contextlib
    with contextlib.redirect_stderr(io.StringIO()):
        job, t = _descarga(True, "zip")
    assert job["estado"] == "error" and "tus partidos siguen igual" in job["error"]
    assert not (t / "nueva").exists() and not (t / "preparada").exists()


def test_la_copia_de_desarrollo_no_se_toca():
    if (RAIZ / ".git").exists():
        assert "git" in (act.impedimento() or "")


if __name__ == "__main__":
    for nombre, f in list(globals().items()):
        if nombre.startswith("test_"):
            f()
    print("actualizar desde la app: OK")
