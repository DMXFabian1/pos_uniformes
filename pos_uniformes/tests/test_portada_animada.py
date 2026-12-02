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


class PortadaDeHoyTests(unittest.TestCase):
    def setUp(self) -> None:
        patcher = patch.dict("os.environ", {"POS_PORTADA": ""})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_cada_temporada_con_las_fechas_del_pos(self) -> None:
        with patch("pos_uniformes.services.calendario.temporada_service.forzada", return_value=None):
            self.assertEqual(pa.portada_de(date(2027, 7, 14)), pa.NORMAL)
            self.assertEqual(pa.portada_de(date(2027, 7, 15)), pa.CLASES)
            self.assertEqual(pa.portada_de(date(2027, 9, 10)), pa.CLASES)
            self.assertEqual(pa.portada_de(date(2027, 9, 18)), pa.NORMAL)
            self.assertEqual(pa.portada_de(date(2026, 10, 20)), pa.HALLOWEEN)
            self.assertEqual(pa.portada_de(date(2026, 10, 31)), pa.HALLOWEEN)
            self.assertEqual(pa.portada_de(date(2026, 11, 1)), pa.MUERTOS)
            self.assertEqual(pa.portada_de(date(2026, 11, 2)), pa.MUERTOS)
            self.assertEqual(pa.portada_de(date(2026, 11, 3)), pa.NORMAL)
            self.assertEqual(pa.portada_de(date(2026, 12, 1)), pa.NAVIDAD)
            self.assertEqual(pa.portada_de(date(2026, 12, 25)), pa.NAVIDAD)
            self.assertEqual(pa.portada_de(date(2026, 12, 26)), pa.ANIO_NUEVO)
            self.assertEqual(pa.portada_de(date(2027, 1, 6)), pa.ANIO_NUEVO)
            self.assertEqual(pa.portada_de(date(2027, 1, 7)), pa.NORMAL)
            self.assertEqual(pa.portada_de(date(2027, 3, 1)), pa.NORMAL)
            self.assertEqual(pa.portada_de(date(2027, 9, 11)), pa.INDEPENDENCIA)
            self.assertEqual(pa.portada_de(date(2027, 9, 17)), pa.INDEPENDENCIA)
            self.assertEqual(pa.portada_de(date(2027, 2, 10)), pa.SAN_VALENTIN)
            self.assertEqual(pa.portada_de(date(2027, 2, 15)), pa.NORMAL)
            self.assertEqual(pa.portada_de(date(2027, 5, 10)), pa.MADRES)
            self.assertEqual(pa.portada_de(date(2027, 5, 11)), pa.NORMAL)

    def test_la_temporada_forzada_del_pos_tambien_cambia_la_portada(self) -> None:
        from pos_uniformes.services.calendario import temporada_service as ts

        halloween = next(t for t in ts.TEMPORADAS if t.nombre == "Halloween")
        with patch.object(ts, "forzada", return_value=halloween):
            self.assertEqual(pa.portada_de(date(2027, 3, 1)), pa.HALLOWEEN)

    def test_si_no_se_puede_leer_el_pos_va_por_fecha(self) -> None:
        with patch("pos_uniformes.services.calendario.temporada_service.forzada", side_effect=OSError("sin disco")):
            self.assertEqual(pa.portada_de(date(2026, 10, 25)), pa.HALLOWEEN)
            self.assertEqual(pa.portada_de(date(2026, 12, 25)), pa.NAVIDAD)
            self.assertEqual(pa.portada_de(date(2026, 12, 31)), pa.ANIO_NUEVO)
            self.assertEqual(pa.portada_de(date(2027, 1, 2)), pa.ANIO_NUEVO)
            self.assertEqual(pa.portada_de(date(2026, 11, 2)), pa.MUERTOS)
            self.assertEqual(pa.portada_de(date(2027, 8, 20)), pa.CLASES)
            self.assertEqual(pa.portada_de(date(2026, 6, 1)), pa.NORMAL)
            self.assertEqual(pa.portada_de(date(2027, 9, 15)), pa.INDEPENDENCIA)
            self.assertEqual(pa.portada_de(date(2027, 2, 14)), pa.SAN_VALENTIN)
            self.assertEqual(pa.portada_de(date(2027, 5, 8)), pa.MADRES)

    def test_se_puede_pedir_una_para_verla(self) -> None:
        with patch.dict("os.environ", {"POS_PORTADA": "halloween"}):
            self.assertEqual(pa.portada_de(date(2027, 3, 1)), pa.HALLOWEEN)


