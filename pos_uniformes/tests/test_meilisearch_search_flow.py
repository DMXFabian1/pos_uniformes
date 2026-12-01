"""Tests del flujo de búsqueda con Meilisearch.

Bug original: los consumidores re-filtraban los hits de Meilisearch con un
"todas las palabras como substring" — eso mataba la tolerancia a typos y los
sinónimos ("camisa balnca" → 0 resultados aunque Meilisearch la encontraba).
El fix: matchingStrategy=all en el motor (exige todas las palabras CON typos
y sinónimos) y el filtro local de texto solo corre como fallback sin Meili.
"""

from __future__ import annotations

import os
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class IndexSettingsTests(unittest.TestCase):
    def test_genero_is_searchable(self) -> None:
        from pos_uniformes.services.meilisearch_service import index_settings

        self.assertIn("genero", index_settings()["searchableAttributes"])

    def test_level_gender_and_color_synonyms_present(self) -> None:
        from pos_uniformes.services.meilisearch_service import index_settings

        synonyms = index_settings()["synonyms"]
        self.assertIn("secundaria", synonyms["sec"])
        self.assertIn("primaria", synonyms["prim"])
        self.assertIn("preescolar", synonyms["kinder"])
        self.assertIn("mujer", synonyms["niña"])
        self.assertIn("hombre", synonyms["niño"])
        self.assertIn("azul marino", synonyms["marino"])
        self.assertIn("moño", synonyms["corbatin"])

    def test_typo_tolerance_still_disabled_on_sku(self) -> None:
        from pos_uniformes.services.meilisearch_service import index_settings

        self.assertIn("sku", index_settings()["typoTolerance"]["disableOnAttributes"])


class IndexDataTests(unittest.TestCase):
    """2026-09-09: nivel/atributo/escudo indexados, sku corto, ranking por stock y ventas."""

    def test_settings_traen_campos_nuevos(self) -> None:
        from pos_uniformes.services.meilisearch_service import index_settings

        st = index_settings()
        for campo in ("nivel_educativo", "atributo", "escudo", "sku_num"):
            self.assertIn(campo, st["searchableAttributes"])
        for campo in ("talla", "color", "en_stock"):
            self.assertIn(campo, st["filterableAttributes"])
        self.assertEqual(st["rankingRules"][-2:], ["en_stock:desc", "ventas_60d:desc"])
        self.assertIn("sku_num", st["typoTolerance"]["disableOnAttributes"])
        self.assertIn("obscuro", st["synonyms"]["oscuro"])
        self.assertIn("telesecundaria", st["synonyms"]["tele"])

    def test_orden_talla_y_sku_numero(self) -> None:
        from pos_uniformes.services.meilisearch_service import orden_talla, sku_numero

        tallas = ["GD", "16", "4", "CH", "13-18", "EXG", "Uni", "8", "MD"]
        self.assertEqual(sorted(tallas, key=orden_talla), ["4", "8", "16", "CH", "MD", "GD", "EXG", "Uni", "13-18"])
        self.assertEqual(sku_numero("SKU000621"), "621")
        self.assertEqual(sku_numero("SIN-CODIGO"), "")

    def test_documento_variante(self) -> None:
        from types import SimpleNamespace

        from pos_uniformes.services.meilisearch_service import documento_variante

        p = SimpleNamespace(
            id=7, nombre="Camisa Manga Corta Blanca | Oficial | Camisa", nombre_base="Camisa Manga Corta Blanca",
            categoria=SimpleNamespace(nombre="Camisas"), marca=SimpleNamespace(nombre="Prowear"),
            escuela=None, escuela_id=None, tipo_pieza=SimpleNamespace(nombre="Camisa"), tipo_pieza_id=3,
            tipo_prenda=SimpleNamespace(nombre="Oficial"), tipo_prenda_id=2,
            nivel_educativo=SimpleNamespace(nombre="Secundaria"), atributo=SimpleNamespace(nombre="Manga Corta"),
            escudo="Con Escudo", genero="Unisex",
        )
        v = SimpleNamespace(id=99, sku="SKU000230", talla="14", color="Blanca", precio_venta=180, stock_actual=0, activo=True)
        d = documento_variante(p, v, {"SKU000230": 14})
        self.assertEqual(d["sku_num"], "230")
        self.assertEqual(d["talla_orden"], 14)
        self.assertEqual(d["en_stock"], 0)
        self.assertEqual(d["ventas_60d"], 14)
        self.assertEqual(d["nivel_educativo"], "Secundaria")
        self.assertEqual(d["atributo"], "Manga Corta")
        self.assertEqual(d["escudo"], "Con Escudo")
        self.assertEqual(d["modo"], "basics")

    def test_ventas_por_sku_sin_postgres_devuelve_vacio(self) -> None:
        from unittest.mock import MagicMock

        from pos_uniformes.services.meilisearch_service import ventas_por_sku

        session = MagicMock()
        session.get_bind.return_value.dialect.name = "sqlite"
        self.assertEqual(ventas_por_sku(session), {})


