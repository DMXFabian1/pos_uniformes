"""apartado_desde_libreta: el apartado del kiosko tiene su ficha formal (2026-12-02).

Hasta hoy el kiosko anotaba el apartado y sus abonos solo en la Libreta,
sueltos: nada decía qué abono era de qué apartado ni cuánto se debía. Desde
esta versión cada renglón «apartado» de la Libreta crea su fila en
`apartado` (con su saldo y vencimiento) y cada abono ligado crea su fila en
`apartado_abono`.

Cambios (todos aditivos):

- `apartado.libreta_venta_id` y `apartado_abono.libreta_venta_id`: el renglón
  de la Libreta del que nacieron (único, ON DELETE SET NULL).
- `apartado.usuario_id` y `apartado_abono.usuario_id` aceptan NULL: en el
  kiosko quien aparta es la empleada (su gafete), no un usuario del POS.

No hay backfill: los apartados de antes siguen como estaban. El downgrade
quita las columnas nuevas; solo puede volver a NOT NULL si no hay filas con
usuario vacío (si las hay, se borran primero las que vinieron de la Libreta).

Revision ID: b8e4f0a2c3d5
Revises: a7d3e9f1c2b4
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "b8e4f0a2c3d5"
down_revision = "a7d3e9f1c2b4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("apartado") as batch:
        batch.alter_column("usuario_id", existing_type=sa.Integer(), nullable=True)
        batch.add_column(sa.Column("libreta_venta_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_apartado_libreta_venta_id_libreta_venta", "libreta_venta", ["libreta_venta_id"], ["id"], ondelete="SET NULL"
        )
        batch.create_unique_constraint("uq_apartado_libreta_venta_id", ["libreta_venta_id"])
    with op.batch_alter_table("apartado_abono") as batch:
        batch.alter_column("usuario_id", existing_type=sa.Integer(), nullable=True)
        batch.add_column(sa.Column("libreta_venta_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_apartado_abono_libreta_venta_id_libreta_venta",
            "libreta_venta",
            ["libreta_venta_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_unique_constraint("uq_apartado_abono_libreta_venta_id", ["libreta_venta_id"])


def downgrade() -> None:
    op.execute("DELETE FROM apartado_abono WHERE usuario_id IS NULL")
    op.execute("DELETE FROM apartado WHERE usuario_id IS NULL")
    with op.batch_alter_table("apartado_abono") as batch:
        batch.drop_constraint("uq_apartado_abono_libreta_venta_id", type_="unique")
        batch.drop_constraint("fk_apartado_abono_libreta_venta_id_libreta_venta", type_="foreignkey")
        batch.drop_column("libreta_venta_id")
        batch.alter_column("usuario_id", existing_type=sa.Integer(), nullable=False)
    with op.batch_alter_table("apartado") as batch:
        batch.drop_constraint("uq_apartado_libreta_venta_id", type_="unique")
        batch.drop_constraint("fk_apartado_libreta_venta_id_libreta_venta", type_="foreignkey")
        batch.drop_column("libreta_venta_id")
        batch.alter_column("usuario_id", existing_type=sa.Integer(), nullable=False)