class AnioNuevoTests(unittest.TestCase):
    """Dany (02/12/2026): «año nuevo lucete, quiero algo vistoso»."""

    def texto(self, c) -> str:
        return "\n".join("".join(ch for ch, _ in fila) for fila in c)

    def test_el_anio_que_se_festeja(self) -> None:
        self.assertEqual(pa.anio_que_llega(date(2026, 12, 31)), 2027)
        self.assertEqual(pa.anio_que_llega(date(2027, 1, 3)), 2027)

    def test_cuenta_regresiva_3_2_1_y_luego_maximoda(self) -> None:
        hoy = date(2026, 12, 31)
        self.assertIn("C U E N T A   R E G R E S I V A   A   2 0 2 7", self.texto(pa.cuadro_cuenta_regresiva(0.5, 110, 37, hoy)))
        final = self.texto(pa.cuadro_cuenta_regresiva(pa.T_ARBOL - 0.1, 110, 37, hoy))
        self.assertIn("F E L I Z   2 0 2 7", final)
        self.assertIn("███╗   ███╗", final)

    def test_el_letrero_trae_el_anio_y_el_saludo(self) -> None:
        c = pa.cuadro_letrero_anio_nuevo(4.5, 110, 37, date(2027, 1, 2))
        texto = self.texto(c)
        self.assertIn("F E L I Z   A Ñ O   N U E V O", texto)
        self.assertIn("MAXIMODA_2027", texto)
        self.assertIn("███╗   ███╗", texto)          # la letra de bloques de las otras portadas
        self.assertIn("[>] ACCESO CONCEDIDO", texto)

    def test_cabe_en_ventanas_chicas_y_grandes(self) -> None:
        for ancho, alto in ((60, 20), (110, 37), (160, 42)):
            for t in (0.0, 1.5, 3.05, 4.0, 6.0, 7.0, 10.0):
                c = pa.cuadro(t, ancho, alto, pa.ANIO_NUEVO, [], date(2026, 12, 31))
                self.assertEqual((len(c), len(c[0])), (alto, ancho))

    def test_se_puede_pedir_para_verla(self) -> None:
        with patch.dict("os.environ", {"POS_PORTADA": "anio_nuevo"}):
            self.assertEqual(pa.portada_de(date(2027, 3, 1)), pa.ANIO_NUEVO)