class EnsureRunningTests(unittest.TestCase):
    """Auto-arranque silencioso: sin binario instalado NO descarga nada."""

    def test_returns_true_if_already_running(self) -> None:
        from pos_uniformes.services import meilisearch_service

        with patch.object(meilisearch_service, "is_available", return_value=True):
            self.assertTrue(meilisearch_service.ensure_running())

    def test_missing_binary_returns_false_without_downloading(self) -> None:
        from pos_uniformes.services import meilisearch_service

        with patch.object(meilisearch_service, "is_available", return_value=False), patch.object(
            meilisearch_service, "_start_binary"
        ) as start:
            result = meilisearch_service.ensure_running(install_dir="/ruta/inexistente")
        self.assertFalse(result)
        start.assert_not_called()

    def test_starts_binary_when_installed(self) -> None:
        import tempfile
        from pathlib import Path

        from pos_uniformes.services import meilisearch_service

        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "meilisearch.exe").write_bytes(b"")
            with patch.object(meilisearch_service, "is_available", return_value=False), patch.object(
                meilisearch_service, "_start_binary", return_value=True
            ) as start:
                result = meilisearch_service.ensure_running(install_dir=tmp)
            self.assertTrue(result)
            start.assert_called_once()


class SearchUsesMatchingStrategyAllTests(unittest.TestCase):
    def test_search_requests_all_words_matching(self) -> None:
        from pos_uniformes.services import meilisearch_service

        fake_index = Mock()
        fake_index.search.return_value = {"hits": [{"sku": "SKU-1"}]}
        with patch.object(meilisearch_service, "_indice_de_busqueda", return_value=fake_index):
            hits = meilisearch_service.search("camisa blanca")
        self.assertEqual(hits, [{"sku": "SKU-1"}])
        _query, opts = fake_index.search.call_args.args
        self.assertEqual(opts.get("matchingStrategy"), "all")


class BuscadorQueNoContestaTests(unittest.TestCase):
    """25-nov: Meilisearch prendido pero sin contestar trabó el kiosko armando
    un presupuesto (Windows lo cerró). Nunca se espera sin límite."""

    def setUp(self) -> None:
        from pos_uniformes.services import meilisearch_service as ms

        self.ms = ms
        self._antes = (ms._client, ms._buscador, ms._client_checked_at)
        ms._client, ms._buscador, ms._client_checked_at = None, None, 0

    def tearDown(self) -> None:
        self.ms._client, self.ms._buscador, self.ms._client_checked_at = self._antes

    def test_la_busqueda_y_el_health_esperan_poco_e_indexar_mas(self) -> None:
        creados = []

        def _cliente(url, key, timeout=None):
            c = Mock()
            creados.append(timeout)
            return c

        with patch("meilisearch.Client", side_effect=_cliente):
            self.assertTrue(self.ms.is_available())
        self.assertNotIn(None, creados)
        self.assertEqual(creados[0], self.ms.TIEMPO_BUSQUEDA_SEG)
        self.assertLessEqual(self.ms.TIEMPO_BUSQUEDA_SEG, 2)
        self.assertIn(self.ms.TIEMPO_INDEXAR_SEG, creados)

    def test_si_no_contesta_las_siguientes_van_al_catalogo_local_sin_esperar(self) -> None:
        lento = Mock()
        lento.index.return_value.search.side_effect = TimeoutError("read timed out")
        with patch("meilisearch.Client", return_value=lento):
            self.assertTrue(self.ms.is_available())
            self.assertEqual(self.ms.search("pantalon cqa"), [])
            # Ya no se vuelve a preguntar en cada letra: se da por caído.
            self.assertFalse(self.ms.is_available())
            self.assertEqual(self.ms.search("pantalon cq"), [])
        self.assertEqual(lento.index.return_value.search.call_count, 1)

    def test_se_vuelve_a_probar_pasado_el_intervalo(self) -> None:
        lento = Mock()
        lento.index.return_value.search.side_effect = TimeoutError("read timed out")
        with patch("meilisearch.Client", return_value=lento):
            self.ms.search("pantalon")
            self.ms._client_checked_at -= self.ms._CLIENT_RETRY_INTERVAL + 1
            self.assertTrue(self.ms.is_available())

    def test_el_dialogo_busca_local_si_meili_no_contesta(self) -> None:
        from PyQt6.QtWidgets import QApplication

        self.app = QApplication.instance() or QApplication([])   # que viva toda la prueba
        from pos_uniformes.ui.dialogs.quick_product_search_dialog import QuickProductSearchDialog

        lento = Mock()
        lento.index.return_value.search.side_effect = TimeoutError("read timed out")
        with patch("meilisearch.Client", return_value=lento):
            dlg = QuickProductSearchDialog(catalog_rows=[_catalog_row("SKU-1", "Pantalon Gabardina")])
            dlg._search_input.setText("pantalon")
            dlg._run_search()
        self.assertEqual([r["sku"] for r in dlg._result_rows], ["SKU-1"])


