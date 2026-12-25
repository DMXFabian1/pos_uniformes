"""Diálogos de caja: hacer corte por periodo y editar reactivo/nómina.

Los usan el dueño (Libreta → Imprimir corte) y el encargado (su pantalla
grande). El corte muestra lo que debería haber en el cajón, pide lo contado
y cuánto se queda de fondo, guarda con `corte_caja_service.cerrar_corte` e imprime.
"""

from __future__ import annotations

import logging
from decimal import Decimal

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from pos_uniformes.services.cortes.corte_caja_service import diferencia
from pos_uniformes.services.nomina.nomina_service import OWNER_CODE
from pos_uniformes.services.nombres_empleadas_service import mostrar as _nombre_de
from pos_uniformes.services.nombres_empleadas_service import nombres_por_codigo
from pos_uniformes.services.cortes.corte_ticket_texto_service import (  # noqa: F401 — reexportados
    _seccion_retiros,
    _tk,
    _fila_que_cabe,
    _nombre_pila,
    _bloque_cuenta,
    _bloque_pagos,
    _hoy_del_corte,
    lineas_pago_dueno,
    _partir_renglon,
    _bloque_pago_dueno,
    texto_ticket_corte,
    _con_ajuste,
    pagos_previos_del_periodo,
    contado_desde_venta,
    contar_tarjeta,
    _hora_local,
    _desglose_pago,
    texto_estado_caja,
    texto_estado_caja_sin_totales,
    _cuando,
    _periodo,
    texto_previa_corte_encargado,
    texto_ticket_corte_encargado,
)

logger = logging.getLogger(__name__)

_GRANDE = "font-size: 22px; font-weight: 800; padding: 8px;"
_NORMAL = "font-size: 18px; font-weight: 700; padding: 6px;"


# La ventana de «Hacer corte» (rediseño 2026-11-06). Solo colores y formas;
# los tamaños de letra van en cada widget.
_ESTILO_CORTE = """
QDialog#corteDialog { background: #f4ede2; }
QDialog#corteDialog QLabel { color: #2c2a27; }
QDialog#corteDialog QScrollArea { background: transparent; border: none; }
QDialog#corteDialog QScrollArea > QWidget > QWidget { background: transparent; }
QDialog#corteDialog QLabel#cortePeriodo { color: #8a8177; font-size: 13px; }
QFrame#corteCifra { background: #fbf7f0; border: 1px solid #e6dccb; border-radius: 12px; }
QFrame#corteCifra[acento="true"] { background: #6b1f3a; border: none; }
QDialog#corteDialog QFrame#corteCifra[acento="true"] QLabel { color: #ffffff; }
QDialog#corteDialog QLabel#corteCifraTitulo { color: #8a8177; font-size: 11px; font-weight: 700; letter-spacing: 1px; }
QDialog#corteDialog QFrame#corteCifra[acento="true"] QLabel#corteCifraTitulo { color: #e9cfd6; }
QDialog#corteDialog QLabel#corteCifraValor { font-size: 22px; font-weight: 800; }
QDialog#corteDialog QLabel#corteCifraPie { color: #8a8177; font-size: 12px; }
QFrame#corteCard { background: #fbf7f0; border: 1px solid #e6dccb; border-radius: 12px; }
QDialog#corteDialog QLabel#corteCardTitulo { color: #8a8177; font-size: 11px; font-weight: 700; letter-spacing: 1px; }
QDialog#corteDialog QLabel#cortePregunta { font-size: 16px; font-weight: 700; }
QDialog#corteDialog QLabel#corteAviso { color: #8a8177; font-size: 13px; }
QDialog#corteDialog QLabel#corteAviso[estado="igual"] { color: #1c7c54; font-weight: 700; }
QDialog#corteDialog QLabel#corteAviso[estado="mas"], QLabel#corteAviso[estado="menos"] { color: #a35a00; font-weight: 700; }
QDoubleSpinBox#dinero, QLineEdit#corteTexto { background: #ffffff; color: #2c2a27; border: 1px solid #d9cdb8;
                                             border-radius: 10px; padding: 6px 12px; }
QDoubleSpinBox#dinero:focus, QLineEdit#corteTexto:focus { border: 2px solid #6b1f3a; }
QPushButton#corteMas { background: transparent; color: #6b1f3a; border: none; font-size: 14px;
                       font-weight: 700; text-align: left; padding: 6px 2px; }
QFrame#corteResultado { background: #e7f3ec; border: 1px solid #bfdccb; border-radius: 12px; }
QDialog#corteDialog QLabel#corteResultadoTitulo { color: #1c7c54; font-size: 12px; font-weight: 700; letter-spacing: 1px; }
QDialog#corteDialog QLabel#corteResultadoValor { color: #1c7c54; font-size: 30px; font-weight: 800; }
QDialog#corteDialog QLabel#corteResultadoPie { color: #2c2a27; font-size: 14px; }
QPushButton#cortePrimario { background: #8b4a2b; color: #ffffff; border: none; border-radius: 12px;
                            font-size: 17px; font-weight: 800; padding: 14px 20px; }
QPushButton#cortePrimario:hover { background: #a2583a; }
QPushButton#corteChip { background: #ffffff; color: #6b1f3a; border: 1px solid #d9cdb8; border-radius: 16px;
                        font-size: 13px; font-weight: 700; padding: 6px 14px; }
QPushButton#corteChip:hover { background: #f1e6d6; border-color: #6b1f3a; }
QPushButton#corteTarjeta { background: #ffffff; color: #8a8177; border: 2px solid #d9cdb8; border-radius: 12px;
                           font-weight: 700; text-align: left; padding: 12px 16px; }
QPushButton#corteTarjeta:hover { border-color: #6b1f3a; }
QPushButton#corteTarjeta:checked { background: #e7f3ec; color: #1c7c54; border: 2px solid #1c7c54; }
QPushButton#corteCancelar { background: #fbf7f0; color: #8b4a2b; border: 1px solid #e6dccb; border-radius: 12px;
                            font-size: 15px; font-weight: 700; padding: 14px 20px; }
"""


