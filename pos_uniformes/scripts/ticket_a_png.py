"""Dibuja el texto de un ticket como PNG, igual que sale en el papel.

    python -m pos_uniformes.scripts.ticket_a_png entrada.txt salida.png

Lo corre `services/telegram/telegram_foto_corte_service.py` para mandar la foto
del corte al celular. Va en su propio proceso porque dibuja con Qt y el bot no
lo carga: si Qt truena o se traba, el bot sigue contestando (2026-12-31).

Usa el mismo dibujo que la impresora (`ui/helpers/ticket_imagen_helper.py`).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        print("Uso: ticket_a_png entrada.txt salida.png")
        return 2
    entrada, salida = (Path(a) for a in argv)
    if not sys.platform.startswith("win"):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtGui import QGuiApplication

    from pos_uniformes.ui.helpers.ticket_imagen_helper import render_ticket_png

    # Sin una sola ventana: las letras la necesitan.
    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    png = render_ticket_png(entrada.read_text(encoding="utf-8"))
    del app
    if not png:
        return 1
    salida.write_bytes(png)
    return 0


if __name__ == "__main__":
    sys.exit(main())
