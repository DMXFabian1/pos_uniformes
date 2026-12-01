"""La ventana «Nueva prenda» (tanda 3 del alta, 2026-11-13).

Se prueba sobre la caja en miniatura (SQLite) con la pantalla de verdad
(offscreen): el recorrido completo crea lo mismo que el plan del motor,
Cancelar no crea nada, varias escuelas de una vez, «¿Quisiste decir…?» en el
color, el $0 bloqueado y nada se corta a 1366×768 (el formulario anterior se
retiró en la tanda 5).
"""

from __future__ import annotations

import os
import unittest
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QElapsedTimer, QEvent, QRect
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QAbstractButton, QApplication, QCheckBox, QLabel, QMessageBox, QPushButton, QToolButton
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from pos_uniformes.database.models import CambioCatalogo, Producto, RolUsuario, UniformePieza, Variante
from pos_uniformes.services.prenda import alta_prenda_service as alta
from pos_uniformes.services import copiar_escuela_service as ce
from pos_uniformes.services.catalogo.catalog_service import CatalogService
from pos_uniformes.ui.dialogs import nueva_prenda_dialog as npd
from pos_uniformes.ui.dialogs.quisiste_decir_dialog import ACCION_CORREGIR, ACCION_CREAR, ACCION_USAR, Eleccion
from pos_uniformes.ui.helpers import nueva_prenda_abrir
from pos_uniformes.ui.styles import nueva_prenda_styles as nps_estilos
from tests._ayuda_mini_caja import ESCALERAS, MiniCaja


def _esperar_a(condicion, limite_ms: int = 10_000) -> bool:
    """Corre el ciclo de eventos hasta que `condicion()` se cumpla (PyQt6 no
    trae QTest.qWaitFor). Antes se esperaba «pausa + 100 ms» fijos y, con la
    suite en paralelo, el temporizador a veces aún no disparaba (2026-12-01).
    El límite solo evita colgarse si nunca llega."""
    reloj = QElapsedTimer()
    reloj.start()
    while not condicion():
        if reloj.elapsed() > limite_ms:
            return False
        QTest.qWait(5)
    return True

JARAL = "Ignacio Allende (Jaral)"
#: Área libre de 1366×768 sin la barra de tareas de Windows, a 100 % y a 125 %.
AREA_100 = QRect(0, 0, 1366, 728)
AREA_125 = QRect(0, 0, 1093, 574)
D = Decimal


def _procesar() -> None:
    for _ in range(3):
        QApplication.processEvents()


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.engine = create_engine("sqlite://")
        self.caja = MiniCaja(self.engine)
        self.s = self.caja.s
        quieto = patch.object(CatalogService, "_avisar_busqueda")
        quieto.start()
        self.addCleanup(quieto.stop)
        # La pantalla offscreen mide 800×800: se hace como la de la caja.
        self.area = patch.object(npd, "_area_disponible", return_value=AREA_100)
        self.area.start()
        self.addCleanup(self.area.stop)
        self.al_terminar = Mock()
        self.al_imprimir = Mock()
        self.al_ver = Mock()

    def dialogo(self, usuario=None, padre=None) -> npd.NuevaPrendaDialog:
        d = npd.NuevaPrendaDialog(
            padre,
            session_factory=lambda: Session(self.engine, expire_on_commit=False),
            usuario_id=(usuario or self.caja.admin).id,
            al_imprimir=self.al_imprimir, al_ver=self.al_ver,
            al_terminar=self.al_terminar,
        )
        self.addCleanup(self._cerrar, d)
        return d

    @staticmethod
    def _cerrar(d) -> None:
        d.close()
        d.deleteLater()
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)

    def contar(self, modelo) -> int:
        self.s.expire_all()
        return int(self.s.scalar(select(func.count()).select_from(modelo)))

    def foto(self) -> dict:
        return {m.__name__: self.contar(m) for m in (Producto, Variante, UniformePieza, CambioCatalogo)}

    @staticmethod
    def escuela(d, nombre: str, nivel: str = "Primaria"):
        return next(e for e in d.escuelas if e.nombre == nombre and e.nivel == nivel)

    def a_principal(self, d, escuela: str = JARAL, pieza: str = "Pants Suelto") -> None:
        d.tarjetas[npd.TARJETA_ESCUELA].click()
        self.assertEqual(d.pasos.currentIndex(), npd.ESCUELA)
        d.elegir_escuela(self.escuela(d, escuela))
        self.assertEqual(d.pasos.currentIndex(), npd.FALTA)
        boton = d.botones_falta.get(pieza)
        if boton is not None:
            boton.click()
        else:
            d.elegir_pieza(pieza)
        self.assertEqual(d.pasos.currentIndex(), npd.PRINCIPAL)