def _spin(valor: Decimal, grande: bool) -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setObjectName("dinero")
    s.setRange(0.0, 9_999_999.0)
    s.setDecimals(2)
    s.setPrefix("$ ")
    s.setGroupSeparatorShown(True)
    s.setValue(float(valor))
    # Sin flechitas: nadie sube una venta de centavo en centavo. Se escribe.
    s.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
    s.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    s.setStyleSheet(_GRANDE if grande else _NORMAL)
    return s


def _cifra(titulo: str, valor: str, pie: str = "", *, acento: bool = False) -> QFrame:
    """Una tarjeta chica con un número: ABRIÓ CON · VENTA · DEBE HABER."""
    caja = QFrame()
    caja.setObjectName("corteCifra")
    caja.setProperty("acento", "true" if acento else "false")
    ly = QVBoxLayout(caja)
    ly.setContentsMargins(14, 10, 14, 10)
    ly.setSpacing(2)
    t = QLabel(titulo.upper())
    t.setObjectName("corteCifraTitulo")
    v = QLabel(valor)
    v.setObjectName("corteCifraValor")
    ly.addWidget(t)
    ly.addWidget(v)
    if pie:
        p = QLabel(pie)
        p.setObjectName("corteCifraPie")
        ly.addWidget(p)
    return caja


def _boton_tarjeta(sale: bool, tam_letra: str) -> QPushButton:
    """El botón que decide si el pago con tarjeta sale en el ticket del corte.

    Encendido = sale. Dice siempre cómo está, para no tener que adivinarlo."""
    boton = QPushButton()
    boton.setObjectName("corteTarjeta")
    boton.setCheckable(True)
    boton.setAutoDefault(False)
    boton.setCursor(Qt.CursorShape.PointingHandCursor)
    boton.setStyleSheet(tam_letra)

    def _rotular(encendido: bool) -> None:
        boton.setText(
            "💳  Pago con tarjeta: SÍ sale en el ticket" if encendido
            else "🔒  Pago con tarjeta: NO sale en el ticket"
        )

    boton.toggled.connect(_rotular)
    boton.setChecked(sale)
    _rotular(sale)
    return boton


def _card(titulo: str) -> tuple[QFrame, QVBoxLayout]:
    caja = QFrame()
    caja.setObjectName("corteCard")
    ly = QVBoxLayout(caja)
    ly.setContentsMargins(16, 12, 16, 14)
    ly.setSpacing(8)
    if titulo:
        t = QLabel(titulo.upper())
        t.setObjectName("corteCardTitulo")
        ly.addWidget(t)
    return caja, ly


