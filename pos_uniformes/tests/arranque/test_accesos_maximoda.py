"""Los accesos del Escritorio: «Oficina MAXIMODA» y «Kiosko MAXIMODA».

Dany, 2026-12-02: los íconos salían en blanco en las dos PCs, y «Presupuestos
Satélite genuinamente ya es un kiosko; POS Uniformes pasó a ser mi oficina».
Solo cambia lo visible (nombre e ícono del acceso); carpetas, programas y
archivos se quedan igual. Los .ps1 no corren en la Mac: se revisa el guion.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import patch

from pos_uniformes.scripts import postactualizacion as post

_BASE = Path(__file__).resolve().parents[2]
_SCRIPTS = _BASE / "scripts"


def _leer(nombre: str) -> str:
    return (_SCRIPTS / nombre).read_text(encoding="ascii")   # PowerShell 5.1: solo ASCII


class IconosTests(unittest.TestCase):
    def test_los_dos_iconos_existen_con_todos_los_tamanos(self) -> None:
        from PIL import Image

        for nombre in ("oficina_maximoda.ico", "kiosko_maximoda.ico"):
            with Image.open(_BASE / "assets" / nombre) as im:
                tamanos = {t[0] for t in im.info["sizes"]}
            self.assertTrue({16, 32, 48, 256} <= tamanos, nombre)


class KioskoTests(unittest.TestCase):
    def setUp(self) -> None:
        self.lanzador = _leer("lanzador_satelite.ps1")

    def test_el_build_lleva_el_icono_en_el_bundle(self) -> None:
        build = _leer("build_presupuestos_satelite_windows.ps1")
        self.assertIn('assets\\kiosko_maximoda.ico', build)
        self.assertLess(build.index("kiosko_maximoda.ico"), build.index("Compress-Archive -Path"))

    def test_el_acceso_se_revisa_en_cada_arranque_con_su_icono(self) -> None:
        self.assertIn('"Kiosko MAXIMODA.lnk"', self.lanzador)
        self.assertIn('Join-Path $appDir "kiosko_maximoda.ico"', self.lanzador)
        # Antes solo se creaba si no existía, con el ícono del exe: quedaba en blanco para siempre.
        self.assertIn("$actual.IconLocation -ne $iconLoc", self.lanzador)

    def test_el_acceso_viejo_solo_se_quita_si_abre_este_kiosko(self) -> None:
        i = self.lanzador.index('"Presupuestos Sat*.lnk"')  # también «Satélite» con acento
        bloque = self.lanzador[i:]
        self.assertIn('-like "*lanzador_satelite.bat"', bloque)
        # setup_satelite.ps1 los hacía apuntando directo al exe: por eso no se iban (Dany, 02/12).
        self.assertIn('-like "*PresupuestosSatelite*.exe"', bloque)
        self.assertLess(bloque.index("$esNuestro ="), bloque.index("if ($esNuestro) { Remove-Item"))

    def test_tambien_revisa_el_escritorio_de_todos_los_usuarios(self) -> None:
        self.assertIn('GetFolderPath("CommonDesktopDirectory")', self.lanzador)

    def test_las_marcas_del_lanzador_siguen_en_su_lugar(self) -> None:
        self.assertTrue(self.lanzador.rstrip().endswith("# Fin del lanzador del satelite"))


class OficinaTests(unittest.TestCase):
    def setUp(self) -> None:
        self.ps1 = _leer("crear_accesos_principal.ps1")

    def test_nombre_icono_y_destino(self) -> None:
        self.assertIn('"Oficina MAXIMODA.lnk"', self.ps1)
        self.assertIn("assets\\oficina_maximoda.ico", self.ps1)
        self.assertIn("scripts\\abrir_pos.bat", self.ps1)

    def test_con_solo_si_existe_no_crea_accesos_nuevos(self) -> None:
        self.assertIn("param([switch]$SoloSiExiste)", self.ps1)
        self.assertIn("if ($SoloSiExiste -and -not $habia) { exit 0 }", self.ps1)

    def test_los_viejos_solo_se_quitan_si_son_de_este_repo(self) -> None:
        i = self.ps1.index("foreach ($v in $viejos)")
        self.assertIn("if (Es-Nuestro $v)", self.ps1[i:])

    def test_tambien_deja_el_acceso_del_kiosko_en_la_pc_principal(self) -> None:
        # Dany, 02/12: «oficina maximoda no me crea el acceso directo de satélite en la pc principal».
        i = self.ps1.index('"Kiosko MAXIMODA.lnk"')
        bloque = self.ps1[i - 2000:i + 800]
        self.assertIn('Join-Path $kioskoDir "lanzador_satelite.bat"', bloque)
        self.assertIn('"C:\\pos_updates"', bloque)        # se instala desde lo publicado, como instalar_kiosko_aqui.bat
        self.assertIn("-not (Test-Path $kiosko)", bloque)    # solo si falta: no pisa uno que ya exista
        self.assertIn("assets\\kiosko_maximoda.ico", bloque)

    def test_el_acceso_del_kiosko_va_antes_de_salir_por_solo_si_existe(self) -> None:
        self.assertLess(self.ps1.index('"Kiosko MAXIMODA.lnk"'), self.ps1.index("if ($SoloSiExiste -and -not $habia) { exit 0 }"))

    def test_los_viejos_se_buscan_con_sus_copias_y_en_el_escritorio_publico(self) -> None:
        self.assertIn('$_.BaseName -like "POS Uniformes*"', self.ps1)
        self.assertIn('$_.BaseName -like "Actualizar POS*"', self.ps1)
        self.assertIn('GetFolderPath("CommonDesktopDirectory")', self.ps1)

    def test_es_nuestro_si_abre_algo_dentro_del_pos(self) -> None:
        i = self.ps1.index("function Es-Nuestro")
        cuerpo = self.ps1[i:self.ps1.index("\n}\n", i)]
        self.assertIn('$t -like "$repo\\*"', cuerpo)
        self.assertIn('$a -like "*$repo\\*"', cuerpo)
        self.assertIn('$t -like "*\\POSUniformes-*.exe"', cuerpo)   # la «M negra»: el POS empaquetado

    def test_cada_actualizacion_corrige_el_acceso_sin_crear_uno(self) -> None:
        llamadas: list[list[str]] = []
        with patch.object(post.sys, "platform", "win32"), patch.object(post, "version_aplicada", return_value=post.INFRA_VERSION), \
                patch.object(post, "limpiar_registro_satelites", return_value=[]), \
                patch.object(post, "_correr", side_effect=lambda cmd, **_: llamadas.append(cmd) or True):
            hechos = post.aplicar()
        self.assertEqual(len(llamadas), 1)
        self.assertTrue(llamadas[0][-2].endswith("crear_accesos_principal.ps1"))
        self.assertEqual(llamadas[0][-1], "-SoloSiExiste")
        self.assertFalse(any("Escritorio" in h for h in hechos))

    def test_si_falla_se_anota_y_la_actualizacion_sigue(self) -> None:
        with patch.object(post.sys, "platform", "win32"), patch.object(post, "version_aplicada", return_value=post.INFRA_VERSION), \
                patch.object(post, "limpiar_registro_satelites", return_value=[]), \
                patch.object(post, "_correr", return_value=False):
            hechos = post.aplicar()
        self.assertTrue(any("Oficina MAXIMODA" in h for h in hechos))


if __name__ == "__main__":
    unittest.main()
