"""
DataVision - Modèle de données (étape 1)
Analyse des ventes, du stock et des clients de Kamershoes Canada.

Les données viennent des trois autres projets :
- StockMaster : lignes de vente (site et boutique), coûts, stock de Douala et de Winnipeg ;
- ClientFlow  : ventes en cours, province et langue des clients ;
- Kamershoes  : ses commandes payées arrivent déjà par StockMaster, on ne les compte donc pas une 2e fois.

Le modèle est « en étoile » :
- au centre, les FAITS, que l'on additionne : sales, stock_snapshots, deals ;
- autour, les DIMENSIONS, par lesquelles on filtre et on regroupe : dates, products, customers.

Vie privée : ni nom, ni e-mail, ni téléphone. Un client est un code anonyme (customer_key).
"""
import enum
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON, Boolean, CheckConstraint, Computed, Date, DateTime, Enum, ForeignKey, Integer, LargeBinary,
    Numeric, SmallInteger, String, Text, UniqueConstraint, func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def text_enum(enum_cls):
    """Enum enregistré en texte simple : ajouter une valeur ne demande pas de migration."""
    return Enum(enum_cls, native_enum=False, length=30, values_callable=lambda e: [m.value for m in e])


# ---------- Énumérations ----------

class Role(str, enum.Enum):
    ADMIN = "admin"      # tout, y compris les comptes
    ANALYST = "analyst"  # importe des fichiers, lance les mises à jour, crée des rapports
    VIEWER = "viewer"    # consulte seulement


class Channel(str, enum.Enum):
    ONLINE = "online"  # site Kamershoes
    STORE = "store"    # boutique


class SaleStatus(str, enum.Enum):
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"


class RunStatus(str, enum.Enum):
    RUNNING = "running"
    OK = "ok"
    FAILED = "failed"


class Severity(str, enum.Enum):
    WARNING = "warning"  # la ligne est gardée, mais elle est à vérifier
    ERROR = "error"      # la ligne est écartée des calculs


# ---------- Utilisateurs et sécurité ----------

class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(150))
    role: Mapped[Role] = mapped_column(text_enum(Role), default=Role.VIEWER)
    language: Mapped[str] = mapped_column(String(2), default="fr")  # fr | en
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LoginAttempt(Base):
    """Une ligne par échec de connexion, pour bloquer les essais à répétition."""
    __tablename__ = "login_attempts"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), index=True)
    ip: Mapped[str] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


# ---------- Dimensions : par quoi on filtre et on regroupe ----------

class CalendarDay(Base):
    """Une ligne par jour, même sans vente : un jour à 0 $ doit apparaître à 0 $ dans une courbe."""
    __tablename__ = "dates"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    year: Mapped[int] = mapped_column(SmallInteger)
    quarter: Mapped[int] = mapped_column(SmallInteger)
    month: Mapped[int] = mapped_column(SmallInteger)
    iso_week: Mapped[int] = mapped_column(SmallInteger)
    weekday: Mapped[int] = mapped_column(SmallInteger)  # 1 = lundi, 7 = dimanche
    is_weekend: Mapped[bool] = mapped_column(Boolean)


class Product(Base):
    """Une ligne par SKU (modèle + taille), telle que StockMaster la connaît."""
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    sku: Mapped[str] = mapped_column(String(50), unique=True)       # ex. BONANJO-42
    model_code: Mapped[str] = mapped_column(String(30), index=True)  # ex. BONANJO
    name: Mapped[str] = mapped_column(String(150))
    name_en: Mapped[str | None] = mapped_column(String(150))
    category: Mapped[str] = mapped_column(String(100), index=True)
    category_en: Mapped[str | None] = mapped_column(String(100))
    size: Mapped[str | None] = mapped_column(String(10))
    cost_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    sale_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    reorder_level: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class Customer(Base):
    """Un client anonyme : on sait que c'est la même personne qui revient, jamais qui elle est."""
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_key: Mapped[str] = mapped_column(String(64), unique=True)  # empreinte HMAC de l'e-mail
    province: Mapped[str | None] = mapped_column(String(2), index=True)
    language: Mapped[str | None] = mapped_column(String(2))
    first_seen_on: Mapped[date | None] = mapped_column(Date)


# ---------- Faits : ce que l'on additionne ----------

