"""La portada animada del actualizador es solo estética: nunca debe detener
una actualización ni ensuciar el log. Aquí se prueba lo puro (qué cuadro
sale) y que `main()` siempre devuelva 0."""

from __future__ import annotations

import io
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from pos_uniformes.scripts import portada_animada as pa

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


class TemporadaTests(unittest.TestCase):
    def test_navidad_va_del_1_de_diciembre_al_6_de_enero(self) -> None:
        self.assertTrue(pa.es_temporada_navidena(date(2026, 12, 1)))
        self.assertTrue(pa.es_temporada_navidena(date(2027, 1, 6)))
        self.assertFalse(pa.es_temporada_navidena(date(2027, 1, 7)))
        self.assertFalse(pa.es_temporada_navidena(date(2026, 11, 30)))


class CuadrosTests(unittest.TestCase):
    def test_el_arbol_cabe_en_la_pantalla_y_trae_su_letrero(self) -> None:
        puntos = pa.armar_arbol()
        c = pa.cuadro_arbol(1.0, 80, 25, puntos)
        self.assertEqual((len(c), len(c[0])), (25, 80))
        texto = "\n".join("".join(ch for ch, _ in fila) for fila in c)
        self.assertIn("actualizando el POS", texto)
        self.assertTrue(any(ch in "MAXIMODA" for ch in texto))

    def test_el_letrero_se_escribe_completo(self) -> None:
        c = pa.cuadro_letrero(3.0, 80, 25)
        texto = "\n".join("".join(ch for ch, _ in fila) for fila in c)
        self.assertIn("P U N T O", texto)
        self.assertIn("/_/   \\_\\", texto)                   # la A de MAXIMODA

    def test_a_ansi_respeta_las_filas(self) -> None:
        c = pa.cuadro_letrero(0.5, 40, 20)
        self.assertEqual(pa.a_ansi(c).count("\n"), 19)


class NuncaDetieneNadaTests(unittest.TestCase):
    def test_sin_consola_no_hace_nada(self) -> None:
        with patch("sys.stdout", new=io.StringIO()) as out:
            self.assertEqual(pa.main(["--segundos", "0.1"]), 0)
        self.assertEqual(out.getvalue(), "")             # nada de basura en el log

    def test_si_algo_truena_igual_devuelve_0(self) -> None:
        with patch("sys.stdout.isatty", return_value=True), \
                patch.object(pa, "_activar_colores", return_value=True), \
                patch.object(pa, "animar", side_effect=OSError("sin consola")):
            self.assertEqual(pa.main([]), 0)

    def test_los_bat_la_llaman_sin_que_pueda_cortar_el_flujo(self) -> None:
        for bat in ("abrir_pos.bat", "actualizar_pc_principal.bat"):
            texto = (SCRIPTS / bat).read_text(encoding="utf-8", errors="replace")
            linea = next(l for l in texto.splitlines() if "portada_animada.py" in l and not l.lstrip().startswith("rem"))
            self.assertIn("2>nul", linea, bat)
            self.assertFalse(linea.lstrip().startswith("if"), bat)


if __name__ == "__main__":
    unittest.main()