class RecorridoTests(_Base):
    def test_flujo_completo_crea_lo_mismo_que_el_plan(self) -> None:
        esperado = alta.planear_desde_modelo(self.s, JARAL, "Pants Suelto")
        self.s.rollback()
        d = self.dialogo()
        self.a_principal(d)
        self.assertEqual(d.principal.text(), "Dar de alta 10 tallas")
        self.assertTrue(d.principal.isEnabled())
        self.assertIn("Pants Suelto Ignacio Allende (Jaral)", d.ficha.textos())
        self.assertIn("10 tallas · $245 a $295", d.ficha.textos())
        self.assertIn("Queda en su uniforme: Deportivo", d.ficha.textos())
        self.assertIn("igual en 3 escuelas de primaria", d.modelo.text())

        d.principal.click()
        self.assertEqual(d.pasos.currentIndex(), npd.CONFIRMAR)
        self.assertEqual(d.frase.text(), esperado.resumen)
        d.principal.click()  # «Sí, dar de alta»
        self.assertEqual(d.pasos.currentIndex(), npd.LISTO, d.error_confirmar.text())
        _procesar()
        self.al_terminar.assert_called_once()

        producto = self.s.scalar(select(Producto).where(Producto.nombre == esperado.nombre))
        self.assertIsNotNone(producto)
        tallas = {v.talla: v.precio_venta for v in producto.variantes}
        self.assertEqual(tallas, {t.talla: t.precio for t in esperado.tallas})
        self.assertEqual({v.color for v in producto.variantes}, {esperado.color})
        self.assertEqual(sorted(v.sku for v in producto.variantes), sorted(esperado.skus_previstos))
        liga = self.s.scalar(select(UniformePieza).where(UniformePieza.producto_id == producto.id))
        self.assertEqual(liga.grupo, "Deportivo")
        bitacora = self.s.scalars(select(CambioCatalogo.observacion).where(
            CambioCatalogo.entidad_id == producto.id)).all()
        self.assertTrue(any("Alta desde POS · modelo:" in (o or "") for o in bitacora))
        self.assertIn("10 tallas de Pants Suelto Ignacio Allende (Jaral), de $245 a $295.", d.texto_listo.text())

        # [Imprimir etiquetas] manda las tallas creadas (tras la pausa del doble clic).
        ids = d.variantes_creadas()
        self.assertTrue(_esperar_a(d.principal.isEnabled))
        d.principal.click()
        _procesar()
        self.al_imprimir.assert_called_once_with(ids)
        self.assertEqual(len(ids), 10)

    def test_doble_clic_en_si_dar_de_alta_guarda_una_vez_y_no_imprime(self) -> None:
        d = self.dialogo()
        self.a_principal(d)
        d.principal.click()
        self.assertEqual(d.pasos.currentIndex(), npd.CONFIRMAR)
        aplicar = Mock(wraps=alta.aplicar)
        # Como `refresh_all`, que procesa eventos: el segundo clic llega mientras refresca.
        self.al_terminar.side_effect = lambda _r: d._al_principal()
        with patch.object(npd.alta, "aplicar", aplicar):
            d._al_principal()
            self.assertFalse(d.principal.isEnabled())  # «Imprimir etiquetas» espera
            d._al_principal()  # el segundo clic del doble clic
            _procesar()
        self.assertEqual(aplicar.call_count, 1)
        self.al_terminar.assert_called_once()
        self.assertEqual(d.pasos.currentIndex(), npd.LISTO)
        self.assertEqual(d.result(), 0)  # «Imprimir etiquetas» no la cerró
        self.al_imprimir.assert_not_called()
        self.s.expire_all()
        self.assertEqual(self.s.scalar(select(func.count()).select_from(Producto).where(
            Producto.nombre == "Pants Suelto Ignacio Allende (Jaral)")), 1)
        self.assertTrue(_esperar_a(d.principal.isEnabled))

    def test_cancelar_no_crea_nada(self) -> None:
        antes = self.foto()
        d = self.dialogo()
        self.a_principal(d)
        d.principal.click()
        self.assertEqual(d.pasos.currentIndex(), npd.CONFIRMAR)
        d.secundarios[0].click()  # «Revisar otra vez»
        self.assertEqual(d.pasos.currentIndex(), npd.PRINCIPAL)
        d.cancelar.click()
        self.assertEqual(self.foto(), antes)
        self.al_terminar.assert_not_called()

    def test_varias_escuelas_de_una_vez(self) -> None:
        antes = self.contar(Producto)
        d = self.dialogo()
        self.a_principal(d, pieza="Chaleco")
        self.assertIn("le falta a 3 escuelas de primaria", d.otras.text())
        d.marcar_otra_escuela("Miguel Hidalgo")
        d.marcar_otra_escuela("Justo Sierra")
        self.assertEqual(d.principal.text(), "Dar de alta 3 prendas (21 tallas)")
        self.assertIn("También para 2 escuelas más", d.ficha.textos())
        d.principal.click()
        self.assertIn("una para cada escuela: Ignacio Allende (Jaral), Justo Sierra y Miguel Hidalgo", d.frase.text())
        d.principal.click()
        self.assertEqual(d.pasos.currentIndex(), npd.LISTO, d.error_confirmar.text())
        self.assertEqual(self.contar(Producto), antes + 3)
        nombres = set(self.s.scalars(select(Producto.nombre).where(Producto.nombre.like("Chaleco Rojo %"))).all())
        self.assertEqual(nombres, {"Chaleco Rojo Ignacio Allende", "Chaleco Rojo Ignacio Allende (Jaral)",
                                   "Chaleco Rojo Miguel Hidalgo", "Chaleco Rojo Justo Sierra"})
        skus = d.resultado.skus
        self.assertEqual(len(skus), len(set(skus)))
        self.assertEqual(len(skus), 21)

    def test_color_con_quisiste_decir(self) -> None:
        d = self.dialogo()
        preguntas = []
        d.preguntar = lambda _p, rev, _c: preguntas.append(rev) or Eleccion(ACCION_USAR, "Blanco")
        self.a_principal(d, pieza="Chaleco")
        self.assertEqual(d.plan.nombre, "Chaleco Rojo Ignacio Allende (Jaral)")
        d.color.setEditText("blanca")
        d.color.lineEdit().editingFinished.emit()
        self.assertEqual(len(preguntas), 1)
        self.assertEqual(preguntas[0].valor, "Blanco")
        self.assertEqual(d.plan.color, "Blanco")
        self.assertEqual(d.plan.nombre, "Chaleco Blanco Ignacio Allende (Jaral)")
        self.assertIn("Chaleco Blanco Ignacio Allende (Jaral)", d.ficha.textos())
        # «Corregir» deja el color como estaba.
        d.preguntar = lambda *_a: Eleccion(ACCION_CORREGIR)
        d.color.setEditText("Azulx")
        d.color.lineEdit().editingFinished.emit()
        self.assertEqual(d.plan.color, "Blanco")
        self.assertEqual(d.color.currentText(), "Blanco")
        # Un color de la lista no pregunta nada.
        d.preguntar = Mock()
        d.color.setEditText("Azul")
        d.color.lineEdit().editingFinished.emit()
        d.preguntar.assert_not_called()
        self.assertEqual(d.plan.nombre, "Chaleco Azul Ignacio Allende (Jaral)")

    def test_cambiar_modelo_conserva_color_nuevo_costo_y_mas_datos(self) -> None:
        d = self.dialogo()
        d.preguntar = lambda *_a: Eleccion(ACCION_CREAR)
        self.a_principal(d)
        d.color.setEditText("Vino Tinto")
        d.color.lineEdit().editingFinished.emit()
        self.assertTrue(d.plan.puede_aplicar, d.plan.todos_los_errores)
        d.mas_datos.setChecked(True)
        d.costo.setText("150")
        d.costo.editingFinished.emit()
        d.descripcion.setPlainText("Tela antipilling")
        self.assertTrue(d.plan.alternativas)
        d.cambiar_modelo(d.plan.alternativas[0].producto_id)
        self.assertEqual(d.plan.color, "Vino Tinto")
        self.assertTrue(d.plan.puede_aplicar, d.plan.todos_los_errores)
        self.assertTrue(d.principal.isEnabled())
        self.assertEqual({t.costo for t in d.plan.tallas}, {D(150)})
        self.assertEqual(d.costo.text(), "150")
        self.assertEqual(d.descripcion.toPlainText(), "Tela antipilling")

    def test_precio_en_cero_o_vacio_bloquea(self) -> None:
        d = self.dialogo()
        self.a_principal(d)
        fila = d.tabla.filas["4"]
        fila.precio.setText("0")
        fila.precio.editingFinished.emit()
        self.assertFalse(d.principal.isEnabled())
        self.assertEqual(d.bloqueo.text(), "La talla 4 está en $0.")
        self.assertEqual(fila.precio.property("estado"), "error")
        d.principal.click()
        self.assertEqual(d.pasos.currentIndex(), npd.PRINCIPAL)
        fila.precio.setText("")
        fila.precio.editingFinished.emit()
        self.assertEqual(d.bloqueo.text(), "Falta precio en 1 talla.")
        fila.precio.setText("245")
        fila.precio.editingFinished.emit()
        self.assertTrue(d.principal.isEnabled())
        self.assertEqual(d.bloqueo.text(), "")
        self.assertEqual(fila.donde.text(), "como las demás")

    def test_precio_mas_bajo_avisa_y_deja_y_sugerencia_5_9(self) -> None:
        d = self.dialogo()
        self.a_principal(d)
        fila = d.tabla.filas["GD"]
        fila.precio.setText("290")
        fila.precio.editingFinished.emit()
        self.assertTrue(d.principal.isEnabled())
        self.assertEqual(fila.donde.property("tono"), "warning")
        self.assertIn("más bajo", fila.donde.text())
        self.assertFalse(fila.sugerencia.isHidden())
        self.assertEqual(fila.sugerencia.text(), "¿$295?")
        fila.sugerencia.click()
        self.assertEqual(d.plan.tallas[-1].precio, D(295))
        self.assertEqual(fila.donde.text(), "como las demás")
        self.assertTrue(fila.sugerencia.isHidden())

    def test_talla_que_no_trae_el_modelo_se_marca(self) -> None:
        d = self.dialogo()
        self.a_principal(d)
        exg = d.tabla.filas["EXG"]
        self.assertFalse(exg.marca.isChecked())
        self.assertEqual(exg.donde.text(), "la tienen 1 de las 4 prendas de Pants Suelto")
        self.assertFalse(exg.precio.isEnabled())
        self.assertEqual(exg.llegan.placeholderText(), "")  # sin «—» en la fila gris
        exg.marca.setChecked(True)
        self.assertEqual(d.principal.text(), "Dar de alta 11 tallas")
        self.assertEqual(d.plan.tallas[-1].talla, "EXG")
        d.tabla.filas["4"].marca.setChecked(False)
        self.assertEqual(d.principal.text(), "Dar de alta 10 tallas")
        self.assertNotIn("4", [t.talla for t in d.plan.tallas])

    def test_otra_talla_entra_sin_precio(self) -> None:
        d = self.dialogo()
        self.a_principal(d)
        d.otra_talla.setCurrentIndex(d.otra_talla.findData("18"))
        d.otra_talla.activated.emit(d.otra_talla.currentIndex())
        self.assertIn("18", [t.talla for t in d.plan.tallas])
        self.assertEqual(d.bloqueo.text(), "Falta precio en 1 talla.")
        self.assertEqual(d.otra_talla.findData("18"), -1)
        fila = d.tabla.filas["18"]
        fila.precio.setText("305")
        fila.precio.editingFinished.emit()
        self.assertEqual(d.principal.text(), "Dar de alta 11 tallas")
        self.assertTrue(d.principal.isEnabled())

    def test_precio_escrito_enciende_el_boton_sin_perder_el_foco(self) -> None:
        # Se escribe el precio que faltaba y se va directo al botón: sin Enter ni
        # Tab (un clic en un botón apagado no le quita el foco al campo).
        d = self.dialogo()
        d.show()
        self.a_principal(d)
        d.agregar_talla("18")
        self.assertFalse(d.principal.isEnabled())
        fila = d.tabla.filas["18"]
        fila.precio.setFocus()
        QTest.keyClicks(fila.precio, "305")
        self.assertTrue(_esperar_a(d.principal.isEnabled), d.bloqueo.text())
        self.assertEqual(d._talla("18").precio, D(305))
        self.assertEqual(fila.precio.text(), "305")
        d.principal.click()
        self.assertEqual(d.pasos.currentIndex(), npd.CONFIRMAR)

    def test_llegan_entra_como_entrada(self) -> None:
        d = self.dialogo()
        self.a_principal(d)
        d.tabla.filas["10"].llegan.setText("5")
        d.tabla.filas["10"].llegan.editingFinished.emit()
        self.assertIn("Llegan 5 piezas", d.ficha.textos())
        d.principal.click()
        d.principal.click()
        self.assertEqual(d.pasos.currentIndex(), npd.LISTO, d.error_confirmar.text())
        v = self.s.scalar(select(Variante).join(Producto).where(
            Producto.nombre == "Pants Suelto Ignacio Allende (Jaral)", Variante.talla == "10"))
        self.assertEqual(v.stock_actual, 5)

    def test_descripcion_escrita_al_final_se_guarda(self) -> None:
        # Se escribe la descripción y se toca directo «Dar de alta» (sin que la
        # descripción avise nada): se guarda en esta escuela y en las otras.
        d = self.dialogo()
        self.a_principal(d, pieza="Chaleco")
        d.marcar_otra_escuela("Miguel Hidalgo")
        d.mas_datos.setChecked(True)
        d.descripcion.setPlainText("Tela antipilling")
        d.principal.click()
        self.assertEqual(d.pasos.currentIndex(), npd.CONFIRMAR)
        d.principal.click()
        self.assertEqual(d.pasos.currentIndex(), npd.LISTO, d.error_confirmar.text())
        descripciones = self.s.scalars(select(Producto.descripcion).where(Producto.nombre.in_(
            ["Chaleco Rojo Ignacio Allende (Jaral)", "Chaleco Rojo Miguel Hidalgo"]))).all()
        self.assertEqual(descripciones, ["Tela antipilling", "Tela antipilling"])

    def test_otra_igual_desde_ultimas_altas(self) -> None:
        d = self.dialogo()
        ultima = d.ultimas[0]
        d._hacer_otra_igual(ultima)
        self.assertEqual(d.pasos.currentIndex(), npd.ESCUELA)
        d.elegir_escuela(self.escuela(d, "Miguel Hidalgo"))
        self.assertEqual(d.pasos.currentIndex(), npd.PRINCIPAL)
        self.assertEqual(d.plan.modelo_id, ultima.producto_id)

    def test_listo_otra_prenda_y_misma_pieza_para_otra(self) -> None:
        d = self.dialogo()
        self.a_principal(d)
        d.principal.click()
        d.principal.click()
        textos = [b.text() for b in d.secundarios]
        self.assertEqual(textos, ["Ver en Inventario", "Esta misma pieza para otra escuela",
                                  "Otra prenda para esta escuela"])
        d.secundarios[2].click()
        self.assertEqual(d.pasos.currentIndex(), npd.FALTA)
        self.assertNotIn("Pants Suelto", d.botones_falta)  # ya lo tiene
        creado = d.resultado.productos[0].producto_id
        d._ir(npd.LISTO)
        d.secundarios[1].click()
        self.assertEqual(d.pasos.currentIndex(), npd.ESCUELA)
        self.assertEqual(d.modelo_forzado, creado)

    def test_escuela_sin_prendas_pide_nivel(self) -> None:
        self.caja._escuela("Rancho Nuevo")
        self.s.commit()
        d = self.dialogo()
        d.tarjetas[npd.TARJETA_ESCUELA].click()
        d.buscar.setText("rancho")
        self.assertEqual(d.lista.count(), 1)
        d._elegir_primera()
        self.assertEqual(d.pasos.currentIndex(), npd.FALTA)
        self.assertEqual(d.sub.text(), "¿De qué nivel es la prenda?")
        d._elegir_nivel("Primaria")
        self.assertIn("Pants Suelto", d.botones_falta)

    def test_buscador_sin_acentos(self) -> None:
        d = self.dialogo()
        d.tarjetas[npd.TARJETA_ESCUELA].click()
        d.buscar.setText("IGNACIO jaral")
        self.assertEqual(d.lista.count(), 1)
        self.assertIn("Primaria · 4 prendas", d.lista.item(0).text())


