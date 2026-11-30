"""Tables de la base des marchés de Nejah."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from nejah.donnees.db import Base


class Marche(Base):
    """Un appel d'offres, une consultation ou un lot, du plan prévisionnel jusqu'au règlement définitif."""
    __tablename__ = "marches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reference: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    numero: Mapped[int | None] = mapped_column(Integer)
    lot: Mapped[str | None] = mapped_column(String(40))
    objet: Mapped[str] = mapped_column(Text)
    nature: Mapped[str | None] = mapped_column(String(20))            # travaux | etudes | fournitures | services
    mode_passation: Mapped[str | None] = mapped_column(String(40))   # normale | simplifiee | cadre
    duree_contractuelle_j: Mapped[int | None] = mapped_column(Integer)
    situation: Mapped[str | None] = mapped_column(Text)               # texte libre du suivi AFI
    titulaire: Mapped[str | None] = mapped_column(String(200))
    infructueux: Mapped[bool] = mapped_column(Boolean, default=False)
    demo: Mapped[bool] = mapped_column(Boolean, default=False)        # donnée fictive de démonstration

    # Passation
    date_plan: Mapped[date | None] = mapped_column(Date)
    date_insertion_tuneps: Mapped[date | None] = mapped_column(Date)
    date_ouverture: Mapped[datetime | None] = mapped_column(DateTime)
    date_envoi_evaluation: Mapped[date | None] = mapped_column(Date)
    date_rapport_evaluation: Mapped[date | None] = mapped_column(Date)
    autorisation_dg: Mapped[str | None] = mapped_column(String(20))
    j120_suivi_afi: Mapped[date | None] = mapped_column(Date)         # valeur lue dans le fichier, pour contrôle
    numero_commission: Mapped[str | None] = mapped_column(String(40))
    date_soumission_commission: Mapped[date | None] = mapped_column(Date)
    avis_commission: Mapped[str | None] = mapped_column(String(200))
    numero_ca: Mapped[str | None] = mapped_column(String(40))
    date_ca: Mapped[date | None] = mapped_column(Date)
    avis_ca: Mapped[str | None] = mapped_column(String(200))
    date_signature: Mapped[date | None] = mapped_column(Date)
    date_enregistrement: Mapped[date | None] = mapped_column(Date)
    montant_contrat: Mapped[Decimal | None] = mapped_column(Numeric(16, 3))

    # Clauses utiles à l'exécution
    montant_ht: Mapped[Decimal | None] = mapped_column(Numeric(16, 3))
    taux_penalite: Mapped[str | None] = mapped_column(String(20))     # ex. 1/1000, selon le marché
    date_soumission_reglement_definitif: Mapped[date | None] = mapped_column(Date)

    # Traçabilité de l'import
    source_fichier: Mapped[str | None] = mapped_column(String(255))
    source_ligne: Mapped[int | None] = mapped_column(Integer)
    importe_le: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())

    ordres_service: Mapped[list["OrdreService"]] = relationship(back_populates="marche", cascade="all, delete-orphan", order_by="OrdreService.date")
    situations: Mapped[list["SituationAvancement"]] = relationship(back_populates="marche", cascade="all, delete-orphan", order_by="SituationAvancement.date")
    decomptes: Mapped[list["Decompte"]] = relationship(back_populates="marche", cascade="all, delete-orphan", order_by="Decompte.numero")
    receptions: Mapped[list["Reception"]] = relationship(back_populates="marche", cascade="all, delete-orphan", order_by="Reception.date")


class _Execution:
    """Colonnes communes aux événements d'exécution (traçabilité de la saisie)."""
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    marche_id: Mapped[int] = mapped_column(ForeignKey("marches.id", ondelete="CASCADE"), index=True)
    reference_piece: Mapped[str | None] = mapped_column(String(120))  # n° de l'OS, du PV, du décompte...
    observation: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str | None] = mapped_column(String(255))


class OrdreService(_Execution, Base):
    """Ordre de service : commencement, arrêt ou reprise (le délai est suspendu entre arrêt et reprise)."""
    __tablename__ = "ordres_service"
    type: Mapped[str] = mapped_column(String(20))   # commencement | arret | reprise
    date: Mapped[date] = mapped_column(Date)
    marche: Mapped[Marche] = relationship(back_populates="ordres_service")


class SituationAvancement(_Execution, Base):
    """Constat d'avancement physique (et financier) à une date donnée."""
    __tablename__ = "situations_avancement"
    date: Mapped[date] = mapped_column(Date)
    avancement_physique_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    avancement_financier_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    marche: Mapped[Marche] = relationship(back_populates="situations")


class Decompte(_Execution, Base):
    """Décompte (situation de travaux, facture) et son circuit : dépôt, constatation, mandatement, paiement."""
    __tablename__ = "decomptes"
    numero: Mapped[int] = mapped_column(Integer)
    montant_ttc: Mapped[Decimal | None] = mapped_column(Numeric(16, 3))
    date_depot: Mapped[date | None] = mapped_column(Date)
    date_constatation: Mapped[date | None] = mapped_column(Date)
    date_mandatement: Mapped[date | None] = mapped_column(Date)
    date_paiement: Mapped[date | None] = mapped_column(Date)
    marche: Mapped[Marche] = relationship(back_populates="decomptes")


class Reception(_Execution, Base):
    """Réception provisoire ou définitive."""
    __tablename__ = "receptions"
    type: Mapped[str] = mapped_column(String(20))   # provisoire | definitive
    date: Mapped[date] = mapped_column(Date)
    reserves: Mapped[str | None] = mapped_column(Text)
    marche: Mapped[Marche] = relationship(back_populates="receptions")
