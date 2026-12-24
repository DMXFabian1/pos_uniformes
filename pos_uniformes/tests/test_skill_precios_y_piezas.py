"""Scripts de las skills «analisis-precios» y «piezas-por-escuela» (2026-12-03).

Los dos son de solo lectura contra la caja. Cada prueba arma una mini caja
SQLite en un archivo temporal y corre el script como lo corre Claude
(`--db-url sqlite:///…`), dentro del mismo proceso.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import shutil
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from sqlalchemy import create_engine, select

from pos_uniformes.database.models import Variante
from tests._ayuda_mini_caja import MiniCaja

RAIZ = Path(__file__).resolve().parents[2]
SKILLS = RAIZ / ".claude" / "skills"


def _cargar(skill: str, nombre: str):
    carpeta = SKILLS / skill / "scripts"
    spec = importlib.util.spec_from_file_location(f"skill_{nombre}", carpeta / f"{nombre}.py")
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


class _Base(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="skill_precios_"))
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))
        self.url = f"sqlite:///{self.tmp / 'mini.db'}"
        self.engine = create_engine(self.url)
        self.addCleanup(self.engine.dispose)
        caja = MiniCaja(self.engine)
        # Jaral: Playera 10 más barata que las demás ($189 contra $199) y GD a $150.
        jaral = caja.productos[("Ignacio Allende (Jaral)", "Playera")].id
        tallas = {v.talla: v for v in caja.s.scalars(select(Variante).where(Variante.producto_id == jaral))}
        tallas["10"].precio_venta = Decimal(189)
        tallas["GD"].precio_venta = Decimal(150)
        self.sku_10, self.sku_gd = tallas["10"].sku, tallas["GD"].sku
        self.precio_antes = {v.sku: v.precio_venta for v in caja.s.scalars(select(Variante))}
        caja.s.commit()
        caja.s.close()

    def correr(self, skill: str, nombre: str, *args: str) -> str:
        modulo = _cargar(skill, nombre)
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            codigo = modulo.main(["--db-url", self.url, *args])
        self.assertEqual(codigo, 0)
        return salida.getvalue()

    def precios(self) -> dict[str, Decimal]:
        with self.engine.connect() as con:
            return {s: p for s, p in con.execute(select(Variante.sku, Variante.precio_venta))}


class AnalisisPrecios(_Base):
    def test_encuentra_lo_que_sale_de_la_escalera_y_no_escribe(self) -> None:
        texto = self.correr("analisis-precios", "analizar_precios",
                            "--secciones", "escalera,tallas,cinco_nueve,raros")
        self.assertIn("10 $189→$199", texto)
        self.assertIn("GD $150→$235", texto)
        self.assertIn("MD $225 > GD $150", texto)  # la talla grande cuesta menos
        self.assertIn("$150 (¿$155?)", texto)
        self.assertEqual(self.precios(), self.precio_antes)

    def test_plan_solo_sube_y_deja_respaldo(self) -> None:
        carpeta = self.tmp / "plan"
        self.correr("analisis-precios", "analizar_precios", "--secciones", "escalera", "--plan", str(carpeta))
        plan = json.loads((carpeta / "plan_normalizar.json").read_text(encoding="utf-8"))
        por_sku = {c["sku"]: c["precio"] for c in plan["cambios"]}
        self.assertEqual(por_sku, {self.sku_10: 199.0, self.sku_gd: 235.0})
        self.assertTrue(plan["referencia"].startswith("PRECIO-"))
        respaldo = (carpeta / "respaldo_precios.csv").read_text(encoding="utf-8")
        self.assertIn(f"{self.sku_gd},150", respaldo)
        self.assertEqual(self.precios(), self.precio_antes)

    def test_el_plan_pasa_la_vista_previa_de_aplicar_precios(self) -> None:
        carpeta = self.tmp / "plan"
        self.correr("analisis-precios", "analizar_precios", "--secciones", "escalera", "--plan", str(carpeta))
        texto = self.correr("cambio-precios-catalogo", "aplicar_precios", str(carpeta / "plan_normalizar.json"))
        self.assertIn("2 suben · 0 bajan", texto)
        self.assertEqual(self.precios(), self.precio_antes)

    def test_plan_no_va_dentro_del_repo(self) -> None:
        with self.assertRaises(SystemExit):
            self.correr("analisis-precios", "analizar_precios", "--secciones", "escalera",
                        "--plan", str(RAIZ / "plan_prueba"))
        self.assertFalse((RAIZ / "plan_prueba").exists())


class PiezasPorEscuela(_Base):
    def setUp(self) -> None:
        super().setUp()
        # Justo Sierra: una falda de niña, opcional, en el grupo Diario.
        from sqlalchemy.orm import Session

        from pos_uniformes.database.models import (
            Escuela, NivelEducativo, Producto, TipoPieza, TipoPrenda, Uniforme, UniformePieza,
        )

        with Session(self.engine) as s:
            esc = s.scalar(select(Escuela).where(Escuela.nombre == "Justo Sierra"))
            molde = s.scalar(select(Producto).where(Producto.escuela_id == esc.id))
            pieza = TipoPieza(nombre="Falda")
            s.add(pieza)
            s.flush()
            falda = Producto(nombre="Falda Tableada Justo Sierra", nombre_base="Falda Tableada Justo Sierra",
                             categoria_id=molde.categoria_id, marca_id=molde.marca_id, escuela_id=esc.id,
                             tipo_prenda_id=s.scalar(select(TipoPrenda.id).where(TipoPrenda.nombre == "Oficial")),
                             tipo_pieza_id=pieza.id, genero="Mujer",
                             nivel_educativo_id=s.scalar(select(NivelEducativo.id).where(NivelEducativo.nombre == "Primaria")))
            s.add(falda)
            s.flush()
            uni = s.scalar(select(Uniforme).where(Uniforme.escuela_id == esc.id))
            s.add(UniformePieza(uniforme_id=uni.id, producto_id=falda.id, grupo="Diario", orden=0, obligatoria=False))
            s.commit()

    def test_cuantas_piezas_lleva_cada_uniforme(self) -> None:
        texto = self.correr("piezas-por-escuela", "piezas_por_escuela")
        # Escuela | Nivel | Piezas | Obligatorias | Diario | Deportivo | Otras | Niño | Niña
        self.assertIn("| Ignacio Allende | Primaria | 7 | 7 | 2 | 5 | 0 | 7 | 7 |", texto)
        self.assertIn("| Justo Sierra | Primaria | 6 | 5 | 1 | 5 | 0 | 5 | 5 |", texto)
        self.assertIn("| Técnica 18 | Secundaria | 1 | 1 |", texto)
        self.assertIn("Lo más común por nivel: Primaria: entre 3 y 7 piezas (5 uniformes)", texto)

    def test_ficha_lista_el_uniforme_con_genero_y_receta(self) -> None:
        texto = self.correr("piezas-por-escuela", "piezas_por_escuela", "--escuela", "Justo Sierra")
        self.assertIn("6 piezas, 5 obligatorias", texto)
        self.assertIn("| Diario | Falda | Falda Tableada Justo Sierra | — | Mujer | opcional | de la escuela | — |", texto)
        self.assertIn("Pants 2pz Deportivo Justo Sierra + Playera Deportiva Justo Sierra", texto)

    def test_existencias_por_escuela(self) -> None:
        texto = self.correr("piezas-por-escuela", "piezas_por_escuela", "--existencias")
        self.assertIn("| Ignacio Allende | Primaria | 7 | 7 |", texto)
        self.assertIn("| Técnica 18 | Secundaria | 1 | 1 | 6 |", texto)

    def test_ficha_dice_lo_que_le_falta_y_no_cuenta_los_conjuntos(self) -> None:
        texto = self.correr("piezas-por-escuela", "piezas_por_escuela", "--escuela", "jaral")
        self.assertIn("# Ignacio Allende (Jaral)", texto)
        self.assertIn("Le falta: Pants Suelto (lo tienen 4 de 4)", texto)
        self.assertIn("(se arma de sus piezas) | 10 | 0 | 0 |", texto)

    def test_escuela_ambigua_pide_el_nombre_completo(self) -> None:
        with self.assertRaises(SystemExit) as error:
            self.correr("piezas-por-escuela", "piezas_por_escuela", "--escuela", "ignacio")
        self.assertIn("varias escuelas", str(error.exception))

    def test_escuelas_sin_una_pieza(self) -> None:
        texto = self.correr("piezas-por-escuela", "piezas_por_escuela", "--pieza", "Chaleco", "--nivel", "Primaria")
        self.assertIn("Chaleco: le falta a 4 de primaria", texto)
        self.assertIn("- Justo Sierra", texto)


if __name__ == "__main__":
    unittest.main()
