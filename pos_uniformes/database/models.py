"""Modelos ORM para catalogo, inventario, compras, ventas y seguridad."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import Enum

from sqlalchemy import CheckConstraint, DateTime, Enum as SqlEnum, Index
from sqlalchemy import Date, JSON, Boolean, ForeignKey, Integer, LargeBinary, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy import false as sa_false
from sqlalchemy import text as sa_text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from pos_uniformes.database.connection import Base


class TipoMovimientoInventario(str, Enum):
    ENTRADA_COMPRA = "ENTRADA_COMPRA"
    SALIDA_VENTA = "SALIDA_VENTA"
    AJUSTE_ENTRADA = "AJUSTE_ENTRADA"
    AJUSTE_SALIDA = "AJUSTE_SALIDA"
    CANCELACION_VENTA = "CANCELACION_VENTA"
    APARTADO_RESERVA = "APARTADO_RESERVA"
    APARTADO_LIBERACION = "APARTADO_LIBERACION"


class TipoMovimientoBodega(str, Enum):
    INGRESO = "INGRESO"
    RETIRO = "RETIRO"
    TRANSFERENCIA = "TRANSFERENCIA"
    MOVER_CAJA = "MOVER_CAJA"
    CREAR_CAJA = "CREAR_CAJA"
    AJUSTE = "AJUSTE"
    CORRECCION = "CORRECCION"


class CategoriaCaja(str, Enum):
    A = "A"
    B = "B"
    C = "C"
    D = "D"


CATEGORIA_CAJA_LABELS: dict[str, str] = {
    "A": "Alta rotación",
    "B": "Excedentes escuelas",
    "C": "Temporada",
    "D": "Descatalogado",
}


class EstadoCaja(str, Enum):
    ACTIVA = "ACTIVA"
    VACIA = "VACIA"
    CERRADA = "CERRADA"


class RolUsuario(str, Enum):
    ADMIN = "ADMIN"
    CAJERO = "CAJERO"


class TipoCliente(str, Enum):
    GENERAL = "GENERAL"
    PROFESOR = "PROFESOR"
    MAYORISTA = "MAYORISTA"


class NivelLealtad(str, Enum):
    BASICO = "BASICO"
    LEAL = "LEAL"
    PROFESOR = "PROFESOR"
    MAYORISTA = "MAYORISTA"


class EstadoCompra(str, Enum):
    BORRADOR = "BORRADOR"
    CONFIRMADA = "CONFIRMADA"
    CANCELADA = "CANCELADA"


class EstadoVenta(str, Enum):
    BORRADOR = "BORRADOR"
    CONFIRMADA = "CONFIRMADA"
    CANCELADA = "CANCELADA"


class ModoOrigenVenta(str, Enum):
    UNASSIGNED = "UNASSIGNED"
    EMPLOYEE = "EMPLOYEE"
    OPERATOR_DIRECT = "OPERATOR_DIRECT"


class EstadoApartado(str, Enum):
    ACTIVO = "ACTIVO"
    LIQUIDADO = "LIQUIDADO"
    ENTREGADO = "ENTREGADO"
    CANCELADO = "CANCELADO"


class EstadoPresupuesto(str, Enum):
    BORRADOR = "BORRADOR"
    EMITIDO = "EMITIDO"
    CANCELADO = "CANCELADO"
    CONVERTIDO = "CONVERTIDO"


class TipoEntidadCatalogo(str, Enum):
    CATEGORIA = "CATEGORIA"
    MARCA = "MARCA"
    PRODUCTO = "PRODUCTO"
    PRESENTACION = "PRESENTACION"


class TipoCambioCatalogo(str, Enum):
    CREACION = "CREACION"
    ACTUALIZACION = "ACTUALIZACION"
    ESTADO = "ESTADO"
    ELIMINACION = "ELIMINACION"


class TipoMovimientoCaja(str, Enum):
    REACTIVO = "REACTIVO"
    INGRESO = "INGRESO"
    RETIRO = "RETIRO"


class Usuario(Base):
    __tablename__ = "usuario"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    nombre_completo: Mapped[str] = mapped_column(String(150), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    rol: Mapped[RolUsuario] = mapped_column(
        SqlEnum(RolUsuario, name="rol_usuario"),
        nullable=False,
        index=True,
    )
    activo: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    compras: Mapped[list["Compra"]] = relationship(back_populates="usuario")
    ventas: Mapped[list["Venta"]] = relationship(
        back_populates="usuario",
        foreign_keys="Venta.usuario_id",
    )
    ventas_canceladas: Mapped[list["Venta"]] = relationship(
        back_populates="cancelado_por",
        foreign_keys="Venta.cancelado_por_id",
    )
    apartados: Mapped[list["Apartado"]] = relationship(
        back_populates="usuario",
        foreign_keys="Apartado.usuario_id",
    )
    apartados_cancelados: Mapped[list["Apartado"]] = relationship(
        back_populates="cancelado_por",
        foreign_keys="Apartado.cancelado_por_id",
    )
    apartados_entregados: Mapped[list["Apartado"]] = relationship(
        back_populates="entregado_por",
        foreign_keys="Apartado.entregado_por_id",
    )
    apartados_abonos: Mapped[list["ApartadoAbono"]] = relationship(
        back_populates="usuario",
        foreign_keys="ApartadoAbono.usuario_id",
    )
    cajas_abiertas: Mapped[list["SesionCaja"]] = relationship(
        back_populates="abierta_por",
        foreign_keys="SesionCaja.abierta_por_id",
    )
    cajas_cerradas: Mapped[list["SesionCaja"]] = relationship(
        back_populates="cerrada_por",
        foreign_keys="SesionCaja.cerrada_por_id",
    )
    movimientos_caja: Mapped[list["MovimientoCaja"]] = relationship(back_populates="usuario")
    cambios_catalogo: Mapped[list["CambioCatalogo"]] = relationship(back_populates="usuario")
    cambios_marketing: Mapped[list["CambioMarketingConfiguracion"]] = relationship(
        back_populates="usuario",
        foreign_keys="CambioMarketingConfiguracion.usuario_id",
        order_by="desc(CambioMarketingConfiguracion.created_at)",
    )
    promociones_manual_autorizadas: Mapped[list["AutorizacionPromocionManual"]] = relationship(
        back_populates="usuario",
        foreign_keys="AutorizacionPromocionManual.usuario_id",
        order_by="desc(AutorizacionPromocionManual.created_at)",
    )
    presupuestos: Mapped[list["Presupuesto"]] = relationship(back_populates="usuario")


class ConfiguracionNegocio(Base):
    __tablename__ = "configuracion_negocio"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre_negocio: Mapped[str] = mapped_column(String(160), nullable=False, default="POS Uniformes")
    logo_path: Mapped[str | None] = mapped_column(Text())
    loyalty_review_window_days: Mapped[int] = mapped_column(Integer, nullable=False, default=365)
    leal_spend_threshold: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("3000.00"))
    leal_purchase_count_threshold: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    leal_purchase_sum_threshold: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
        default=Decimal("2000.00"),
    )
    #: E6: importe a precio de lista que cada empleada puede comprar al mes con
    #: su nivel de descuento (de ahí en adelante, el 5 %). 0 = sin tope.
    tope_compra_empleada_mes: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("3000.00"), server_default="3000"
    )
    discount_basico: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("5.00"))
    discount_leal: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("10.00"))
    discount_profesor: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("15.00"))
    discount_mayorista: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("20.00"))
    telefono: Mapped[str | None] = mapped_column(String(40))
    direccion: Mapped[str | None] = mapped_column(Text())
    pie_ticket: Mapped[str | None] = mapped_column(Text())
    #: Cómo se eligen los adornos de temporada en TODA la tienda: "auto"
    #: (calendario), "apagada", o "fija" con `temporada_archivo`. Vacío =
    #: automático. Vive aquí y no en cada máquina porque es de la tienda
    #: (2026-10-09): ponerlo en una y que las otras no se enteren era peor
    #: que no tenerlo.
    temporada_modo: Mapped[str | None] = mapped_column(String(16))
    temporada_archivo: Mapped[str | None] = mapped_column(String(40))
    transferencia_banco: Mapped[str | None] = mapped_column(String(120))
    transferencia_beneficiario: Mapped[str | None] = mapped_column(String(160))
    transferencia_clabe: Mapped[str | None] = mapped_column(String(40))
    transferencia_instrucciones: Mapped[str | None] = mapped_column(Text())
    whatsapp_apartado_recordatorio: Mapped[str | None] = mapped_column(Text())
    whatsapp_apartado_liquidado: Mapped[str | None] = mapped_column(Text())
    whatsapp_cliente_promocion: Mapped[str | None] = mapped_column(Text())
    whatsapp_cliente_seguimiento: Mapped[str | None] = mapped_column(Text())
    whatsapp_cliente_saludo: Mapped[str | None] = mapped_column(Text())
    # Fechas y prioridades de las temporadas que la tienda movió de las de
    # fábrica: {"halloween": {"desde": "10-15", "hasta": "11-02", "prioridad": 2}}
    temporada_fechas: Mapped[dict | None] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql")
    )
    impresora_preferida: Mapped[str | None] = mapped_column(String(200))
    impresora_tickets: Mapped[str | None] = mapped_column(String(200))
    copias_ticket: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    # Frecuencia de conteo de "productos básicos" (sin escuela). NULL = usar el
    # default global. Es global porque los básicos no pertenecen a una escuela.
    dias_vigencia_basicos: Mapped[int | None] = mapped_column(Integer)
    promo_authorization_code_hash: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class SesionCaja(Base):
    __tablename__ = "sesion_caja"

    id: Mapped[int] = mapped_column(primary_key=True)
    abierta_por_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), nullable=False, index=True)
    cerrada_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"), index=True)
    monto_apertura: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    monto_cierre_declarado: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    monto_esperado_cierre: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    diferencia_cierre: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    observacion_apertura: Mapped[str | None] = mapped_column(Text())
    observacion_cierre: Mapped[str | None] = mapped_column(Text())
    abierta_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )
    cerrada_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)

    abierta_por: Mapped["Usuario"] = relationship(
        back_populates="cajas_abiertas",
        foreign_keys=[abierta_por_id],
    )
    cerrada_por: Mapped["Usuario | None"] = relationship(
        back_populates="cajas_cerradas",
        foreign_keys=[cerrada_por_id],
    )
    movimientos: Mapped[list["MovimientoCaja"]] = relationship(
        back_populates="sesion_caja",
        cascade="all, delete-orphan",
        order_by="MovimientoCaja.created_at.desc()",
    )


class MovimientoCaja(Base):
    __tablename__ = "movimiento_caja"

    id: Mapped[int] = mapped_column(primary_key=True)
    sesion_caja_id: Mapped[int] = mapped_column(ForeignKey("sesion_caja.id"), nullable=False, index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), nullable=False, index=True)
    tipo: Mapped[TipoMovimientoCaja] = mapped_column(
        SqlEnum(TipoMovimientoCaja, name="tipo_movimiento_caja"),
        nullable=False,
        index=True,
    )
    monto: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    concepto: Mapped[str | None] = mapped_column(Text())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    sesion_caja: Mapped["SesionCaja"] = relationship(back_populates="movimientos")
    usuario: Mapped["Usuario"] = relationship(back_populates="movimientos_caja")


class Proveedor(Base):
    __tablename__ = "proveedor"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(150), unique=True, nullable=False, index=True)
    telefono: Mapped[str | None] = mapped_column(String(30))
    email: Mapped[str | None] = mapped_column(String(120))
    direccion: Mapped[str | None] = mapped_column(Text())
    activo: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    compras: Mapped[list["Compra"]] = relationship(back_populates="proveedor")


class Cliente(Base):
    __tablename__ = "cliente"

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo_cliente: Mapped[str] = mapped_column(String(30), nullable=False, unique=True, index=True)
    nombre: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    tipo_cliente: Mapped[TipoCliente] = mapped_column(
        SqlEnum(TipoCliente, name="tipo_cliente"),
        default=TipoCliente.GENERAL,
        nullable=False,
        index=True,
    )
    descuento_preferente: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0.00"), nullable=False)
    # E1-A: el nivel histórico se conserva, pero una ficha puede no tener
    # nivel (NULL = «Sin nivel»). No se asigna BASICO por omisión.
    nivel_lealtad: Mapped[NivelLealtad | None] = mapped_column(
        SqlEnum(NivelLealtad, name="nivel_lealtad"),
        nullable=True,
        index=True,
    )
    telefono: Mapped[str | None] = mapped_column(String(40), index=True)
    # E1-A: 10 dígitos derivados de `telefono` para detectar duplicados.
    # No es único: un teléfono compartido es válido. `telefono` no se toca.
    telefono_normalizado: Mapped[str | None] = mapped_column(String(10), index=True)
    origen_alta: Mapped[str | None] = mapped_column(String(30))
    # E1-C0: tipo del catálogo nuevo (GENERAL, DOCENTE, MAYORISTA, INSTITUCION).
    # El enum `tipo_cliente` de arriba queda congelado como historial (etapa R).
    tipo_cliente_id: Mapped[int | None] = mapped_column(
        ForeignKey("cliente_tipo.id", ondelete="RESTRICT"), index=True
    )
    # E1-C0: archivado reversible. Una ficha archivada queda fuera de todo
    # flujo, pero sus operaciones conservan su `cliente_id` (C12).
    archivado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    archivado_motivo: Mapped[str | None] = mapped_column(String(255))
    cliente_desde: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    nivel_asignado_por_user_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"), index=True)
    nivel_asignado_por_rol: Mapped[str | None] = mapped_column(String(20))
    nivel_asignacion_motivo: Mapped[str | None] = mapped_column(String(255))
    card_image_path: Mapped[str | None] = mapped_column(Text())
    notas: Mapped[str | None] = mapped_column(Text())
    activo: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    apartados: Mapped[list["Apartado"]] = relationship(back_populates="cliente")
    ventas: Mapped[list["Venta"]] = relationship(back_populates="cliente")
    promociones_manual_autorizadas: Mapped[list["AutorizacionPromocionManual"]] = relationship(
        back_populates="cliente",
        order_by="desc(AutorizacionPromocionManual.created_at)",
    )
    presupuestos: Mapped[list["Presupuesto"]] = relationship(back_populates="cliente")
    tipo_catalogo: Mapped["ClienteTipo | None"] = relationship()


class ClienteTipo(Base):
    """E1-C0: catálogo de tipos de cliente. Un tipo es una etiqueta: no da
    nivel, membresía ni beneficio. La carga inicial son exactamente GENERAL,
    DOCENTE, MAYORISTA e INSTITUCION (P1); administrarlo es de E3."""

    __tablename__ = "cliente_tipo"

    id: Mapped[int] = mapped_column(primary_key=True)
    clave: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    nombre: Mapped[str] = mapped_column(String(60), nullable=False)
    descripcion: Mapped[str | None] = mapped_column(Text())
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    orden: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class ClienteEvento(Base):
    """E1-A: bitácora de la ficha del cliente (solo agrega; no se borra)."""

    __tablename__ = "cliente_evento"

    id: Mapped[int] = mapped_column(primary_key=True)
    cliente_id: Mapped[int] = mapped_column(
        ForeignKey("cliente.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    tipo: Mapped[str] = mapped_column(String(40), nullable=False)
    detalle: Mapped[dict | None] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="RESTRICT"))
    employee_code: Mapped[str | None] = mapped_column(String(40))
    origen: Mapped[str | None] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )


# -- E4: programas y membresías -------------------------------------------------
# E5-A (2026-11-10): cada programa abona un % al Monedero (`tasa_monedero`) y
# Mayorista puede tomarlo como descuento en la compra (`permite_descuento`).
# Un cliente tiene como máximo UNA membresía activa y UNA propuesta pendiente
# (D1 ajustada); lo garantizan dos índices únicos parciales, no la pantalla.

PROGRAMA_ESTADOS = ("borrador", "activo", "pausado", "cerrado")
PROGRAMA_INGRESO_MODOS = ("directo_empleada", "aprobacion_dueno", "automatico")
MEMBRESIA_ESTADOS = ("pendiente", "activa", "rechazada", "expirada", "cancelada", "vencida", "reemplazada")


def _en(columna: str, valores: tuple[str, ...]) -> str:
    return f"{columna} IN (" + ", ".join(f"'{v}'" for v in valores) + ")"


class Programa(Base):
    __tablename__ = "programa"
    __table_args__ = (
        CheckConstraint(_en("estado", PROGRAMA_ESTADOS), name="programa_estado_valido"),
        CheckConstraint(_en("ingreso_modo", PROGRAMA_INGRESO_MODOS), name="programa_ingreso_modo_valido"),
        CheckConstraint("tasa_monedero >= 0 AND tasa_monedero <= 100", name="programa_tasa_monedero_valida"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    clave: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    nombre: Mapped[str] = mapped_column(String(80), nullable=False)
    descripcion: Mapped[str | None] = mapped_column(Text())
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="borrador")
    ingreso_modo: Mapped[str] = mapped_column(String(30), nullable=False)
    #: Tipo que toma el cliente al aprobarse (P-E4-2). Vacío = no cambia el tipo.
    tipo_sugerido_clave: Mapped[str | None] = mapped_column(String(30))
    #: Vacío = sin vencimiento (P-E4-3).
    vigencia_dias: Mapped[int | None] = mapped_column(Integer)
    orden: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    #: E5-A: % de cada compra que el miembro recibe en su Monedero.
    tasa_monedero: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("0"), server_default=sa_text("0")
    )
    #: E5-A: puede cambiar su % por descuento en la compra (Mayorista).
    permite_descuento: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=sa_text("false")
    )
    creado_por_usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class Membresia(Base):
    __tablename__ = "membresia"
    __table_args__ = (
        CheckConstraint(_en("estado", MEMBRESIA_ESTADOS), name="membresia_estado_valido"),
        Index(
            "ux_membresia_una_activa_por_cliente",
            "cliente_id",
            unique=True,
            postgresql_where=sa_text("estado = 'activa'"),
            sqlite_where=sa_text("estado = 'activa'"),
        ),
        Index(
            "ux_membresia_una_pendiente_por_cliente",
            "cliente_id",
            unique=True,
            postgresql_where=sa_text("estado = 'pendiente'"),
            sqlite_where=sa_text("estado = 'pendiente'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    cliente_id: Mapped[int] = mapped_column(ForeignKey("cliente.id", ondelete="RESTRICT"), nullable=False, index=True)
    programa_id: Mapped[int] = mapped_column(ForeignKey("programa.id", ondelete="RESTRICT"), nullable=False, index=True)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    desde: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    hasta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    propuesta_por_employee_code: Mapped[str | None] = mapped_column(String(40))
    motivo_propuesta: Mapped[str | None] = mapped_column(String(255))
    alta_por_usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="RESTRICT"))
    resuelta_por: Mapped[str | None] = mapped_column(String(80))
    resuelta_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    motivo_resolucion: Mapped[str | None] = mapped_column(String(255))
    #: E4-B: recordatorios diarios al dueño y cuándo vio la empleada la respuesta.
    recordatorios: Mapped[int] = mapped_column(Integer, server_default=sa_text("0"), default=0, nullable=False)
    ultimo_recordatorio_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    avisada_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    programa: Mapped["Programa"] = relationship()


class ProgramaTasaCambio(Base):
    """E5-A: bitácora de cada cambio del % de Monedero de un programa."""

    __tablename__ = "programa_tasa_cambio"

    id: Mapped[int] = mapped_column(primary_key=True)
    programa_id: Mapped[int] = mapped_column(
        ForeignKey("programa.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    antes: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    despues: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class RebajaProducto(Base):
    """E7: una prenda en Oferta o Liquidación (Daniel, 2026-11-11).

    `precio_venta` de la variante NO se toca: aquí va el precio rebajado y, al
    terminar, la prenda vuelve sola a su precio. Una prenda rebajada no lleva
    ningún otro descuento ni genera Monedero (rebaja_service).
    """

    __tablename__ = "rebaja_producto"
    __table_args__ = (
        CheckConstraint("tipo IN ('oferta', 'liquidacion')", name="rebaja_tipo_valido"),
        CheckConstraint("precio > 0", name="rebaja_precio_positivo"),
        Index(
            "uq_rebaja_producto_activa_por_variante",
            "variante_id",
            unique=True,
            postgresql_where=sa_text("activa"),
            sqlite_where=sa_text("activa"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    variante_id: Mapped[int] = mapped_column(ForeignKey("variante.id", ondelete="CASCADE"), nullable=False, index=True)
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    precio: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    #: Precio normal cuando se rebajó (para «Antes $…» y la bitácora).
    precio_antes: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    #: Último día de la oferta (inclusive). Liquidación: sin fecha.
    hasta: Mapped[date | None] = mapped_column(Date, nullable=True)
    activa: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=sa_text("true"))
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    terminada_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class NivelDescuentoEmpleada(Base):
    """E6: niveles del descuento de empleadas (Daniel, 2026-11-10).

    Las comisiones de un mes dan el % con el que compra el mes siguiente
    (incentivo_empleada_service)."""

    __tablename__ = "nivel_descuento_empleada"
    __table_args__ = (
        CheckConstraint("comisiones_minimas >= 0", name="nivel_desc_emp_comisiones_validas"),
        CheckConstraint("porcentaje >= 0 AND porcentaje <= 30", name="nivel_desc_emp_pct_valido"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    comisiones_minimas: Mapped[int] = mapped_column(Integer, nullable=False, unique=True)
    porcentaje: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)


class MembresiaEvento(Base):
    """Historial inmutable de cada membresía (quién, cuándo, por qué)."""

    __tablename__ = "membresia_evento"

    id: Mapped[int] = mapped_column(primary_key=True)
    membresia_id: Mapped[int] = mapped_column(
        ForeignKey("membresia.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    tipo: Mapped[str] = mapped_column(String(40), nullable=False)
    antes: Mapped[str | None] = mapped_column(String(20))
    despues: Mapped[str | None] = mapped_column(String(20))
    motivo: Mapped[str | None] = mapped_column(String(255))
    detalle: Mapped[dict | None] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="RESTRICT"))
    employee_code: Mapped[str | None] = mapped_column(String(40))
    quien: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )


class Empleada(Base):
    __tablename__ = "empleada"

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    nombre_completo: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    pin_hash: Mapped[str | None] = mapped_column(String(255))
    activo: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class Categoria(Base):
    __tablename__ = "categoria"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    descripcion: Mapped[str | None] = mapped_column(Text())
    activo: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    productos: Mapped[list["Producto"]] = relationship(back_populates="categoria")


class Marca(Base):
    __tablename__ = "marca"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    descripcion: Mapped[str | None] = mapped_column(Text())
    activo: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    productos: Mapped[list["Producto"]] = relationship(back_populates="marca")


class Escuela(Base):
    __tablename__ = "escuela"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(150), unique=True, nullable=False, index=True)
    activo: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    productos: Mapped[list["Producto"]] = relationship(back_populates="escuela")


class TipoPrenda(Base):
    __tablename__ = "tipo_prenda"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    activo: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    productos: Mapped[list["Producto"]] = relationship(back_populates="tipo_prenda")


class TipoPieza(Base):
    __tablename__ = "tipo_pieza"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    activo: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    productos: Mapped[list["Producto"]] = relationship(back_populates="tipo_pieza")


class NivelEducativo(Base):
    __tablename__ = "nivel_educativo"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    activo: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    productos: Mapped[list["Producto"]] = relationship(back_populates="nivel_educativo")


class AtributoProducto(Base):
    __tablename__ = "atributo_producto"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    activo: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    productos: Mapped[list["Producto"]] = relationship(back_populates="atributo")


class SkuSequence(Base):
    __tablename__ = "sku_sequence"

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    prefijo: Mapped[str] = mapped_column(String(20), nullable=False, default="SKU")
    padding: Mapped[int] = mapped_column(Integer, nullable=False, default=6)
    ultimo_numero: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class CambioCatalogo(Base):
    __tablename__ = "cambio_catalogo"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuario.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    entidad_tipo: Mapped[TipoEntidadCatalogo] = mapped_column(
        SqlEnum(TipoEntidadCatalogo, name="tipo_entidad_catalogo"),
        nullable=False,
        index=True,
    )
    entidad_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    accion: Mapped[TipoCambioCatalogo] = mapped_column(
        SqlEnum(TipoCambioCatalogo, name="tipo_cambio_catalogo"),
        nullable=False,
        index=True,
    )
    campo: Mapped[str] = mapped_column(String(80), nullable=False)
    valor_anterior: Mapped[str | None] = mapped_column(Text())
    valor_nuevo: Mapped[str | None] = mapped_column(Text())
    descripcion_entidad: Mapped[str] = mapped_column(String(200), nullable=False)
    observacion: Mapped[str | None] = mapped_column(Text())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    usuario: Mapped["Usuario"] = relationship(back_populates="cambios_catalogo")


class AutorizacionPromocionManual(Base):
    __tablename__ = "autorizacion_promocion_manual"

    id: Mapped[int] = mapped_column(primary_key=True)
    venta_id: Mapped[int | None] = mapped_column(
        ForeignKey("venta.id", ondelete="SET NULL"),
        index=True,
    )
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuario.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    cliente_id: Mapped[int | None] = mapped_column(
        ForeignKey("cliente.id", ondelete="SET NULL"),
        index=True,
    )
    rol_usuario: Mapped[str | None] = mapped_column(String(20))
    folio_venta: Mapped[str | None] = mapped_column(String(40), index=True)
    porcentaje_lealtad: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0.00"))
    porcentaje_promocion: Mapped[Decimal] = mapped_column(
        Numeric(5, 2),
        nullable=False,
        default=Decimal("0.00"),
    )
    porcentaje_aplicado: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0.00"))
    origen_aplicado: Mapped[str] = mapped_column(String(40), nullable=False, default="SIN_DESCUENTO")
    observacion: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    venta: Mapped["Venta | None"] = relationship(back_populates="promociones_manual_autorizadas")
    usuario: Mapped["Usuario"] = relationship(back_populates="promociones_manual_autorizadas")
    cliente: Mapped["Cliente | None"] = relationship(back_populates="promociones_manual_autorizadas")


class CambioMarketingConfiguracion(Base):
    __tablename__ = "cambio_marketing_configuracion"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuario.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    rol_usuario: Mapped[str | None] = mapped_column(String(20))
    seccion: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    campo: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    etiqueta_campo: Mapped[str] = mapped_column(String(120), nullable=False)
    valor_anterior: Mapped[str | None] = mapped_column(Text())
    valor_nuevo: Mapped[str | None] = mapped_column(Text())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    usuario: Mapped["Usuario"] = relationship(back_populates="cambios_marketing")


class Producto(Base):
    __tablename__ = "producto"
    __table_args__ = (
        UniqueConstraint("marca_id", "nombre", name="producto_nombre_marca_unico"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    categoria_id: Mapped[int] = mapped_column(
        ForeignKey("categoria.id", ondelete="RESTRICT"),
        nullable=False,
    )
    marca_id: Mapped[int] = mapped_column(
        ForeignKey("marca.id", ondelete="RESTRICT"),
        nullable=False,
    )
    nombre: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    nombre_base: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    escuela_id: Mapped[int | None] = mapped_column(
        ForeignKey("escuela.id", ondelete="RESTRICT"),
        index=True,
    )
    tipo_prenda_id: Mapped[int | None] = mapped_column(
        ForeignKey("tipo_prenda.id", ondelete="RESTRICT"),
        index=True,
    )
    tipo_pieza_id: Mapped[int | None] = mapped_column(
        ForeignKey("tipo_pieza.id", ondelete="RESTRICT"),
        index=True,
    )
    nivel_educativo_id: Mapped[int | None] = mapped_column(
        ForeignKey("nivel_educativo.id", ondelete="RESTRICT"),
        index=True,
    )
    atributo_id: Mapped[int | None] = mapped_column(
        ForeignKey("atributo_producto.id", ondelete="RESTRICT"),
        index=True,
    )
    genero: Mapped[str | None] = mapped_column(String(50), index=True)
    escudo: Mapped[str | None] = mapped_column(String(120))
    ubicacion: Mapped[str | None] = mapped_column(String(120))
    descripcion: Mapped[str | None] = mapped_column(Text())
    # Ropa normal que entró con el código del proveedor como nombre y todavía
    # no se identifica (Daniel la va nombrando conforme saca la mercancía,
    # 2026-10-20). La bandeja «Por nombrar» del POS y del celular lista esto.
    por_identificar: Mapped[bool] = mapped_column(
        Boolean(), default=False, nullable=False, server_default=sa_false(), index=True
    )
    activo: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    categoria: Mapped["Categoria"] = relationship(back_populates="productos")
    marca: Mapped["Marca"] = relationship(back_populates="productos")
    escuela: Mapped["Escuela | None"] = relationship(back_populates="productos")
    tipo_prenda: Mapped["TipoPrenda | None"] = relationship(back_populates="productos")

    @property
    def nombre_completo(self) -> str:
        """'Camisa Cuello olan Blanca · Oficial · Camisa': el nombre con su tipo
        de prenda y de pieza, para donde haga falta decirlo todo. Desde el
        rediseño del catálogo (2026-09-20) `nombre` va limpio y esto se arma."""
        partes = [str(self.nombre or "").split("|")[0].strip()]
        for rel in (self.tipo_prenda, self.tipo_pieza):
            n = str(getattr(rel, "nombre", "") or "").strip()
            if n and n not in partes:
                partes.append(n)
        return " · ".join(partes)
    tipo_pieza: Mapped["TipoPieza | None"] = relationship(back_populates="productos")
    nivel_educativo: Mapped["NivelEducativo | None"] = relationship(back_populates="productos")
    atributo: Mapped["AtributoProducto | None"] = relationship(back_populates="productos")
    variantes: Mapped[list["Variante"]] = relationship(
        back_populates="producto",
        cascade="all, delete-orphan",
    )


class Variante(Base):
    __tablename__ = "variante"
    __table_args__ = (
        UniqueConstraint("producto_id", "talla", "color", name="producto_talla_color_unico"),
        # Sin piso: desde 2026-09-14 la venta del kiosko descuenta y un stock
        # negativo es la lista de qué recontar (migración cd3e4f5a6b7c).
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    producto_id: Mapped[int] = mapped_column(
        ForeignKey("producto.id", ondelete="CASCADE"),
        nullable=False,
    )
    sku: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    talla: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    color: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    nombre_legacy: Mapped[str | None] = mapped_column(String(220), index=True)
    origen_legacy: Mapped[bool] = mapped_column(default=False, nullable=False)
    legacy_last_modified: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    precio_venta: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    costo_referencia: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    stock_actual: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    stock_minimo: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ultimo_conteo_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    disponibilidad_oculta: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    bodega_contenidos: Mapped[list["BodegaContenido"]] = relationship(
        "BodegaContenido", viewonly=True, lazy="noload",
    )

    @property
    def stock_piso(self) -> int:
        if not self.bodega_contenidos:
            return 0
        return sum(
            c.cantidad for c in self.bodega_contenidos
            if c.caja and c.caja.ubicacion and c.caja.ubicacion.rack.upper() == "PISO"
        )

    @property
    def stock_bodega(self) -> int:
        if not self.bodega_contenidos:
            return 0
        return sum(
            c.cantidad for c in self.bodega_contenidos
            if c.caja and c.caja.ubicacion and c.caja.ubicacion.rack.upper() != "PISO"
        )

    @property
    def stock_tienda(self) -> int:
        return self.stock_actual - self.stock_piso - self.stock_bodega
    activo: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    producto: Mapped["Producto"] = relationship(back_populates="variantes")
    movimientos_inventario: Mapped[list["MovimientoInventario"]] = relationship(
        back_populates="variante",
        cascade="all, delete-orphan",
        order_by="MovimientoInventario.created_at.desc()",
    )
    compras_detalle: Mapped[list["CompraDetalle"]] = relationship(back_populates="variante")
    ventas_detalle: Mapped[list["VentaDetalle"]] = relationship(back_populates="variante")
    apartados_detalle: Mapped[list["ApartadoDetalle"]] = relationship(back_populates="variante")
    presupuestos_detalle: Mapped[list["PresupuestoDetalle"]] = relationship(back_populates="variante")
    assets: Mapped[list["ProductoAsset"]] = relationship(
        back_populates="variante",
        cascade="all, delete-orphan",
    )


class ProductoFoto(Base):
    """La foto del modelo (una por producto), en dos tamaños ya listos.

    `miniatura` (~400 px) para la cuadrícula del kiosko, `mediana` (~1000 px)
    para la ficha. El original no se guarda. `hash` es de la miniatura: es lo
    único que viaja en el catálogo a los kioskos, y con eso saben si ya la
    tienen en su disco (2026-10-20).
    """

    __tablename__ = "producto_foto"

    producto_id: Mapped[int] = mapped_column(ForeignKey("producto.id", ondelete="CASCADE"), primary_key=True)
    hash: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    miniatura: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    mediana: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    ancho: Mapped[int] = mapped_column(Integer, nullable=False)
    alto: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class ProductoAsset(Base):
    __tablename__ = "producto_asset"
    __table_args__ = (
        UniqueConstraint(
            "variante_id",
            "tipo",
            "es_legacy",
            "ruta",
            name="producto_asset_variante_tipo_ruta_unico",
        ),
        CheckConstraint(
            "tipo IN ('QR', 'LABEL_SPLIT', 'IMAGE')",
            name="producto_asset_tipo_valido",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    variante_id: Mapped[int] = mapped_column(
        ForeignKey("variante.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tipo: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    ruta: Mapped[str] = mapped_column(Text(), nullable=False)
    es_legacy: Mapped[bool] = mapped_column(default=False, nullable=False, index=True)
    checksum: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    variante: Mapped["Variante"] = relationship(back_populates="assets")


class ImportacionCatalogo(Base):
    __tablename__ = "importacion_catalogo"

    id: Mapped[int] = mapped_column(primary_key=True)
    fuente_nombre: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    fuente_ruta: Mapped[str] = mapped_column(Text(), nullable=False)
    reporte_ruta: Mapped[str | None] = mapped_column(Text())
    filas_leidas: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    familias_creadas: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    variantes_creadas: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    assets_creados: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    movimientos_stock_creados: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicados_fallback: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_sku_legacy: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    observaciones: Mapped[str | None] = mapped_column(Text())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)

    filas: Mapped[list["ImportacionCatalogoFila"]] = relationship(
        back_populates="importacion",
        cascade="all, delete-orphan",
    )
    incidencias: Mapped[list["ImportacionCatalogoIncidencia"]] = relationship(
        back_populates="importacion",
        cascade="all, delete-orphan",
    )


class ImportacionCatalogoFila(Base):
    __tablename__ = "importacion_catalogo_fila"
    __table_args__ = (
        UniqueConstraint("importacion_id", "legacy_sku", name="importacion_catalogo_fila_sku_unico"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    importacion_id: Mapped[int] = mapped_column(
        ForeignKey("importacion_catalogo.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    legacy_sku: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    legacy_nombre: Mapped[str] = mapped_column(String(220), nullable=False)
    legacy_nombre_base: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    legacy_talla: Mapped[str] = mapped_column(String(30), nullable=False)
    legacy_color: Mapped[str] = mapped_column(String(50), nullable=False)
    legacy_precio: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    legacy_inventario: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    legacy_last_modified: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    producto_id: Mapped[int | None] = mapped_column(ForeignKey("producto.id", ondelete="SET NULL"), index=True)
    variante_id: Mapped[int | None] = mapped_column(ForeignKey("variante.id", ondelete="SET NULL"), index=True)
    producto_fallback: Mapped[bool] = mapped_column(default=False, nullable=False, index=True)
    clave_familia: Mapped[str | None] = mapped_column(Text())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    importacion: Mapped["ImportacionCatalogo"] = relationship(back_populates="filas")


class ImportacionCatalogoIncidencia(Base):
    __tablename__ = "importacion_catalogo_incidencia"
    __table_args__ = (
        CheckConstraint(
            "severidad IN ('INFO', 'WARNING', 'ERROR')",
            name="importacion_catalogo_incidencia_severidad_valida",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    importacion_id: Mapped[int] = mapped_column(
        ForeignKey("importacion_catalogo.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    fila_id: Mapped[int | None] = mapped_column(
        ForeignKey("importacion_catalogo_fila.id", ondelete="SET NULL"),
        index=True,
    )
    producto_id: Mapped[int | None] = mapped_column(ForeignKey("producto.id", ondelete="SET NULL"), index=True)
    variante_id: Mapped[int | None] = mapped_column(ForeignKey("variante.id", ondelete="SET NULL"), index=True)
    severidad: Mapped[str] = mapped_column(String(20), nullable=False, default="WARNING", index=True)
    tipo: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    legacy_sku: Mapped[str | None] = mapped_column(String(64), index=True)
    descripcion: Mapped[str] = mapped_column(Text(), nullable=False)
    detalle_json: Mapped[str | None] = mapped_column(Text())
    resuelta: Mapped[bool] = mapped_column(default=False, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    importacion: Mapped["ImportacionCatalogo"] = relationship(back_populates="incidencias")


class AjusteInventarioLote(Base):
    __tablename__ = "ajuste_inventario_lote"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuario.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    tipo_fuente: Mapped[str] = mapped_column(String(30), nullable=False, default="SELECCION")
    tipo_ajuste: Mapped[str] = mapped_column(String(30), nullable=False, default="STOCK_FINAL")
    referencia: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    motivo: Mapped[str] = mapped_column(String(160), nullable=False)
    observacion: Mapped[str | None] = mapped_column(Text())
    total_filas: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    filas_validas: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    filas_error: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unidades_positivas: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unidades_negativas: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    usuario: Mapped["Usuario"] = relationship()
    detalles: Mapped[list["AjusteInventarioLoteDetalle"]] = relationship(
        back_populates="lote",
        cascade="all, delete-orphan",
    )


class AjusteInventarioLoteDetalle(Base):
    __tablename__ = "ajuste_inventario_lote_detalle"
    __table_args__ = (
        CheckConstraint(
            "estado IN ('VALIDO', 'ERROR', 'SIN_CAMBIOS')",
            name="ajuste_inventario_lote_detalle_estado_valido",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    lote_id: Mapped[int] = mapped_column(
        ForeignKey("ajuste_inventario_lote.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    variante_id: Mapped[int] = mapped_column(
        ForeignKey("variante.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    sku_snapshot: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    stock_anterior: Mapped[int] = mapped_column(Integer, nullable=False)
    apartado_comprometido: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    valor_capturado: Mapped[int] = mapped_column(Integer, nullable=False)
    delta_aplicado: Mapped[int] = mapped_column(Integer, nullable=False)
    stock_final: Mapped[int] = mapped_column(Integer, nullable=False)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="VALIDO", index=True)
    mensaje: Mapped[str | None] = mapped_column(Text())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    lote: Mapped["AjusteInventarioLote"] = relationship(back_populates="detalles")
    variante: Mapped["Variante"] = relationship()


class ConteoInventario(Base):
    """Registro de cada conteo físico de inventario por variante."""

    __tablename__ = "conteo_inventario"

    id: Mapped[int] = mapped_column(primary_key=True)
    variante_id: Mapped[int] = mapped_column(
        ForeignKey("variante.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    escuela_id: Mapped[int | None] = mapped_column(
        ForeignKey("escuela.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    stock_sistema: Mapped[int] = mapped_column(Integer, nullable=False)
    stock_fisico: Mapped[int] = mapped_column(Integer, nullable=False)
    diferencia: Mapped[int] = mapped_column(Integer, nullable=False)
    ajustado: Mapped[bool] = mapped_column(default=False, nullable=False, index=True)
    ajuste_lote_id: Mapped[int | None] = mapped_column(
        ForeignKey("ajuste_inventario_lote.id", ondelete="SET NULL"),
        nullable=True,
    )
    contado_por: Mapped[str] = mapped_column(String(100), nullable=False)
    contado_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )
    notas: Mapped[str | None] = mapped_column(Text())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    # A qué jornada pertenece (2026-09-10). NULL en los conteos viejos.
    jornada_id: Mapped[int | None] = mapped_column(
        ForeignKey("conteo_jornada.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    # Lo que Daniel decidió pedir al revisar (2026-09-13), junto a lo que el
    # sistema le sugirió. Es la memoria con la que la siguiente revisión
    # aprende: "pediste 6, se vendieron 4 en 3 semanas".
    pedido_sugerido: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pedido: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pedido_decidido_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    variante: Mapped["Variante"] = relationship()
    escuela: Mapped["Escuela"] = relationship()
    ajuste_lote: Mapped["AjusteInventarioLote"] = relationship()
    jornada: Mapped["ConteoJornada | None"] = relationship(back_populates="conteos")


class ConteoJornada(Base):
    """Una sesión de conteo: quién, qué (escuela o prenda básica) y cuándo.

    Antes cada renglón de `conteo_inventario` vivía suelto: no se podía dejar
    un conteo a medias y seguir mañana, ni saber "voy en 4 de 14", ni revisar
    "lo que contó Cristal el martes" como un bloque. La jornada es ese folio.

    `escuela_id` NULL = productos básicos, acotados por `tipo_pieza`.
    `terminada_at` NULL = sigue abierta (se puede retomar).
    `revisada_at` NULL = Daniel todavía no la aplicó al inventario.
    """

    __tablename__ = "conteo_jornada"

    id: Mapped[int] = mapped_column(primary_key=True)
    escuela_id: Mapped[int | None] = mapped_column(
        ForeignKey("escuela.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    tipo_pieza: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    # Una sola prenda de básicos (nombre del producto); "" = todo el tipo (2026-09-14).
    prenda: Mapped[str] = mapped_column(String(200), nullable=False, default="", server_default="")
    titulo: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    empleada_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    empleada_nombre: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    iniciada_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    terminada_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    revisada_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revisada_por: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    # Hojas de papel impresas para esta jornada y cuándo fue la última: imprimir
    # la hoja ya cuenta como "la está contando" (2026-09-18).
    hojas_impresas: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    impresa_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Cuántas tallas abarca la jornada al abrirse (para el "4 de 14").
    total_tallas: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    notas: Mapped[str | None] = mapped_column(Text())

    escuela: Mapped["Escuela | None"] = relationship()
    conteos: Mapped[list["ConteoInventario"]] = relationship(back_populates="jornada")


class ConfigConteoEscuela(Base):
    """Configuración de frecuencia de conteo por escuela."""

    __tablename__ = "config_conteo_escuela"
    __table_args__ = (
        UniqueConstraint("escuela_id", name="config_conteo_escuela_escuela_unico"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    escuela_id: Mapped[int] = mapped_column(
        ForeignKey("escuela.id", ondelete="CASCADE"),
        nullable=False,
    )
    dias_vigencia: Mapped[int] = mapped_column(Integer, nullable=False, default=90)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    escuela: Mapped["Escuela"] = relationship()


class Recordatorio(Base):
    """Recordatorio del calendario: pagos, descansos o notas.

    Puede ser en una fecha específica (recurrencia='unica') o repetirse cada mes
    (día del mes) o cada semana (día de la semana). Compartido entre todas las PCs.
    """

    __tablename__ = "recordatorio"

    id: Mapped[int] = mapped_column(primary_key=True)
    # "pago" | "descanso" | "nota" (validado en el servicio, no como enum de PG).
    tipo: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    titulo: Mapped[str] = mapped_column(String(160), nullable=False)
    monto: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))  # opcional, para pagos
    # "unica" | "mensual" | "semanal"
    recurrencia: Mapped[str] = mapped_column(String(20), nullable=False, default="unica")
    fecha: Mapped[date | None] = mapped_column(Date, index=True)   # para 'unica'
    dia_mes: Mapped[int | None] = mapped_column(Integer)           # 1..31 para 'mensual'
    dia_semana: Mapped[int | None] = mapped_column(Integer)        # 0=lun..6=dom para 'semanal'
    notas: Mapped[str | None] = mapped_column(Text())
    activo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class RecordatorioCompletado(Base):
    """Marca de que una ocurrencia de un recordatorio ya se hizo/pagó.

    `fecha` es la fecha de la ocurrencia marcada (ej. un pago mensual del día 1
    de junio → 2026-06-01). Un par (recordatorio, fecha) es único.
    """

    __tablename__ = "recordatorio_completado"
    __table_args__ = (
        UniqueConstraint("recordatorio_id", "fecha", name="uq_recordatorio_completado"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    recordatorio_id: Mapped[int] = mapped_column(
        ForeignKey("recordatorio.id", ondelete="CASCADE"), nullable=False, index=True
    )
    fecha: Mapped[date] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class MovimientoInventario(Base):
    __tablename__ = "movimiento_inventario"
    __table_args__ = (
        CheckConstraint("cantidad <> 0", name="movimiento_inventario_cantidad_no_cero"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    variante_id: Mapped[int] = mapped_column(
        ForeignKey("variante.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    tipo_movimiento: Mapped[TipoMovimientoInventario] = mapped_column(
        SqlEnum(TipoMovimientoInventario, name="tipo_movimiento_inventario"),
        nullable=False,
        index=True,
    )
    cantidad: Mapped[int] = mapped_column(Integer, nullable=False)
    stock_anterior: Mapped[int] = mapped_column(Integer, nullable=False)
    stock_posterior: Mapped[int] = mapped_column(Integer, nullable=False)
    referencia: Mapped[str | None] = mapped_column(String(120), index=True)
    observacion: Mapped[str | None] = mapped_column(Text())
    creado_por: Mapped[str] = mapped_column(String(60), default="SYSTEM", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    variante: Mapped["Variante"] = relationship(back_populates="movimientos_inventario")


class Compra(Base):
    __tablename__ = "compra"

    id: Mapped[int] = mapped_column(primary_key=True)
    proveedor_id: Mapped[int] = mapped_column(
        ForeignKey("proveedor.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuario.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    numero_documento: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    estado: Mapped[EstadoCompra] = mapped_column(
        SqlEnum(EstadoCompra, name="estado_compra"),
        default=EstadoCompra.BORRADOR,
        nullable=False,
        index=True,
    )
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    # Sin descuento: esas dos columnas se copiaron de Venta en marzo, pero la
    # migración (d91f3a7c2b44) solo las creó en `venta`. Ningún código las usa
    # y la tabla `compra` nunca las tuvo: cualquier consulta de compras tronaba
    # («no existe la columna compra.descuento_porcentaje»). Se vio el 2026-10-20
    # al simular la primera nota de compra; en producción hay 0 compras.
    observacion: Mapped[str | None] = mapped_column(Text())
    confirmada_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    proveedor: Mapped["Proveedor"] = relationship(back_populates="compras")
    usuario: Mapped["Usuario"] = relationship(back_populates="compras")
    detalles: Mapped[list["CompraDetalle"]] = relationship(
        back_populates="compra",
        cascade="all, delete-orphan",
    )


class CompraDetalle(Base):
    __tablename__ = "compra_detalle"
    __table_args__ = (
        CheckConstraint("cantidad > 0", name="compra_detalle_cantidad_positiva"),
        CheckConstraint("costo_unitario >= 0", name="compra_detalle_costo_unitario_no_negativo"),
        UniqueConstraint("compra_id", "variante_id", name="compra_detalle_variante_unica"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    compra_id: Mapped[int] = mapped_column(
        ForeignKey("compra.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    variante_id: Mapped[int] = mapped_column(
        ForeignKey("variante.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    cantidad: Mapped[int] = mapped_column(Integer, nullable=False)
    costo_unitario: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    subtotal_linea: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    compra: Mapped["Compra"] = relationship(back_populates="detalles")
    variante: Mapped["Variante"] = relationship(back_populates="compras_detalle")


class Venta(Base):
    __tablename__ = "venta"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuario.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    cancelado_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuario.id", ondelete="RESTRICT"),
        index=True,
    )
    cliente_id: Mapped[int | None] = mapped_column(
        ForeignKey("cliente.id", ondelete="SET NULL"),
        index=True,
    )
    credit_mode: Mapped[ModoOrigenVenta] = mapped_column(
        SqlEnum(ModoOrigenVenta, name="credit_mode_venta"),
        default=ModoOrigenVenta.UNASSIGNED,
        nullable=False,
        index=True,
    )
    seller_employee_code: Mapped[str | None] = mapped_column(String(40), index=True)
    seller_employee_display_name: Mapped[str | None] = mapped_column(String(120))
    folio: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    estado: Mapped[EstadoVenta] = mapped_column(
        SqlEnum(EstadoVenta, name="estado_venta"),
        default=EstadoVenta.BORRADOR,
        nullable=False,
        index=True,
    )
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    descuento_porcentaje: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0.00"), nullable=False)
    descuento_monto: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    observacion: Mapped[str | None] = mapped_column(Text())
    confirmada_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelada_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    usuario: Mapped["Usuario"] = relationship(
        back_populates="ventas",
        foreign_keys=[usuario_id],
    )
    cancelado_por: Mapped["Usuario | None"] = relationship(
        back_populates="ventas_canceladas",
        foreign_keys=[cancelado_por_id],
    )
    cliente: Mapped["Cliente | None"] = relationship(back_populates="ventas")
    detalles: Mapped[list["VentaDetalle"]] = relationship(
        back_populates="venta",
        cascade="all, delete-orphan",
    )
    promociones_manual_autorizadas: Mapped[list["AutorizacionPromocionManual"]] = relationship(
        back_populates="venta",
        order_by="desc(AutorizacionPromocionManual.created_at)",
    )


class Presupuesto(Base):
    __tablename__ = "presupuesto"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuario.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    cliente_id: Mapped[int | None] = mapped_column(
        ForeignKey("cliente.id", ondelete="SET NULL"),
        index=True,
    )
    folio: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    cliente_nombre: Mapped[str | None] = mapped_column(String(150), index=True)
    cliente_telefono: Mapped[str | None] = mapped_column(String(40))
    estado: Mapped[EstadoPresupuesto] = mapped_column(
        SqlEnum(EstadoPresupuesto, name="estado_presupuesto"),
        default=EstadoPresupuesto.BORRADOR,
        nullable=False,
        index=True,
    )
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    vigencia_hasta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    observacion: Mapped[str | None] = mapped_column(Text())
    emitido_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelado_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    convertido_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    usuario: Mapped["Usuario"] = relationship(back_populates="presupuestos")
    cliente: Mapped["Cliente | None"] = relationship(back_populates="presupuestos")
    detalles: Mapped[list["PresupuestoDetalle"]] = relationship(
        back_populates="presupuesto",
        cascade="all, delete-orphan",
    )


class PresupuestoDetalle(Base):
    __tablename__ = "presupuesto_detalle"
    __table_args__ = (
        CheckConstraint("cantidad > 0", name="presupuesto_detalle_cantidad_positiva"),
        CheckConstraint("precio_unitario >= 0", name="presupuesto_detalle_precio_unitario_no_negativo"),
        UniqueConstraint("presupuesto_id", "sku_snapshot", name="presupuesto_detalle_sku_unico"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    presupuesto_id: Mapped[int] = mapped_column(
        ForeignKey("presupuesto.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    variante_id: Mapped[int | None] = mapped_column(
        ForeignKey("variante.id", ondelete="SET NULL"),
        index=True,
    )
    sku_snapshot: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    descripcion_snapshot: Mapped[str] = mapped_column(String(220), nullable=False)
    talla_snapshot: Mapped[str | None] = mapped_column(String(30))
    color_snapshot: Mapped[str | None] = mapped_column(String(50))
    precio_unitario: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    cantidad: Mapped[int] = mapped_column(Integer, nullable=False)
    subtotal_linea: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    presupuesto: Mapped["Presupuesto"] = relationship(back_populates="detalles")
    variante: Mapped["Variante | None"] = relationship(back_populates="presupuestos_detalle")


class VentaDetalle(Base):
    __tablename__ = "venta_detalle"
    __table_args__ = (
        CheckConstraint("cantidad > 0", name="venta_detalle_cantidad_positiva"),
        CheckConstraint("precio_unitario >= 0", name="venta_detalle_precio_unitario_no_negativo"),
        UniqueConstraint("venta_id", "variante_id", name="venta_detalle_variante_unica"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    venta_id: Mapped[int] = mapped_column(
        ForeignKey("venta.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    variante_id: Mapped[int | None] = mapped_column(
        ForeignKey("variante.id", ondelete="RESTRICT"),
        index=True,
    )
    sku_snapshot: Mapped[str | None] = mapped_column(String(64), index=True)
    descripcion_snapshot: Mapped[str | None] = mapped_column(String(220))
    cantidad: Mapped[int] = mapped_column(Integer, nullable=False)
    precio_unitario: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    subtotal_linea: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    venta: Mapped["Venta"] = relationship(back_populates="detalles")
    variante: Mapped["Variante | None"] = relationship(back_populates="ventas_detalle")


class Apartado(Base):
    __tablename__ = "apartado"

    id: Mapped[int] = mapped_column(primary_key=True)
    #: NULL en los apartados que nacen de la Libreta del kiosko: ahí quien
    #: apartó es la empleada (`seller_employee_code`), no un usuario del POS.
    usuario_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuario.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    #: El renglón «apartado» de la Libreta del que nació (2026-12-02). Una
    #: sola fila formal por renglón. NULL en los apartados del POS viejo.
    libreta_venta_id: Mapped[int | None] = mapped_column(
        ForeignKey("libreta_venta.id", ondelete="SET NULL"),
        nullable=True,
        unique=True,
    )
    cancelado_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuario.id", ondelete="RESTRICT"),
        index=True,
    )
    entregado_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuario.id", ondelete="RESTRICT"),
        index=True,
    )
    cliente_id: Mapped[int | None] = mapped_column(
        ForeignKey("cliente.id", ondelete="SET NULL"),
        index=True,
    )
    folio: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    cliente_nombre: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    cliente_telefono: Mapped[str | None] = mapped_column(String(40))
    estado: Mapped[EstadoApartado] = mapped_column(
        SqlEnum(EstadoApartado, name="estado_apartado"),
        default=EstadoApartado.ACTIVO,
        nullable=False,
        index=True,
    )
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    total_abonado: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    saldo_pendiente: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    fecha_compromiso: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    observacion: Mapped[str | None] = mapped_column(Text())
    seller_employee_code: Mapped[str | None] = mapped_column(String(40), index=True)
    seller_employee_display_name: Mapped[str | None] = mapped_column(String(120))
    delivery_employee_code: Mapped[str | None] = mapped_column(String(40), index=True)
    delivery_employee_display_name: Mapped[str | None] = mapped_column(String(120))
    liquidado_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    entregado_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelado_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    usuario: Mapped["Usuario | None"] = relationship(
        back_populates="apartados",
        foreign_keys=[usuario_id],
    )
    cancelado_por: Mapped["Usuario | None"] = relationship(
        back_populates="apartados_cancelados",
        foreign_keys=[cancelado_por_id],
    )
    entregado_por: Mapped["Usuario | None"] = relationship(
        back_populates="apartados_entregados",
        foreign_keys=[entregado_por_id],
    )
    cliente: Mapped["Cliente | None"] = relationship(back_populates="apartados")
    detalles: Mapped[list["ApartadoDetalle"]] = relationship(
        back_populates="apartado",
        cascade="all, delete-orphan",
    )
    abonos: Mapped[list["ApartadoAbono"]] = relationship(
        back_populates="apartado",
        cascade="all, delete-orphan",
        order_by="desc(ApartadoAbono.created_at)",
    )


class ApartadoDetalle(Base):
    __tablename__ = "apartado_detalle"
    __table_args__ = (
        CheckConstraint("cantidad > 0", name="apartado_detalle_cantidad_positiva"),
        CheckConstraint("precio_unitario >= 0", name="apartado_detalle_precio_unitario_no_negativo"),
        UniqueConstraint("apartado_id", "variante_id", name="apartado_detalle_variante_unica"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    apartado_id: Mapped[int] = mapped_column(
        ForeignKey("apartado.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    variante_id: Mapped[int] = mapped_column(
        ForeignKey("variante.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    cantidad: Mapped[int] = mapped_column(Integer, nullable=False)
    precio_unitario: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    subtotal_linea: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    apartado: Mapped["Apartado"] = relationship(back_populates="detalles")
    variante: Mapped["Variante"] = relationship(back_populates="apartados_detalle")


class CatalogSchoolProductLink(Base):
    """Liga manual entre un producto general y una escuela para el catálogo guiado."""

    __tablename__ = "catalog_school_product_link"
    __table_args__ = (
        UniqueConstraint("escuela_id", "producto_id", name="uq_school_product_link"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    escuela_id: Mapped[int] = mapped_column(
        ForeignKey("escuela.id", ondelete="CASCADE"), nullable=False, index=True
    )
    producto_id: Mapped[int] = mapped_column(
        ForeignKey("producto.id", ondelete="CASCADE"), nullable=False, index=True
    )
    activo: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    escuela: Mapped["Escuela"] = relationship()
    producto: Mapped["Producto"] = relationship()


class Uniforme(Base):
    """El uniforme de una escuela como entidad (catálogo, fase 2): sus piezas
    señalan productos (propios de la escuela o generales) sin copiarlos.
    Ver Obsidian 38 - Catálogo Fase 2 - Uniformes."""

    __tablename__ = "uniforme"
    __table_args__ = (
        UniqueConstraint("escuela_id", "nombre", name="uq_uniforme_escuela_nombre"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    escuela_id: Mapped[int] = mapped_column(
        ForeignKey("escuela.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    nivel_educativo_id: Mapped[int | None] = mapped_column(
        ForeignKey("nivel_educativo.id", ondelete="RESTRICT"), index=True
    )
    nombre: Mapped[str] = mapped_column(String(80), nullable=False, default="Uniforme")
    activo: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    escuela: Mapped["Escuela"] = relationship()
    nivel_educativo: Mapped["NivelEducativo | None"] = relationship()
    piezas: Mapped[list["UniformePieza"]] = relationship(
        back_populates="uniforme", cascade="all, delete-orphan", order_by="UniformePieza.orden"
    )


class UniformePieza(Base):
    """Una prenda dentro de un uniforme: qué producto, en qué grupo (Diario,
    Deportivo…), en qué orden, si es obligatoria y en qué color va."""

    __tablename__ = "uniforme_pieza"
    __table_args__ = (
        UniqueConstraint("uniforme_id", "producto_id", name="uq_uniforme_pieza_producto"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    uniforme_id: Mapped[int] = mapped_column(
        ForeignKey("uniforme.id", ondelete="CASCADE"), nullable=False, index=True
    )
    producto_id: Mapped[int] = mapped_column(
        ForeignKey("producto.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    grupo: Mapped[str] = mapped_column(String(30), nullable=False, default="Diario")
    orden: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    obligatoria: Mapped[bool] = mapped_column(default=True, nullable=False)
    color: Mapped[str | None] = mapped_column(String(50))
    nota: Mapped[str | None] = mapped_column(String(200))
    activo: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    uniforme: Mapped["Uniforme"] = relationship(back_populates="piezas")
    producto: Mapped["Producto"] = relationship()


class ConjuntoComponente(Base):
    """Receta de un producto artificial (catálogo, fase 3): el Pants 3pz "se
    arma de" un Pants 2pz y una Playera; la Chamarra "sale de" un Pants 2pz y
    deja un Pants Suelto. `cantidad` > 0 = se consume al venderlo; < 0 = queda.
    El conjunto conserva su SKU y su precio; su stock se calcula de sus piezas."""

    __tablename__ = "conjunto_componente"
    __table_args__ = (
        UniqueConstraint("conjunto_id", "componente_id", name="uq_conjunto_componente"),
        CheckConstraint("cantidad <> 0", name="conjunto_componente_cantidad_no_cero"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    conjunto_id: Mapped[int] = mapped_column(
        ForeignKey("producto.id", ondelete="CASCADE"), nullable=False, index=True
    )
    componente_id: Mapped[int] = mapped_column(
        ForeignKey("producto.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    cantidad: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    # Piezas con el mismo `grupo` son **alternativas**: vale cualquiera de ellas
    # (SABES, 2026-09-22: "puede llevar de hombre o de mujer playera deportiva").
    # Cada pieza en su propio grupo = todas se llevan, como siempre.
    grupo: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    conjunto: Mapped["Producto"] = relationship(foreign_keys=[conjunto_id])
    componente: Mapped["Producto"] = relationship(foreign_keys=[componente_id])


class ApartadoAbono(Base):
    __tablename__ = "apartado_abono"
    __table_args__ = (
        CheckConstraint("monto > 0", name="apartado_abono_monto_positivo"),
        CheckConstraint(
            "monto_efectivo IS NULL OR monto_efectivo >= 0",
            name="apartado_abono_monto_efectivo_no_negativo",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    apartado_id: Mapped[int] = mapped_column(
        ForeignKey("apartado.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    #: NULL en los abonos que vienen de la Libreta del kiosko.
    usuario_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuario.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    #: El renglón «abono» de la Libreta que lo registró (2026-12-02).
    libreta_venta_id: Mapped[int | None] = mapped_column(
        ForeignKey("libreta_venta.id", ondelete="SET NULL"),
        nullable=True,
        unique=True,
    )
    monto: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    metodo_pago: Mapped[str | None] = mapped_column(String(30))
    monto_efectivo: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    referencia: Mapped[str | None] = mapped_column(String(120))
    observacion: Mapped[str | None] = mapped_column(Text())
    seller_employee_code: Mapped[str | None] = mapped_column(String(40), index=True)
    seller_employee_display_name: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    anulado: Mapped[bool] = mapped_column(default=False, server_default="false", nullable=False)
    anulado_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuario.id", ondelete="RESTRICT"),
        nullable=True,
    )
    anulado_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    anulado_observacion: Mapped[str | None] = mapped_column(Text(), nullable=True)

    apartado: Mapped["Apartado"] = relationship(back_populates="abonos")
    usuario: Mapped["Usuario | None"] = relationship(back_populates="apartados_abonos", foreign_keys=[usuario_id])
    anulado_por: Mapped["Usuario | None"] = relationship(foreign_keys=[anulado_por_id])


# ═══════════════════════════════════════════════════════════════════════════════
# BODEGA / WAREHOUSE
# ══════���═══════════════��════════════════════════════════════════════════════════


class BodegaUbicacion(Base):
    __tablename__ = "bodega_ubicacion"
    __table_args__ = (
        UniqueConstraint("rack", "nivel", name="bodega_ubicacion_rack_nivel_unico"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    rack: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    nivel: Mapped[int] = mapped_column(Integer, nullable=False)
    descripcion: Mapped[str | None] = mapped_column(String(120))
    activo: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    cajas: Mapped[list["BodegaCaja"]] = relationship(back_populates="ubicacion")


class BodegaCaja(Base):
    __tablename__ = "bodega_caja"
    __table_args__ = (
        CheckConstraint(
            "estado IN ('ACTIVA', 'VACIA', 'CERRADA')",
            name="bodega_caja_estado_valido",
        ),
        CheckConstraint(
            "categoria IN ('A', 'B', 'C', 'D')",
            name="bodega_caja_categoria_valida",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    categoria: Mapped[str] = mapped_column(
        String(1), nullable=False, default=CategoriaCaja.A.value, index=True
    )
    ubicacion_id: Mapped[int | None] = mapped_column(
        ForeignKey("bodega_ubicacion.id", ondelete="SET NULL"),
        index=True,
    )
    estado: Mapped[str] = mapped_column(
        String(20), nullable=False, default=EstadoCaja.ACTIVA.value
    )
    qr_data: Mapped[str | None] = mapped_column(Text())
    notas: Mapped[str | None] = mapped_column(Text())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    ubicacion: Mapped["BodegaUbicacion | None"] = relationship(back_populates="cajas")
    contenido: Mapped[list["BodegaContenido"]] = relationship(
        back_populates="caja",
        cascade="all, delete-orphan",
    )
    movimientos: Mapped[list["BodegaMovimiento"]] = relationship(
        back_populates="caja",
        foreign_keys="BodegaMovimiento.caja_id",
        order_by="BodegaMovimiento.created_at.desc()",
    )


class BodegaContenido(Base):
    __tablename__ = "bodega_contenido"
    __table_args__ = (
        UniqueConstraint("caja_id", "variante_id", name="bodega_contenido_caja_variante_unico"),
        CheckConstraint("cantidad > 0", name="bodega_contenido_cantidad_positiva"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    caja_id: Mapped[int] = mapped_column(
        ForeignKey("bodega_caja.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    variante_id: Mapped[int] = mapped_column(
        ForeignKey("variante.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    cantidad: Mapped[int] = mapped_column(Integer, nullable=False)

    caja: Mapped["BodegaCaja"] = relationship(back_populates="contenido")
    variante: Mapped["Variante"] = relationship()


class BodegaMovimiento(Base):
    __tablename__ = "bodega_movimiento"
    __table_args__ = (
        CheckConstraint(
            "tipo IN ('INGRESO', 'RETIRO', 'TRANSFERENCIA', 'MOVER_CAJA', 'CREAR_CAJA', 'AJUSTE', 'CORRECCION')",
            name="bodega_movimiento_tipo_valido",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    caja_id: Mapped[int] = mapped_column(
        ForeignKey("bodega_caja.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    variante_id: Mapped[int | None] = mapped_column(
        ForeignKey("variante.id", ondelete="RESTRICT"),
        index=True,
    )
    tipo: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    cantidad: Mapped[int | None] = mapped_column(Integer)
    caja_destino_id: Mapped[int | None] = mapped_column(
        ForeignKey("bodega_caja.id", ondelete="RESTRICT"),
    )
    ubicacion_anterior_id: Mapped[int | None] = mapped_column(
        ForeignKey("bodega_ubicacion.id", ondelete="SET NULL"),
    )
    ubicacion_nueva_id: Mapped[int | None] = mapped_column(
        ForeignKey("bodega_ubicacion.id", ondelete="SET NULL"),
    )
    observacion: Mapped[str | None] = mapped_column(Text())
    creado_por: Mapped[str] = mapped_column(String(60), default="SYSTEM", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    caja: Mapped["BodegaCaja"] = relationship(
        back_populates="movimientos",
        foreign_keys=[caja_id],
    )
    variante: Mapped["Variante | None"] = relationship()
    caja_destino: Mapped["BodegaCaja | None"] = relationship(foreign_keys=[caja_destino_id])


class TipoTrabajo(str, Enum):
    """Qué clase de trabajo se despacha al satélite."""

    TICKET = "TICKET"
    ETIQUETA = "ETIQUETA"
    CONTEO = "CONTEO"
    PEDIDO = "PEDIDO"
    #: El corte de caja. Se imprime igual que un ticket, pero es su propio tipo
    #: para poder decir en QUÉ PC sale: lleva la venta del día, los pagos y los
    #: retiros, y Daniel lo quiere solo donde no queda a la mano de cualquiera
    #: (2026-10-07).
    CORTE = "CORTE"


class EstadoTrabajo(str, Enum):
    """Ciclo de vida genérico de un trabajo.

    Es intencionalmente compartido por todos los tipos para que el esquema
    no cambie fase a fase. La GUI etiqueta cada estado según el tipo:
    EN_PROCESO -> "imprimiendo" (ticket/etiqueta/conteo) o "preparando" (pedido);
    HECHO -> "impreso" o "listo".
    """

    PENDIENTE = "PENDIENTE"
    EN_PROCESO = "EN_PROCESO"
    HECHO = "HECHO"
    ERROR = "ERROR"
    CANCELADO = "CANCELADO"


class Trabajo(Base):
    """Cola de trabajos que el POS/kiosko envían al satélite para imprimir o atender.

    El emisor (principal/kiosko) solo hace INSERT; el despachador del satélite
    toma los PENDIENTE por (prioridad, created_at) y actualiza su estado.
    `contenido` guarda el payload específico del tipo (texto del ticket, datos de
    la etiqueta, hojas de conteo, etc.) como JSON, para no acoplar el esquema a
    cada formato de impresión.
    """

    __tablename__ = "trabajo"

    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[TipoTrabajo] = mapped_column(
        SqlEnum(TipoTrabajo, name="tipo_trabajo"),
        nullable=False,
        index=True,
    )
    estado: Mapped[EstadoTrabajo] = mapped_column(
        SqlEnum(EstadoTrabajo, name="estado_trabajo"),
        nullable=False,
        default=EstadoTrabajo.PENDIENTE,
        server_default=EstadoTrabajo.PENDIENTE.value,
        index=True,
    )
    origen: Mapped[str] = mapped_column(String(60), nullable=False, default="principal", index=True)
    #: Identificador de la PC que DEBE imprimirlo (`satelite.identificador`).
    #: Vacío = lo imprime quien lo tome, como siempre.
    destino: Mapped[str | None] = mapped_column(String(40), index=True)
    prioridad: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    contenido: Mapped[dict] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
    )
    error_msg: Mapped[str | None] = mapped_column(Text())
    creado_por: Mapped[str] = mapped_column(String(60), default="SYSTEM", nullable=False)
    procesado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Reintentos automáticos: cuántas veces se intentó y desde cuándo vuelve a
    # estar disponible (backoff). disponible_en NULL = disponible ya.
    intentos: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    disponible_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class Anuncio(Base):
    """Anuncio/imagen que se difunde a TODOS los satélites (cartelera + aviso).

    A diferencia de `Trabajo` (una máquina reclama y consume cada trabajo), un
    anuncio es *broadcast*: cada satélite lee los que están `activo=True` y los
    muestra. Membresía en la cartelera = `activo`; el aviso inmediato lo dispara
    un NOTIFY al canal 'anuncio' (no un estado persistente). Se crea desde el
    menú admin del propio satélite y se replica al resto vía la DB central.

    El contenido es texto (`titulo`/`mensaje`) y/o una imagen embebida (`imagen`,
    JPEG/PNG ya reducido). Se embebe en la DB para que los satélites la reciban
    por la misma conexión que ya usan, sin carpetas compartidas.
    """

    __tablename__ = "anuncio"

    id: Mapped[int] = mapped_column(primary_key=True)
    titulo: Mapped[str | None] = mapped_column(String(120))
    mensaje: Mapped[str | None] = mapped_column(Text())
    imagen: Mapped[bytes | None] = mapped_column(LargeBinary())
    imagen_mime: Mapped[str | None] = mapped_column(String(40))
    # A qué satélites va dirigido: lista de `identificador`. NULL o vacío = TODOS.
    destinos: Mapped[list | None] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql")
    )
    activo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true", index=True
    )
    prioridad: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    # Segundos que se muestra en la rotación de cartelera antes de pasar al siguiente.
    duracion_seg: Mapped[int] = mapped_column(Integer, nullable=False, default=8, server_default="8")
    #: Nombre del sonido de `assets/sonidos` que se oye al aparecer ("risa").
    #: El audio NO se guarda aquí: viaja dentro de la app del satélite.
    sonido: Mapped[str | None] = mapped_column(String(60))
    # Cuándo deja de verse por sí solo. NULL = hasta que alguien lo quite.
    # Un aviso de «hoy cerramos temprano» no debe seguir en la cartelera en
    # diciembre: quien lo manda de lejos no vuelve a pasar a apagarlo.
    expira_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # True = pide que alguien toque «Enterada»; se registra quién y desde cuál
    # pantalla en `AnuncioVisto`. Es la diferencia entre mandar un mensaje y
    # saber que llegó.
    pide_acuse: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    creado_por: Mapped[str] = mapped_column(String(60), nullable=False, default="satelite")
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class AnuncioVisto(Base):
    """Acuse de recibo de un anuncio: quién lo vio y desde cuál pantalla.

    Un aviso mandado desde el celular es un mensaje al vacío si nadie contesta.
    Esta tabla es la contestación: una fila por (anuncio, satélite) cuando
    alguien toca «Enterada». Se guarda el nombre de la empleada tal como estaba
    en la sesión del kiosko — no un FK — porque lo que importa es el testimonio
    del momento, y un cambio de nombre o una baja no debe borrarlo.
    """

    __tablename__ = "anuncio_visto"
    __table_args__ = (
        UniqueConstraint("anuncio_id", "satelite", name="uq_anuncio_visto_pantalla"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    anuncio_id: Mapped[int] = mapped_column(
        ForeignKey("anuncio.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # `identificador` del satélite; vacío si no se pudo averiguar.
    satelite: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    # Nombre de la pantalla y de quien tocó, como se veían en ese momento.
    satelite_nombre: Mapped[str | None] = mapped_column(String(80))
    empleada: Mapped[str | None] = mapped_column(String(80))
    visto_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Satelite(Base):
    """Registro de satélites conocidos, para presencia y para dirigir anuncios.

    Cada satélite se autoregistra al arrancar y late (`ultimo_visto`) cada
    minuto. "Encendido" = latió hace poco. `identificador` es el id estable que
    guarda cada máquina localmente; `nombre` es la etiqueta legible editable.
    La misma tabla la puede leer la PWA para mostrar el estado.
    """

    __tablename__ = "satelite"

    id: Mapped[int] = mapped_column(primary_key=True)
    identificador: Mapped[str] = mapped_column(String(40), nullable=False, unique=True, index=True)
    nombre: Mapped[str] = mapped_column(String(60), nullable=False, default="satelite")
    ultimo_visto: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    #: Qué sabe imprimir esta PC ("TICKET,CORTE,…"), publicado con su latido:
    #: así otra PC puede ofrecerla como destino si su impresora falla.
    imprime: Mapped[str | None] = mapped_column(String(120))
    #: Qué versión trae («2026.11.06+6ba73b01»), también con el latido: para
    #: ver quién ya tomó la actualización y quién se quedó atrás.
    version: Mapped[str | None] = mapped_column(String(40))
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class LibretaVenta(Base):
    """Registro digital de operaciones del mostrador (la "Libreta").

    Cada venta/apartado de venta rápida se anota aquí automáticamente, ligado
    al gafete de la empleada en sesión. Sustituye la libreta física y la copia
    de ticket que se imprimía solo para registrar. Las empleadas ven sus
    piezas (sin montos); los montos son para la vista del dueño.
    """

    __tablename__ = "libreta_venta"
    __table_args__ = (
        CheckConstraint(
            "monto_monedero >= 0 AND monto_monedero <= monto_total",
            name="libreta_monto_monedero_valido",
        ),
        Index("uq_libreta_venta_operacion_uuid", "operacion_uuid", unique=True),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    employee_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    # "venta" | "apartado" | "abono"
    tipo: Mapped[str] = mapped_column(String(20), nullable=False, default="venta", index=True)
    cliente: Mapped[str | None] = mapped_column(String(120))
    piezas: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Comisiones para la empleada: 3pz vale 2, lo demás 1 por unidad;
    # los abonos no dan comisión (0).
    comisiones: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    monto_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    # Lo que realmente entra tras la comisión de terminal (4.5% por producto
    # si fue pago con tarjeta); igual a monto_total en efectivo.
    monto_neto: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    pago_tarjeta: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    # Privado del dueño: el encargado no ve el DINERO de este cobro en
    # ninguna parte (ticket, pantalla, celular). Las comisiones y piezas sí
    # cuentan: la empleada cobra lo que trabajó. Solo cobros con TARJETA:
    # ocultar efectivo descuadraría el corte del cajón.
    privado: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    descuento_empleada: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Líneas de la operación: [{sku, nombre, talla, cantidad, precio, subtotal}]
    detalle: Mapped[list] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=list,
    )
    # Identificador del satélite/PC donde se registró (presencia/auditoría).
    origen: Mapped[str | None] = mapped_column(String(60), index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )
    # Monedero: cliente identificado con su QR (para cashback y canje).
    cliente_id: Mapped[int | None] = mapped_column(
        ForeignKey("cliente.id", ondelete="SET NULL"), index=True
    )
    # Identidad persistente de la venta: la misma en todos los reintentos de
    # la cola offline. Base de la idempotencia del monedero.
    operacion_uuid: Mapped[str | None] = mapped_column(String(36))
    # Parte de monto_total pagada con saldo del monedero: no es efectivo ni
    # tarjeta, no entra al cajón ni genera cashback.
    #: E5-A: % descontado por el programa del cliente (Mayorista que eligió
    #: descuento en vez de Monedero). Una venta con él no genera cashback.
    descuento_programa: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    #: E6: en una compra de empleada, quién compra (su nivel y su tope). Vacío
    #: en las de antes y cuando el dueño no eligió a nadie (5 % de siempre).
    compradora_code: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    #: Cómo se identificó al cliente de la venta (2026-12-02): «qr» (escaneó o
    #: tecleó su código CLI-…) o «busqueda» (se eligió por nombre o teléfono).
    #: NULL sin cliente y en las ventas de antes. Solo se guarda para auditar
    #: quién liga ventas a qué cliente; no cambia ninguna regla.
    cliente_por: Mapped[str | None] = mapped_column(String(10), nullable=True)
    monto_monedero: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00"), server_default="0"
    )
    #: M2 (T2): la fotografía del motor de beneficios con que se cobró:
    #: entrada, cálculo del kiosko y lo que recalculó el servidor (T3). NULL
    #: en las ventas de antes y en abonos/apartados sin motor.
    calculo: Mapped[dict | None] = mapped_column(JSON().with_variant(JSONB(), "postgresql"), nullable=True)
    version_reglas: Mapped[str | None] = mapped_column(String(20), nullable=True)
    #: Unir ventas en UNA operación (Daniel, 2026-11-13): la clienta compró,
    #: se imprimió el ticket y luego se llevó otra cosa más. Las dos ventas
    #: siguen valiendo (dinero, piezas, comisiones, existencia y Monedero no
    #: cambian); solo cuentan como 1 operación. Todas las ventas del grupo
    #: guardan aquí el id de la primera (la más vieja); NULL = sola.
    #: Ver services/libreta/libreta_unir_service.py.
    operacion_grupo_id: Mapped[int | None] = mapped_column(
        ForeignKey("libreta_venta.id", ondelete="SET NULL"), nullable=True, index=True
    )
    #: Rastro de la unión: el gafete de quien la unió y cuándo.
    operacion_unida_por: Mapped[str | None] = mapped_column(String(40), nullable=True)
    operacion_unida_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


_MONEDERO_TIPOS_CREDITO = "'cashback', 'devolucion_canje', 'ajuste_abono'"
_MONEDERO_TIPOS_DEBITO = "'canje', 'reversa_cashback', 'expiracion', 'ajuste_cargo'"


class Monedero(Base):
    """Monedero de fidelización de un cliente (saldo en MXN).

    El saldo NO se guarda aquí: se deriva de `monedero_movimiento`. Esta fila
    existe para el estado (activo/bloqueado/cerrado) y para bloquearla con
    SELECT ... FOR UPDATE durante un canje. Ver services/fidelizacion/monedero_service.py.
    """

    __tablename__ = "monedero"
    __table_args__ = (
        CheckConstraint("estado IN ('activo', 'bloqueado', 'cerrado')", name="monedero_estado_valido"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    cliente_id: Mapped[int] = mapped_column(
        ForeignKey("cliente.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="activo", server_default="activo")
    motivo_estado: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MonederoMovimiento(Base):
    """Libro inmutable del monedero: créditos (+) y débitos (−).

    Un trigger en Postgres impide editarlos o borrarlos; la única excepción
    es poner `libreta_venta_id` en NULL al anular la venta ya compensada."""

    __tablename__ = "monedero_movimiento"
    __table_args__ = (
        CheckConstraint(
            f"tipo IN ({_MONEDERO_TIPOS_CREDITO}, {_MONEDERO_TIPOS_DEBITO})",
            name="monedero_mov_tipo_valido",
        ),
        CheckConstraint(
            f"(tipo IN ({_MONEDERO_TIPOS_CREDITO}) AND monto > 0)"
            f" OR (tipo IN ({_MONEDERO_TIPOS_DEBITO}) AND monto < 0)",
            name="monedero_mov_signo_valido",
        ),
        CheckConstraint(
            f"tipo NOT IN ({_MONEDERO_TIPOS_CREDITO}) OR expira_at IS NOT NULL",
            name="monedero_mov_credito_con_vencimiento",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    monedero_id: Mapped[int] = mapped_column(
        ForeignKey("monedero.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    tipo: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    monto: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    libreta_venta_id: Mapped[int | None] = mapped_column(
        ForeignKey("libreta_venta.id", ondelete="RESTRICT"), index=True
    )
    operacion_uuid: Mapped[str | None] = mapped_column(String(36), index=True)
    movimiento_relacionado_id: Mapped[int | None] = mapped_column(
        ForeignKey("monedero_movimiento.id", ondelete="RESTRICT"), index=True
    )
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    tasa_snapshot: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    base_calculo: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    expira_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    motivo: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="RESTRICT"))
    employee_code: Mapped[str | None] = mapped_column(String(40))
    origen: Mapped[str | None] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )


class MonederoAplicacion(Base):
    """Qué crédito consumió cada débito (y cuánto): FIFO por vencimiento."""

    __tablename__ = "monedero_aplicacion"
    __table_args__ = (
        CheckConstraint("monto > 0", name="monedero_aplicacion_monto_positivo"),
        UniqueConstraint("debito_id", "credito_id", name="uq_monedero_aplicacion_par"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    debito_id: Mapped[int] = mapped_column(
        ForeignKey("monedero_movimiento.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    credito_id: Mapped[int] = mapped_column(
        ForeignKey("monedero_movimiento.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    monto: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MonederoConfig(Base):
    """Bitácora de configuración del cashback. Rige la última vigente.

    Sin ninguna fila (o deshabilitada) el cashback está apagado: la tasa
    nunca se asume."""

    __tablename__ = "monedero_config"
    __table_args__ = (
        CheckConstraint("tasa_cashback >= 0 AND tasa_cashback <= 100", name="monedero_config_tasa_valida"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tasa_cashback: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    habilitado: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=sa_false())
    vigente_desde: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="RESTRICT"), nullable=False)
    nota: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class EmpleadaHorario(Base):
    """Reglas de calendario de una empleada (Libreta → Calendario).

    El descanso es un día fijo de la semana; el pago es cada N días de
    CALENDARIO (7 = semanal, cobran siempre el mismo día; la falta no
    mueve la fecha — se descuenta al pagar).
    """

    __tablename__ = "empleada_horario"

    employee_code: Mapped[str] = mapped_column(String(40), primary_key=True)
    # 0=lunes .. 6=domingo; None = sin descanso fijo configurado.
    descanso_weekday: Mapped[int | None] = mapped_column(Integer)
    ciclo_dias_pago: Mapped[int] = mapped_column(Integer, nullable=False, default=7, server_default="7")
    fecha_ultimo_pago: Mapped[date | None] = mapped_column(Date)
    # "semana" = sueldo fijo con un descanso a la semana (las de siempre).
    # "por_dia" = solo ciertos días (p.ej. fines de semana): cobra por día
    # trabajado (sueldo_base/6) al terminar sus días; sin faltas.
    modo_pago: Mapped[str] = mapped_column(String(20), nullable=False, default="semana", server_default="semana")
    # Días de la semana que trabaja en modo por_dia: [5, 6] = sábado y domingo.
    dias_trabajo: Mapped[list | None] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class EmpleadaDescansoAnterior(Base):
    """El descanso fijo que una empleada TENÍA, y hasta qué día.

    `empleada_horario.descanso_weekday` es el de ahora. Cuando cambia (Stayce
    pasó de sábado a lunes, 2026-11-05), sin esto el cambio repintaba toda su
    historia: cada sábado pasado se volvía día trabajado y cada lunes pasado,
    descanso. Aquí queda «hasta el día `hasta` descansaba en `weekday`», y cada
    fecha consulta cuál le tocaba. Sin filas, todo es como antes.
    """

    __tablename__ = "empleada_descanso_anterior"

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    weekday: Mapped[int | None] = mapped_column(Integer)        # 0=lunes .. 6=domingo; None = sin descanso fijo
    hasta: Mapped[date] = mapped_column(Date, nullable=False)   # último día en que valió
    creado_por: Mapped[str] = mapped_column(String(40), nullable=False, default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class EmpleadaEvento(Base):
    """Excepciones y hechos del calendario de empleadas.

    tipo: "falta" | "descanso" (descanso extra o movido) | "trabajo"
    (trabajó en su día de descanso fijo) | "pago" (se le pagó ese día).
    Un evento explícito le gana al patrón fijo del horario.
    """

    __tablename__ = "empleada_evento"
    __table_args__ = (
        UniqueConstraint("employee_code", "fecha", "tipo", name="uq_empleada_evento_dia"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    fecha: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    nota: Mapped[str | None] = mapped_column(String(200))
    #: La solicitud de descanso que produjo este evento (al aprobarla). Quitar
    #: el evento desde el calendario revoca la solicitud: nunca queda una
    #: aprobación huérfana ni un evento sin explicación.
    solicitud_id: Mapped[int | None] = mapped_column(
        ForeignKey("solicitud_descanso.id"), index=True
    )
    #: Igual, para los días de vacaciones (tipo "vacaciones").
    vacacion_id: Mapped[int | None] = mapped_column(
        ForeignKey("solicitud_vacaciones.id"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class LibretaCorte(Base):
    """Cortes hechos por el dueño (Libreta → Imprimir corte).

    Guarda SOLO la cifra final que el dueño confirmó/editó — nunca la
    esperada ni la diferencia: el número oficial es este y no hay rastro
    de edición ni aquí. Es lo que consulta el encargado en "Ver cortes".
    """

    __tablename__ = "libreta_corte"

    id: Mapped[int] = mapped_column(primary_key=True)
    fecha: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    periodo_label: Mapped[str] = mapped_column(String(80), nullable=False, default="HOY")
    monto_final: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    operaciones: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    piezas: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    nota: Mapped[str | None] = mapped_column(String(200))
    creado_por: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    # Corte POR PERIODO (desde 2026-09-08): del corte anterior (`desde`) a
    # este (`hasta`). Lo vendido después de `hasta` cae en el siguiente.
    desde: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    hasta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Fondo con el que abrió el periodo, efectivo esperado al cerrar, lo que
    # salió del cajón (pagos a empleadas y otros retiros) y el fondo que
    # queda para el siguiente periodo.
    reactivo_inicial: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"), server_default="0")
    monto_esperado: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"), server_default="0")
    retiros_pagos: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"), server_default="0")
    otros_retiros: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"), server_default="0")
    reactivo_final: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"), server_default="0")


class CajaParametros(Base):
    """Una sola fila: fondo de caja vigente (reactivo) y reglas de pago.

    reactivo_actual: efectivo que se queda en el cajón entre cortes.
    sueldo_base: por ciclo de pago (7 días). tarifa_comision: pesos por
    comisión. descuento_falta: pesos que se restan por cada falta del ciclo.
    """

    __tablename__ = "caja_parametros"

    id: Mapped[int] = mapped_column(primary_key=True)
    reactivo_actual: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"), server_default="0")
    sueldo_base: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"), server_default="0")
    tarifa_comision: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"), server_default="0")
    descuento_falta: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"), server_default="0")
    # Última decisión del dueño sobre la casilla "Ocultar los cobros con
    # tarjeta" del corte: la próxima vez llega como la dejó.
    ocultar_tarjeta: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class EmpleadaPago(Base):
    """Pago registrado a una empleada con su desglose.

    total = sueldo_base + comisiones * tarifa_comision - faltas * descuento.
    El corte del periodo lo descuenta del efectivo esperado en el cajón.
    """

    __tablename__ = "empleada_pago"

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    employee_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    fecha: Mapped[date] = mapped_column(Date, nullable=False)
    desde: Mapped[date | None] = mapped_column(Date)
    hasta: Mapped[date] = mapped_column(Date, nullable=False)
    comisiones: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sueldo_base: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    tarifa_comision: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    monto_comisiones: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    faltas: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    descuento_faltas: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    #: Lo que se le descontó por préstamos en este pago (queda guardado para
    #: que el desglose de un pago viejo se siga entendiendo).
    descuento_prestamos: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    creado_por: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    # False = este pago no salió del cajón en el periodo del corte (se pagó
    # con otro dinero, o ya se había contado antes); no se resta del esperado.
    en_cajon: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    # Modo por día: cuántos días trabajó y a cuánto (sueldo_base = días × tarifa).
    dias_trabajados: Mapped[int | None] = mapped_column(Integer)
    tarifa_dia: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )


class PagoDuenoConfig(Base):
    """Cómo se le paga al dueño (VEND-1): una sola fila (2026-11-19).

    Su papá le da `monto_por_pago` en las fechas `dias_de_pago` de cada mes
    ([7, 14, 21, 28] = «1 de 4» … «4 de 4»). `valor_dia` es lo que vale un día
    de más o una falta. Es solo la cuenta: no sale del cajón ni toca el corte.
    Sin fila, o con `activo` en False, no aparece nada en ningún lado.
    """

    __tablename__ = "pago_dueno_config"

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_code: Mapped[str] = mapped_column(String(40), nullable=False, default="VEND-1", server_default="VEND-1")
    monto_por_pago: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("2500.00"), server_default="2500")
    valor_dia: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("385.00"), server_default="385")
    dias_de_pago: Mapped[list] = mapped_column(JSON().with_variant(JSONB(), "postgresql"), nullable=False)
    # Desde qué día cuenta: los pagos y las marcas de antes no existen.
    fecha_inicio: Mapped[date | None] = mapped_column(Date)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class PagoDuenoRegistro(Base):
    """Un pago del dueño que ya le hicieron (lo marca él: fecha real y monto).

    `fecha_programada` es la fecha fija del calendario (p.ej. el 14) y
    `fecha_pago` el día en que de verdad le pagaron. `desglose` guarda cómo
    se calculó en ese momento, para que un pago viejo se siga entendiendo.
    """

    __tablename__ = "pago_dueno_registro"
    __table_args__ = (
        UniqueConstraint("fecha_programada", name="uq_pago_dueno_registro_fecha_programada"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    fecha_programada: Mapped[date] = mapped_column(Date, nullable=False)
    fecha_pago: Mapped[date] = mapped_column(Date, nullable=False)
    monto: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    desglose: Mapped[dict | None] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))
    creado_por: Mapped[str] = mapped_column(String(40), nullable=False, default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class PagoDuenoDiaExtra(Base):
    """Qué se hace con un día de más del dueño: «pagar» (suma un día al pago
    de ese periodo) o «acumular» (un día a favor para cubrir una falta).
    Un día de más sin fila cuenta como acumulado y se muestra «sin decidir»."""

    __tablename__ = "pago_dueno_dia_extra"
    __table_args__ = (
        CheckConstraint("destino IN ('pagar', 'acumular')", name="pago_dueno_dia_extra_destino_valido"),
    )

    fecha: Mapped[date] = mapped_column(Date, primary_key=True)
    destino: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AfluenciaHora(Base):
    """Personas que entran (y pasan por fuera) por cámara y hora.

    La escribe `afluencia/contador_afluencia.py` desde las cámaras del DVR
    (upsert aditivo cada minuto). El kiosko la cruza con `LibretaVenta` para
    mostrar entradas vs ventas por hora.
    """

    __tablename__ = "afluencia_hora"
    __table_args__ = (UniqueConstraint("camara", "hora", name="uq_afluencia_hora_camara_hora"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    camara: Mapped[str] = mapped_column(String(60), nullable=False)
    # Inicio de la hora (timestamptz).
    hora: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    entradas: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    salidas: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    pasan: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AlertaTelegram(Base):
    """Cola de alertas al celular de Daniel. Cualquier máquina (kiosko, PWA,
    tarea) deja aquí el texto; el bot de la PC servidor lo manda y marca
    `enviado_at`. Los kioskos no necesitan el token de Telegram."""

    __tablename__ = "alerta_telegram"

    id: Mapped[int] = mapped_column(primary_key=True)
    texto: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    enviado_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    #: Teclado de Telegram (JSON) para contestar el aviso donde llega. Vacío
    #: en los avisos que solo informan. Viaja con la fila y no se arma al
    #: mandarla: quien encola es el único que sabe qué se puede hacer con ese
    #: aviso; deducirlo del texto sería adivinar (2026-10-08).
    botones: Mapped[str | None] = mapped_column(String(2000))
    intentos: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")


class PrestamoEmpleada(Base):
    """Un préstamo que pidió una empleada y se le descuenta del sueldo.

    Lo pide ella desde la Libreta; Daniel lo aprueba o lo rechaza desde el
    celular. Al aprobarlo se anota solo como retiro del cajón (así el corte de
    esa noche cuadra) y se descuenta COMPLETO en su siguiente pago
    (Daniel, 2026-10-01).
    """

    __tablename__ = "prestamo_empleada"
    __table_args__ = (
        CheckConstraint("monto > 0", name="prestamo_monto_positivo"),
        CheckConstraint(
            "estado IN ('pedido', 'aprobado', 'rechazado', 'cobrado')",
            name="prestamo_estado_valido",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    employee_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    monto: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    motivo: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="pedido", index=True)
    #: Quién lo aprobó o rechazó, y cuándo.
    resuelto_por: Mapped[str | None] = mapped_column(String(40))
    resuelto_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: El pago en el que se descontó (queda el rastro de dónde se cobró).
    pago_id: Mapped[int | None] = mapped_column(ForeignKey("empleada_pago.id", ondelete="SET NULL"))
    cobrado_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Desde qué día se puede descontar (compras a cuenta «del pago
    #: siguiente», 2026-11-12). None = en el siguiente pago.
    cobrar_desde: Mapped[date | None] = mapped_column(Date)
    #: 'prestamo' | 'compra_cuenta' (2026-11-12). Antes se sabía por el texto
    #: del motivo; ahora la compra a cuenta se reconoce por esta columna.
    tipo: Mapped[str] = mapped_column(
        String(20), nullable=False, default="prestamo", server_default="prestamo", index=True
    )
    #: La venta de la Libreta de una compra a cuenta (antes: el folio en el motivo).
    libreta_venta_id: Mapped[int | None] = mapped_column(
        ForeignKey("libreta_venta.id", ondelete="SET NULL"), index=True
    )
    #: La parte cobrada de un pago parcial apunta al préstamo del que salió
    #: (antes: «(parte del #N)» en el motivo).
    origen_id: Mapped[int | None] = mapped_column(ForeignKey("prestamo_empleada.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SolicitudDescanso(Base):
    """Un día libre que pidió una empleada y que Daniel aprueba o rechaza.

    Lo pide ella desde la Libreta; a Daniel le llega al celular con cómo queda
    la semana para poder decidir. Al aprobarlo se marca el descanso en el
    calendario, y eso MUEVE su descanso fijo de esa semana (no gana un día
    extra: cambia de día — decisión de Daniel, 2026-10-05).

    Es tabla aparte y no un evento del calendario a propósito: un descanso
    pedido no es un descanso. Escribirlo en `empleada_evento` desde que se pide
    haría que el calendario lo pintara como día libre, que la nómina dejara de
    contar ese día y que el detector de posibles faltas se callara, todo antes
    de que nadie autorice nada.
    """

    __tablename__ = "solicitud_descanso"
    __table_args__ = (
        CheckConstraint(
            "estado IN ('pedido', 'aprobado', 'rechazado', 'cancelado', 'vencido', 'revocado')",
            name="solicitud_descanso_estado_valido",
        ),
        CheckConstraint(
            "tipo IN ('cambio', 'intercambio')", name="solicitud_descanso_tipo_valido"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    employee_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    fecha: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    motivo: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="pedido", index=True)
    #: Quién la resolvió, cuándo, y lo que le contestó (va de vuelta a la Libreta).
    resuelto_por: Mapped[str | None] = mapped_column(String(40))
    resuelto_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    respuesta: Mapped[str | None] = mapped_column(String(200))
    #: "cambio" (mueve su descanso de esa semana) o "intercambio" (dos
    #: compañeras se cambian el día; ambas aceptan y Daniel aprueba).
    tipo: Mapped[str] = mapped_column(String(20), nullable=False, default="cambio", server_default="cambio")
    #: kiosko | calendario | telegram | movil | admin
    origen: Mapped[str | None] = mapped_column(String(20))
    #: El día de descanso que ella deja (pasa a trabajo al aprobar).
    fecha_fijo: Mapped[date | None] = mapped_column(Date)
    #: Intercambio: la compañera, el día que ella pasa a descansar y cuándo aceptó.
    companera_code: Mapped[str | None] = mapped_column(String(40), index=True)
    companera_name: Mapped[str | None] = mapped_column(String(120))
    fecha_companera: Mapped[date | None] = mapped_column(Date)
    companera_acepto_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Cuándo vio ella la respuesta en la Libreta (None = todavía no).
    avisada_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    companera_avisada_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ultimo_recordatorio_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recordatorios: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AuditoriaAusencias(Base):
    """Bitácora de todo lo que mueve descansos: quién, cuándo, desde dónde,
    qué había antes y qué quedó. Solo se agrega; nunca se edita ni se borra."""

    __tablename__ = "auditoria_ausencias"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    actor: Mapped[str] = mapped_column(String(40), nullable=False)
    origen: Mapped[str] = mapped_column(String(20), nullable=False)
    operacion: Mapped[str] = mapped_column(String(40), nullable=False)
    entidad: Mapped[str] = mapped_column(String(40), nullable=False)
    entidad_id: Mapped[int | None] = mapped_column(Integer)
    solicitud_id: Mapped[int | None] = mapped_column(Integer, index=True)
    employee_code: Mapped[str | None] = mapped_column(String(40), index=True)
    antes: Mapped[dict | None] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))
    despues: Mapped[dict | None] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))
    motivo: Mapped[str | None] = mapped_column(String(200))


class ExpedienteVacacional(Base):
    """Fecha de ingreso de la empleada, capturada por Daniel. Sin esto no hay
    vacaciones: el saldo nunca se infiere de datos incompletos."""

    __tablename__ = "expediente_vacacional"

    employee_code: Mapped[str] = mapped_column(String(40), primary_key=True)
    fecha_ingreso: Mapped[date] = mapped_column(Date, nullable=False)
    #: Antigüedad reconocida si es anterior al ingreso; None = desde el ingreso.
    antiguedad_desde: Mapped[date | None] = mapped_column(Date)
    #: Contrato o condición más favorable que la ley: el cálculo automático
    #: no se aplica sin que alguien lo revise.
    condiciones_especiales: Mapped[str | None] = mapped_column(String(300))
    #: ¿Puede pedirlas ella desde su Libreta? Arranca en NO: Daniel las
    #: gestiona y lo abre una por una cuando vea que todo va bien.
    autoservicio: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    capturado_por: Mapped[str] = mapped_column(String(40), nullable=False)
    nota: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class PeriodoVacaciones(Base):
    """Un año de servicio cumplido y los días que le corresponden (LFT art. 76)."""

    __tablename__ = "periodo_vacaciones"
    __table_args__ = (
        UniqueConstraint("employee_code", "anio_servicio", name="uq_periodo_vacaciones_anio"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    anio_servicio: Mapped[int] = mapped_column(Integer, nullable=False)
    aniversario: Mapped[date] = mapped_column(Date, nullable=False)
    #: Hasta cuándo deben concederse (LFT art. 81: seis meses tras el aniversario).
    fecha_limite: Mapped[date] = mapped_column(Date, nullable=False)
    dias_correspondientes: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SolicitudVacaciones(Base):
    """Vacaciones pedidas. Al aprobarse reservan días y se pintan en el
    calendario; al pasar los días se consumen; cancelar o revocar devuelve lo
    que no se disfrutó."""

    __tablename__ = "solicitud_vacaciones"
    __table_args__ = (
        CheckConstraint(
            "estado IN ('pedido', 'aprobado', 'rechazado', 'cancelado', 'vencido', 'revocado')",
            name="solicitud_vacaciones_estado_valido",
        ),
        CheckConstraint("hasta >= desde AND dias > 0", name="solicitud_vacaciones_rango"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    employee_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    periodo_id: Mapped[int] = mapped_column(ForeignKey("periodo_vacaciones.id"), nullable=False)
    desde: Mapped[date] = mapped_column(Date, nullable=False)
    hasta: Mapped[date] = mapped_column(Date, nullable=False)
    #: Días LABORABLES del rango (sus descansos no cuentan).
    dias: Mapped[int] = mapped_column(Integer, nullable=False)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="pedido", index=True)
    motivo: Mapped[str | None] = mapped_column(String(200))
    origen: Mapped[str | None] = mapped_column(String(20))
    resuelto_por: Mapped[str | None] = mapped_column(String(40))
    resuelto_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    respuesta: Mapped[str | None] = mapped_column(String(200))
    #: Prima vacacional estimada al aprobar (LFT art. 80). Pagarla todavía no
    #: pasa por la nómina del POS: queda como dato para Daniel.
    prima_estimada: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    #: Cuándo vio ella la respuesta en la Libreta.
    avisada_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class PrimaVacacional(Base):
    """La prima de vacaciones de una solicitud (LFT art. 80). La nómina del
    POS no la paga sola: queda PENDIENTE hasta que Daniel la marca pagada.
    Una por solicitud (único), así no se registra ni se paga dos veces."""

    __tablename__ = "prima_vacacional"
    __table_args__ = (
        CheckConstraint(
            "estado IN ('pendiente', 'pagada', 'cancelada')", name="prima_vacacional_estado_valido"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    solicitud_id: Mapped[int] = mapped_column(
        ForeignKey("solicitud_vacaciones.id"), nullable=False, unique=True
    )
    employee_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    dias: Mapped[int] = mapped_column(Integer, nullable=False)
    salario_diario: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    porcentaje: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    monto: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="pendiente", index=True)
    pagada_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pagada_por: Mapped[str | None] = mapped_column(String(40))
    nota: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class MovimientoVacaciones(Base):
    """El saldo de vacaciones es la SUMA de estos renglones; nunca se edita."""

    __tablename__ = "movimiento_vacaciones"
    __table_args__ = (
        CheckConstraint(
            "tipo IN ('generacion', 'reserva', 'liberacion', 'consumo', 'ajuste')",
            name="movimiento_vacaciones_tipo_valido",
        ),
        CheckConstraint("tipo = 'ajuste' OR dias > 0", name="movimiento_vacaciones_dias_positivos"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    periodo_id: Mapped[int] = mapped_column(ForeignKey("periodo_vacaciones.id"), nullable=False, index=True)
    solicitud_id: Mapped[int | None] = mapped_column(ForeignKey("solicitud_vacaciones.id"))
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    dias: Mapped[int] = mapped_column(Integer, nullable=False)
    actor: Mapped[str] = mapped_column(String(40), nullable=False)
    motivo: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CajaEntrada(Base):
    """Dinero que ENTRÓ al cajón y no es venta: el fondo que deja el papá de
    Daniel para cubrir la nómina (2026-10-20: «este domingo me dejó 1750»).
    Antes se resolvía desmarcando pagos como «no salió del cajón», y se
    perdía el desglose. Ahora los pagos siempre salen del cajón y esto entra;
    el corte lo suma al esperado y el ticket lo dice. Lo que sobre se queda
    en el cajón como dinero normal."""

    __tablename__ = "caja_entrada"

    id: Mapped[int] = mapped_column(primary_key=True)
    monto: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    motivo: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    creado_por: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )


class CajaRetiro(Base):
    """Dinero que salió del cajón por algo que no es pago a empleada
    (proveedor, renta, cambio, comida...). Lo apuntan Daniel o León; el corte
    del periodo lo descuenta del efectivo esperado y el ticket lo lista."""

    __tablename__ = "caja_retiro"

    id: Mapped[int] = mapped_column(primary_key=True)
    monto: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    motivo: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    creado_por: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    en_cajon: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    #: El préstamo o la compra a cuenta que sacó este dinero (2026-11-12).
    #: El corte deja fuera SOLO el retiro de una compra a cuenta no rechazada,
    #: por esta columna; un retiro manual con el mismo texto sí cuenta.
    prestamo_id: Mapped[int | None] = mapped_column(
        ForeignKey("prestamo_empleada.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )


class DemandaNoAtendida(Base):
    """Lo que la gente pidió y no se pudo vender.

    Es el dato que ninguna tabla tiene: las ventas dicen qué SÍ había, nunca
    qué faltó. Aquí se anota solo, sin que la empleada llene nada:

    - `busqueda_vacia`: buscó algo y el catálogo no devolvió nada.
    - `talla_agotada`: tocó una talla que está en cero.
    - `carrito_vacio`: armó una venta y la canceló sin cobrar.

    Se agrega por producto/talla para decidir qué pedir. Una señal suelta es
    ruido; la misma repetida es una orden de compra.
    """

    __tablename__ = "demanda_no_atendida"

    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    # Lo que se tecleó (solo en `busqueda_vacia`).
    texto: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    # Lo que se tocó (en `talla_agotada` y `carrito_vacio`).
    sku: Mapped[str] = mapped_column(String(40), nullable=False, default="", index=True)
    producto: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    talla: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    piezas: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    employee_code: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    origen: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )


class BuzonMensaje(Base):
    """Un mensaje del buzón entre las PCs (Mac, PC principal, kioskos).

    Sirve para pasar comandos y respuestas sin WhatsApp: se escribe en una
    pantalla, se copia en otra. `para` vacío = a todas (2026-10-15).
    """

    __tablename__ = "buzon_mensaje"

    id: Mapped[int] = mapped_column(primary_key=True)
    de: Mapped[str] = mapped_column(String(60), nullable=False)
    para: Mapped[str | None] = mapped_column(String(60), index=True)
    texto: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    # 2026-11-06, el buzón como chat completo:
    # a qué mensaje contesta (una respuesta a mano, o el resultado de un comando)
    responde_a: Mapped[int | None] = mapped_column(Integer, index=True)
    # solo en lo que contesta a un comando: "recibido" | "ok" | "error"
    estado: Mapped[str | None] = mapped_column(String(12))
    # se borró: el renglón queda (para que el chat no brinque) pero sin texto ni imagen
    borrado_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # trae una imagen en `buzon_adjunto` (aparte, para no cargarla con cada consulta)
    adjunto: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=sa_false())


class BuzonAdjunto(Base):
    """La imagen de un mensaje del buzón (una captura de pantalla pegada)."""

    __tablename__ = "buzon_adjunto"

    id: Mapped[int] = mapped_column(primary_key=True)
    mensaje_id: Mapped[int] = mapped_column(
        ForeignKey("buzon_mensaje.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    datos: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)


class BuzonLeido(Base):
    """Hasta qué mensaje leyó cada PC cada chat: de aquí salen las palomitas.

    `chat` es la clave desde quien lee: "*" (el grupo) o el nombre de la otra PC.
    """

    __tablename__ = "buzon_leido"

    lector: Mapped[str] = mapped_column(String(60), primary_key=True)
    chat: Mapped[str] = mapped_column(String(60), primary_key=True)
    hasta_id: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
