"""libreta_pago_transferencia: tercer método de pago (2026-12-17).

Dany, 17 dic 2026: «me gustaría añadir un nuevo método de pago» y eligió
Transferencia. Hasta hoy la Libreta solo sabía «¿fue con tarjeta? sí/no»
(`pago_tarjeta`); lo que no era tarjeta se daba por efectivo en el cajón.

- `libreta_venta.pago_transferencia`: el cobro (lo que no se pagó con
  saldo del Monedero) llegó por transferencia a la cuenta. No está en el
  cajón y no paga comisión de terminal.
- Una fila no puede ser tarjeta y transferencia a la vez (check).

Todo lo que ya existe queda en `false`: ninguna venta de antes cambia de
método. Solo agrega una columna y un check; el downgrade los quita.

Revision ID: a7c3e5f9b2d4
Revises: f2b4d6a8c0e1
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "a7c3e5f9b2d4"
down_revision = "f2b4d6a8c0e1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "libreta_venta",
        sa.Column("pago_transferencia", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.create_check_constraint(
        "libreta_un_solo_metodo_de_pago",
        "libreta_venta",
        "NOT (pago_tarjeta AND pago_transferencia)",
    )


def downgrade() -> None:
    op.drop_constraint("libreta_un_solo_metodo_de_pago", "libreta_venta", type_="check")
    op.drop_column("libreta_venta", "pago_transferencia")