def _catalog_row(sku: str, nombre: str, color: str = "Blanco") -> dict:
    return {
        "sku": sku,
        "producto_nombre_base": nombre,
        "talla": "6",
        "color": color,
        "escuela_nombre": "General",
        "tipo_prenda_nombre": "",
        "tipo_pieza_nombre": "Camisa",
        "producto_activo": True,
        "variante_activo": True,
        "precio_venta": "100.00",
    }


class QuickSearchTypoSurvivalTests(unittest.TestCase):
    """El resultado de Meilisearch con typo NO debe morir en el filtro local."""

    @classmethod
    def setUpClass(cls) -> None:
        from PyQt6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def _make_dialog(self, rows: list[dict]):
        from pos_uniformes.ui.dialogs.quick_product_search_dialog import QuickProductSearchDialog

        return QuickProductSearchDialog(catalog_rows=rows)

    def test_typo_query_keeps_meilisearch_hit(self) -> None:
        rows = [
            _catalog_row("SKU-1", "Camisa Blanca"),
            _catalog_row("SKU-2", "Pants Rojo", color="Rojo"),
        ]
        dialog = self._make_dialog(rows)
        dialog._search_input.setText("camisa balnca")  # typo intencional
        with patch(
            "pos_uniformes.services.meilisearch_service.is_available", return_value=True
        ), patch(
            "pos_uniformes.services.meilisearch_service.search",
            return_value=[{"sku": "SKU-1"}],
        ):
            dialog._run_search()
        # Antes: el filtro local exigía el substring "balnca" → 0 resultados.
        self.assertEqual([r["sku"] for r in dialog._result_rows], ["SKU-1"])

    def test_local_fallback_still_filters_by_all_terms(self) -> None:
        rows = [
            _catalog_row("SKU-1", "Camisa Blanca"),
            _catalog_row("SKU-2", "Camisa Roja", color="Rojo"),
        ]
        dialog = self._make_dialog(rows)
        dialog._search_input.setText("camisa blanca")
        with patch(
            "pos_uniformes.services.meilisearch_service.is_available", return_value=False
        ):
            dialog._run_search()
        self.assertEqual([r["sku"] for r in dialog._result_rows], ["SKU-1"])

    def test_meili_path_still_excludes_inactive_rows(self) -> None:
        inactive = _catalog_row("SKU-3", "Camisa Blanca")
        inactive["variante_activo"] = False
        dialog = self._make_dialog([_catalog_row("SKU-1", "Camisa Blanca"), inactive])
        dialog._search_input.setText("camisa")
        with patch(
            "pos_uniformes.services.meilisearch_service.is_available", return_value=True
        ), patch(
            "pos_uniformes.services.meilisearch_service.search",
            return_value=[{"sku": "SKU-1"}, {"sku": "SKU-3"}],
        ):
            dialog._run_search()
        self.assertEqual([r["sku"] for r in dialog._result_rows], ["SKU-1"])


class SatelliteCatalogSearchTests(unittest.TestCase):
    """El catálogo del satélite no re-aplica el texto cuando Meilisearch ya lo resolvió."""

    @classmethod
    def setUpClass(cls) -> None:
        from PyQt6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_search_text_not_reapplied_when_meili_used(self) -> None:
        from pos_uniformes.ui.kiosko.quote_satellite_window import QuoteSatelliteWindow

        window = QuoteSatelliteWindow(user_id=1)
        window.catalog_snapshot_rows = [{"sku": "SKU-1"}]
        window.catalog_search_input.setText("camisa balnca")
        captured: dict = {}

        def _fake_browser(**kwargs):
            captured.update(kwargs)
            return (), Mock(status_label="")

        with patch(
            "pos_uniformes.services.meilisearch_service.is_available", return_value=True
        ), patch(
            "pos_uniformes.services.meilisearch_service.search",
            return_value=[{"sku": "SKU-1"}],
        ), patch(
            "pos_uniformes.ui.kiosko.quote_satellite_catalogo.build_quote_catalog_browser",
            side_effect=_fake_browser,
        ):
            window._refresh_catalog_browser()

        self.assertEqual(captured.get("search_text"), "")
        self.assertEqual([r["sku"] for r in captured.get("snapshot_rows", [])], ["SKU-1"])


class AutostartRunsOfflineTests(unittest.TestCase):
    """El auto-arranque de Meilisearch NO debe depender de la PC principal.

    Bug original: autostart_and_reindex() estaba dentro de la rama online del
    arranque — si el satélite encendía antes que la PC principal, Meilisearch
    nunca se levantaba y las empleadas se quedaban sin búsqueda con typos.
    """

    def test_autostart_is_called_before_db_probe_in_entry_point(self) -> None:
        from pathlib import Path

        import pos_uniformes.presupuestos_satelite_main as entry

        source = Path(entry.__file__).read_text(encoding="utf-8")
        autostart_pos = source.index("autostart_and_reindex()")
        probe_pos = source.index("connection_available = esperar_base(")
        self.assertLess(
            autostart_pos,
            probe_pos,
            "autostart_and_reindex() debe correr ANTES del probe de DB para "
            "que Meilisearch levante también en modo offline",
        )


if __name__ == "__main__":

    unittest.main()