def hacer_corte_caja(parent: QWidget | None, *, creado_por: str, grande: bool = False):
    """Flujo completo: estado → captura → guarda → imprime. Devuelve el corte o None."""
    from pos_uniformes.database.connection import get_session
    from pos_uniformes.services.cortes.corte_caja_service import (
        cerrar_corte,
        estado_caja,
        operaciones_del_periodo,
        pagos_registrados_del_periodo,
    )
    from pos_uniformes.services.libreta.libreta_service import resumir_por_empleada

    try:
        with get_session() as session:
            nombres_por_codigo(session)
            estado = estado_caja(session)
            rows = operaciones_del_periodo(session, estado.desde, estado.hasta)
            por_empleada = resumir_por_empleada(rows)
            from pos_uniformes.services.cortes.corte_caja_service import cargar_parametros, pagos_que_tocan_hoy

            parametros = cargar_parametros(session)
            # Lo que YA salió del cajón en el periodo, uno por uno: Daniel
            # desmarca lo que no salió (2026-09-18: "el pago a Evelyn lo hice
            # ayer, así que no tomé el dinero hoy, pero los otros gastos sí").
            from pos_uniformes.services.cajon.retiros_service import retiros_del_periodo

            pagos_hechos = [
                (p.id, _nombre_de(p.employee_name or p.employee_code, corto=True), Decimal(p.total), _cuando(p.created_at), bool(p.en_cajon))
                for p in pagos_registrados_del_periodo(session, estado.desde, estado.hasta, solo_en_cajon=False)
            ]
            # Sin red: si no se leen, la ventana no abre («Sin conexión») en
            # vez de enseñar un corte sin retiros ni entradas (2026-11-12).
            retiros_hechos = [
                (r.id, str(r.motivo or "Retiro"), Decimal(r.monto), _cuando(r.created_at), bool(r.en_cajon))
                for r in retiros_del_periodo(session, estado.desde, estado.hasta, solo_en_cajon=False)
            ]
            from pos_uniformes.services.cajon.entradas_service import entradas_del_periodo

            entradas_hechas = [
                (str(e.motivo or "Entrada"), Decimal(e.monto), _cuando(e.created_at))
                for e in entradas_del_periodo(session, estado.desde, estado.hasta)
            ]
            # Los pagos que caen hoy y nadie ha registrado: se ofrecen aquí
            # mismo (Daniel 2026-09-13: "al hacer corte no me descontó los pagos").
            try:
                avisos_hoy = pagos_que_tocan_hoy(session, estado.hasta.date())
            except Exception:  # noqa: BLE001
                session.rollback()
                avisos_hoy = []
            # El pago del dueño: solo se recuerda, no entra en la cuenta.
            pago_dueno = lineas_pago_dueno(session, estado.hasta)
    except Exception:  # noqa: BLE001
        logger.exception("Corte: no se pudo calcular el estado de caja")
        QMessageBox.warning(parent, "Sin conexión", "No se alcanzó la base. Inténtalo otra vez.")
        return None

    # ── La ventana (rediseño 2026-11-06: «necesito que mejoremos esta ventana») ──
    # Antes: un bloque de texto, cuatro cajas negras con flechitas y todo al
    # mismo nivel. Ahora: las tres cifras arriba, UNA pregunta grande (la venta)
    # con su respuesta en vivo, el fondo, lo raro plegado en «Más opciones» y
    # abajo, en grande, lo que queda en el cajón. Nada se quitó.
    dlg = QDialog(parent)
    dlg.setObjectName("corteDialog")
    dlg.setWindowTitle("Hacer corte")
    dlg.setStyleSheet(_ESTILO_CORTE)
    tam_etiqueta = "font-size: 16px;" if grande else "font-size: 14px;"

    cuerpo = QWidget()
    ly = QVBoxLayout(cuerpo)
    ly.setContentsMargins(22, 18, 22, 10)
    ly.setSpacing(12)

    periodo = QLabel(f"Periodo: {_periodo(estado)}")
    periodo.setObjectName("cortePeriodo")
    ly.addWidget(periodo)

    r = estado.resumen
    cifras = QHBoxLayout()
    cifras.setSpacing(10)
    cifras.addWidget(_cifra("Abrió con", f"${estado.reactivo:,.2f}", "fondo (reactivo)"), 1)
    cifras.addWidget(_cifra(
        "Venta en efectivo", f"${r.efectivo:,.2f}",
        f"{r.operaciones} operación{'es' if r.operaciones != 1 else ''}",
    ), 1)
    cifra_esperado = _cifra("Debe haber en el cajón", f"${estado.esperado:,.2f}", acento=True)
    cifras.addWidget(cifra_esperado, 1)
    ly.addLayout(cifras)
    notas_arriba = []
    if r.tarjeta:
        notas_arriba.append(
            f"💳 Con tarjeta llega ${r.tarjeta_neto:,.2f} (cobrado ${r.tarjeta:,.2f}); no está en el cajón."
        )
    if estado.entradas and not entradas_hechas:
        notas_arriba.append(f"➕ Entró al cajón sin ser venta: ${estado.entradas:,.2f}")
    if not (pagos_hechos or retiros_hechos):
        if estado.pagos:
            notas_arriba.append(f"Pagos a empleadas ya hechos: −${estado.pagos:,.2f}")
        if estado.retiros:
            notas_arriba.append(f"Retiros apuntados: −${estado.retiros:,.2f}")
    for texto_nota in notas_arriba:
        n = QLabel(texto_nota)
        n.setObjectName("corteAviso")
        n.setWordWrap(True)
        ly.addWidget(n)

    # ¿Sale el pago con tarjeta en el papel? Solo lo ve Daniel y llega como lo
    # dejó la última vez (2026-09-10). Era una casilla escondida en «Más
    # opciones»; ahora es un botón a la vista (Daniel, 2026-12-25).
    tarjeta_sale = _boton_tarjeta(not bool(getattr(parametros, "ocultar_tarjeta", False)), tam_etiqueta)
    ly.addWidget(tarjeta_sale)
    tarjeta_sale.setVisible(str(creado_por or "").strip().upper() == OWNER_CODE)
    dlg.tarjeta_sale = tarjeta_sale    # para las pruebas

    # Desglose de lo que ya salió: marcado = salió del cajón en este periodo.
    casillas_hechos: list[tuple[QCheckBox, str, int, Decimal]] = []   # (casilla, "pago"/"retiro", id, monto)
    esperado_lbl = None
    if pagos_hechos or retiros_hechos or entradas_hechas:
        card, cly = _card("Lo que ya salió del cajón en este periodo")
        pista = QLabel("Marcado = salió de este cajón. Desmarca lo que se pagó con otro dinero.")
        pista.setObjectName("corteAviso")
        pista.setWordWrap(True)
        cly.addWidget(pista)
        for filas, tipo in ((pagos_hechos, "pago"), (retiros_hechos, "retiro")):
            for rid, quien, monto, cuando, en_cajon in filas:
                # El nombre va primero (las pruebas y la vista lo buscan así).
                cb = QCheckBox(f"{quien}  ·  ${monto:,.2f}  ·  {cuando}")
                cb.setToolTip("Pago a empleada" if tipo == "pago" else "Retiro apuntado")
                cb.setChecked(en_cajon)
                cb.setProperty("en_cajon_inicial", en_cajon)
                cb.setStyleSheet(tam_etiqueta)
                cly.addWidget(cb)
                casillas_hechos.append((cb, tipo, rid, monto))
        for motivo_e, monto_e, cuando_e in entradas_hechas:
            lbl_e = QLabel(f"➕ Entró ({motivo_e})  ·  ${monto_e:,.2f}  ·  {cuando_e}")
            lbl_e.setStyleSheet(tam_etiqueta)
            cly.addWidget(lbl_e)
        if pagos_hechos or retiros_hechos:
            esperado_lbl = QLabel("")
            esperado_lbl.setObjectName("corteAviso")
            esperado_lbl.setWordWrap(True)
            cly.addWidget(esperado_lbl)
        ly.addWidget(card)

    # Pagos que tocan hoy: marcados = "ya le pagué del cajón", se registran
    # al guardar y se restan de lo que debe quedar.
    casillas_pago: list[tuple[QCheckBox, object]] = []
    if avisos_hoy:
        card, cly = _card("Pagos que tocan hoy")
        pista = QLabel("Marca los que salieron del cajón; se registran al guardar el corte.")
        pista.setObjectName("corteAviso")
        pista.setWordWrap(True)
        cly.addWidget(pista)
        for aviso in avisos_hoy:
            nombre = _nombre_de(aviso.employee_name or aviso.employee_code, corto=True)
            cb = QCheckBox(f"{nombre}  ·  ${Decimal(aviso.total_estimado):,.2f}  ({aviso.comisiones} comisiones)")
            cb.setChecked(True)
            cb.setStyleSheet(tam_etiqueta)
            cly.addWidget(cb)
            casillas_pago.append((cb, aviso))
        ly.addWidget(card)

    # Recordatorio del pago del dueño (2026-11-19): no sale del cajón, así que
    # no se marca ni se resta; solo se ve.
    dlg.pago_dueno = None              # para las pruebas
    if pago_dueno:
        card, cly = _card(pago_dueno[0])
        recordatorio = QLabel("\n".join(t.strip() for t in pago_dueno[1:]))
        recordatorio.setWordWrap(True)
        recordatorio.setStyleSheet(tam_etiqueta)
        cly.addWidget(recordatorio)
        ly.addWidget(card)
        dlg.pago_dueno = recordatorio

    # La pregunta: se pregunta por la VENTA (Daniel 2026-09-10), es la cifra
    # con la que se razona el corte. Lo que debe haber en el cajón se calcula.
    card, cly = _card("")
    pregunta = QLabel("¿Cuánto se vendió en efectivo?")
    pregunta.setObjectName("cortePregunta")
    cly.addWidget(pregunta)
    venta = _spin(estado.resumen.efectivo, True)
    venta.setMinimumHeight(52)
    cly.addWidget(venta)
    dif = QLabel("")
    dif.setObjectName("corteAviso")
    dif.setWordWrap(True)
    cly.addWidget(dif)
    fondo_fila = QHBoxLayout()
    fondo_lbl = QLabel("Se queda de fondo para mañana")
    fondo_lbl.setStyleSheet(tam_etiqueta)
    fondo_fila.addWidget(fondo_lbl, 1)
    fondo = _spin(estado.reactivo, False)
    fondo.setFixedWidth(190)
    fondo_fila.addWidget(fondo)
    cly.addLayout(fondo_fila)
    ly.addWidget(card)

    # Lo que casi nunca se usa, plegado: no estorba y sigue a un toque.
    from pos_uniformes.services.cajon.entradas_service import MOTIVO_POR_DEFECTO

    mas_btn = QPushButton("▸  Más opciones  (otros retiros, dinero que entró, nota)")
    mas_btn.setObjectName("corteMas")
    mas_btn.setAutoDefault(False)
    mas_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    ly.addWidget(mas_btn)
    mas_card, mly = _card("Más opciones")
    form = QFormLayout()
    form.setHorizontalSpacing(14)
    form.setVerticalSpacing(10)
    otros = _spin(Decimal("0.00"), False)
    form.addRow("Otros retiros que salieron hoy:", otros)
    # Lo que papá dejó para la nómina: entra al cajón, los pagos salen
    # completos y el sobrante se queda (Daniel, 2026-10-20).
    entro = _spin(Decimal("0.00"), False)
    form.addRow("Entró dinero que no es venta:", entro)
    entro_motivo = QLineEdit()
    entro_motivo.setObjectName("corteTexto")
    entro_motivo.setPlaceholderText(MOTIVO_POR_DEFECTO)
    form.addRow("¿De dónde entró?", entro_motivo)
    nota = QLineEdit()
    nota.setObjectName("corteTexto")
    nota.setPlaceholderText("Algo que quieras dejar escrito en el corte")
    form.addRow("Nota:", nota)
    for i_fila in range(form.rowCount()):
        etiqueta = form.itemAt(i_fila, QFormLayout.ItemRole.LabelRole)
        if etiqueta is not None and etiqueta.widget() is not None:
            etiqueta.widget().setStyleSheet(tam_etiqueta)
    mly.addLayout(form)
    mas_card.setVisible(False)
    ly.addWidget(mas_card)

    def _alternar_mas() -> None:
        abrir = not mas_card.isVisible()
        mas_card.setVisible(abrir)
        mas_btn.setText(
            "▾  Menos opciones" if abrir
            else "▸  Más opciones  (otros retiros, dinero que entró, nota)"
        )

    mas_btn.clicked.connect(_alternar_mas)
    dlg.mas_opciones = mas_card        # para las pruebas
    dlg.mas_btn = mas_btn

    # Abajo, en grande: lo que queda en el cajón.
    resultado = QFrame()
    resultado.setObjectName("corteResultado")
    rly = QGridLayout(resultado)
    rly.setContentsMargins(16, 12, 16, 12)
    rly.setHorizontalSpacing(16)
    res_titulo = QLabel("EN EL CAJÓN QUEDAN")
    res_titulo.setObjectName("corteResultadoTitulo")
    res_valor = QLabel("")
    res_valor.setObjectName("corteResultadoValor")
    res_pie = QLabel("")
    res_pie.setObjectName("corteResultadoPie")
    res_pie.setWordWrap(True)
    res_pie.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    rly.addWidget(res_titulo, 0, 0)
    rly.addWidget(res_valor, 1, 0)
    rly.addWidget(res_pie, 0, 1, 2, 1)
    rly.setColumnStretch(1, 1)
    dlg.resultado_valor = res_valor    # para las pruebas
    dlg.resultado_pie = res_pie
    dlg.aviso_venta = dif

    def _pagos_marcados() -> list:
        return [a for cb, a in casillas_pago if cb.isChecked()]

    def _fuera_del_cajon() -> tuple[list[int], list[int], Decimal]:
        """(pagos desmarcados, retiros desmarcados, cuánto NO se resta)."""
        pagos_ids, retiros_ids, monto = [], [], Decimal("0.00")
        for cb, tipo, rid, m in casillas_hechos:
            if cb.isChecked():
                continue
            (pagos_ids if tipo == "pago" else retiros_ids).append(rid)
            monto += m
        return pagos_ids, retiros_ids, monto.quantize(Decimal("0.01"))

    def _dentro_del_cajon() -> tuple[list[int], list[int]]:
        pagos_ids = [rid for cb, tipo, rid, _m in casillas_hechos if cb.isChecked() and tipo == "pago"]
        retiros_ids = [rid for cb, tipo, rid, _m in casillas_hechos if cb.isChecked() and tipo == "retiro"]
        return pagos_ids, retiros_ids

    def _contado() -> Decimal:
        """Lo que queda en el cajón con la venta capturada."""
        base = contado_desde_venta(
            estado, Decimal(str(venta.value())), Decimal(str(otros.value()))
        )
        pagos_nuevos = sum((Decimal(a.total_estimado) for a in _pagos_marcados()), Decimal("0.00"))
        base += Decimal(str(entro.value()))
        # `estado` ya viene con lo guardado en la base; aquí solo se corrige lo
        # que Daniel cambió en las casillas: lo que desmarcó nunca salió de
        # aquí (se regresa) y lo que volvió a marcar sí salió (se resta).
        regresa = sum((m for cb, _t, _i, m in casillas_hechos if not cb.isChecked() and cb.property("en_cajon_inicial")), Decimal("0.00"))
        resta = sum((m for cb, _t, _i, m in casillas_hechos if cb.isChecked() and not cb.property("en_cajon_inicial")), Decimal("0.00"))
        return max(base - pagos_nuevos + regresa - resta, Decimal("0.00")).quantize(Decimal("0.01"))

    def _refrescar_dif() -> None:
        v = Decimal(str(venta.value())).quantize(Decimal("0.01"))
        d = diferencia(v, estado.resumen.efectivo)
        if esperado_lbl is not None:
            _p, _r, no_salio = _fuera_del_cajon()
            marcados = sum((m for cb, _t, _i, m in casillas_hechos if cb.isChecked()), Decimal("0.00"))
            entradas_total = Decimal(getattr(estado, "entradas", 0) or 0) + Decimal(str(entro.value()))
            esperado_lbl.setText(
                (f"Entró sin ser venta: +${entradas_total:,.2f}\n" if entradas_total else "")
                + f"Salió del cajón en este periodo: −${marcados:,.2f}"
                + (f"  (no se resta ${no_salio:,.2f} que no salió de aquí)" if no_salio else "")
            )
            cifra_esperado.findChild(QLabel, "corteCifraValor").setText(
                f"${(estado.reactivo + estado.resumen.efectivo + entradas_total - marcados):,.2f}"
            )
        if d == 0:
            dif.setText("✅ Es la venta registrada.")
            dif.setProperty("estado", "igual")
        elif d > 0:
            dif.setText(f"${d:,.2f} más que lo registrado (${estado.resumen.efectivo:,.2f}).")
            dif.setProperty("estado", "mas")
        else:
            dif.setText(f"${-d:,.2f} menos que lo registrado (${estado.resumen.efectivo:,.2f}).")
            dif.setProperty("estado", "menos")
        dif.style().unpolish(dif)
        dif.style().polish(dif)
        queda = _contado()
        res_valor.setText(f"${queda:,.2f}")
        sacar = max(queda - Decimal(str(fondo.value())), Decimal("0.00")).quantize(Decimal("0.01"))
        res_pie.setText(
            f"Se saca de la venta: ${sacar:,.2f}\n"
            f"Se queda de fondo: ${Decimal(str(fondo.value())):,.2f}"
        )

    venta.valueChanged.connect(lambda _v: _refrescar_dif())
    fondo.valueChanged.connect(lambda _v: _refrescar_dif())
    otros.valueChanged.connect(lambda _v: _refrescar_dif())
    entro.valueChanged.connect(lambda _v: _refrescar_dif())
    for cb, _a in casillas_pago:
        cb.toggled.connect(lambda _v: _refrescar_dif())
    for cb, _t, _i, _m in casillas_hechos:
        cb.toggled.connect(lambda _v: _refrescar_dif())
    _refrescar_dif()

    # Con muchos pagos o retiros la ventana crecía más que la pantalla: el
    # cuerpo scrollea y los botones se quedan siempre a la vista.
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(cuerpo)
    area.setFrameShape(QScrollArea.Shape.NoFrame)
    raiz = QVBoxLayout(dlg)
    raiz.setContentsMargins(0, 0, 0, 0)
    raiz.setSpacing(0)
    raiz.addWidget(area, 1)
    # El resultado va FUERA del scroll: con muchos pagos arriba, lo que queda
    # en el cajón y los botones se quedan siempre a la vista.
    pie_fijo = QVBoxLayout()
    pie_fijo.setContentsMargins(22, 6, 22, 0)
    pie_fijo.addWidget(resultado)
    raiz.addLayout(pie_fijo)
    botones = QHBoxLayout()
    botones.setContentsMargins(22, 8, 22, 18)
    botones.setSpacing(10)
    cancelar = QPushButton("Cancelar")
    cancelar.setObjectName("corteCancelar")
    cancelar.setAutoDefault(False)
    cancelar.clicked.connect(dlg.reject)
    botones.addWidget(cancelar)
    ok = QPushButton("🖨  Guardar e imprimir corte")
    ok.setObjectName("cortePrimario")
    ok.setDefault(True)
    ok.clicked.connect(dlg.accept)
    botones.addWidget(ok, 1)
    raiz.addLayout(botones)
    dlg.resize(640, 720 if (casillas_hechos or casillas_pago) else 600)
    venta.setFocus()
    venta.selectAll()
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return None

    try:
        with get_session() as session:
            # Primero los pagos marcados, con la hora del corte para que caigan
            # DENTRO del periodo que se cierra (mismo cuidado que el corte automático).
            from pos_uniformes.services.nomina.nomina_service import registrar_pago_con_monto

            for aviso in _pagos_marcados():
                registrar_pago_con_monto(
                    session, aviso.employee_code, creado_por=creado_por,
                    fecha=estado.hasta.date(), momento=estado.hasta,
                )
            if Decimal(str(entro.value())) > 0:
                from pos_uniformes.services.cajon.entradas_service import registrar_entrada

                registrar_entrada(
                    session, monto=Decimal(str(entro.value())), motivo=entro_motivo.text(),
                    creado_por=creado_por, momento=estado.hasta,
                )
            # Lo que Daniel desmarcó no salió del cajón: queda anotado y el
            # esperado del corte se calcula sin eso (y al revés si volvió a marcar).
            from pos_uniformes.services.cortes.corte_caja_service import marcar_fuera_del_cajon

            fuera_p, fuera_r, _no_salio = _fuera_del_cajon()
            marcar_fuera_del_cajon(session, pagos_ids=fuera_p, retiros_ids=fuera_r, en_cajon=False)
            dentro_p, dentro_r = _dentro_del_cajon()
            marcar_fuera_del_cajon(session, pagos_ids=dentro_p, retiros_ids=dentro_r, en_cajon=True)
            corte = cerrar_corte(
                session,
                contado=_contado(),
                reactivo_final=Decimal(str(fondo.value())),
                otros_retiros=Decimal(str(otros.value())),
                nota=nota.text(),
                creado_por=creado_por,
                ahora=estado.hasta,
            )
            from pos_uniformes.services.cortes.corte_caja_service import recordar_ocultar_tarjeta

            ocultar_tarjeta = not tarjeta_sale.isChecked()
            recordar_ocultar_tarjeta(session, ocultar_tarjeta)
            if ocultar_tarjeta:
                # Privados: desaparecen de TODO lo que ve el encargado (su
                # ticket, su pantalla y su celular), no solo de este papel.
                from pos_uniformes.services.libreta.libreta_service import marcar_privadas_del_periodo

                ocultos = marcar_privadas_del_periodo(
                    session, estado.desde, estado.hasta, creado_por=creado_por
                )
            else:
                ocultos = 0
            pagos_periodo = pagos_registrados_del_periodo(session, estado.desde, estado.hasta)
            from pos_uniformes.services.cajon.retiros_service import retiros_del_periodo

            retiros_periodo = retiros_del_periodo(session, estado.desde, estado.hasta)
            from pos_uniformes.services.cajon.entradas_service import entradas_del_periodo

            entradas_periodo = entradas_del_periodo(session, estado.desde, estado.hasta)
            # Formato por defecto: el ticket SIMPLE (Daniel 2026-09-10), el
            # mismo que sale del encargado y de /corte. El completo (con
            # operaciones por empleada) se saca desde 🧾 Cortes.
            texto = texto_ticket_corte_encargado(
                corte,
                Decimal(str(venta.value())),          # la venta que se reporta
                [],                                    # este corte no registra pagos
                por_empleada,
                retiros=retiros_periodo,
                tarjeta=None if ocultar_tarjeta else estado.resumen.tarjeta,
                tarjeta_ops=None if ocultar_tarjeta else contar_tarjeta(rows),
                tarjeta_neto=None if ocultar_tarjeta else estado.resumen.tarjeta_neto,
                # La transferencia sale siempre: el botón solo esconde la tarjeta.
                transferencia=estado.resumen.transferencia,
                transferencia_ops=estado.resumen.transferencia_ops,
                ya_pagados=pagos_periodo,              # los del periodo ya salieron del cajón
                entradas=entradas_periodo,
                pago_dueno=pago_dueno,                 # solo recordatorio
            )
    except ValueError as exc:
        QMessageBox.warning(parent, "Corte", str(exc))
        return None
    except Exception:  # noqa: BLE001
        logger.exception("Corte: no se pudo guardar")
        QMessageBox.warning(parent, "No se guardó", "Inténtalo otra vez.")
        return None
    if ocultos:
        QMessageBox.information(
            parent,
            "Movimientos ocultos",
            f"{ocultos} cobro(s) con tarjeta quedaron ocultos para el encargado: "
            "ese dinero no aparece en su ticket, su pantalla ni su celular.\n\n"
            "Las comisiones de la empleada sí siguen contando: su pago no cambia.",
        )
    try:
        from pos_uniformes.ui.helpers.ticket_routing_helper import route_tickets

        from pos_uniformes.database.models import TipoTrabajo

        route_tickets(parent, "Corte de caja", [texto], tipo=TipoTrabajo.CORTE)
    except Exception:  # noqa: BLE001 — el corte ya quedó guardado
        logger.exception("Corte: falló la impresión")
    return corte


