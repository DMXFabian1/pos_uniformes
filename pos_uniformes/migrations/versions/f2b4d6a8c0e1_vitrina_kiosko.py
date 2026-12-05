"""vitrina_kiosko: la publicidad del kiosko se separa de los avisos (2026-12-05).

Dany, 5 dic 2026: quiere «mostrar publicidad en el kiosko», en «modo
vitrina»: imágenes que él sube y que rotan cuando nadie usa el kiosko. Es
la idea que había empezado con `/cartel`, que hasta hoy se guardaba igual
que un aviso (vencía a las 12 h y salía revuelto en `/avisos`).

- `anuncio.tipo`: «aviso» (recado para las empleadas, lo de siempre) o
  «vitrina» (publicidad para las clientas). Todo lo que ya existe queda
  como «aviso», así que nada de lo que hoy está en las pantallas cambia.
- `anuncio.visible_desde`: desde cuándo sale. Vacío = desde ya. Sirve
  para subir hoy una promo que empieza otro día.
- `anuncio.cada_anio`: se repite cada año entre el día y mes de
  `visible_desde` y los de `expira_en`. Dany mandó 13 imágenes de
  temporada («me gustaría que estas estén en cada mes»).
- `anuncio.relleno`: imagen para los huecos entre temporadas; solo sale
  cuando ninguna otra de la vitrina está al aire («este funcionará para
  los huecos»).

Solo agrega columnas; el downgrade las quita.

Revision ID: f2b4d6a8c0e1
Revises: e8c2a4f6b1d3
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "f2b4d6a8c0e1"
down_revision = "e8c2a4f6b1d3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "anuncio",
        sa.Column("tipo", sa.String(20), nullable=False, server_default="aviso"),
    )
    op.create_index("ix_anuncio_tipo", "anuncio", ["tipo"])
    op.add_column(
        "anuncio",
        sa.Column("visible_desde", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "anuncio",
        sa.Column("cada_anio", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "anuncio",
        sa.Column("relleno", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("anuncio", "relleno")
    op.drop_column("anuncio", "cada_anio")
    op.drop_column("anuncio", "visible_desde")
    op.drop_index("ix_anuncio_tipo", table_name="anuncio")
    op.drop_column("anuncio", "tipo")
