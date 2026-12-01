"""Imprime la etiqueta de una caja de bodega: HTML a PDF con Qt y abre el visor.

El HTML lo arma `services/inventario/bodega_label_service.py` (sin Qt). Esta parte vivía
allí hasta 2026-11-30.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from sqlalchemy.orm import Session

from pos_uniformes.database.models import BodegaCaja
from pos_uniformes.services.inventario.bodega_label_service import _qr_png_to_data_uri, generate_caja_label_html
from pos_uniformes.utils.qr_generator import QrGenerator


def _html_to_pdf(html: str, pdf_path: Path) -> None:
    """Renderiza HTML a PDF usando QTextDocument + QPrinter de PyQt6."""
    from PyQt6.QtCore import QMarginsF
    from PyQt6.QtGui import QPageLayout, QPageSize, QTextDocument
    from PyQt6.QtPrintSupport import QPrinter

    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(str(pdf_path))

    page_layout = QPageLayout(
        QPageSize(QPageSize.PageSizeId.Letter),
        QPageLayout.Orientation.Portrait,
        QMarginsF(12, 12, 12, 10),
        QPageLayout.Unit.Millimeter,
    )
    printer.setPageLayout(page_layout)

    doc = QTextDocument()
    doc.setHtml(html)
    doc.setPageSize(printer.pageRect(QPrinter.Unit.Point).size())
    doc.print(printer)


def print_caja_label(session: Session, caja_id: int, qr_data_uri: str = "") -> Path:
    """Genera PDF de etiqueta de caja y lo abre con el visor del sistema."""
    if not qr_data_uri:
        caja = session.get(BodegaCaja, caja_id)
        if caja:
            qr_png_path = QrGenerator.generate_for_caja(caja)
            qr_data_uri = _qr_png_to_data_uri(qr_png_path)
    html = generate_caja_label_html(session, caja_id, qr_data_uri=qr_data_uri)

    tmp_dir = Path(tempfile.mkdtemp())
    pdf_path = tmp_dir / "etiqueta_caja.pdf"
    _html_to_pdf(html, pdf_path)

    if sys.platform == "darwin":
        subprocess.Popen(["open", str(pdf_path)])
    elif sys.platform == "win32":
        os.startfile(str(pdf_path))
    else:
        subprocess.Popen(["xdg-open", str(pdf_path)])

    return pdf_path
