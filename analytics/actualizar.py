"""Actualizar Pizarra desde la propia app (Mac, Windows y Linux) sin tocar nada del usuario.

1. `consultar()` pregunta a las Releases de GitHub cuál es la última versión.
2. `descargar()` baja el instalador, comprueba su suma SHA-256 y lo deja preparado; la app se puede seguir usando.
3. `instalar()` hace una copia de seguridad y deja el cambio pendiente; el servidor se cierra y la app vuelve a abrirse.
   - Mac: un guion espera a que se cierre, cambia Pizarra.app por la nueva y la abre. Si no arranca, vuelve la anterior.
   - Windows y Linux: el lanzador (Pizarra.cmd, pizarra.sh) ve el cambio pendiente y ejecuta este archivo con
     --aplicar antes de abrir. Solo toca archivos del programa. Si se corta a medias, se termina al volver a abrir.

Este archivo se ejecuta suelto con --aplicar mientras se cambia el código: arriba, solo la biblioteca estándar.
"""
from __future__ import annotations

import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import traceback
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLATAFORMA = "windows" if os.name == "nt" else "mac" if sys.platform == "darwin" else "linux"
REPO = f"aulafy/pizarra-app-{PLATAFORMA}"
ARCHIVO = {"mac": "Pizarra.dmg", "windows": "Pizarra-Windows-x64.zip", "linux": "Pizarra-Linux-x64.tar.gz"}[PLATAFORMA]
API = os.environ.get("PIZARRA_UPDATE_API") or f"https://api.github.com/repos/{REPO}/releases/latest"   # la variable, para las pruebas
PAGINA = f"https://github.com/{REPO}/releases/latest"
DEL_USUARIO = ("models", "output", "uploads", "copias", "web/data", "web/dataset", ".venv", ".actualizacion")   # nunca se tocan
REINICIAR = 75                                             # con este código, el lanzador vuelve a abrir la app
CADA = 12 * 3600                                           # la consulta automática, como mucho cada 12 horas
JOB: dict = dict(estado="nada", done=0, total=0, error=None, version=None)
_ULTIMA: dict = dict(cuando=0.0, datos=None)
_CERROJO = threading.Lock()
VISTA: list = []                                          # una página ha preguntado la versión: ya hay ventana abierta


def actual(raiz: Path = ROOT) -> str:
    return (raiz / "VERSION").read_text(encoding="utf-8").strip()


def orden(v: str) -> tuple:
    """0.12.0-win.3 < 0.12.0-win.4 < 0.12.0 < 0.12.1"""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)(?:-[a-z]+\.(\d+))?", v.strip())
    if not m:
        raise ValueError(v[:40])
    return (*map(int, m.groups()[:3]), int(m[4]) if m[4] else float("inf"))


# ---------------- dónde está instalada ----------------
def paquete_mac(exe: str | None = None) -> Path | None:
    """Pizarra.app, si se está usando la app con Python dentro (no la carpeta del proyecto)."""
    p = Path(exe or sys.executable).resolve()
    return next((x for x in p.parents if x.suffix == ".app" and (x / "Contents/Resources/app/VERSION").is_file()), None)


def impedimento() -> str | None:
    """Por qué esta instalación no puede actualizarse sola, o None si puede."""
    if PLATAFORMA == "mac":
        app = paquete_mac()
        if app is None:
            return "Esta copia de Pizarra se abre desde su código: actualízala con git."
        if "/AppTranslocation/" in str(app) or str(app).startswith("/Volumes/"):
            return "Arrastra Pizarra a la carpeta Aplicaciones, ábrela desde ahí y vuelve a intentarlo."
        if not (os.access(app.parent, os.W_OK) and os.access(app, os.W_OK)):
            return "Tu usuario no puede cambiar esa aplicación. Pide a quien administra el ordenador que instale la versión nueva."
        return None
    lanzador = ROOT / ("Pizarra.exe" if PLATAFORMA == "windows" else "linux/uv")
    if (ROOT / ".git").exists() or not lanzador.exists():
        return "Esta copia de Pizarra se abre desde su código: actualízala con git."
    if not os.access(ROOT, os.W_OK):
        return "Tu usuario no puede cambiar la carpeta de Pizarra. Muévela a tus documentos y vuelve a intentarlo."
    return None


def trabajo() -> Path:
    """Donde se prepara la versión nueva: en el mismo disco que la app, para cambiarla de una vez."""
    app = paquete_mac() if PLATAFORMA == "mac" else None
    return app.parent / ".Pizarra-actualizacion" if app else ROOT / ".actualizacion"