class PuertaTests(_Base):
    def test_tres_tarjetas_sin_formulario_anterior(self) -> None:
        d = self.dialogo()
        self.assertEqual(d.pasos.currentIndex(), npd.PUERTA)
        self.assertEqual([t.titulo.text() for t in d.tarjetas.values()],
                         ["Prenda para una escuela", "Escuela igual a otra", "Prenda general o de temporada"])
        # Tanda 5: «Escuela igual a otra» ya no dice «Próximamente».
        d.tarjetas[npd.TARJETA_IGUAL].click()
        self.assertTrue(d.nota_puerta.isHidden())
        self.assertEqual(d.pasos.currentIndex(), npd.COPIAR_ESCUELAS)
        d.atras.click()
        self.assertEqual(d.pasos.currentIndex(), npd.PUERTA)
        # Tanda 4: la prenda general tiene su pantalla; tanda 5: el formulario anterior se retiró.
        d.tarjetas[npd.TARJETA_GENERAL].click()
        self.assertEqual(d.pasos.currentIndex(), npd.GENERAL)
        self.assertFalse(hasattr(d.general, "boton_anterior"))
        self.assertFalse(hasattr(d, "al_formulario_anterior"))

    def test_solo_admin(self) -> None:
        ventana = SimpleNamespace(current_role=RolUsuario.CAJERO, user_id=self.caja.cajera.id)
        with patch.object(QMessageBox, "warning") as aviso:
            self.assertIsNone(nueva_prenda_abrir.abrir_nueva_prenda(ventana))
        aviso.assert_called_once()

    def test_abrir_desde_inventario_conecta_con_la_ventana(self) -> None:
        ventana = Mock()
        ventana.current_role = RolUsuario.ADMIN
        ventana.user_id = self.caja.admin.id
        with patch.object(npd, "NuevaPrendaDialog") as clase:
            nueva_prenda_abrir.abrir_nueva_prenda(ventana, session_factory=Mock())
        clase.return_value.open.assert_called_once_with()
        self.assertEqual(clase.call_args.kwargs["usuario_id"], self.caja.admin.id)
        d = SimpleNamespace(**clase.call_args.kwargs)
        self.assertNotIn("al_formulario_anterior", clase.call_args.kwargs)
        d.al_imprimir([7])
        ventana._open_inventory_label_dialog_for_variant.assert_called_once_with(7)
        d.al_imprimir([7, 8])
        ventana._handle_inventory_print_label_batch.assert_called_once_with([7, 8])
        resultado = alta.ResultadoAlta(productos=(alta.ProductoCreado(
            5, "Pants Suelto Jaral", "Jaral", (alta.TallaCreada(9, "SKU9", "4", "Gris", D(245)),)),))
        d.al_ver(resultado)
        ventana.inventory_search_input.setText.assert_called_once_with("Pants Suelto Jaral")
        ventana.inventario_pantalla.seleccionar.assert_called_once_with(9)
        d.al_terminar(resultado)
        ventana.refresh_all.assert_called_once_with()
        # «Escuela igual a otra» que solo cambió un color: busca la escuela destino.
        ventana.inventory_search_input.setText.reset_mock()
        ventana.inventario_pantalla.seleccionar.reset_mock()
        d.al_ver(ce.ResultadoCopia(cambiados=("Playera Gris → Playera Azul",), escuela="Jaral"))
        ventana.inventory_search_input.setText.assert_called_once_with("Jaral")
        ventana.inventario_pantalla.seleccionar.assert_not_called()

    def test_una_cajera_no_puede_guardar(self) -> None:
        antes = self.contar(Producto)
        d = self.dialogo(usuario=self.caja.cajera)
        self.a_principal(d)
        d.principal.click()
        d.principal.click()
        self.assertEqual(d.pasos.currentIndex(), npd.CONFIRMAR)
        self.assertIn("solo un ADMIN", d.error_confirmar.text())
        self.assertEqual(self.contar(Producto), antes)


