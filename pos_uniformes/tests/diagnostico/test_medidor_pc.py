"""Medidor MAXIMODA (2026-12-16): medir el programa en las PCs de la tienda.

Daniel: «siento que si hacemos las pruebas aquí es muy probable que nada
falle, esta PC tiene muchos más recursos y mejor SSD que las otras máquinas».
El medidor corre en la principal (`scripts\\medir_pc.bat`) y en los kioskos
(`…exe --medir`). Lo que se cuida aquí:

- Solo LEE (lo prueba `test_medidor_pc_solo_lectura.py`).
- Nunca truena: una falla se cuenta y sale en el reporte.
- Lee bien lo que el medidor de trabas ya deja en `kiosko.log`.
- No deja basura: los archivos de prueba del disco se borran.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pos_uniformes.services.diagnostico import medidor_pc_runner as runner
from pos_uniformes.services.diagnostico import medidor_pc_service as svc
from pos_uniformes.services.diagnostico.medidor_pc_service import Medida, cronometrar

RAIZ = Path(__file__).resolve().parents[2]


class _Reloj:
    """Avanza 10 ms cada vez que se lee."""

    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        self.t += 0.010
        return self.t


class CronometrarTests(unittest.TestCase):
    def test_anota_cada_vuelta(self):
        m = cronometrar(Medida("x", "X", ""), lambda: None, 4, reloj=_Reloj())
        self.assertEqual(m.veces, 4)
        self.assertAlmostEqual(m.mediana_ms, 10.0)
        self.assertEqual(m.fallas, 0)

    def test_una_falla_no_tumba_y_se_cuenta(self):
        llamadas = iter([None, ValueError("se cayó"), None])

        def accion():
            r = next(llamadas)
            if isinstance(r, Exception):
                raise r

        m = cronometrar(Medida("x", "X", ""), accion, 3)
        self.assertEqual((m.veces, m.fallas), (2, 1))
        self.assertIn("se cayó", m.error)

    def test_deja_de_intentar_tras_tres_fallas_seguidas(self):
        llamadas = []

        def accion():
            llamadas.append(1)
            raise ConnectionError("la caja no contesta")

        m = cronometrar(Medida("x", "X", ""), accion, 20)
        self.assertEqual(len(llamadas), 3)
        self.assertEqual(m.semaforo(), "NO SE PUDO")


class SemaforoTests(unittest.TestCase):
    def test_umbrales(self):
        self.assertEqual(svc.semaforo_de(50), "VERDE")
        self.assertEqual(svc.semaforo_de(100), "AMARILLO")
        self.assertEqual(svc.semaforo_de(499), "AMARILLO")
        self.assertEqual(svc.semaforo_de(500), "ROJO")

    def test_se_juzga_por_el_peor_caso(self):
        m = Medida("x", "X", "", tiempos_ms=[5, 5, 5, 5, 900])
        self.assertEqual(m.semaforo(), "ROJO")

    def test_trabajo_de_fondo_sin_semaforo(self):
        m = Medida("x", "X", "", tiempos_ms=[3000], con_semaforo=False)
        self.assertEqual(m.semaforo(), "")


_LOG = """\
2026-12-14 10:00:00,000 INFO [12] medidor_de_trabas: Medidor de trabas activo (avisa a los 2 s sin responder).
2026-12-14 10:05:00,000 WARNING [12] medidor_de_trabas: La pantalla lleva 2.1 s sin responder. Estaba en:
  File "C:\\x\\_internal\\pos_uniformes\\ui\\views\\quick_sale_view.py", line 1082, in _lookup_sku
    return finder(sku)
  File "C:\\x\\_internal\\sqlalchemy\\engine\\base.py", line 10, in connect
    return self._connect()
  File "C:\\x\\_internal\\pos_uniformes\\utils\\medidor_de_trabas.py", line 50, in pila_del_hilo
2026-12-14 10:05:03,500 WARNING [12] medidor_de_trabas: La pantalla volvió a responder tras 3.5 s trabada.
2026-12-15 09:00:00,000 WARNING [12] medidor_de_trabas: La pantalla lleva 2.0 s sin responder. Estaba en:
  File "C:\\x\\_internal\\pos_uniformes\\ui\\views\\quick_sale_view.py", line 1082, in _lookup_sku
2026-12-15 09:00:09,000 WARNING [12] medidor_de_trabas: La pantalla volvió a responder tras 9.0 s trabada.
"""

_FALLAS = """\

