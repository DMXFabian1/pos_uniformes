"""El kiosko se actualiza copiando solo lo que cambió y sin quedar a medias.

Dany, 2026-12-02: el kiosko (PC humilde) copiaba los ~300 MB en cada
actualización y salió ERROR 32 con un .dll en uso. «El punto es que sea
sumamente seguro y eficiente.» Los .ps1 no corren en la Mac: se revisa el
guion (el orden de los pasos es lo que lo hace seguro) y que la PC principal
y el kiosko hablen el mismo formato de MANIFIESTO.txt.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"


def _leer(nombre: str) -> str:
    return (_SCRIPTS / nombre).read_bytes().decode("ascii").replace("\r\n", "\n")


def _funcion(texto: str, nombre: str) -> str:
    return texto.split(f"function {nombre}", 1)[1].split("\nfunction ", 1)[0]


class PublicarSoloLoQueCambioTests(unittest.TestCase):
    def setUp(self) -> None:
        self.pub = _leer("publicar_satelite.ps1")

    def test_lo_identico_conserva_la_fecha_publicada(self) -> None:
        # Mismo tamaño Y misma huella: solo entonces se le pone la fecha de lo publicado.
        i_tam = self.pub.index("(Get-Item -LiteralPath $publicado).Length -eq $f.Length")
        i_hash = self.pub.index("(Get-FileHash -LiteralPath $publicado -Algorithm SHA256).Hash -eq $hash")
        i_fecha = self.pub.index("$f.LastWriteTimeUtc = (Get-Item -LiteralPath $publicado).LastWriteTimeUtc")
        self.assertLess(i_tam, i_hash)
        self.assertLess(i_hash, i_fecha)

    def test_la_lista_va_antes_de_publicar_y_la_version_al_final(self) -> None:
        i_lista = self.pub.index('WriteAllLines((Join-Path $BundleDir "MANIFIESTO.txt")')
        i_copia = self.pub.index("robocopy $BundleDir $publishDir /MIR")
        i_version = self.pub.index('Set-Content -Path (Join-Path $publishDir "VERSION.txt")')
        self.assertLess(i_lista, i_copia)
        self.assertLess(i_copia, i_version)

    def test_la_lista_dice_de_que_version_es(self) -> None:
        self.assertIn('$manifiesto.Add("# version $publishedVersion")', self.pub)
        self.assertIn('$manifiesto.Add("$hash`t$($f.Length)`t$rel")', self.pub)


class KioskoSeguroTests(unittest.TestCase):
    def setUp(self) -> None:
        self.ps1 = _leer("lanzador_satelite.ps1")
        self.bloque = self.ps1[self.ps1.index("if ($versionRemota -and ($versionRemota -ne $versionLocal)) {"):]

    def test_nunca_copia_encima_de_la_app(self) -> None:
        self.assertNotRegex(self.ps1, r"robocopy \$share \$appDir")
        self.assertIn("$codigo = Copy-ConAvance $share $prepDir", self.bloque)

    def test_la_carpeta_aparte_arranca_sin_marca_de_lista(self) -> None:
        # VERSION.txt en la carpeta aparte = «completa y revisada»: se borra antes de copiar.
        i_borra = self.bloque.index('Remove-Item (Join-Path $prepDir "VERSION.txt")')
        i_copia = self.bloque.index("Copy-ConAvance $share $prepDir")
        self.assertLess(i_borra, i_copia)

    def test_orden_copiar_revisar_marcar_cerrar_cambiar(self) -> None:
        pasos = ["Copy-ConAvance $share $prepDir",
                 "Test-CopiaCompleta $prepDir $versionRemota $share",
                 'Copy-Item (Join-Path $share "VERSION.txt") (Join-Path $prepDir "VERSION.txt")',
                 "Close-AppSatelite",
                 "Rename-Item $appDir (Split-Path $viejaDir -Leaf) -ErrorAction Stop",
                 "Rename-Item $prepDir $hoja -ErrorAction Stop"]
        posiciones = [self.bloque.index(p) for p in pasos]
        self.assertEqual(posiciones, sorted(posiciones))

    def test_si_el_segundo_renombre_falla_regresa_la_app(self) -> None:
        captura = self.bloque.split("Rename-Item $prepDir $hoja -ErrorAction Stop", 1)[1].split("} catch {", 1)[1]
        self.assertIn("Rename-Item $viejaDir $hoja", captura.split("throw", 1)[0])

    def test_revisa_tamano_huella_y_que_no_sobre_nada(self) -> None:
        revisar = _funcion(self.ps1, "Test-CopiaCompleta")
        self.assertIn("if ($m.version -ne $version)", revisar)
        self.assertIn("Get-FileHash -LiteralPath $f -Algorithm SHA256", revisar)
        self.assertIn("archivo de mas", revisar)

    def test_un_cambio_interrumpido_se_arregla_al_arrancar(self) -> None:
        arreglo = self.ps1.split("# Arreglo de un cambio de carpetas interrumpido", 1)[1]
        self.assertLess(arreglo.index('Test-Path (Join-Path $prepDir "VERSION.txt")'),
                        arreglo.index("Rename-Item $prepDir $hoja"))
        self.assertLess(self.ps1.index("# Arreglo de un cambio de carpetas interrumpido"),
                        self.ps1.index("$versionLocal = Get-VersionDe $appDir"))

    def test_espera_a_que_la_app_cierre_de_verdad(self) -> None:
        cerrar = _funcion(self.ps1, "Close-AppSatelite")
        self.assertIn('Get-Process "PresupuestosSatelite*"', cerrar.split("for ($i", 1)[1])
        self.assertNotIn("Start-Sleep -Seconds 3", self.ps1)

    def test_la_barra_no_depende_del_idioma_de_windows(self) -> None:
        copiar = _funcion(self.ps1, "Copy-ConAvance")
        self.assertNotIn("New File", copiar.split("#", 1)[0])
        patron = re.search(r"-match '([^']+)'", copiar).group(1)
        regex = re.compile(patron.replace("\\t", "\t"))
        for renglon in ("\t    New File  \t\t     219136\t\\\\srv\\pos_updates\\a\\b.pyd",
                        "\t  Nuevo archivo\t\t   1893\t\\\\srv\\x\\pos_uniformes.env"):
            self.assertTrue(regex.match(renglon), renglon)
        self.assertIsNone(regex.match("2026/12/01 19:12:44 ERROR 32 (0x00000020) Copiando archivo x"))


class MismoFormatoTests(unittest.TestCase):
    def test_el_kiosko_lee_lo_que_escribe_la_principal(self) -> None:
        kiosko = _funcion(_leer("lanzador_satelite.ps1"), "Read-Manifiesto")
        self.assertIn('$l -like "# version *"', kiosko)
        self.assertIn("$l.Substring(10)", kiosko)
        self.assertEqual(len("# version "), 10)
        self.assertIn('$l -split "`t"', kiosko)


if __name__ == "__main__":
    unittest.main()


class PruebaEnWindowsTests(unittest.TestCase):
    """La prueba de punta a punta corre en GitHub con Windows PowerShell 5.1."""

    _PRUEBA = Path(__file__).resolve().parents[1] / "windows" / "probar_actualizacion_kiosko.ps1"
    _FLUJO = Path(__file__).resolve().parents[3] / ".github" / "workflows" / "kiosko-actualizacion.yml"

    def test_la_prueba_es_ascii_con_crlf(self) -> None:
        # PowerShell 5.1 lee sin BOM como ANSI: un acento la rompe.
        crudo = self._PRUEBA.read_bytes()
        crudo.decode("ascii")
        self.assertNotIn(b"\n", crudo.replace(b"\r\n", b""))

    def test_usa_los_guiones_reales_y_no_la_tienda(self) -> None:
        texto = self._PRUEBA.read_bytes().decode("ascii")
        self.assertIn('"publicar_satelite.ps1"', texto)
        self.assertIn('"lanzador_satelite.ps1"', texto)
        self.assertIn("$env:POS_UNIFORMES_UPDATES_DIR = $updates", texto)
        self.assertIn("$env:LOCALAPPDATA = $localApp", texto)
        self.assertNotIn("C:\\pos_updates", texto.split("param(", 1)[1])

    def test_el_flujo_corre_en_windows_con_powershell_51(self) -> None:
        flujo = self._FLUJO.read_text(encoding="utf-8")
        self.assertIn("runs-on: windows-latest", flujo)
        self.assertIn("shell: powershell", flujo)
        self.assertIn("probar_actualizacion_kiosko.ps1", flujo)
        for guion in ("lanzador_satelite.ps1", "publicar_satelite.ps1"):
            self.assertIn(f"pos_uniformes/scripts/{guion}", flujo)


class LoQueSalioEnWindowsTests(unittest.TestCase):
    """Lo que encontró la prueba en Windows (2026-12-02)."""

    def setUp(self) -> None:
        self.lanz = _leer("lanzador_satelite.ps1")

    def test_el_arreglo_del_apagon_va_antes_de_leer_el_servidor(self) -> None:
        # Sin la carpeta de la app no hay .env y se usaría el servidor por defecto.
        self.assertLess(
            self.lanz.index("Arreglo de un cambio de carpetas interrumpido"),
            self.lanz.index('$envFile = Join-Path $appDir "pos_uniformes.env"'),
        )

    def test_lo_que_no_cuadra_se_borra_de_la_preparacion_y_se_reintenta(self) -> None:
        revisar = _funcion(self.lanz, "Test-CopiaCompleta")
        self.assertEqual(revisar.count("Remove-Item -LiteralPath $f -Force"), 2)
        self.assertIn("for ($intento = 1; $intento -le 2; $intento++)", self.lanz)

    def test_publicado_danado_con_la_misma_fecha_recibe_fecha_nueva(self) -> None:
        pub = _leer("publicar_satelite.ps1")
        self.assertIn("$f.LastWriteTimeUtc = [DateTime]::UtcNow", pub)


class ManifiestoEnUtf8Tests(unittest.TestCase):
    """Dany (02/12): en la PC principal el kiosko nunca se actualizaba:
    «No se actualizo: falta _internal\\pos_uniformes\\assets\\qr_icons\\moÃ±o.png».
    La lista se escribe en UTF-8 y PowerShell 5.1 la leía como ANSI."""

    def setUp(self) -> None:
        raiz = Path(__file__).resolve().parents[2]
        self.lanzador = (raiz / "scripts" / "lanzador_satelite.ps1").read_text(encoding="ascii")
        self.prueba = (raiz / "tests" / "windows" / "probar_actualizacion_kiosko.ps1").read_text(encoding="ascii")
        self.publicar = (raiz / "scripts" / "publicar_satelite.ps1").read_text(encoding="utf-8")

    def test_el_lanzador_lee_la_lista_en_utf8(self) -> None:
        inicio = self.lanzador.index("function Read-Manifiesto")
        cuerpo = self.lanzador[inicio:self.lanzador.index("function Test-CopiaCompleta")]
        self.assertIn("[System.Text.Encoding]::UTF8", cuerpo)
        self.assertNotIn("in Get-Content", cuerpo)

    def test_la_pc_principal_la_escribe_en_utf8(self) -> None:
        # WriteAllLines sin codificación = UTF-8 sin BOM.
        self.assertIn('[System.IO.File]::WriteAllLines((Join-Path $BundleDir "MANIFIESTO.txt"), $manifiesto)', self.publicar)

    def test_la_prueba_de_windows_usa_un_nombre_con_enie(self) -> None:
        self.assertIn("[char]0x00F1", self.prueba)
