"""Pase lo que pase con un trabajo (cancelado o fallido, partido nuevo o ya analizado), el partido nunca se queda en «Procesando»."""
import json
import shutil
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import serve as S  # noqa: E402

NUEVO, VIEJO = "p1_nuevo", "p2_viejo"


def preparar(d: Path) -> None:
    S.ROOT, S.DATA, S.PREVIO, S.TRABAJO = d, d / "web/data", d / "output/.previo", d / "output/.trabajo.json"
    S.DATA.mkdir(parents=True); (d / "output").mkdir()
    S.biblioteca.ROOT, S.biblioteca.DATA, S.biblioteca.COPIAS = d, S.DATA, d / "copias"     # nunca la biblioteca de verdad
    (S.DATA / "matches.json").write_text(json.dumps([dict(id=NUEVO, status="queued"), dict(id=VIEJO, status="queued")]))
    (S.DATA / f"{VIEJO}.json").write_text('{"antes": 1}'); (d / "output" / VIEJO).mkdir(); (d / "output" / VIEJO / "meta.json").write_text("{}")


def probar(kind: str, mid: str, error: Exception, cancelar: bool) -> dict:
    d = Path(tempfile.mkdtemp())
    try:
        preparar(d)

        def trabajo(m):
            S.update(m, status="processing", stage="teams", progress=.1)
            if kind != "numbers":
                S.guardar_previo(m)
            S.RUN["cancel"] = cancelar
            raise error
        for n in ("_job_analyze", "_job_numbers", "_job_recalibrate", "_job_metrics"):
            setattr(S, n, trabajo)
        S.jobs.put((kind, mid)); S.jobs.join()
        return next(m for m in S.load() if m["id"] == mid)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_el_motivo_de_la_calibracion_llega_al_entrenador():
    """«MOTIVO: …» de recalibrate.py se enseña tal cual; un fallo de Pizarra, con la ruta del registro."""
    import subprocess
    d, previo = Path(tempfile.mkdtemp()), (S._popen, S.video_of, S.PY)
    try:
        preparar(d); S.video_of = lambda _: d / "v.mp4"
        for txt, espera in (("cámara: 40%\\n\\nMOTIVO: Con esos puntos el campo no encaja", "Con esos puntos el campo no encaja"),
                            ("Traceback: se rompió", f"Calibration failed. See output/{VIEJO}.calib.log")):
            S._popen = lambda cmd, t=txt, **k: subprocess.Popen([sys.executable, "-c", f"import sys; print('{t}'); sys.exit(1)"], **k)
            try:
                S.run_recalibration(VIEJO); dicho = None
            except RuntimeError as e:
                dicho = str(e)
            assert dicho == espera, dicho
    finally:
        S._popen, S.video_of, S.PY = previo; shutil.rmtree(d, ignore_errors=True)


def test_ningun_trabajo_deja_el_partido_colgado():
    S.avisar = lambda mid: None
    threading.Thread(target=S.worker, daemon=True).start()
    casos = [(k, m, e, c) for k in ("analyze", "numbers", "recalibrate") for m in (NUEVO, VIEJO)
             for e, c in ((S.Cancelled(), True), (RuntimeError("se paró"), True), (RuntimeError("falló"), False),
                          (S.CalibrationNeededError("campo"), False), (S.FramingError("cerca"), False))]
    casos += [("metrics", VIEJO, e, c) for e, c in ((S.Cancelled(), True), (RuntimeError("falló"), False))]
    for kind, mid, e, c in casos:
        m = probar(kind, mid, e, c)
        assert m["status"] in ("ready", "error") and not m.get("stage"), (kind, mid, repr(e), c, m)
        if mid == VIEJO:
            assert m["status"] == "ready", (kind, repr(e), m)
        if kind == "analyze" and mid == NUEVO:             # el motivo decide qué botón sale en la tarjeta
            assert m["status"] == "error" and m["error"] and bool(m.get("cancelled")) == c, m
            assert bool(m.get("needs_calibration")) == isinstance(e, S.CalibrationNeededError), m
            assert bool(m.get("too_close")) == isinstance(e, S.FramingError), m


if __name__ == "__main__":
    test_el_motivo_de_la_calibracion_llega_al_entrenador()
    test_ningun_trabajo_deja_el_partido_colgado()
    print("cola y fallos: OK")