=== Kiosko abierto 2026-12-14 08:00:00 ===
Windows fatal exception: access violation

=== Kiosko abierto 2026-12-14 08:10:00 ===
"""


class ResumirLogTests(unittest.TestCase):
    def test_cuenta_trabas_duracion_y_lugar(self):
        r = svc.resumir_log_kiosko(_LOG.splitlines(), _FALLAS.splitlines())
        self.assertEqual(r.trabas, 2)
        self.assertEqual(r.peor_s, 9.0)
        self.assertEqual(r.segundos_total, 12.5)
        self.assertEqual(r.por_dia, {"2026-12-14": 1, "2026-12-15": 1})
        # El lugar es NUESTRO código más cercano, no SQLAlchemy ni el propio medidor.
        self.assertEqual(r.donde, [("ui/views/quick_sale_view.py:1082 (_lookup_sku)", 2)])
        self.assertEqual((r.aperturas, r.cierres_de_golpe), (2, 1))

    def test_log_vacio(self):
        r = svc.resumir_log_kiosko([], [])
        self.assertEqual((r.trabas, r.donde), (0, []))

    def test_lee_los_logs_rotados_del_kiosko(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        logs = tmp / "PresupuestosSatelite" / "logs"
        logs.mkdir(parents=True)
        partes = _LOG.splitlines(keepends=True)
        (logs / "kiosko.log.1").write_text("".join(partes[:7]), encoding="utf-8")
        (logs / "kiosko.log").write_text("".join(partes[7:]), encoding="utf-8")
        (logs / "kiosko_fallas.log").write_text(_FALLAS, encoding="utf-8")
        with mock.patch.dict(os.environ, {"APPDATA": str(tmp)}), \
                mock.patch("pos_uniformes.utils.config.satellite_data_dir", return_value=tmp / "nada"):
            datos = runner.leer_trabas()
        self.assertTrue(datos["encontrado"])
        self.assertEqual((datos["trabas"], datos["peor_s"]), (2, 9.0))

    def test_sin_logs_lo_dice(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        with mock.patch.dict(os.environ, {"APPDATA": str(tmp)}), \
                mock.patch("pos_uniformes.utils.config.satellite_data_dir", return_value=tmp):
            self.assertEqual(runner.leer_trabas(), {"encontrado": False})


def _reporte(nombre: str, mediana: float) -> dict:
    return {
        "modo": "Kiosko", "fecha": "2026-12-16 18:00", "version_programa": "16 dic",
        "maquina": {"nombre": nombre, "procesador": "AMD A4-7210"},
        "secciones": [{"titulo": "Procesador", "nota": "", "medidas": [
            Medida("cpu", "Trabajo fijo", "", tiempos_ms=[mediana], con_semaforo=False).a_dict(),
            Medida("membresia_leer", "Membresía", "", tiempos_ms=[mediana / 2, 700]).a_dict(),
        ]}],
        "trabas": {"encontrado": True, "trabas": 1, "peor_s": 3.5, "segundos_total": 3.5,
                   "por_dia": {"2026-12-15": 1}, "donde": [["ui/x.py:1 (f)", 1]],
                   "cierres_de_golpe": 0, "aperturas": 2},
        "duracion_s": 40,
    }


class ReporteTests(unittest.TestCase):
    def test_texto_legible(self):
        texto = svc.armar_reporte_texto(_reporte("KIOSKO1", 300))
        self.assertIn("MEDIDOR MAXIMODA — KIOSKO1", texto)
        self.assertIn("Solo LEE", texto)
        self.assertIn("AMD A4-7210", texto)
        self.assertIn("ROJO", texto)  # la membresía tuvo una espera de 700 ms
        self.assertIn("Trabas de 2 s o más: 1", texto)
        self.assertIn("1× ui/x.py:1 (f)", texto)

    def test_comparar_dice_cuantas_veces_mas_lento(self):
        texto = svc.comparar(_reporte("MAC", 100), _reporte("KIOSKO1", 600))
        self.assertIn("×6.0", texto)
        self.assertIn("KIOSKO1 contra MAC", texto)

    def test_guardar_txt_y_json(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        txt, js = runner.guardar_reporte(_reporte("KIOSKO1", 300), tmp)
        self.assertTrue(txt.name.startswith("medicion_KIOSKO1_"))
        self.assertEqual(json.loads(js.read_text(encoding="utf-8"))["maquina"]["nombre"], "KIOSKO1")

    def test_juntar_lo_de_los_kioskos_sin_pisar(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        origen, destino = tmp / "compartida", tmp / "reportes"
        origen.mkdir()
        (origen / "medicion_K1_x.txt").write_text("nuevo", encoding="utf-8")
        (origen / "medicion_K1_x.json").write_text("{}", encoding="utf-8")
        (origen / "otra_cosa.txt").write_text("no", encoding="utf-8")
        destino.mkdir()
        (destino / "medicion_K1_x.txt").write_text("ya estaba", encoding="utf-8")
        traidos = runner.juntar_de_kioskos(origen, destino)
        self.assertEqual([t.name for t in traidos], ["medicion_K1_x.json"])
        self.assertEqual((destino / "medicion_K1_x.txt").read_text(encoding="utf-8"), "ya estaba")


class MaquinaYDiscoTests(unittest.TestCase):
    def test_trabajo_fijo_siempre_igual(self):
        filas = runner._filas_de_prueba(500)
        self.assertEqual(filas, runner._filas_de_prueba(500))
        self.assertEqual(runner.trabajo_fijo(filas), runner.trabajo_fijo(filas))

    def test_disco_no_deja_basura(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        medidas = runner.medir_disco(tmp)
        self.assertEqual([m.veces for m in medidas], [5, 5, 100])
        self.assertEqual(list(tmp.iterdir()), [])

    def test_describir_maquina_no_truena(self):
        datos = runner.describir_maquina(Path(tempfile.gettempdir()))
        self.assertTrue(datos["nombre"])
        self.assertTrue(datos["nucleos"])

    def test_catalogo_guardado_se_lee_de_appdata(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        ruta = tmp / "PresupuestosSatelite" / "data" / "catalog_cache.json"
        ruta.parent.mkdir(parents=True)
        ruta.write_text(json.dumps({"rows": [{"sku": "SKU1"}, {"sku": "SKU2"}]}), encoding="utf-8")
        with mock.patch.dict(os.environ, {"APPDATA": str(tmp)}), mock.patch(
            "pos_uniformes.services.catalogo.catalog_local_cache_service._cache_path",
            return_value=tmp / "no_existe.json",
        ):
            medidas, filas, donde = runner.medir_catalogo_local()
        self.assertEqual(len(filas), 2)
        self.assertEqual([m.clave for m in medidas], ["catalogo_cargar", "catalogo_indice"])
        self.assertEqual(donde, str(ruta))

    def test_sin_red_no_intenta_la_base(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        sin_red = Medida("red_tcp", "Red", "", error="no contesta")
        with mock.patch.object(runner, "medir_red", return_value=sin_red), \
                mock.patch.object(runner, "medir_base") as base, \
                mock.patch.object(runner, "medir_disco", return_value=[]), \
                mock.patch.object(runner, "leer_trabas", return_value={"encontrado": False}), \
                mock.patch.object(runner, "_filas_de_prueba", return_value=[]):
            datos = runner.medir_todo(tmp / "trabajo", modo="prueba")
        base.assert_not_called()
        caja = [s for s in datos["secciones"] if s["titulo"].startswith("Caja")][0]
        self.assertIn("no contestó", caja["nota"])


class ArranqueTests(unittest.TestCase):
    def test_kiosko_entiende_medir_antes_del_candado(self):
        fuente = (RAIZ / "presupuestos_satelite_main.py").read_text(encoding="utf-8")
        principal = fuente[fuente.index("def main() -> int:"):]
        self.assertIn('if "--medir" in sys.argv:', principal)
        self.assertLess(principal.index('"--medir"'), principal.index("QLockFile"))

    def test_el_reporte_dice_si_es_la_mac_o_la_tienda(self):
        from pos_uniformes.scripts.medir_pc import modo_de_esta_pc

        self.assertEqual(modo_de_esta_pc("darwin"), "Mac (referencia)")
        self.assertEqual(modo_de_esta_pc("win32"), "PC principal")

    def test_bats_y_publicacion(self):
        kiosko = (RAIZ / "scripts" / "medir_kiosko.bat").read_text(encoding="utf-8")
        self.assertIn("--medir", kiosko)
        pc = (RAIZ / "scripts" / "medir_pc.bat").read_text(encoding="utf-8")
        self.assertIn("pos_uniformes.scripts.medir_pc", pc)
        publicar = (RAIZ / "scripts" / "publicar_satelite.ps1").read_text(encoding="utf-8")
        self.assertIn('Publicar-Archivo "medir_kiosko.bat" -Opcional', publicar)


if __name__ == "__main__":
    unittest.main()
