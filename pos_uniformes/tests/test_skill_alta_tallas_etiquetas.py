"""Scripts de la skill alta-productos: `agregar_tallas` de aplicar_alta.py y etiquetas.py.

Salen de las sesiones del 2026-11-24 al 29: la talla «Infantil» de la Chamarra
Yellowstone (Daniel dijo «Niño», que no existe en la base), la «Juvenil 469» de
la Malboro que ya existía, y el «me pasas el QR?» de la Malla Efecto Piel, que
se generó sin ensuciar `pos_uniformes/generated/`.

Cada prueba arma una mini caja SQLite en un archivo temporal y corre el script
como lo corre Claude (`--db-url sqlite:///…`), dentro del mismo proceso.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from pos_uniformes.database.models import CambioCatalogo, Producto, Variante
from pos_uniformes.services.catalogo.catalog_service import CatalogService
from tests._ayuda_mini_caja import MiniCaja

D = Decimal
RAIZ = Path(__file__).resolve().parents[2]
SCRIPTS = RAIZ / ".claude" / "skills" / "alta-productos" / "scripts"
GENERADOS = RAIZ / "pos_uniformes" / "generated"


def _cargar(nombre: str):
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(f"skill_alta_{nombre}", SCRIPTS / f"{nombre}.py")
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo  # los dataclass del script lo necesitan
    spec.loader.exec_module(modulo)
    return modulo


def _general(caja: MiniCaja, nombre: str, tallas: dict[str, int], color: str = "Surtido",
             colores: tuple[str, ...] = ()) -> Producto:
    """Prenda general (sin escuela), como la Chamarra Tipo Yellowstone."""
    s = caja.s
    p = Producto(nombre=nombre, nombre_base=nombre, categoria_id=caja.cat["Oficial"].id,
                 marca_id=caja.marca.id, tipo_prenda_id=caja.prenda["Básico"].id,
                 tipo_pieza_id=caja.pieza["Chamarra"].id, genero="Unisex")
    s.add(p)
    s.flush()
    for c in colores or (color,):
        for talla, precio in tallas.items():
            caja._sku += 1
            s.add(Variante(producto_id=p.id, sku=f"SKU{caja._sku:06d}", talla=talla, color=c,
                           precio_venta=D(precio), stock_actual=0))
    s.flush()
    return p


def _foto(carpeta: Path) -> dict[str, int]:
    if not carpeta.exists():
        return {}
    return {str(p): p.stat().st_mtime_ns for p in carpeta.rglob("*") if p.is_file()}


class _Base(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="skill_alta_"))
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))
        self.url = f"sqlite:///{self.tmp / 'mini.db'}"
        engine = create_engine(self.url)
        caja = MiniCaja(engine)
        self.yellowstone = _general(caja, "Chamarra Tipo Yellowstone",
                                    {"CH": 549, "MD": 549, "GD": 549, "EXG": 549}).id
        # La Malboro trae Infantil / Juvenil / Adulto: así «Infantil» existe en la base.
        self.malboro = _general(caja, "Chamarra Tipo Malboro", {"Infantil": 429, "Juvenil": 469, "Adulto": 499}).id
        self.short = _general(caja, "Short Deportivo", {"CH": 150, "MD": 150}, colores=("Rojo", "Azul")).id
        # La secuencia va en el último SKU usado: la talla nueva toma el siguiente libre.
        from pos_uniformes.database.models import SkuSequence

        caja.s.scalar(select(SkuSequence)).ultimo_numero = caja._sku
        caja.s.commit()
        self.ultimo_sku = caja._sku
        caja.s.close()
        engine.dispose()
        self.engine = create_engine(self.url)
        self.addCleanup(self.engine.dispose)
        quieto = patch.object(CatalogService, "_avisar_busqueda")
        quieto.start()
        self.addCleanup(quieto.stop)

    def correr(self, modulo: str, *argv: str) -> tuple[int, str]:
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            codigo = _cargar(modulo).main(list(argv))
        return codigo, salida.getvalue()

    def plan(self, *bloques: dict, **spec) -> Path:
        ruta = self.tmp / "plan.json"
        ruta.write_text(json.dumps({"agregar_tallas": list(bloques), **spec}), encoding="utf-8")
        return ruta

    def alta(self, *bloques: dict, aplicar: bool = True, **spec) -> tuple[int, str]:
        args = [str(self.plan(*bloques, **spec)), "--db-url", self.url]
        return self.correr("aplicar_alta", *args, *(["--aplicar"] if aplicar else []))

    def tallas(self, producto_id: int) -> dict[str, Variante]:
        with Session(self.engine) as s:
            return {v.talla: v for v in s.scalars(select(Variante).where(Variante.producto_id == producto_id))}

    def contar(self, modelo) -> int:
        with Session(self.engine) as s:
            return int(s.scalar(select(func.count()).select_from(modelo)))


class AgregarTallasTests(_Base):
    def test_crea_la_talla_con_sku_automatico_y_bitacora(self) -> None:
        codigo, texto = self.alta({"producto_id": self.yellowstone, "tallas": [{"talla": "Infantil", "precio": 289}]})
        self.assertEqual(codigo, 0, texto)
        nueva = self.tallas(self.yellowstone)["Infantil"]
        sku = f"SKU{self.ultimo_sku + 1:06d}"
        self.assertEqual(nueva.sku, sku)
        self.assertEqual(nueva.color, "Surtido")  # el único color de la prenda
        self.assertEqual(nueva.precio_venta, D("289"))
        self.assertEqual(nueva.stock_actual, 0)  # no da existencia
        self.assertIn(sku, texto)
        self.assertIn("$289", texto)
        self.assertIn("fuera del rango", texto)  # $289 contra $549: aviso, no bloquea
        with Session(self.engine) as s:
            obs = s.scalars(select(CambioCatalogo.observacion)).all()
        self.assertIn("Claude (skill alta-productos) · talla agregada", obs)

    def test_por_nombre_y_el_ensayo_no_guarda(self) -> None:
        antes = self.contar(Variante)
        codigo, texto = self.alta({"producto": "Chamarra Tipo Yellowstone",
                                   "tallas": [{"talla": "Infantil", "precio": 289, "costo": 150}]}, aplicar=False)
        self.assertEqual(codigo, 0, texto)
        self.assertIn("ENSAYO", texto)
        self.assertIn(f"SKU{self.ultimo_sku + 1:06d}", texto)
        self.assertEqual(self.contar(Variante), antes)

    def test_talla_que_ya_existe_es_error_con_su_sku_precio_y_existencia(self) -> None:
        antes = self.contar(Variante)
        codigo, texto = self.alta({"producto_id": self.malboro, "tallas": [{"talla": "Juvenil", "precio": 469}]})
        self.assertEqual(codigo, 1)
        juvenil = self.tallas(self.malboro)["Juvenil"]
        self.assertIn(f"ya existe: {juvenil.sku} Juvenil Surtido $469, existencia 0", texto)
        self.assertIn("entradas-inventario", texto)
        self.assertEqual(self.contar(Variante), antes)

    def test_nino_sin_confirmar_es_error_y_sugiere_infantil(self) -> None:
        codigo, texto = self.alta({"producto_id": self.yellowstone, "tallas": [{"talla": "Niño", "precio": 289}]})
        self.assertEqual(codigo, 1)
        self.assertIn("«Niño» no la usa ninguna prenda", texto)
        self.assertIn("«Infantil»", texto)
        self.assertNotIn("Niño", self.tallas(self.yellowstone))

    def test_nino_confirmado_se_crea_tal_cual(self) -> None:
        codigo, texto = self.alta({"producto_id": self.yellowstone, "confirmados": ["Niño"],
                                   "tallas": [{"talla": "Niño", "precio": 289}]})
        self.assertEqual(codigo, 0, texto)
        self.assertIn("Niño", self.tallas(self.yellowstone))

    def test_la_talla_se_escribe_como_en_la_base(self) -> None:
        codigo, texto = self.alta({"producto_id": self.yellowstone, "tallas": [{"talla": "infantil", "precio": 289}]})
        self.assertEqual(codigo, 0, texto)
        self.assertIn("Infantil", self.tallas(self.yellowstone))

    def test_varios_colores_sin_color_es_error(self) -> None:
        codigo, texto = self.alta({"producto_id": self.short, "tallas": [{"talla": "GD", "precio": 150}]})
        self.assertEqual(codigo, 1)
        self.assertIn("varios colores (Azul, Rojo)", texto)
        codigo, texto = self.alta({"producto_id": self.short, "color": "Rojo",
                                   "tallas": [{"talla": "GD", "precio": 150}]})
        self.assertEqual(codigo, 0, texto)
        self.assertEqual(self.tallas(self.short)["GD"].color, "Rojo")

    def test_llegan_es_error(self) -> None:
        for bloque in (
            {"producto_id": self.yellowstone, "tallas": [{"talla": "Infantil", "precio": 289, "llegan": 13}]},
            {"producto_id": self.yellowstone, "stock": 13, "tallas": [{"talla": "Infantil", "precio": 289}]},
        ):
            with self.subTest(bloque=bloque):
                codigo, texto = self.alta(bloque)
                self.assertEqual(codigo, 1)
                self.assertIn("no da existencia", texto)
                self.assertIn("entradas-inventario", texto)
                self.assertNotIn("Infantil", self.tallas(self.yellowstone))

    def test_un_error_no_deja_crear_las_demas(self) -> None:
        antes = self.contar(Variante)
        codigo, texto = self.alta(
            {"producto_id": self.yellowstone, "tallas": [{"talla": "Infantil", "precio": 289}]},
            {"producto_id": self.malboro, "tallas": [{"talla": "Adulto", "precio": 499}]},
        )
        self.assertEqual(codigo, 1)
        self.assertIn("No se guardó nada", texto)
        self.assertEqual(self.contar(Variante), antes)

    def test_nombre_mal_escrito_sugiere_la_prenda(self) -> None:
        codigo, texto = self.alta({"producto": "Chamarra tipo malboro", "tallas": [{"talla": "GD", "precio": 499}]})
        self.assertEqual(codigo, 1)
        self.assertIn("«Chamarra Tipo Malboro»", texto)

    def test_precio_en_cero_es_error(self) -> None:
        codigo, texto = self.alta({"producto_id": self.yellowstone, "tallas": [{"talla": "Infantil", "precio": 0}]})
        self.assertEqual(codigo, 1)
        self.assertIn("es $0", texto)

    def test_precio_con_centavos_se_ve_y_mas_de_dos_decimales_es_error(self) -> None:
        codigo, texto = self.alta({"producto_id": self.yellowstone, "tallas": [{"talla": "Infantil", "precio": 289.5}]},
                                  aplicar=False)
        self.assertEqual(codigo, 0, texto)
        self.assertIn("$289.50", texto)
        codigo, texto = self.alta({"producto_id": self.yellowstone, "tallas": [{"talla": "Infantil", "precio": "300.555"}]})
        self.assertEqual(codigo, 1)
        self.assertIn("más de dos decimales", texto)

    def _dar_de_baja(self, producto_id: int, talla: str) -> str:
        with Session(self.engine) as s:
            v = s.scalar(select(Variante).where(Variante.producto_id == producto_id, Variante.talla == talla))
            v.activo = False
            s.commit()
            return v.sku

    def test_talla_de_baja_dice_reactivala_aunque_nadie_mas_la_use(self) -> None:
        # «Adulto» solo la usa la Malboro: de baja, contar_usos ya no la ve.
        sku = self._dar_de_baja(self.malboro, "Adulto")
        antes = self.contar(Variante)
        codigo, texto = self.alta({"producto_id": self.malboro, "tallas": [{"talla": "adulto", "precio": 499}]})
        self.assertEqual(codigo, 1)
        self.assertIn(f"ya existe pero está dada de baja: {sku} Adulto", texto)
        self.assertIn("Reactívala en el POS", texto)
        self.assertNotIn("confirmados", texto)
        self.assertEqual(self.contar(Variante), antes)

    def test_spec_con_forma_rara_da_error_claro(self) -> None:
        malos = (
            ({"agregar_tallas": {"producto_id": self.yellowstone, "tallas": [{"talla": "Infantil", "precio": 289}]}},
             '"agregar_tallas" debe ser una lista'),
            ({"agregar_tallas": [{"producto_id": self.yellowstone, "tallas": ["Infantil"]}]},
             '"tallas" debe ser una lista de {"talla"'),
            ({"agregar_tallas": [{"producto_id": "veintiseis", "tallas": [{"talla": "Infantil", "precio": 289}]}]},
             '"producto_id" debe ser un número entero'),
            ({"agregar_tallas": [{"producto_id": self.yellowstone, "confirmados": [1],
                                  "tallas": [{"talla": "Infantil", "precio": 289}]}]},
             '"confirmados" debe ser una lista de textos'),
        )
        for spec, mensaje in malos:
            with self.subTest(mensaje=mensaje):
                ruta = self.tmp / "raro.json"
                ruta.write_text(json.dumps(spec), encoding="utf-8")
                codigo, texto = self.correr("aplicar_alta", str(ruta), "--db-url", self.url, "--aplicar")
                self.assertEqual(codigo, 1, texto)
                self.assertIn(mensaje, texto)
                self.assertIn("No se guardó nada", texto)

    def test_clave_desconocida_o_de_existencia_es_error(self) -> None:
        for bloque, mensaje in (
            ({"producto_id": self.yellowstone, "tallas": [{"talla": "Infantil", "precio": 289, "cantidad": 13}]},
             "no da existencia («cantidad»)"),
            ({"producto_id": self.yellowstone, "colr": "Surtido", "tallas": [{"talla": "Infantil", "precio": 289}]},
             "no conozco «colr»"),
            ({"producto_id": self.yellowstone, "tallas": [{"talla": "Infantil", "precio": 289, "precion": 1}]},
             "no conozco «precion»"),
        ):
            with self.subTest(mensaje=mensaje):
                codigo, texto = self.alta(bloque)
                self.assertEqual(codigo, 1, texto)
                self.assertIn(mensaje, texto)
                self.assertNotIn("Infantil", self.tallas(self.yellowstone))

    def test_uni_usa_unica_si_la_base_no_tiene_unitalla(self) -> None:
        with Session(self.engine) as s:
            caja_prod = s.get(Producto, self.malboro)
            s.add(Variante(producto_id=caja_prod.id, sku="SKU900001", talla="Única", color="Azul",
                           precio_venta=D("99"), stock_actual=0))
            s.commit()
        codigo, texto = self.alta({"producto_id": self.yellowstone, "tallas": [{"talla": "uni", "precio": 549}]})
        self.assertEqual(codigo, 0, texto)
        self.assertIn("«uni» se guarda como «Única»", texto)
        self.assertIn("Única", self.tallas(self.yellowstone))

    def test_color_que_la_prenda_no_usa_se_avisa(self) -> None:
        codigo, texto = self.alta({"producto_id": self.yellowstone, "color": "Rojo",
                                   "tallas": [{"talla": "Infantil", "precio": 289}]}, aplicar=False)
        self.assertEqual(codigo, 0, texto)
        self.assertIn("la prenda solo tiene Surtido; la talla nueva queda en Rojo", texto)


class VerPrendaTests(_Base):
    def test_busca_por_partes_y_enseña_sku_precio_y_existencia(self) -> None:
        sku_baja = self._baja()
        codigo, texto = self.correr("aplicar_alta", "--ver", "malboro", "--db-url", self.url)
        self.assertEqual(codigo, 0, texto)
        self.assertIn("solo lectura", texto)
        self.assertIn(f"#{self.malboro}  Chamarra Tipo Malboro", texto)
        juvenil = self.tallas(self.malboro)["Juvenil"]
        self.assertRegex(texto, rf"{juvenil.sku}\s+Juvenil\s+Surtido\s+\$469\s+existencia 0")
        self.assertRegex(texto, rf"{sku_baja}\s+Adulto.*de baja")
        self.assertNotIn("Yellowstone", texto)

    def _baja(self) -> str:
        with Session(self.engine) as s:
            v = s.scalar(select(Variante).where(Variante.producto_id == self.malboro, Variante.talla == "Adulto"))
            v.activo = False
            s.commit()
            return v.sku

    def test_sin_espacios_y_por_parecido(self) -> None:
        codigo, texto = self.correr("aplicar_alta", "--ver", "yellow stone", "--db-url", self.url)
        self.assertEqual(codigo, 0, texto)
        self.assertIn("Chamarra Tipo Yellowstone", texto)
        codigo, texto = self.correr("aplicar_alta", "--ver", "chamara tipo malbor", "--db-url", self.url)
        self.assertEqual(codigo, 0, texto)
        self.assertIn("Chamarra Tipo Malboro", texto)

    def test_ver_no_acepta_aplicar(self) -> None:
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            self.correr("aplicar_alta", "--ver", "malboro", "--aplicar", "--db-url", self.url)


class EtiquetasTests(_Base):
    def test_escribe_solo_en_salida_y_sigue_si_falta_un_sku(self) -> None:
        from pos_uniformes.utils import label_generator, qr_generator

        antes_globales = (qr_generator.QR_OUTPUT_DIR, label_generator.LABELS_OUTPUT_DIR)
        antes_repo = _foto(GENERADOS)
        sku = self.tallas(self.malboro)["Juvenil"].sku
        salida = self.tmp / "etiquetas"
        codigo, texto = self.correr("etiquetas", sku, "SKU999999", "--salida", str(salida), "--db-url", self.url)

        self.assertEqual(codigo, 1)  # faltó uno
        self.assertIn("SKU999999: NO EXISTE", texto)
        self.assertIn("Chamarra Tipo Malboro · talla Juvenil", texto)
        self.assertTrue((salida / "qr" / f"{sku}.png").is_file())
        self.assertTrue((salida / "standard" / f"{sku}_standard.png").is_file())
        self.assertTrue((salida / "dk1221" / f"{sku}_dk1221.png").is_file())
        self.assertEqual(_foto(GENERADOS), antes_repo)
        self.assertEqual((qr_generator.QR_OUTPUT_DIR, label_generator.LABELS_OUTPUT_DIR), antes_globales)

    def test_el_qr_lleva_solo_el_sku(self) -> None:
        from pos_uniformes.utils import qr_generator

        sku = self.tallas(self.yellowstone)["CH"].sku
        capturado: list[str] = []
        original = qr_generator.QrGenerator._build_qr_image

        def espia(payload: str):
            capturado.append(payload)
            return original(payload)

        salida = self.tmp / "solo_qr"
        with patch.object(qr_generator.QrGenerator, "_build_qr_image", staticmethod(espia)):
            codigo, texto = self.correr("etiquetas", sku, "--salida", str(salida), "--modos", "standard",
                                        "--db-url", self.url)
        self.assertEqual(codigo, 0, texto)
        self.assertEqual(set(capturado), {sku})
        self.assertFalse((salida / "dk1221").exists())

    def test_salida_dentro_del_repo_no_se_permite(self) -> None:
        sku = self.tallas(self.yellowstone)["CH"].sku
        codigo, texto = self.correr("etiquetas", sku, "--salida", str(GENERADOS / "qrs"), "--db-url", self.url)
        self.assertEqual(codigo, 2)
        self.assertIn("dentro del repo", texto)


if __name__ == "__main__":
    unittest.main()
