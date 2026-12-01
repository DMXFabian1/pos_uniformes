"""Todo de una escuela en una sola pregunta.

Este servicio no calcula: junta lo que ya saben el mapa de conteos, los
pedidos decididos, los movimientos y la demanda no atendida. Los tests cuidan
que junte **lo de esa escuela** y que lo más urgente se diga primero.
"""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from pos_uniformes.database.connection import Base
from pos_uniformes.database.models import (
    Categoria,
    CatalogSchoolProductLink,
    ConteoInventario,
    DemandaNoAtendida,
    Escuela,
    Marca,
    MovimientoInventario,
    NivelEducativo,
    Producto,
    TipoMovimientoInventario,
    TipoPieza,
    TipoPrenda,
    Variante,
)
from pos_uniformes.services.escuelas import escuela_estado_service as ee


def _hace(dias: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=dias)


class _Base(unittest.TestCase):
    def setUp(self) -> None:
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        self.s = Session(engine)
        self.cat = Categoria(nombre="Uniformes")
        self.marca = Marca(nombre="G")
        self.prenda = TipoPrenda(nombre="Deportivo")
        self.primaria = NivelEducativo(nombre="Primaria")
        self.s.add_all([self.cat, self.marca, self.prenda, self.primaria])
        self.piezas = {n: TipoPieza(nombre=n) for n in ("Playera", "Pants 2pz", "Calceta")}
        self.s.add_all(list(self.piezas.values()))
        self.esc = Escuela(nombre="Justo Sierra")
        self.otra = Escuela(nombre="Frida Kahlo")
        self.s.add_all([self.esc, self.otra])
        self.s.flush()

    def _prod(self, nombre, pieza="Playera", *, escuela=None):
        p = Producto(
            nombre=nombre, nombre_base=nombre,
            categoria_id=self.cat.id, marca_id=self.marca.id,
            escuela_id=escuela.id if escuela else None,
            nivel_educativo_id=self.primaria.id,
            tipo_prenda_id=self.prenda.id, tipo_pieza_id=self.piezas[pieza].id,
        )
        self.s.add(p)
        self.s.flush()
        return p

    def _var(self, producto, talla, stock=0):
        v = Variante(
            producto_id=producto.id, sku=f"SKU{producto.id}{talla}", talla=talla,
            color="Rojo", precio_venta=100, stock_actual=stock,
        )
        self.s.add(v)
        self.s.flush()
        return v

    def _vender(self, variante, piezas, *, hace_dias=1):
        self.s.add(MovimientoInventario(
            variante_id=variante.id,
            tipo_movimiento=TipoMovimientoInventario.SALIDA_VENTA,
            cantidad=-piezas, stock_anterior=0, stock_posterior=-piezas,
            created_at=_hace(hace_dias), creado_por="TEST",
        ))
        self.s.flush()

    def estado(self, escuela=None, **kw):
        return ee.estado_de(self.s, (escuela or self.esc).id, **kw)


class QueSeVendioTest(_Base):
    def test_suma_solo_las_salidas_por_venta_de_esta_escuela(self):
        mia = self._var(self._prod("Playera JS", escuela=self.esc), "10")
        ajena = self._var(self._prod("Playera FK", escuela=self.otra), "10")
        self._vender(mia, 3)
        self._vender(mia, 2)
        self._vender(ajena, 9)
        self.assertEqual(self.estado().vendido_piezas, 5)

    def test_lo_viejo_queda_fuera_de_la_ventana(self):
        v = self._var(self._prod("Playera JS", escuela=self.esc), "10")
        self._vender(v, 4, hace_dias=2)
        self._vender(v, 7, hace_dias=90)
        self.assertEqual(self.estado().vendido_piezas, 4)
        self.assertEqual(self.estado(dias=365).vendido_piezas, 11)

    def test_la_general_ligada_cuenta_como_de_la_escuela(self):
        # La escuela tiene lo suyo (de ahí sale su nivel) y además lleva una
        # prenda general: un básico liso que le sirve igual.
        propia = self._var(self._prod("Playera JS", escuela=self.esc), "10")
        self._vender(propia, 2)
        general = self._prod("Calceta Blanca", "Calceta")
        v = self._var(general, "6-8")
        self._vender(v, 6)
        self.assertEqual(self.estado().vendido_piezas, 2, "todavía no la lleva")

        self.s.add(CatalogSchoolProductLink(escuela_id=self.esc.id, producto_id=general.id))
        self.s.flush()
        self.assertEqual(self.estado().vendido_piezas, 8)

    def test_una_escuela_sin_prendas_propias_no_hereda_generales(self):
        """Límite heredado del reparto: los niveles de una escuela salen de sus
        propias prendas, así que una que solo llevara generales no tendría de
        dónde colgarlas. En la tienda no pasa — toda escuela tiene lo suyo —
        pero queda escrito para que no sorprenda."""
        general = self._prod("Calceta Blanca", "Calceta")
        self._vender(self._var(general, "6-8"), 6)
        self.s.add(CatalogSchoolProductLink(escuela_id=self.esc.id, producto_id=general.id))
        self.s.flush()
        self.assertEqual(self.estado().vendido_piezas, 0)