class LasQueFaltabanTests(unittest.TestCase):
    """Dany (02/12/2026): «haz las que nos faltan»: Independencia, San Valentín y Madres."""

    PORTADAS = {
        "independencia": (date(2027, 9, 15), "¡  V I V A   M É X I C O  !", "el 16 de septiembre"),
        "san_valentin": (date(2027, 2, 13), "F E L I Z   1 4   D E   F E B R E R O", "el 14 de febrero"),
        "madres": (date(2027, 5, 9), "F E L I Z   D Í A   M A M Á", "el 10 de mayo"),
    }

    def texto(self, c) -> str:
        return "\n".join("".join(ch for ch, _ in fila) for fila in c)

    def test_escena_con_cuenta_de_dias_y_letrero_con_maximoda_y_cinta(self) -> None:
        for portada, (hoy, cinta, fecha) in self.PORTADAS.items():
            with self.subTest(portada):
                escena = self.texto(pa.cuadro(1.0, 110, 37, portada, [], hoy))
                self.assertIn(f"falta 1 dia para {fecha}", escena)
                letrero = self.texto(pa.cuadro(pa.T_ARBOL + 4.5, 110, 37, portada, [], hoy))
                self.assertIn("███╗   ███╗", letrero)
                self.assertIn(cinta, letrero)
                self.assertIn("[>] ACCESO CONCEDIDO", letrero)

    def test_maximoda_aparece_en_la_escena(self) -> None:
        for portada, (hoy, _, _) in self.PORTADAS.items():
            with self.subTest(portada):
                # (sobre los pixeles, los huecos de las letras dejan ver el fondo)
                self.assertIn("██╔████╔██║", self.texto(pa.cuadro(pa.T_ARBOL - 0.2, 110, 37, portada, [], hoy)))

    def test_el_dia_mismo_dice_hoy(self) -> None:
        self.assertEqual(pa._faltan_para(date(2027, 5, 10), 5, 10, "el 10 de mayo"), "hoy es el 10 de mayo")
        self.assertEqual(pa._faltan_para(date(2027, 5, 11), 5, 10, "el 10 de mayo"), "faltan 365 dias para el 10 de mayo")

    def test_caben_en_ventanas_chicas_y_grandes(self) -> None:
        for portada, (hoy, _, _) in self.PORTADAS.items():
            for ancho, alto in ((60, 20), (110, 37), (160, 42)):
                for t in (0.0, 1.5, 3.5, 4.2, 6.4, 7.0, 9.0, 11.0):
                    c = pa.cuadro(t, ancho, alto, portada, [], hoy)
                    self.assertEqual((len(c), len(c[0])), (alto, ancho), (portada, ancho, alto, t))

    def test_cada_una_tiene_su_color_en_el_panel(self) -> None:
        for portada in self.PORTADAS:
            self.assertIn(portada, pa.ACENTO)

    def test_las_flores_de_muertos_no_cambian(self) -> None:
        # Las rosas usan su propia paleta: las de cempasúchil siguen igual.
        self.assertEqual(pa._sprite_flor(5, 0, 4, 1), pa._sprite_flor(5, 0, 4, 1, pa.VARIEDADES_CEMPA))
        self.assertNotEqual(pa._sprite_flor(5, 0, 4, 1), pa._sprite_flor(5, 0, 4, 1, pa.PALETA_ROSAS))


class HalloweenTests(unittest.TestCase):
    hoy = date(2026, 10, 28)

    def texto(self, c) -> str:
        return "\n".join("".join(ch for ch, _ in f) for f in c)

    def test_primero_el_rey_calabaza_y_luego_el_letrero(self) -> None:
        cuerpo = pa.armar_espantapajaros()
        escena = pa.cuadro(1.0, 100, 40, pa.HALLOWEEN, cuerpo, self.hoy)
        self.assertIn("rey_calabaza", self.texto(escena))
        self.assertIn("faltan 58 dias para navidad", self.texto(escena))
        letrero = self.texto(pa.cuadro(pa.T_ARBOL + 5.0, 100, 40, pa.HALLOWEEN, cuerpo, self.hoy))
        self.assertIn("F E L I Z   H A L L O W E E N", letrero)
        self.assertIn("█████╗", letrero)
        self.assertIn("ACCESO CONCEDIDO", letrero)

    def test_se_incendia_y_el_fuego_sube(self) -> None:
        cuerpo = pa.armar_espantapajaros()

        def llamas(t: float) -> int:
            c = pa.cuadro_rey_calabaza(t, 100, 40, cuerpo, self.hoy)
            fuego = {pa._color_llama(v / 10)[1] for v in range(9)}
            return sum(1 for fila in c for _, col in fila if col in fuego)

        self.assertLess(llamas(1.0), 15)                           # antes del fuego, casi nada
        self.assertGreater(llamas(pa.T_FUEGO + pa.T_LLAMAS), 3 * max(1, llamas(pa.T_FUEGO + 0.3)))

    def test_la_calabaza_gira_y_la_cara_brilla_de_frente(self) -> None:
        cuerpo = pa.armar_espantapajaros()
        caras = []
        for t in (0.0, 0.5, 1.0, 1.5, 2.0):
            c = pa.cuadro_rey_calabaza(t, 100, 40, cuerpo, self.hoy)
            caras.append(sum(1 for fila in c for ch, col in fila if ch == "█" and col[0] > 240 and col[1] > 140))
        self.assertTrue(max(caras) > 10, caras)                    # de frente se ve la cara calada
        self.assertTrue(min(caras) < max(caras) / 2, caras)        # y de espaldas no

    def test_cabe_en_cualquier_ventana(self) -> None:
        cuerpo = pa.armar_espantapajaros()
        for ancho, alto in ((60, 20), (80, 25), (110, 42)):
            for t in (0.0, 3.0, 6.4, 7.0, 11.0):
                c = pa.cuadro(t, ancho, alto, pa.HALLOWEEN, cuerpo, self.hoy)
                self.assertEqual((len(c), {len(f) for f in c}), (alto, {ancho}))


