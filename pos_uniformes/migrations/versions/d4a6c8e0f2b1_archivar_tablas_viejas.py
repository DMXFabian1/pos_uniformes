"""archivar_tablas_viejas: 5 tablas en desuso pasan al esquema `archivo` (2026-12-02).

Daniel, «Sí, prepara el PR» (diagnóstico de tablas en desuso). Nada en el
programa lee ni escribe estas tablas, ninguna otra tabla depende de ellas y
en la caja no tuvieron ni un cambio:

- `sesion_caja` (18 filas, mar-jun 2026) y `movimiento_caja` (vacía): la Caja
  antigua del POS principal. Su servicio se retiró el 2026-11-12; la
  reemplazó el corte con reactivo (`libreta_corte`, `caja_entrada`,
  `caja_retiro`, `caja_parametros`). También se mueve su tipo
  `tipo_movimiento_caja`.
- `importacion_catalogo`, `importacion_catalogo_incidencia` y
  `producto_asset`: la importación única del Gestor viejo (marzo 2026). Su
  importador se quitó del repo en este mismo cambio.

NO se borra nada: las tablas, con sus datos, índices y secuencias, solo se
mueven del esquema `public` al esquema `archivo`. Así el programa ya no las
ve y, si algún día hacen falta, siguen ahí (`SELECT * FROM archivo.sesion_caja`).
Borrarlas de verdad sería un paso aparte (`DROP SCHEMA archivo CASCADE`), solo
con el OK de Daniel.

`importacion_catalogo_fila` se queda en `public` porque el catálogo y el
inventario leen su `producto_fallback`. Se le quita la llave foránea hacia
`importacion_catalogo` (la columna `importacion_id` y sus datos se quedan).

El downgrade regresa todo a `public` y vuelve a poner la llave foránea.

Revision ID: d4a6c8e0f2b1
Revises: c9f1a3b5d7e2
"""

from __future__ import annotations

from alembic import op

revision = "d4a6c8e0f2b1"
down_revision = "c9f1a3b5d7e2"
branch_labels = None
depends_on = None

ESQUEMA_ARCHIVO = "archivo"

# Orden: primero las que apuntan a otras, al final a las que apuntan.
TABLAS_ARCHIVADAS = (
    "movimiento_caja",
    "sesion_caja",
    "importacion_catalogo_incidencia",
    "importacion_catalogo",
    "producto_asset",
)
TIPOS_ARCHIVADOS = ("tipo_movimiento_caja",)

# Postgres corta los nombres a 63 caracteres; así quedó en la base original.
FK_FILA_IMPORTACION = "fk_importacion_catalogo_fila_importacion_id_importacion_catalogo"[:63]


def upgrade() -> None:
    # La fila deja de depender de importacion_catalogo. Se busca la llave por
    # lo que une (no por su nombre) para no depender de cómo se llame en cada base.
    op.execute(
        """
        DO $$
        DECLARE r record;
        BEGIN
            FOR r IN
                SELECT c.conname
                FROM pg_constraint c
                WHERE c.contype = 'f'
                  AND c.conrelid = 'public.importacion_catalogo_fila'::regclass
                  AND c.confrelid = 'public.importacion_catalogo'::regclass
            LOOP
                EXECUTE format('ALTER TABLE public.importacion_catalogo_fila DROP CONSTRAINT %I', r.conname);
            END LOOP;
        END $$;
        """
    )
    op.execute(f"CREATE SCHEMA IF NOT EXISTS {ESQUEMA_ARCHIVO}")
    for tabla in TABLAS_ARCHIVADAS:
        op.execute(f"ALTER TABLE IF EXISTS public.{tabla} SET SCHEMA {ESQUEMA_ARCHIVO}")
    for tipo in TIPOS_ARCHIVADOS:
        op.execute(
            f"""
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace
                    WHERE n.nspname = 'public' AND t.typname = '{tipo}'
                ) THEN
                    ALTER TYPE public.{tipo} SET SCHEMA {ESQUEMA_ARCHIVO};
                END IF;
            END $$;
            """
        )


def downgrade() -> None:
    for tipo in TIPOS_ARCHIVADOS:
        op.execute(
            f"""
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace
                    WHERE n.nspname = '{ESQUEMA_ARCHIVO}' AND t.typname = '{tipo}'
                ) THEN
                    ALTER TYPE {ESQUEMA_ARCHIVO}.{tipo} SET SCHEMA public;
                END IF;
            END $$;
            """
        )
    for tabla in reversed(TABLAS_ARCHIVADAS):
        op.execute(f"ALTER TABLE IF EXISTS {ESQUEMA_ARCHIVO}.{tabla} SET SCHEMA public")
    op.execute(
        f"ALTER TABLE public.importacion_catalogo_fila ADD CONSTRAINT {FK_FILA_IMPORTACION} "
        "FOREIGN KEY (importacion_id) REFERENCES public.importacion_catalogo (id) ON DELETE CASCADE"
    )
    # El esquema se queda solo si alguien guardó algo más ahí.
    op.execute(f"DROP SCHEMA IF EXISTS {ESQUEMA_ARCHIVO} RESTRICT")
