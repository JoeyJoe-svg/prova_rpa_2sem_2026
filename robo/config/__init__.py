import os
from dotenv import load_dotenv

load_dotenv()


def carregar_config() -> dict:
    def para_bool(valor: str) -> bool:
        return valor.strip().lower() in ["true", "1", "sim"]

    return {
        "PORTAL_USUARIO": os.environ.get("PORTAL_USUARIO", ""),
        "PORTAL_SENHA": os.environ.get("PORTAL_SENHA", ""),
        "ERP_TOKEN": os.environ.get("ERP_TOKEN", ""),
        "SMTP_HOST": os.environ.get("SMTP_HOST", "localhost"),
        "SMTP_PORTA": int(os.environ.get("SMTP_PORTA", "1025")),
        "SMTP_USA_TLS": para_bool(os.environ.get("SMTP_USA_TLS", "false")),
        "SMTP_USUARIO": os.environ.get("SMTP_USUARIO", ""),
        "SMTP_SENHA": os.environ.get("SMTP_SENHA", ""),
        "EMAIL_REMETENTE": os.environ.get("EMAIL_REMETENTE", ""),
        "EMAIL_DESTINATARIO": os.environ.get("EMAIL_DESTINATARIO", ""),
        "BOT_NOME": os.environ.get("BOT_NOME", "RoboContaFacil"),
        "BOT_RA": os.environ.get("BOT_RA", ""),
        "MAX_RETRIES": int(os.environ.get("MAX_RETRIES", "3")),
        "TIMEOUT_SEGUNDOS": float(os.environ.get("TIMEOUT_SEGUNDOS", "10.0")),
        "MODO_PRODUCAO": para_bool(os.environ.get("MODO_PRODUCAO", "false")),
        "LIMITE_ALCADA": float(os.environ.get("LIMITE_ALCADA", "10000.00")),
        "LIMITE_MARKETING": float(os.environ.get("LIMITE_MARKETING", "5000.00")),
    }