def editar_parametros_caja(parent: QWidget | None) -> bool:
    """Reactivo vigente y reglas de pago (solo dueño). True si guardó."""
    from pos_uniformes.database.connection import get_session
    from pos_uniformes.services.cortes.corte_caja_service import cargar_parametros, guardar_parametros

    try:
        with get_session() as session:
            p = cargar_parametros(session)
    except Exception:  # noqa: BLE001
        QMessageBox.warning(parent, "Sin conexión", "No se alcanzó la base.")
        return False
    dlg = QDialog(parent)
    dlg.setObjectName("corteDialog")
    dlg.setWindowTitle("Caja y nómina")
    dlg.setStyleSheet(_ESTILO_CORTE)
    ly = QVBoxLayout(dlg)
    ly.setContentsMargins(22, 18, 22, 18)
    ly.setSpacing(12)
    card, cly = _card("Fondo de caja")
    fila = QHBoxLayout()
    fila.addWidget(QLabel("Reactivo con el que abre la caja"), 1)
    reactivo = _spin(p.reactivo_actual, False)
    reactivo.setFixedWidth(190)
    fila.addWidget(reactivo)
    cly.addLayout(fila)
    hint = QLabel("Se actualiza solo en cada corte; cámbialo aquí únicamente para corregirlo.")
    hint.setObjectName("corteAviso")
    hint.setWordWrap(True)
    cly.addWidget(hint)
    ly.addWidget(card)
    card, cly = _card("Reglas de pago")
    sueldo = _spin(p.sueldo_base, False)
    tarifa = _spin(p.tarifa_comision, False)
    falta = _spin(p.descuento_falta, False)
    for texto, caja in (("Sueldo base por semana", sueldo), ("Pesos por comisión", tarifa), ("Descuento por falta", falta)):
        fila = QHBoxLayout()
        fila.addWidget(QLabel(texto), 1)
        caja.setFixedWidth(190)
        fila.addWidget(caja)
        cly.addLayout(fila)
    ly.addWidget(card)
    botones = QHBoxLayout()
    botones.setSpacing(10)
    cancelar = QPushButton("Cancelar")
    cancelar.setObjectName("corteCancelar")
    cancelar.setAutoDefault(False)
    cancelar.clicked.connect(dlg.reject)
    ok = QPushButton("Guardar")
    ok.setObjectName("cortePrimario")
    ok.setDefault(True)
    ok.clicked.connect(dlg.accept)
    botones.addWidget(cancelar)
    botones.addWidget(ok, 1)
    ly.addLayout(botones)
    dlg.resize(520, 380)
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return False
    try:
        with get_session() as session:
            guardar_parametros(
                session,
                reactivo_actual=Decimal(str(reactivo.value())),
                sueldo_base=Decimal(str(sueldo.value())),
                tarifa_comision=Decimal(str(tarifa.value())),
                descuento_falta=Decimal(str(falta.value())),
            )
    except Exception:  # noqa: BLE001
        logger.exception("Caja: no se pudieron guardar los parámetros")
        QMessageBox.warning(parent, "No se guardó", "Inténtalo otra vez.")
        return False
    return True


