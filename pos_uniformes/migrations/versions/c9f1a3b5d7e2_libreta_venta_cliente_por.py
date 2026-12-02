"""libreta_venta_cliente_por: cómo se identificó al cliente de la venta (2026-12-02).

Daniel, «vamos a lo seguro» (revisión del Monedero): para poder auditar quién
liga ventas a qué cliente, cada venta guarda si el cliente se identificó con
su QR («qr») o eligiéndolo por nombre o teléfono («busqueda»).

Cambio aditivo: una columna `cliente_por` VARCHAR(10) que acepta NULL. Las
ventas de antes se quedan en NULL (no se sabe). No cambia ninguna regla del
Monedero ni del cobro. El downgrade la quita.

Revision ID: c9f1a3b5d7e2
Revises: b8e4f0a2c3d5
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "c9f1a3b5d7e2"
down_revision = "b8e4f0a2c3d5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("libreta_venta") as batch:
        batch.add_column(sa.Column("cliente_por", sa.String(length=10), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("libreta_venta") as batch:
        batch.drop_column("cliente_por")
