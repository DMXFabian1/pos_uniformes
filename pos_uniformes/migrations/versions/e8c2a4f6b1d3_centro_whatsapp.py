"""centro_whatsapp: baja de promociones y registro de mensajes (2026-12-04).

Dany, 4 dic 2026: «una especie de centro de control … para gestionar el
marketing por WhatsApp, tampoco quiero estar molestándolos a cada rato y se
den de baja». Eligió: 1 promoción cada 14 días y máximo 2 al mes por clienta.

Para cumplir esas reglas el programa tiene que recordar qué se le mandó a
quién y quién pidió no recibir promociones:

- `cliente.whatsapp_baja_en` / `whatsapp_baja_motivo`: la clienta respondió
  BAJA. Vacío = sí recibe promociones. Los avisos de servicio (Monedero
  abonado, apartado listo) le siguen llegando.
- `whatsapp_campana`: cada campaña de promoción (nombre, texto, filtros).
- `whatsapp_mensaje`: cada mensaje que Dany marcó como enviado o saltado.
  `clave` dice de qué fue («campana:7», «monedero_abono:123»); con el
  teléfono es única, para no mandar dos veces el mismo aviso.

Solo agrega columnas vacías y tablas nuevas: no cambia ningún dato.
El downgrade las quita.

Revision ID: e8c2a4f6b1d3
Revises: d4a6c8e0f2b1
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "e8c2a4f6b1d3"
down_revision = "d4a6c8e0f2b1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("cliente", sa.Column("whatsapp_baja_en", sa.DateTime(timezone=True), nullable=True))
    op.add_column("cliente", sa.Column("whatsapp_baja_motivo", sa.String(200), nullable=True))

    op.create_table(
        "whatsapp_campana",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("nombre", sa.String(120), nullable=False),
        sa.Column("texto", sa.Text(), nullable=False),
        sa.Column("filtros", sa.JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=True),
        sa.Column("usuario_id", sa.Integer(), sa.ForeignKey("usuario.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("cerrada_en", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "whatsapp_mensaje",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("cliente_id", sa.Integer(), sa.ForeignKey("cliente.id", ondelete="SET NULL"), nullable=True),
        sa.Column("telefono", sa.String(20), nullable=False),
        sa.Column("tipo", sa.String(20), nullable=False),
        sa.Column("clave", sa.String(80), nullable=False),
        sa.Column(
            "campana_id", sa.Integer(), sa.ForeignKey("whatsapp_campana.id", ondelete="RESTRICT"), nullable=True
        ),
        sa.Column("estado", sa.String(20), nullable=False),
        sa.Column("texto", sa.Text(), nullable=False, server_default=""),
        sa.Column("usuario_id", sa.Integer(), sa.ForeignKey("usuario.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("tipo IN ('promocion', 'aviso')", name="whatsapp_mensaje_tipo_valido"),
        sa.CheckConstraint("estado IN ('enviado', 'saltado')", name="whatsapp_mensaje_estado_valido"),
        sa.UniqueConstraint("clave", "telefono", name="uq_whatsapp_mensaje_clave_telefono"),
    )
    op.create_index("ix_whatsapp_mensaje_cliente_id", "whatsapp_mensaje", ["cliente_id"])
    op.create_index("ix_whatsapp_mensaje_telefono", "whatsapp_mensaje", ["telefono"])
    op.create_index("ix_whatsapp_mensaje_campana_id", "whatsapp_mensaje", ["campana_id"])
    op.create_index("ix_whatsapp_mensaje_created_at", "whatsapp_mensaje", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_whatsapp_mensaje_created_at", table_name="whatsapp_mensaje")
    op.drop_index("ix_whatsapp_mensaje_campana_id", table_name="whatsapp_mensaje")
    op.drop_index("ix_whatsapp_mensaje_telefono", table_name="whatsapp_mensaje")
    op.drop_index("ix_whatsapp_mensaje_cliente_id", table_name="whatsapp_mensaje")
    op.drop_table("whatsapp_mensaje")
    op.drop_table("whatsapp_campana")
    op.drop_column("cliente", "whatsapp_baja_motivo")
    op.drop_column("cliente", "whatsapp_baja_en")
