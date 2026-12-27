"""Los avisos tácticos no salen de instantes con el reparto de equipos imposible ni de escalones que no son una línea."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analytics import tactics  # noqa: E402

FPS, N = 10, 200


def partido(atras: float, extra: int = 0):
    """B ataca hacia x=0 con el balón a 20 m; A defiende con cuatro atrás, uno de ellos `atras` metros por delante."""
    f = []
    def pon(team, i, x, y, role="player"):
        for k in range(N):
            f.append(dict(frame=k, track_id=len(ids), label=f"{team}{i:02d}", team_label=team, role=role,
                          x=x + (k // 5 + i) % 4 * .2, y=y,   # se turnan en ser el último: si no, pasaría por portero
                          estimated=False))
        ids.append(1)
    ids = []
    for i, (x, y) in enumerate([(12 + atras, 10), (12, 26), (12, 42), (12, 58), (45, 12), (45, 27), (45, 41), (45, 56), (52, 25), (52, 43)]):
        pon("A", i + 1, x, y)
    for i in range(10 + extra):
        pon("B", i + 1, 60 + 3 * i, 5 + 4.5 * (i % 13))
    ball = pd.DataFrame(dict(frame=range(N), x=20.0, y=34.0))
    pos = pd.DataFrame(dict(frame=range(N), team="B"))
    ev = pd.DataFrame(columns=["frame", "type", "team", "from_label", "to_label"])
    return [m["type"] for m in tactics.detect(pd.DataFrame(f), ball, pos, ev, FPS, N)]


def test_escalon():
    assert "linea_desalineada" in partido(12)
    assert "linea_desalineada" not in partido(28)        # 28 m no es un escalón


def test_doce_jugadores():
    assert "linea_desalineada" not in partido(12, extra=2)     # B con 12: el reparto falla y no se juzga
