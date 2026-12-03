"""Los botones «Refrescar» del kiosko, sin congelar la pantalla (2026-12-03).

Antes, tocar «Refrescar» (arriba, en Catálogo o en Presupuestos) bajaba todo
el catálogo, las fotos nuevas, los clientes y los presupuestos en el mismo
hilo que dibuja la pantalla: el kiosko se trababa hasta terminar, y solo al
final decía «Datos actualizados.» en letra chiquita. Sin conexión esperaba y
salía una ventana de error técnica.

Dany eligió (2026-12-03) «en segundo plano y que avise». Ahora el catálogo
baja por el mismo camino de fondo del watchdog; esta clase solo se encarga de
lo que se ve en los botones:

- al tocar: todos dicen «Actualizando…» y no aceptan otro toque;
- al terminar: unos segundos «✓ Al día» (o «Sin conexión») y regresan a
  «Refrescar».

La ventana decide qué se baja y qué se repinta; aquí no hay base de datos.
"""

from __future__ import annotations

from datetime import datetime

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QPushButton

TEXTO_TRABAJANDO = "Actualizando…"
TEXTO_LISTO = "✓ Al día"
TEXTO_SIN_CONEXION = "Sin conexión"
MOSTRAR_RESULTADO_MS = 4_000
# Si la respuesta nunca llega (no debería: el hilo de fondo siempre avisa),
# los botones se liberan solos.
ESPERA_MAXIMA_MS = 90_000


def texto_catalogo_al_dia(prendas: int, ahora: datetime | None = None) -> str:
    """El aviso de la barra de estado al terminar bien."""
    hora = (ahora or datetime.now()).strftime("%H:%M")
    return f"Catálogo al día: {prendas:,} prendas ({hora}).".replace(",", " ")


TEXTO_ESTADO_TRABAJANDO = "Actualizando el catálogo desde la PC principal… puedes seguir usando el kiosko."
TEXTO_ESTADO_SIN_CONEXION = (
    "Sin conexión con la PC principal: sigues con el catálogo guardado."
)


class BotonesRefrescar:
    """Pone y quita el «Actualizando…» de los botones Refrescar."""

    def __init__(self, botones: list[QPushButton], parent=None) -> None:
        self._botones = [b for b in botones if b is not None]
        self._textos = {id(b): b.text() for b in self._botones}
        self._trabajando = False
        self._habilitados: dict[int, bool] = {}

        self._regreso = QTimer(parent)
        self._regreso.setSingleShot(True)
        self._regreso.setInterval(MOSTRAR_RESULTADO_MS)
        self._regreso.timeout.connect(self._regresar_textos)

        self._espera = QTimer(parent)
        self._espera.setSingleShot(True)
        self._espera.setInterval(ESPERA_MAXIMA_MS)
        self._espera.timeout.connect(lambda: self.terminar(False))

    @property
    def trabajando(self) -> bool:
        return self._trabajando

    def empezar(self) -> bool:
        """False si ya estaba actualizando (un segundo toque no cuenta)."""
        if self._trabajando:
            return False
        self._trabajando = True
        self._regreso.stop()
        # Se recuerda cómo estaba cada uno: el de arriba va apagado cuando el
        # kiosko arrancó sin conexión, y así debe quedarse.
        self._habilitados = {id(b): b.isEnabled() for b in self._botones}
        for boton in self._botones:
            boton.setEnabled(False)
            boton.setText(TEXTO_TRABAJANDO)
        self._espera.start()
        return True

    def terminar(self, ok: bool) -> None:
        """Muestra el resultado unos segundos y deja los botones listos."""
        if not self._trabajando:
            return
        self._trabajando = False
        self._espera.stop()
        resultado = TEXTO_LISTO if ok else TEXTO_SIN_CONEXION
        for boton in self._botones:
            boton.setEnabled(self._habilitados.get(id(boton), True))
            boton.setText(resultado)
        self._regreso.start()

    def _regresar_textos(self) -> None:
        if self._trabajando:
            return
        for boton in self._botones:
            boton.setText(self._textos.get(id(boton), "Refrescar"))