class DiaDeMuertosTests(unittest.TestCase):
    hoy = date(2026, 11, 1)

    def texto(self, c) -> str:
        return "\n".join("".join(ch for ch, _ in f) for f in c)

    def test_primero_las_flores_y_luego_el_letrero(self) -> None:
        escena = self.texto(pa.cuadro(3.0, 100, 40, pa.MUERTOS, [], self.hoy))
        self.assertIn("MAXIMODA_DIA_DE_MUERTOS", escena)
        letrero = self.texto(pa.cuadro(pa.T_ARBOL + 5.0, 100, 40, pa.MUERTOS, [], self.hoy))
        self.assertIn("D I A   D E   M U E R T O S", letrero)
        self.assertIn("ACCESO CONCEDIDO", letrero)
        self.assertIn("01/11/2026", letrero)

    def test_el_campo_florece_de_enfrente_hacia_atras(self) -> None:
        def naranjas(t: float, filas: range) -> int:
            # Cada celda del campo son dos pixeles: el de arriba es la letra ▀, el de abajo el fondo.
            c = pa.cuadro_cempasuchil(t, 100, 40, self.hoy)
            es_flor = lambda col: col[0] > 150 and col[1] > 40 and col[2] < 70
            return sum(es_flor(col) * (ch == "▀") + es_flor(c.fondo.get((x, y), (0, 0, 0)))
                       for y in filas for x, (ch, col) in enumerate(c[y]))
        enfrente, atras = range(28, 40), range(17, 23)
        self.assertLess(naranjas(0.1, enfrente), naranjas(2.5, enfrente) / 2)   # al principio, botones
        self.assertGreater(naranjas(2.5, enfrente), 250)                       # un campo, no un par de flores
        self.assertLess(naranjas(1.0, atras), naranjas(4.0, atras))             # lo de atrás florece después

    def test_el_camino_lleva_a_la_puerta_del_mictlan_que_se_enciende(self) -> None:
        def portal(t: float) -> int:
            c = pa.cuadro_cempasuchil(t, 100, 40, self.hoy)
            rosas = lambda col: col[0] > 180 and col[2] > 90 and col[1] < 150
            return sum(rosas(col) * (ch == "▀") + rosas(c.fondo.get((x, y), (0, 0, 0)))
                       for y in range(5, 17) for x, (ch, col) in enumerate(c[y]) if 35 <= x <= 65)
        self.assertLess(portal(0.3), portal(3.0) / 3)                 # al principio, apagada
        self.assertGreater(portal(3.0), 40)
        self.assertIn("puerta al mictlan", self.texto(pa.cuadro_cempasuchil(3.0, 100, 40, self.hoy)))

    def test_las_flores_tienen_tallo_y_hojas_verdes(self) -> None:
        c = pa.cuadro_cempasuchil(4.0, 100, 40, self.hoy)
        verdes = sum(1 for (x, y), col in c.fondo.items() if y > 20 and col[1] > 90 and col[1] > 1.4 * col[0])
        self.assertGreater(verdes, 150)

    def test_llueven_petalos_y_se_amontonan(self) -> None:
        def abajo(t: float) -> int:
            c = pa.cuadro_letrero_muertos(t, 100, 40, self.hoy)
            return sum(1 for fila in c[-6:] for ch, _ in fila if ch in "o@*%&")
        self.assertLess(abajo(0.1), abajo(4.5))
        c = pa.cuadro_cempasuchil(3.0, 100, 40, self.hoy)
        self.assertGreater(sum(1 for fila in c[8:16] for ch, _ in fila if ch in pa.PETALOS), 25)

    def test_cabe_en_cualquier_ventana(self) -> None:
        for ancho, alto in ((60, 20), (80, 25), (150, 42)):
            for t in (0.0, 2.0, 6.4, 7.0, 11.0):
                c = pa.cuadro(t, ancho, alto, pa.MUERTOS, [], self.hoy)
                self.assertEqual((len(c), {len(f) for f in c}), (alto, {ancho}))