class SaleLine(Base):
    """Une ligne par article vendu. C'est le grain le plus fin : tout le reste s'en déduit."""
    __tablename__ = "sales"
    __table_args__ = (
        UniqueConstraint("sale_ref", "line_no"),  # relancer la mise à jour ne compte jamais une vente deux fois
        CheckConstraint("quantity > 0", name="ck_sales_quantity"),
        CheckConstraint("unit_price >= 0 AND unit_cost >= 0", name="ck_sales_amounts"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    sale_ref: Mapped[str] = mapped_column(String(50))   # ex. SM-2026-00002
    line_no: Mapped[int] = mapped_column(SmallInteger)
    order_ref: Mapped[str | None] = mapped_column(String(50))  # ex. ATK-0022, si la vente vient du site
    sold_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    day: Mapped[date] = mapped_column(ForeignKey("dates.day"), index=True)  # le jour à Winnipeg, pas en UTC
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id", ondelete="SET NULL"), index=True)
    channel: Mapped[Channel] = mapped_column(text_enum(Channel))
    status: Mapped[SaleStatus] = mapped_column(text_enum(SaleStatus), default=SaleStatus.CONFIRMED)
    province: Mapped[str | None] = mapped_column(String(2))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))  # prix payé, avant taxes
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(10, 2))   # coût au moment de la vente
    # Calculés par PostgreSQL : impossible qu'un écran et un rapport donnent deux chiffres différents
    revenue: Mapped[Decimal] = mapped_column(Numeric(12, 2), Computed("quantity * unit_price", persisted=True))
    profit: Mapped[Decimal] = mapped_column(Numeric(12, 2), Computed("quantity * (unit_price - unit_cost)", persisted=True))

    product: Mapped[Product] = relationship()
    customer: Mapped[Customer | None] = relationship()


class StockSnapshot(Base):
    """La photo du stock, une par jour. StockMaster connaît le stock d'aujourd'hui ; ici, on garde son histoire."""
    __tablename__ = "stock_snapshots"
    __table_args__ = (UniqueConstraint("day", "product_id", "warehouse"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[date] = mapped_column(ForeignKey("dates.day"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    warehouse: Mapped[str] = mapped_column(String(10))  # DLA, WPG
    quantity: Mapped[int] = mapped_column(Integer)
    reserved: Mapped[int] = mapped_column(Integer, default=0)

    product: Mapped[Product] = relationship()


class Deal(Base):
    """Une vente en cours de ClientFlow, sans son titre ni le nom du client."""
    __tablename__ = "deals"
    __table_args__ = (CheckConstraint("amount >= 0", name="ck_deals_amount"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(Integer, unique=True)  # son numéro dans ClientFlow
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id", ondelete="SET NULL"), index=True)
    stage: Mapped[str] = mapped_column(String(30), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    opened_on: Mapped[date] = mapped_column(ForeignKey("dates.day"))
    closed_on: Mapped[date | None] = mapped_column(ForeignKey("dates.day"))
    lost_reason: Mapped[str | None] = mapped_column(String(200))


# ---------- Mises à jour et qualité des données ----------

class SyncRun(Base):
    """Chaque mise à jour : d'où, quand, combien de lignes. Un chiffre faux se retrouve en remontant ici."""
    __tablename__ = "sync_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(30), index=True)  # stockmaster | clientflow | file
    status: Mapped[RunStatus] = mapped_column(text_enum(RunStatus), default=RunStatus.RUNNING)
    rows_read: Mapped[int] = mapped_column(Integer, default=0)
    rows_saved: Mapped[int] = mapped_column(Integer, default=0)
    rows_rejected: Mapped[int] = mapped_column(Integer, default=0)
    message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    issues: Mapped[list["QualityIssue"]] = relationship(back_populates="run", passive_deletes=True)


class QualityIssue(Base):
    """Une anomalie trouvée dans les données, ex. un prix à 0 $. Rien n'est corrigé en silence."""
    __tablename__ = "quality_issues"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("sync_runs.id", ondelete="CASCADE"), index=True)
    severity: Mapped[Severity] = mapped_column(text_enum(Severity))
    rule: Mapped[str] = mapped_column(String(50), index=True)  # ex. price_zero
    reference: Mapped[str | None] = mapped_column(String(100))  # ex. SM-2026-00002, ou « ligne 14 »
    detail: Mapped[str] = mapped_column(Text)

    run: Mapped[SyncRun] = relationship(back_populates="issues")


# ---------- Fichiers importés et rapports ----------

class Dataset(Base):
    """Un fichier Excel ou CSV importé, avec le profil de ses colonnes calculé par pandas."""
    __tablename__ = "datasets"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    filename: Mapped[str] = mapped_column(String(255))
    checksum: Mapped[str] = mapped_column(String(64), unique=True)  # SHA-256 : le même fichier n'est importé qu'une fois
    row_count: Mapped[int] = mapped_column(Integer)
    columns: Mapped[list] = mapped_column(JSON)  # nom, type, valeurs vides, minimum, maximum...
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DatasetFile(Base):
    """Le contenu compressé, dans une table à part : la liste des fichiers reste rapide."""
    __tablename__ = "dataset_files"

    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), primary_key=True)
    content: Mapped[bytes] = mapped_column(LargeBinary)


class Report(Base):
    """Un rapport PDF. On garde les chiffres du jour où il a été créé : il ne change plus ensuite."""
    __tablename__ = "reports"
    __table_args__ = (CheckConstraint("period_end >= period_start", name="ck_reports_period"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    language: Mapped[str] = mapped_column(String(2), default="fr")
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    figures: Mapped[dict] = mapped_column(JSON)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