class QueSePidioTest(_Base):
    def _conteo(self, variante, *, pedido, hace_dias=1):
        self.s.add(ConteoInventario(
            variante_id=variante.id, escuela_id=self.esc.id,
            stock_sistema=0, stock_fisico=0, diferencia=0,
            pedido=pedido, pedido_decidido_at=_hace(hace_dias), contado_por="TEST",
        ))
        self.s.flush()

    def test_trae_lo_que_se_decidio_pedir(self):
        v = self._var(self._prod("Pants JS", "Pants 2pz", escuela=self.esc), "14")
        self._conteo(v, pedido=6)
        pedido = self.estado().pedido
        self.assertEqual(len(pedido), 1)
        self.assertEqual((pedido[0].prenda, pedido[0].talla, pedido[0].cuantas), ("Pants JS", "14", 6))

    def test_decidir_no_pedir_nada_no_es_un_pedido(self):
        v = self._var(self._prod("Pants JS", "Pants 2pz", escuela=self.esc), "14")
        self._conteo(v, pedido=0)
        self.assertEqual(self.estado().pedido, [], "cero es una decisión, no un pedido")


class LoQuePidieronYNoHabiaTest(_Base):
    def test_se_amarra_por_sku_y_solo_el_de_esta_escuela(self):
        mia = self._var(self._prod("Playera JS", escuela=self.esc), "10")
        ajena = self._var(self._prod("Playera FK", escuela=self.otra), "10")
        for sku, veces in ((mia.sku, 3), (ajena.sku, 5)):
            for _ in range(veces):
                self.s.add(DemandaNoAtendida(
                    tipo="TALLA_AGOTADA", sku=sku, producto="Playera", talla="10",
                    piezas=1, created_at=_hace(2),
                ))
        self.s.flush()
        faltas = self.estado().faltas_sentidas
        self.assertEqual(len(faltas), 1)
        self.assertEqual(faltas[0].veces, 3)


    def test_lo_que_se_vendio_enseguida_si_habia(self):
        """Misma regla que /faltas: el kiosko decía 0 y se vendió (2026-11-30)."""
        from datetime import date, time

        from pos_uniformes.database.models import LibretaVenta

        v = self._var(self._prod("Pants 3pz JS", escuela=self.esc), "10")
        tocada = datetime.combine(date.today() - timedelta(days=2), time(18, 0), tzinfo=timezone.utc)
        self.s.add(DemandaNoAtendida(
            tipo="talla_agotada", sku=v.sku, producto="Pants 3pz JS", talla="10", piezas=1, created_at=tocada,
        ))
        self.s.add(LibretaVenta(
            employee_code="VEND-1", tipo="venta", piezas=1,
            detalle=[{"sku": v.sku, "cantidad": 1}], created_at=tocada + timedelta(seconds=40),
        ))
        self.s.flush()
        self.assertEqual(self.estado().faltas_sentidas, [])

    def test_un_carrito_cancelado_no_es_falta(self):
        v = self._var(self._prod("Playera JS", escuela=self.esc), "10")
        self.s.add(DemandaNoAtendida(
            tipo="carrito_vacio", sku=v.sku, producto="Playera JS", talla="10", piezas=1, created_at=_hace(2),
        ))
        self.s.flush()
        self.assertEqual(self.estado().faltas_sentidas, [])