# ---------------- consultar ----------------
def consultar(forzar: bool = False) -> dict:
    """La última versión publicada. Solo se pide la lista pública de versiones: no se envía nada del usuario."""
    if not forzar and _ULTIMA["datos"] and time.time() - _ULTIMA["cuando"] < CADA:
        return _ULTIMA["datos"]
    req = urllib.request.Request(API, headers={"User-Agent": "Pizarra", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        d = json.load(r)
    a = next((x for x in d.get("assets", []) if x.get("name") == ARCHIVO), None)
    suma = re.fullmatch(r"sha256:([0-9a-f]{64})", (a or {}).get("digest") or "")
    datos = dict(version=d["tag_name"].lstrip("v"), notas=(d.get("body") or "")[:20000],
                 url=a["browser_download_url"] if a else None, bytes=a["size"] if a else 0, sha=suma[1] if suma else None)
    if datos["url"] and "PIZARRA_UPDATE_API" not in os.environ and not datos["url"].startswith(f"https://github.com/{REPO}/releases/download/"):
        raise ValueError(datos["url"][:200])
    _ULTIMA.update(cuando=time.time(), datos=datos)
    return datos


def recuperar() -> None:
    """Una versión descargada y sin instalar al cerrar la app no se vuelve a descargar."""
    f = trabajo() / "preparada"
    if JOB["estado"] == "nada" and f.exists() and orden(v := f.read_text().strip()) > orden(actual()):
        JOB.update(estado="lista", version=v)


def estado(buscar: bool = False, forzar: bool = False) -> dict:
    recuperar()
    out = dict(version=actual(), pagina=PAGINA, trabajo=dict(JOB), impedimento=impedimento(), resultado=resultado(), nueva=None, error=None)
    if not buscar and not _ULTIMA["datos"]:
        return out
    try:
        d = consultar(forzar)
        if orden(d["version"]) > orden(out["version"]):
            out["nueva"] = {k: d[k] for k in ("version", "notas", "bytes")}
            if not out["impedimento"] and not (d["url"] and d["sha"]):   # versión a medio publicar
                out["impedimento"] = "La versión nueva aún se está publicando. Prueba dentro de un rato."
    except Exception as e:  # noqa: BLE001
        out["error"] = explica(e)
    return out


def explica(e: Exception) -> str:
    if isinstance(e, urllib.error.HTTPError) and e.code in (403, 429):
        return "La página de descargas pide esperar un poco. Prueba dentro de una hora."
    if isinstance(e, (urllib.error.URLError, TimeoutError, ConnectionError)):
        return "No hay conexión a internet. Compruébala y vuelve a intentarlo."
    if isinstance(e, OSError) and e.errno in (28, 112):
        return "No queda espacio en el disco. Libera espacio y vuelve a intentarlo."
    return str(e)[:300] if isinstance(e, Aviso) else "No se pudo preparar la actualización. Vuelve a intentarlo; tus partidos siguen igual."


class Aviso(RuntimeError):
    """Fallo con un texto que ya entiende cualquiera."""


# ---------------- descargar y preparar ----------------
def descargar() -> None:
    """En segundo plano. Al terminar, JOB["estado"] es «lista» o «error»."""
    with _CERROJO:
        if JOB["estado"] in ("descargando", "preparando", "instalando"):
            return
        JOB.update(estado="descargando", done=0, total=0, error=None)

    def go():
        try:
            if m := impedimento():
                raise Aviso(m)
            d = consultar(True)
            if orden(d["version"]) <= orden(actual()):
                raise Aviso("Ya tienes la última versión.")
            if not d["url"] or not d["sha"]:
                raise Aviso("La versión nueva aún se está publicando. Prueba dentro de un rato.")
            JOB.update(total=d["bytes"], version=d["version"])
            t = trabajo(); t.mkdir(parents=True, exist_ok=True)
            (t / "preparada").unlink(missing_ok=True)
            falta = 5 * d["bytes"] - shutil.disk_usage(t).free
            if falta > 0:
                raise Aviso(f"Falta espacio en el disco: libera {max(0.1, falta / 1e9):.1f} GB y vuelve a intentarlo.")
            from analytics import models_dl
            destino = t / ARCHIVO
            for viejo in t.glob("*.part"):                 # restos de otra versión: no se puede seguir con ellos
                if viejo.name != f"{ARCHIVO}.part" or not (t / "sha").exists() or (t / "sha").read_text() != d["sha"]:
                    viejo.unlink()
            (t / "sha").write_text(d["sha"])
            models_dl._download(d["url"], destino, d["sha"], d["bytes"], JOB)
            JOB["estado"] = "preparando"
            (preparar_mac if PLATAFORMA == "mac" else preparar_carpeta)(destino, t, d["version"])
            destino.unlink(missing_ok=True)
            (t / "preparada").write_text(d["version"])     # si se cierra la app sin instalar, mañana sigue lista
            JOB["estado"] = "lista"
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            JOB.update(estado="error", error=explica(e))
    threading.Thread(target=go, daemon=True).start()


def preparar_carpeta(archivo: Path, t: Path, version: str) -> Path:
    nueva = t / "nueva"
    for d in (nueva, t / "anterior"):
        shutil.rmtree(d, ignore_errors=True)
    nueva.mkdir()
    if archivo.name.endswith(".zip"):
        with zipfile.ZipFile(archivo) as z:                # extractall no deja salir de la carpeta
            z.extractall(nueva)
    else:
        with tarfile.open(archivo) as z:
            z.extractall(nueva, filter="data")
    comprobar(nueva / "Pizarra", version)
    return nueva / "Pizarra"


def comprobar(carpeta: Path, version: str) -> None:
    if not (carpeta / "serve.py").is_file() or actual(carpeta) != version:
        raise Aviso("La descarga no es la versión esperada. Vuelve a intentarlo.")


def preparar_mac(dmg: Path, t: Path, version: str) -> Path:
    nueva, punto = t / "Pizarra.app", t / "disco"
    shutil.rmtree(nueva, ignore_errors=True); punto.mkdir(exist_ok=True)
    subprocess.run(["hdiutil", "attach", str(dmg), "-nobrowse", "-readonly", "-noautoopen", "-mountpoint", str(punto)], check=True, capture_output=True)
    try:
        subprocess.run(["ditto", str(punto / "Pizarra.app"), str(nueva)], check=True, capture_output=True)
    finally:
        subprocess.run(["hdiutil", "detach", str(punto), "-force"], capture_output=True)
    subprocess.run(["codesign", "--verify", "--deep", "--strict", str(nueva)], check=True, capture_output=True)
    if plistlib.loads((nueva / "Contents/Info.plist").read_bytes()).get("CFBundleIdentifier") != "net.aulafy.pizarra":
        raise Aviso("La descarga no es la versión esperada. Vuelve a intentarlo.")
    comprobar(nueva / "Contents/Resources/app", version)
    return nueva


# ---------------- instalar ----------------
def instalar(puerto: int) -> None:
    """Copia de seguridad y cambio pendiente. Después, quien llama tiene que cerrar el servidor."""
    if JOB["estado"] != "lista":
        raise Aviso("La actualización todavía no está descargada.")
    from analytics import biblioteca
    try:
        biblioteca.copiar()                                # partidos y cuaderno, además de no tocarlos
    except Exception as e:  # noqa: BLE001                 # un cuaderno ya dañado no puede impedir la versión que quizá lo arregla
        print(f"copia de seguridad: {e}", flush=True)
    t, version = trabajo(), JOB["version"]
    if PLATAFORMA != "mac":
        plan = t / "lista.json.tmp"
        plan.write_text(json.dumps(dict(version=version, desde=actual())), encoding="utf-8")
        plan.replace(t / "lista.json")
    else:
        app = paquete_mac()
        guion = t / "cambiar.sh"
        guion.write_text(CAMBIAR_MAC, encoding="utf-8")
        ventanas = [ln.split(None, 1)[0] for ln in subprocess.run(["ps", "-axo", "pid=,command="], capture_output=True, text=True).stdout.splitlines()
                    if f"{app}/Contents/" in ln and "pizarra_app.py" in ln]
        with (t / "cambiar.log").open("w") as log:
            subprocess.Popen(["/bin/sh", str(guion), str(app), str(t), version, str(puerto), str(ROOT / "output" / "actualizacion.json"),
                              actual(), str(os.getpid()), *ventanas], stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                             start_new_session=True, cwd="/")
    JOB["estado"] = "instalando"


CAMBIAR_MAC = r"""#!/bin/sh
# Cambia Pizarra.app por la versión nueva cuando se cierra y la abre. Si no arranca, vuelve la anterior.
APP=$1; T=$2; VERSION=$3; PUERTO=$4; NOTA=$5; DESDE=$6; shift 6
abre() { if [ "$PUERTO" = 8795 ]; then open "$@" "$APP"; else open --env PIZARRA_PORT="$PUERTO" "$@" "$APP"; fi; }
nota() { printf '{"ok": %s, "version": "%s", "desde": "%s"}' "$1" "$VERSION" "$DESDE" > "$NOTA"; }
vivos() { for p in "$@"; do kill -0 "$p" 2>/dev/null && return 0; done; return 1; }
n=0
while vivos "$@"; do
  n=$((n + 1))
  [ $n = 20 ] && kill "$@" 2>/dev/null
  if [ $n = 120 ]; then echo "no se cierra"; nota false; exit 1; fi
  sleep 0.5
done
rm -rf "$T/anterior.app"; rm -f "$T/preparada"
if ! mv "$APP" "$T/anterior.app"; then nota false; abre; exit 1; fi
if ! mv "$T/Pizarra.app" "$APP"; then mv "$T/anterior.app" "$APP"; nota false; abre; exit 1; fi
abre --env PIZARRA_RECIEN_ACTUALIZADA=1                   # si no arranca, sin ventana de error: vuelve la anterior
n=0
while [ $n -lt 180 ]; do
  [ $n -gt 15 ] && ! pgrep -qf "$APP/Contents/" && break     # ya se ha cerrado: no hace falta esperar más
  if curl -s -m 2 "http://127.0.0.1:$PUERTO/api/version" | grep -qF "\"version\": \"$VERSION\""; then
    nota true; rm -rf "$T"; exit 0
  fi
  n=$((n + 1)); sleep 1
done
echo "la nueva no arranca: vuelve la anterior"
pkill -f "$APP/Contents/Resources/python"; sleep 3
mv "$APP" "$T/fallida.app" && mv "$T/anterior.app" "$APP"
nota false; abre; rm -rf "$T/fallida.app"
"""


def protegido(rel: str) -> bool:
    return any(rel == d or rel.startswith(d + "/") for d in DEL_USUARIO)


def _poner(origen: Path, destino: Path, apartados: Path) -> None:
    """Sustituye un archivo de una vez. En Windows un programa abierto no se puede pisar, pero sí apartar."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_name(destino.name + ".nuevo")
    shutil.copy2(origen, tmp)
    try:
        tmp.replace(destino)
    except PermissionError:
        apartados.mkdir(parents=True, exist_ok=True)
        destino.replace(apartados / f"{destino.name}.{time.time_ns()}")
        tmp.replace(destino)


def aplicar(raiz: Path = ROOT) -> bool:
    """Windows y Linux: pone los archivos del programa y quita los que la versión nueva ya no trae."""
    t = raiz / ".actualizacion"
    plan = json.loads((t / "lista.json").read_text(encoding="utf-8"))
    nueva, anterior, apartados = t / "nueva" / "Pizarra", t / "anterior", t / "apartados"
    hechos: list[str] = []
    try:
        comprobar(nueva, plan["version"])
        lista = sorted(p.relative_to(nueva).as_posix() for p in nueva.rglob("*") if p.is_file())
        lista = [r for r in lista if not protegido(r)]
        registro = raiz / ".archivos.json"                 # lo que puso la actualización anterior
        viejos = json.loads(registro.read_text(encoding="utf-8")) if registro.exists() else []
        sobran = [r for r in viejos if r not in set(lista) and not protegido(r) and ".." not in Path(r).parts and (raiz / r).is_file()]
        cambian = [r for r in lista if not (raiz / r).exists() or (raiz / r).read_bytes() != (nueva / r).read_bytes()]
        cambian.sort(key=lambda r: r == "VERSION")         # la versión, al final: hasta entonces no está hecha
        for r in [*cambian, *sobran]:                      # lo anterior, a salvo antes de cambiar nada (si se cortó, ya estaba)
            if (raiz / r).is_file() and not (anterior / r).exists():
                (anterior / r).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(raiz / r, anterior / r)
        for r in cambian:
            hechos.append(r); _poner(nueva / r, raiz / r, apartados)
        for r in sobran:
            hechos.append(r); (raiz / r).unlink()
        registro.write_text(json.dumps(lista), encoding="utf-8")
        ok = True
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        ok = False
        # todo lo apartado, también lo de un intento anterior que se cortó
        antes = {p.relative_to(anterior).as_posix() for p in anterior.rglob("*") if p.is_file()} if anterior.exists() else set()
        for r in [*antes, *(h for h in hechos if h not in antes)]:
            try:
                if r in antes:
                    _poner(anterior / r, raiz / r, apartados)
                else:
                    (raiz / r).unlink(missing_ok=True)
            except OSError:
                traceback.print_exc()
    (raiz / "output").mkdir(exist_ok=True)
    (raiz / "output" / "actualizacion.json").write_text(json.dumps(dict(ok=ok, version=plan["version"], desde=plan["desde"])), encoding="utf-8")
    (t / "lista.json").unlink(missing_ok=True)
    shutil.rmtree(t, ignore_errors=True)                   # en Windows, Pizarra.exe apartado se borra en la siguiente
    return ok


def resultado() -> dict | None:
    """Cómo acabó la última actualización. Se cuenta hasta que la página dice que ya la ha enseñado."""
    try:
        return json.loads((ROOT / "output" / "actualizacion.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def visto() -> None:
    (ROOT / "output" / "actualizacion.json").unlink(missing_ok=True)


if __name__ == "__main__" and sys.argv[1:] == ["--aplicar"]:
    print("Updating Pizarra...", flush=True)
    bien = aplicar()
    print("Pizarra is up to date." if bien else "The update could not be installed. The previous version is still in place.", flush=True)
