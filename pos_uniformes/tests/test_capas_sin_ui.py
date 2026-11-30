"""Las flechas solo bajan: `services/` y `api/` no importan de `ui/` ni de Qt.

Un servicio que carga Qt no se puede probar ni usar desde la API o el bot sin
arrastrar la interfaz, y un cambio visual en un diálogo podía romper la API (el
texto del corte vivía en `corte_caja_dialog.py` hasta 2026-11-30). Ver
docs/ARQUITECTURA.md.

La lista de abajo son las excepciones que quedan hoy. Solo puede achicarse:
- si un archivo nuevo importa de `ui/` o de Qt, esta prueba falla;
- si uno de la lista ya no lo hace, también falla, para sacarlo de la lista.

Lee el código sin importarlo, así que corre con `--fast`. (Por eso aquí no se
escribe el nombre del paquete de Qt de corrido: `tests/conftest.py` marcaría
este archivo como de Qt y lo sacaría de `--fast`.)
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

_RAIZ = Path(__file__).resolve().parents[1]

# Cualquier import de Qt o de la interfaz del POS, arriba o dentro de una función.
_QT = "PyQt" + "6"
_IMPORTA_UI = re.compile(rf"^\s*(?:from|import)\s+(?:{_QT}|pos_uniformes[.]ui)\b", re.MULTILINE)

# Excepciones de hoy (2026-11-30) y por qué siguen aquí.
EXCEPCIONES = {
    "services/bodega_label_service.py": "imprime la etiqueta con QPrinter (dentro de una función)",
    "services/bodega_service.py": "orden de tallas desde ui/helpers/size_option_sort_helper",
    "services/catalog_snapshot_service.py": "filas del catálogo desde ui/helpers/catalog_refresh_helper",
    "services/layaway_receipt_text_service.py": "detección de playera deportiva desde ui/helpers/sale_sports_uniform_helper",
    "services/ticket_adornos_service.py": "dibuja los adornos del ticket con Qt (dentro de funciones)",
    "services/ticket_imagen_service.py": "arma la imagen del ticket con Qt (dentro de funciones)",
}


def _que_importan_ui() -> set[str]:
    encontrados = set()
    for carpeta in ("services", "api"):
        for archivo in (_RAIZ / carpeta).rglob("*.py"):
            if "__pycache__" in archivo.parts:
                continue
            if _IMPORTA_UI.search(archivo.read_text(encoding="utf-8", errors="replace")):
                encontrados.add(archivo.relative_to(_RAIZ).as_posix())
    return encontrados


class CapasSinUiTests(unittest.TestCase):
    def test_ningun_archivo_nuevo_importa_de_la_interfaz(self) -> None:
        nuevos = sorted(_que_importan_ui() - set(EXCEPCIONES))
        self.assertEqual(
            nuevos, [],
            "Estos archivos de services/ o api/ importan de ui/ o de Qt. La lógica "
            "va en services/ sin Qt; lo visual se queda en ui/.",
        )

    def test_la_lista_de_excepciones_no_guarda_archivos_ya_limpios(self) -> None:
        limpios = sorted(set(EXCEPCIONES) - _que_importan_ui())
        self.assertEqual(
            limpios, [],
            "Estos archivos ya no importan de ui/ ni de Qt: sácalos de EXCEPCIONES.",
        )

    def test_el_texto_del_corte_y_los_renglones_del_ticket_no_cargan_qt(self) -> None:
        for modulo in ("services/corte_ticket_texto_service.py", "services/ticket_texto.py",
                       "services/corte_remoto_service.py", "api/routers/movil.py"):
            with self.subTest(modulo=modulo):
                fuente = (_RAIZ / modulo).read_text(encoding="utf-8")
                self.assertIsNone(_IMPORTA_UI.search(fuente))


if __name__ == "__main__":
    unittest.main()
