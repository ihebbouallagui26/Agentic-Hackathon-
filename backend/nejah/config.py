"""Configuration de Nejah, intégré à Dalila : aucune clé ni mot de passe dans le code.

- règles et assistants : nejah/config/*.yaml (inchangés) ;
- secrets : le même fichier .env que Dalila (GEMINI_API_KEY…), variables NEJAH_… pour la base ;
- base des marchés : SQLite locale (data/nejah.db) par défaut, MariaDB si NEJAH_DB_MODE=mariadb.
"""
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

RACINE = Path(__file__).resolve().parent                 # backend/nejah : config/, demo/, modeles/
PROJET = RACINE.parent.parent                            # dalila-agent : .env, data/
DONNEES = PROJET / "data" / "nejah"                      # base SQLite, journal d'audit


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=PROJET / ".env", env_file_encoding="utf-8", extra="ignore")

    # Base des marchés : « sqlite » (défaut, sans serveur) ou « mariadb » (Docker afi-marches-db, port 3307)
    nejah_db_mode: str = "sqlite"
    db_host: str = "127.0.0.1"
    db_port: int = 3307
    db_name: str = "afi_marches"
    db_user: str = "root"
    db_password: SecretStr = SecretStr("")

    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = "gemini-3.1-flash-lite"
    # Comme Dalila : si le modèle principal tarde ou est saturé (503, 429), le suivant prend le relais.
    gemini_modeles_secours: list[str] = ["gemini-3.5-flash-lite"]
    gemini_delai_s: float = 20.0     # par appel et par modèle (avant : 60 s sur un seul modèle)

    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3:4b"
    embed_model: str = "bge-m3"

    assistants_file: Path = RACINE / "config" / "assistants.yaml"


settings = Settings()