class TitularTest(_Base):
    def test_lo_rojo_se_dice_antes_que_nada(self):
        p = self._prod("Calceta Blanca", "Calceta", escuela=self.esc)
        self._var(p, "6-8", stock=-2)
        self.assertEqual(self.estado().titular, "una talla en rojo: se vendió sin contar")

    def test_sin_contar_lo_dice(self):
        p = self._prod("Playera JS", escuela=self.esc)
        self._var(p, "10", stock=4)
        self.assertEqual(self.estado().titular, "nunca se ha contado")


class SaludTest(_Base):
    """El semáforo vive en el servicio, no en quien lo pinta: el mapa, el panel
    y el kiosko tienen que coincidir en cuándo una escuela está en rojo."""

    def test_en_rojo_manda_sobre_todo(self):
        p = self._prod("Calceta Blanca", "Calceta", escuela=self.esc)
        self._var(p, "6-8", stock=-1)
        self._var(p, "9-12", stock=5)
        self.assertEqual(self.estado().salud, "rojo")

    def test_nunca_contada_va_en_rojo(self):
        """Daniel, 2026-09-22: si nadie la ha contado nunca, el número no lo
        verificó nadie — es tan ciego como una talla en negativo."""
        p = self._prod("Playera JS", escuela=self.esc)
        self._var(p, "10", stock=4)
        self.assertEqual(self.estado().salud, "rojo")
        self.assertEqual(self.estado().titular, "nunca se ha contado")

    def test_contada_a_medias_va_en_ambar(self):
        # Una talla al día y otra sin contar: ya no es ciega, le falta terminar.
        p = self._prod("Playera JS", escuela=self.esc)
        contada = self._var(p, "10", stock=4)
        self._var(p, "12", stock=4)
        contada.ultimo_conteo_at = datetime.now(timezone.utc)
        self.s.flush()
        self.assertEqual(self.estado().salud, "ambar")

    def test_una_escuela_sin_prendas_no_esta_en_rojo(self):
        # Nada que contar no es una urgencia: es que no hay nada.
        self.assertEqual(self.estado().salud, "verde")


class EstadosDeTodasTest(_Base):
    def test_trae_una_entrada_por_escuela_activa(self):
        self._var(self._prod("Playera JS", escuela=self.esc), "10", stock=3)
        self._var(self._prod("Playera FK", escuela=self.otra), "10", stock=3)
        todas = ee.estados_de_todas(self.s)
        self.assertEqual(set(todas), {self.esc.id, self.otra.id})
        self.assertEqual(todas[self.esc.id].nombre, "Justo Sierra")

    def test_la_escuela_apagada_no_sale(self):
        self._var(self._prod("Playera JS", escuela=self.esc), "10", stock=3)
        self.otra.activo = False
        self.s.flush()
        self.assertEqual(set(ee.estados_de_todas(self.s)), {self.esc.id})

    def test_pregunta_el_reparto_una_sola_vez(self):
        """Recorrerlo mira uniformes y ligas de todas las escuelas: hacerlo una
        vez por escuela es lo que volvía cara esta consulta."""
        from unittest.mock import patch

        self._var(self._prod("Playera JS", escuela=self.esc), "10", stock=3)
        self._var(self._prod("Playera FK", escuela=self.otra), "10", stock=3)
        real = ee.escuela_piezas_service.productos_por_escuela
        with patch.object(ee.escuela_piezas_service, "productos_por_escuela", side_effect=real) as espia:
            ee.estados_de_todas(self.s)
        self.assertEqual(espia.call_count, 1, "una vez para las dos escuelas")


class EscuelaQueNoExisteTest(_Base):
    def test_avisa_en_vez_de_devolver_vacio(self):
        with self.assertRaises(ValueError):
            ee.estado_de(self.s, 9999)


if __name__ == "__main__":
    unittest.main()
