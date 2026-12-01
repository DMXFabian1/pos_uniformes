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
        self.assertIn("arbol_maximoda", texto)
        self.assertTrue(any(ch in "MAXIMODA" for ch in texto))

    def test_maximoda_se_descifra_y_al_final_se_lee_completa(self) -> None:
        hoy = date(2026, 12, 1)

        def texto(t: float) -> str:
            return "\n".join("".join(ch for ch, _ in fila) for fila in pa.cuadro_hacker(t, 100, 40, hoy))

        self.assertNotIn("█████╗", texto(0.5))           # al principio solo llueve
        final = texto(6.0)
        self.assertIn("█████╗", final)                    # la A de MAXIMODA
        self.assertIn("P U N T O", final)
        self.assertIn("ACCESO CONCEDIDO", final)
        self.assertIn("01/12/2026", final)

    def test_en_navidad_primero_el_arbol_y_luego_el_letrero(self) -> None:
        puntos = pa.armar_arbol()
        hoy = date(2026, 12, 1)
        arbol = pa.cuadro(1.0, 100, 40, True, puntos, hoy)
        self.assertIn("rotacion", "\n".join("".join(ch for ch, _ in f) for f in arbol))
        despues = pa.cuadro(pa.T_ARBOL + 5.0, 100, 40, True, puntos, hoy)
        self.assertIn("ACCESO CONCEDIDO", "\n".join("".join(ch for ch, _ in f) for f in despues))

    def test_el_arbol_se_arma_solo_y_es_a_colores(self) -> None:
        puntos = pa.armar_arbol()
        celdas = lambda t: [cel for fila in pa.cuadro_arbol(t, 100, 40, puntos) for cel in fila]
        letras = lambda t: sum(1 for ch, _ in celdas(t) if ch in pa.LETRAS)
        self.assertLess(letras(0.3), letras(4.0))                    # va apareciendo
        rojos = [col for ch, col in celdas(4.0) if ch in "@o" and col[0] > 2 * col[1] and col[0] > 120]
        self.assertTrue(rojos, "faltan las esferas rojas")

    def test_cuenta_regresiva_al_anio_nuevo(self) -> None:
        from datetime import datetime

        self.assertEqual(pa._cuenta_regresiva(datetime(2026, 12, 1, 11, 35)), "faltan 30d 12h 25m para 2027")

    def test_el_resplandor_pinta_el_fondo_y_se_apaga_al_final_de_la_fila(self) -> None:
        c = pa._nuevo(10, 3)
        c.fondo[(2, 1)] = (150, 110, 20)
        fila = pa.a_ansi(c).split("\n")[1]
        self.assertIn("\x1b[48;2;150;110;20m", fila)
        self.assertIn("\x1b[49m", fila)

    def test_en_diciembre_el_letrero_es_navideno_y_el_resto_del_anio_cyberpunk(self) -> None:
        puntos = pa.armar_arbol()
        hoy = date(2026, 12, 1)
        dic = pa.cuadro(pa.T_ARBOL + 4.5, 100, 40, True, puntos, hoy)
        texto = "\n".join("".join(ch for ch, _ in f) for f in dic)
        self.assertIn("F E L I Z   N A V I D A D", texto)
        self.assertIn("ACCESO CONCEDIDO", texto)
        self.assertNotIn("NET://MAXIMODA", texto)
        resto = pa.cuadro(6.0, 100, 40, False, [], date(2027, 3, 1))
        self.assertIn("NET://MAXIMODA", "\n".join("".join(ch for ch, _ in f) for f in resto))

    def test_el_letrero_es_neon_cian_y_magenta(self) -> None:
        c = pa.cuadro_hacker(6.0, 100, 40, date(2026, 12, 1))
        bloques = {col for fila in c for ch, col in fila if ch == "█"}
        self.assertIn(pa.CIAN, bloques)                              # arriba
        self.assertIn(pa.MAGENTA, bloques)                           # abajo
        self.assertIn(pa.AMARILLO, set(c.fondo.values()))            # la cinta amarilla

    def test_la_portada_fija_se_ve_en_la_consola_de_windows(self) -> None:
        # `type` la muestra tal cual: va en la página de códigos de la consola
        # (437/850, iguales para estos caracteres), no en UTF-8.
        crudo = (SCRIPTS / "banner_actualizacion.txt").read_bytes()
        texto = crudo.decode("cp850")
        self.assertEqual(texto, crudo.decode("cp437"))
        for fila in pa.filas_letrero():
            self.assertIn(fila, texto)

    def test_a_ansi_respeta_las_filas(self) -> None:
        c = pa.cuadro_hacker(0.5, 40, 20)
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
