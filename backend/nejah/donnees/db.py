"""Connexion à la base des marchés (MariaDB en production, SQLite pour les tests)."""
from sqlalchemy import URL, create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from nejah.config import settings


class Base(DeclarativeBase):
    pass


def url_mariadb() -> URL:
    return URL.create(
        "mysql+pymysql",
        username=settings.db_user,
        password=settings.db_password.get_secret_value(),
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
        query={"charset": "utf8mb4"},
    )


def _moteur():
    """MariaDB si demandé (NEJAH_DB_MODE=mariadb), sinon SQLite locale : Nejah fonctionne sans serveur de base."""
    if settings.nejah_db_mode.lower() == "mariadb":
        return create_engine(url_mariadb(), pool_pre_ping=True, pool_recycle=3600)
    from nejah.config import DONNEES
    DONNEES.mkdir(parents=True, exist_ok=True)
    return create_engine(f"sqlite:///{(DONNEES / 'nejah.db').as_posix()}", connect_args={"check_same_thread": False})


moteur = _moteur()
Session = sessionmaker(bind=moteur, expire_on_commit=False)


def creer_tables(engine=moteur) -> list[str]:
    """Crée les tables manquantes et ajoute les colonnes nouvelles (mise à jour sans perte de données).

    Renvoie la liste des colonnes ajoutées.
    """
    from nejah.donnees import modeles  # noqa: F401  (enregistre les tables)
    Base.metadata.create_all(engine)
    ajoutees = []
    inspecteur = inspect(engine)
    with engine.begin() as cnx:
        for table in Base.metadata.sorted_tables:
            existantes = {c["name"] for c in inspecteur.get_columns(table.name)}
            for col in table.columns:
                if col.name not in existantes:
                    type_sql = col.type.compile(dialect=engine.dialect)
                    cnx.execute(text(f"ALTER TABLE {table.name} ADD COLUMN {col.name} {type_sql} NULL"))
                    ajoutees.append(f"{table.name}.{col.name}")
    return ajoutees