def confirmar_pago(parent: QWidget | None, *, employee_code: str, employee_name: str, creado_por: str, grande: bool = False, fecha=None):
    """Muestra el desglose del pago y, si confirma, lo registra. Devuelve EmpleadaPago o None.

    `fecha` permite pagar adelantado o registrar un pago que se hizo otro día:
    el ciclo se reinicia desde esa fecha y las comisiones se cuentan hasta ella."""
    from datetime import date as _date

    from pos_uniformes.database.connection import get_session
    from pos_uniformes.services.nomina.nomina_service import pago_pendiente, registrar_pago_con_monto

    fecha = fecha or _date.today()
    try:
        with get_session() as session:
            d = pago_pendiente(session, employee_code, fecha)
    except Exception:  # noqa: BLE001
        logger.exception("Pago: no se pudo calcular")
        QMessageBox.warning(parent, "Sin conexión", "No se alcanzó la base. Inténtalo otra vez.")
        return None
    desde = d.desde.strftime("%d/%m") if d.desde else "inicio"
    # La ventana (rediseño 2026-11-06): antes era un aviso de sistema con el
    # desglose en texto corrido. Ahora: quién y su periodo, el desglose en
    # renglones (cada resta dice por qué) y A PAGAR en grande.
    dlg = QDialog(parent)
    dlg.setObjectName("corteDialog")
    dlg.setWindowTitle("Pagar")
    dlg.setStyleSheet(_ESTILO_CORTE)
    ly = QVBoxLayout(dlg)
    ly.setContentsMargins(22, 18, 22, 18)
    ly.setSpacing(12)
    quien = QLabel(employee_name)
    quien.setObjectName("cortePregunta")
    quien.setStyleSheet("font-size: 22px; font-weight: 800;")
    ly.addWidget(quien)
    periodo = QLabel(
        f"Periodo: {desde} → {d.hasta:%d/%m}"
        + ("" if fecha == _date.today() else f"   ·   Fecha del pago: {fecha:%d/%m/%Y}")
    )
    periodo.setObjectName("cortePeriodo")
    ly.addWidget(periodo)
    card, cly = _card("Cómo se arma")
    rejilla = QGridLayout()
    rejilla.setHorizontalSpacing(16)
    rejilla.setVerticalSpacing(6)
    renglones: list[tuple[str, str, str]] = []
    if d.por_dia:
        renglones.append((f"{d.dias_trabajados} día(s) × ${d.tarifa_dia:,.2f}", f"${d.sueldo_base:,.2f}", "normal"))
    else:
        renglones.append(("Sueldo base", f"${d.sueldo_base:,.2f}", "normal"))
    renglones.append((f"{d.comisiones} comisiones × ${d.tarifa_comision:,.2f}", f"+${d.monto_comisiones:,.2f}", "suma"))
    if d.faltas:
        renglones.append((f"{d.faltas} falta(s)", f"−${d.descuento_faltas:,.2f}", "resta"))
    # El préstamo SE TIENE que ver: ya venía restado del total, así que sin
    # esta línea el pago aparecía más chico sin decir por qué, y eso se lee
    # como un error del programa (Daniel, 2026-10-04).
    if d.prestamo_cubierto:
        renglones.append(("Préstamo", f"−${d.prestamo_cubierto:,.2f}", "resta"))
    for fila_i, (texto, monto, clase) in enumerate(renglones):
        e = QLabel(texto)
        e.setStyleSheet("font-size: 15px;" if grande else "font-size: 14px;")
        m = QLabel(monto)
        color = {"suma": "#1c7c54", "resta": "#b3261e"}.get(clase, "#2c2a27")
        m.setStyleSheet(f"font-size: 16px; font-weight: 700; color: {color};")
        m.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        rejilla.addWidget(e, fila_i, 0)
        rejilla.addWidget(m, fila_i, 1)
    rejilla.setColumnStretch(0, 1)
    cly.addLayout(rejilla)
    ly.addWidget(card)
    resultado = QFrame()
    resultado.setObjectName("corteResultado")
    rly = QGridLayout(resultado)
    rly.setContentsMargins(16, 12, 16, 12)
    t = QLabel("A PAGAR")
    t.setObjectName("corteResultadoTitulo")
    v = QLabel(f"${d.total:,.2f}")
    v.setObjectName("corteResultadoValor")
    rly.addWidget(t, 0, 0)
    rly.addWidget(v, 1, 0)
    if d.prestamo_sin_cubrir:
        pie = QLabel(f"Le siguen quedando ${d.prestamo_sin_cubrir:,.2f} del préstamo para el próximo pago.")
        pie.setObjectName("corteResultadoPie")
        pie.setWordWrap(True)
        pie.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        rly.addWidget(pie, 0, 1, 2, 1)
        rly.setColumnStretch(1, 1)
    ly.addWidget(resultado)
    botones = QHBoxLayout()
    botones.setSpacing(10)
    cancelar = QPushButton("Cancelar")
    cancelar.setObjectName("corteCancelar")
    cancelar.setAutoDefault(False)
    cancelar.clicked.connect(dlg.reject)
    pagar = QPushButton("💵  Ya le pagué")
    pagar.setObjectName("cortePrimario")
    pagar.setDefault(True)
    pagar.clicked.connect(dlg.accept)
    botones.addWidget(cancelar)
    botones.addWidget(pagar, 1)
    ly.addLayout(botones)
    dlg.resize(520, 420)
    dlg.pagar_btn = pagar          # para las pruebas
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return None
    try:
        with get_session() as session:
            pago = registrar_pago_con_monto(session, employee_code, creado_por=creado_por, fecha=fecha)
            session.refresh(pago)
            session.expunge(pago)
    except PermissionError as exc:
        QMessageBox.warning(parent, "Pago", str(exc))
        return None
    except Exception:  # noqa: BLE001
        logger.exception("Pago: no se pudo registrar")
        QMessageBox.warning(parent, "No se guardó", "Inténtalo otra vez.")
        return None
    return pago