class RegresoAClasesTests(unittest.TestCase):
    hoy = date(2027, 8, 16)

    def texto(self, c) -> str:
        return "\n".join("".join(ch for ch, _ in f) for f in c)

    def test_primero_el_pizarron_y_luego_el_cuaderno(self) -> None:
        escena = self.texto(pa.cuadro(4.0, 100, 40, pa.CLASES, [], self.hoy))
        self.assertIn("MAXIMODA_REGRESO_A_CLASES", escena)
        self.assertIn("regreso a clases 2027", escena)
        letrero = self.texto(pa.cuadro(pa.T_ARBOL + 4.5, 100, 40, pa.CLASES, [], self.hoy))
        self.assertIn("R E G R E S O   A   C L A S E S", letrero)
        self.assertIn("ACCESO CONCEDIDO", letrero)
        self.assertIn("16/08/2027", letrero)

    def test_el_gis_escribe_poco_a_poco(self) -> None:
        def gis(t: float) -> int:
            c = pa.cuadro_pizarron(t, 100, 40, self.hoy)
            return sum(1 for fila in c[3:14] for ch, col in fila if ch != " " and min(col) > 180)
        self.assertLess(gis(0.2), gis(3.0))

    def test_el_camion_cruza_el_salon(self) -> None:
        def donde(t: float) -> int:
            c = pa.cuadro_pizarron(t, 100, 40, self.hoy)
            return self.texto(c).split("\n")[-4].find("M A X I M O D A")
        self.assertLess(donde(2.5), donde(4.0))

    def test_cabe_en_cualquier_ventana(self) -> None:
        for ancho, alto in ((60, 20), (80, 25), (150, 42)):
            for t in (0.0, 2.0, 6.4, 7.0, 11.0):
                c = pa.cuadro(t, ancho, alto, pa.CLASES, [], self.hoy)
                self.assertEqual((len(c), {len(f) for f in c}), (alto, {ancho}))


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