class TamanoTests(_Base):
    def _cortados(self, d) -> list[str]:
        cortados = []
        for w in d.findChildren((QLabel, QAbstractButton)):
            if not w.isVisibleTo(d) or not w.isVisible():
                continue
            if isinstance(w, QLabel) and (w.wordWrap() or not w.text()):
                continue
            texto = w.text()
            if not texto or "\n" in texto:
                continue
            ancho = w.fontMetrics().horizontalAdvance(texto)
            extra = 24 if isinstance(w, QCheckBox) else 0
            if w.width() + 1 < ancho + extra:
                cortados.append(f"{texto!r} {w.width()} < {ancho + extra}")
        return cortados

    def test_hacer_la_misma_a_la_vista_sin_bajar(self) -> None:
        # «Hacer la misma para otras escuelas» va fijo en la ficha, no al pie del
        # scroll; al abrirlo se baja hasta las casillas.
        d = self.dialogo()
        d.show()
        self.a_principal(d, pieza="Chaleco")
        _procesar()
        self.assertTrue(d.ficha.isAncestorOf(d.otras))
        self.assertFalse(d.scroll_principal.widget().isAncestorOf(d.otras))
        self.assertTrue(d.otras.isVisible())
        self.assertIn("le falta a 3", d.otras.text())
        vista = d.scroll_ficha.viewport()
        abajo = d.otras.mapTo(vista, d.otras.rect().bottomLeft()).y()
        self.assertLessEqual(abajo, vista.height())
        d.otras.click()
        _procesar()
        barra = d.scroll_principal.verticalScrollBar()
        self.assertGreater(barra.value(), 0)
        # LLEGAN HOY dice que es opcional, sin tooltip.
        self.assertIn("opcional", d.nota_llegan.text())
        self.assertEqual(d.tabla.filas["4"].llegan.placeholderText(), "—")

    def test_a_1366_nada_cortado(self) -> None:
        # Con el tema de la ventana principal de padre (pinta todo QWidget), como en la caja.
        from PyQt6.QtWidgets import QWidget

        from pos_uniformes.ui.styles.main_window_styles import build_main_window_stylesheet

        padre = QWidget()
        padre.setStyleSheet(build_main_window_stylesheet())
        self.addCleanup(padre.deleteLater)
        d = self.dialogo(padre=padre)
        d.show()
        _procesar()
        # Con su marco (barra de título y bordes de Windows) cabe arriba de la barra de tareas.
        self.assertLessEqual(d.width() + nps_estilos.MARCO_ANCHO, AREA_100.width())
        self.assertLessEqual(d.height() + nps_estilos.MARCO_ALTO, AREA_100.height())
        self.assertLessEqual(d.frameGeometry().height(), AREA_100.height())
        self.assertGreaterEqual(d.frameGeometry().top(), AREA_100.top())
        self.assertEqual(self._cortados(d), [], "puerta")
        self.a_principal(d, pieza="Chaleco")
        d.marcar_otra_escuela("Miguel Hidalgo")
        d.mas_datos.setChecked(True)
        _procesar()
        self.assertEqual(self._cortados(d), [], "principal")
        self.assertEqual(d.scroll_principal.horizontalScrollBar().maximum(), 0)
        for paso in (npd.ESCUELA, npd.FALTA):
            d._ir(paso)
            _procesar()
            self.assertEqual(self._cortados(d), [], paso)
        d._ir(npd.PRINCIPAL)
        d.principal.click()
        _procesar()
        self.assertEqual(self._cortados(d), [], "confirmar")
        d.principal.click()
        _procesar()
        self.assertEqual(d.pasos.currentIndex(), npd.LISTO)
        self.assertEqual(self._cortados(d), [], "listo")


    def test_medidas_contra_la_pantalla(self) -> None:
        for area in (AREA_100, AREA_125, QRect(0, 0, 1920, 1040)):
            ancho, alto, min_ancho, min_alto = nps_estilos.medidas_ventana(area.width(), area.height())
            self.assertLessEqual(ancho + nps_estilos.MARCO_ANCHO, area.width())
            self.assertLessEqual(alto + nps_estilos.MARCO_ALTO, area.height())
            self.assertLessEqual((min_ancho, min_alto), (ancho, alto))
        self.assertEqual(nps_estilos.medidas_ventana(1366, 728), (1240, 688, 1000, 520))
        self.assertEqual(nps_estilos.medidas_ventana(1093, 574), (1077, 534, 1000, 520))
        self.assertEqual(nps_estilos.medidas_ventana(1920, 1040), (1240, 700, 1000, 520))

    def test_a_125_por_ciento_cabe_y_el_boton_se_ve(self) -> None:
        # 1366×768 con la escala de Windows al 125 %: pantalla de 1093×614 lógicos.
        self.area.stop()
        area = patch.object(npd, "_area_disponible", return_value=AREA_125)
        area.start()
        self.addCleanup(area.stop)
        d = self.dialogo()
        d.show()
        _procesar()
        self.assertLessEqual(d.frameGeometry().height(), AREA_125.height())
        self.assertLessEqual(d.height() + nps_estilos.MARCO_ALTO, AREA_125.height())

        def revisar(nombre: str) -> None:
            _procesar()
            pagina = d.pasos.currentWidget()
            self.assertGreaterEqual(d.pasos.height(), pagina.minimumSizeHint().height(), nombre)
            if d.principal.isVisible():
                abajo = d.principal.mapTo(d, d.principal.rect().bottomLeft()).y()
                self.assertLessEqual(abajo, d.height(), nombre)
            self.assertEqual(self._cortados(d), [], nombre)

        revisar("puerta")
        self.a_principal(d, pieza="Chaleco")
        d.marcar_otra_escuela("Miguel Hidalgo")
        revisar("principal")
        self.assertTrue(d.otras.isVisible())
        vista = d.scroll_ficha.viewport()
        abajo = d.otras.mapTo(vista, d.otras.rect().bottomLeft()).y()
        self.assertLessEqual(abajo, vista.height())
        for paso in (npd.ESCUELA, npd.FALTA):
            d._ir(paso)
            revisar(str(paso))
        d._ir(npd.PRINCIPAL)
        d.principal.click()
        revisar("confirmar")
        d.principal.click()
        self.assertEqual(d.pasos.currentIndex(), npd.LISTO)
        revisar("listo")

    def test_se_acomoda_si_el_marco_no_cabe(self) -> None:
        # Si con el marco real se sale de la pantalla, se achica y se sube.
        self.area.stop()
        area = patch.object(npd, "_area_disponible", return_value=QRect(0, 0, 1366, 600))
        area.start()
        self.addCleanup(area.stop)
        d = self.dialogo()
        d.resize(1240, 700)
        d.move(0, 200)
        d._caber_en_pantalla()
        self.assertLessEqual(d.frameGeometry().bottom(), 599)
        self.assertGreaterEqual(d.frameGeometry().top(), 0)


if __name__ == "__main__":
    unittest.main()