def hacer_corte_automatico(parent: QWidget | None, *, creado_por: str):
    """Corte de un botón para el encargado. Devuelve (CorteAutomatico, texto_ticket) o None."""
    from pos_uniformes.database.connection import get_session
    from pos_uniformes.services.cortes.corte_caja_service import cerrar_corte_automatico, datos_ticket_encargado

    try:
        with get_session() as session:
            resultado = cerrar_corte_automatico(session, creado_por=creado_por)
            # Sin los movimientos privados del dueño (dinero, piezas y comisiones).
            datos = datos_ticket_encargado(session, resultado.estado.desde, resultado.estado.hasta)
            texto = texto_ticket_corte_encargado(
                resultado.corte,
                resultado.estado.resumen.efectivo,
                resultado.pagos,
                datos.por_empleada,
                retiros=datos.retiros,
                tarjeta=datos.tarjeta,
                tarjeta_ops=datos.tarjeta_ops,
                tarjeta_neto=getattr(datos, "tarjeta_neto", None),
                transferencia=getattr(datos, "transferencia", None),
                transferencia_ops=getattr(datos, "transferencia_ops", None),
                ya_pagados=pagos_previos_del_periodo(session, resultado),
                pago_dueno=lineas_pago_dueno(session, resultado.estado.hasta),
            )
    except Exception:  # noqa: BLE001
        logger.exception("Corte automático: no se pudo guardar")
        QMessageBox.warning(parent, "No se guardó", "Inténtalo otra vez.")
        return None
    try:
        from pos_uniformes.ui.helpers.ticket_routing_helper import route_tickets

        from pos_uniformes.database.models import TipoTrabajo

        route_tickets(parent, "Corte de caja", [texto], tipo=TipoTrabajo.CORTE)
    except Exception:  # noqa: BLE001 — el corte ya quedó guardado
        logger.exception("Corte automático: falló la impresión")
    return resultado, texto