class AcompanarElBuildTests(unittest.TestCase):
    """`--mientras`: el comando corre igual, con o sin portada, y su código es el que sale."""

    def setUp(self) -> None:
        import tempfile

        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(__import__("shutil").rmtree, self.dir, True)
        self.log = self.dir / "ultimo_update.log"

    def correr(self, codigo: int) -> tuple[int, str]:
        import sys

        guion = ("print('Build del kiosko...'); print('1066 INFO: algo de PyInstaller'); "
                 f"print('Listo.'); raise SystemExit({codigo})")
        with patch("sys.stdout", new=io.StringIO()) as out:
            rc = pa.main(["--mientras", str(self.log), "--", sys.executable, "-c", guion])
        return rc, out.getvalue()

    def test_devuelve_el_codigo_del_comando_y_guarda_su_texto(self) -> None:
        for codigo in (0, 3):
            rc, pantalla = self.correr(codigo)
            self.assertEqual(rc, codigo)
            texto = self.log.read_text(encoding="utf-8")
            self.assertIn("1066 INFO: algo de PyInstaller", texto)
            self.assertIn("Listo.", pantalla)              # sin consola, el texto se ve como antes

    def test_si_la_portada_truena_espera_al_comando_y_da_su_codigo(self) -> None:
        # Si saliera antes, abrir_pos.bat abriría el POS con el build a medias.
        import sys
        import time

        marca = self.dir / "termino.txt"
        guion = f"import time, pathlib; time.sleep(0.6); pathlib.Path({str(marca)!r}).write_text('ya'); raise SystemExit(5)"
        for falla in (RuntimeError("la portada truena"), KeyboardInterrupt()):
            marca.unlink(missing_ok=True)
            inicio = time.monotonic()
            with patch.object(pa, "_mirar", side_effect=falla), patch("sys.stdout", new=io.StringIO()):
                rc = pa.main(["--mientras", str(self.log), "--", sys.executable, "-c", guion])
            self.assertEqual(rc, 5)
            self.assertTrue(marca.exists())
            self.assertGreater(time.monotonic() - inicio, 0.5)

    def test_si_el_comando_no_existe_no_dice_que_salio_bien(self) -> None:
        with patch("sys.stdout", new=io.StringIO()):
            self.assertNotEqual(pa.main(["--mientras", str(self.log), "--", str(self.dir / "no_existe.exe")]), 0)

    def test_el_paso_es_lo_que_dice_el_actualizador_no_el_ruido_de_pyinstaller(self) -> None:
        texto = ("Trayendo lo nuevo del repositorio...\nBuild del kiosko (unos minutos)...\n"
                 "1066 INFO: setup plugin alembic\n1505 WARNING: Failed to collect\n"
                 " 'C:\\\\Users\\\\Pc\\\\pos_uniformes',\n7145 INFO: Building Analysis\n")
        paso, ultima = pa.paso_de_log(texto)
        self.assertEqual(paso, "Build del kiosko (unos minutos)...")
        self.assertEqual(ultima, "7145 INFO: Building Analysis")

    def test_el_build_no_pinta_barras_de_progreso_encima_de_la_portada(self) -> None:
        # 02/12: la barra azul de Compress-Archive tapaba la portada en la tienda.
        texto = (SCRIPTS / "build_presupuestos_satelite_windows.ps1").read_text(encoding="utf-8")
        self.assertIn('$ProgressPreference = "SilentlyContinue"', texto)
        self.assertLess(texto.index("$ProgressPreference"), texto.index("Compress-Archive -Path"))

    def test_el_panel_cabe_en_la_ventana_y_dice_cuanto_va(self) -> None:
        for ancho in (60, 110, 160):
            c = pa.panel_avance(ancho, 2, 0.52, 125.0, "y" * 300, 1.0)
            self.assertEqual((len(c), {len(f) for f in c}), (pa.ALTO_PANEL, {ancho}))
            texto = "\n".join("".join(ch for ch, _ in f) for f in c)
            self.assertIn("02:05", texto)
            self.assertIn("52%", texto)
            self.assertIn("paso 3 de 7", texto)

    def test_las_etapas_salen_del_log_y_no_se_regresan(self) -> None:
        self.assertEqual(pa.etapa_de("nada todavía"), -1)
        self.assertEqual(pa.etapa_de("Build del kiosko (unos minutos)..."), 0)
        self.assertEqual(pa.etapa_de("123 INFO: PyInstaller: 6.10"), 1)
        self.assertEqual(pa.etapa_de("190709 INFO: Build complete! The results"), 3)
        self.assertEqual(pa.etapa_de("Publicando a los kioskos..."), 6)
        self.assertEqual(pa.etapa_de("Build del kiosko", actual=3), 3)

    def test_la_barra_avanza_y_solo_llega_al_cien_al_terminar(self) -> None:
        valores = [pa.porcentaje(-1, 0), pa.porcentaje(0, 10), pa.porcentaje(1, 60), pa.porcentaje(3, 0),
                   pa.porcentaje(6, 5)]
        self.assertEqual(valores, sorted(valores))
        self.assertLess(pa.porcentaje(6, 10_000), 1.0)           # nunca promete de más
        self.assertEqual(pa.porcentaje(6, 0, terminado=True), 1.0)

    def test_abrir_pos_envuelve_el_build_despues_del_pull(self) -> None:
        texto = (SCRIPTS / "abrir_pos.bat").read_text(encoding="utf-8")
        linea = next(l for l in texto.splitlines() if "--mientras" in l)
        self.assertIn("actualizar_seguro.bat --al-abrir", linea)
        # cmd lee el .bat por posición y el pull lo puede cambiar: lo nuevo va después del pull.
        self.assertGreater(texto.index("--mientras"), texto.index("git pull"))


if __name__ == "__main__":
    unittest.main()