def apuntar_retiro(parent: QWidget | None, *, creado_por: str, grande: bool = False):
    """Saqué dinero del cajón: monto + motivo. Devuelve CajaRetiro o None."""
    from pos_uniformes.database.connection import get_session
    from pos_uniformes.services.cajon.retiros_service import MOTIVOS_RAPIDOS, registrar_retiro

    dlg = QDialog(parent)
    dlg.setObjectName("corteDialog")
    dlg.setWindowTitle("Saqué dinero del cajón")
    dlg.setStyleSheet(_ESTILO_CORTE)
    ly = QVBoxLayout(dlg)
    ly.setContentsMargins(22, 18, 22, 18)
    ly.setSpacing(12)
    card, cly = _card("")
    pregunta = QLabel("¿Cuánto sacaste?")
    pregunta.setObjectName("cortePregunta")
    cly.addWidget(pregunta)
    monto = _spin(Decimal("0.00"), True)
    monto.setMinimumHeight(52)
    cly.addWidget(monto)
    ly.addWidget(card)
    card, cly = _card("")
    para = QLabel("¿Para qué?")
    para.setObjectName("cortePregunta")
    cly.addWidget(para)
    motivo = QLineEdit()
    motivo.setObjectName("corteTexto")
    motivo.setPlaceholderText("Ej. proveedor de playeras, renta, cambio…")
    motivo.setStyleSheet("font-size: 16px;")
    motivo.setMinimumHeight(44)
    fila = QHBoxLayout()
    fila.setSpacing(8)
    for m in MOTIVOS_RAPIDOS:
        b = QPushButton(m)
        b.setObjectName("corteChip")
        b.setAutoDefault(False)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(lambda _c=False, t=m: motivo.setText(t))
        fila.addWidget(b)
    fila.addStretch(1)
    cly.addLayout(fila)
    cly.addWidget(motivo)
    ly.addWidget(card)
    botones = QHBoxLayout()
    botones.setSpacing(10)
    cancelar = QPushButton("Cancelar")
    cancelar.setObjectName("corteCancelar")
    cancelar.setAutoDefault(False)
    cancelar.clicked.connect(dlg.reject)
    ok = QPushButton("💸  Apuntar retiro")
    ok.setObjectName("cortePrimario")
    ok.setDefault(True)
    ok.clicked.connect(dlg.accept)
    botones.addWidget(cancelar)
    botones.addWidget(ok, 1)
    ly.addLayout(botones)
    dlg.resize(560, 420)
    monto.setFocus()
    monto.selectAll()
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return None
    try:
        with get_session() as session:
            retiro = registrar_retiro(session, monto=Decimal(str(monto.value())), motivo=motivo.text(), creado_por=creado_por)
            session.refresh(retiro)
            session.expunge(retiro)
    except (ValueError, PermissionError) as exc:
        QMessageBox.warning(parent, "Retiro", str(exc))
        return None
    except Exception:  # noqa: BLE001
        logger.exception("Retiro: no se pudo guardar")
        QMessageBox.warning(parent, "No se guardó", "Inténtalo otra vez.")
        return None
    return retiro
