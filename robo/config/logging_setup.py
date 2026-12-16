import logging
import os
from logging.handlers import RotatingFileHandler

CAMINHO_LOG = os.path.join(os.path.dirname(__file__), "..", "saida", "logs", "robo.log")


def configurar_logging() -> None:
    """Configura logs rotativos em arquivo e saída no console."""
    os.makedirs(os.path.dirname(CAMINHO_LOG), exist_ok=True)

    formato = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(threadName)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Handler rotativo: 1MB por arquivo, 3 backups
    handler_arquivo = RotatingFileHandler(
        CAMINHO_LOG,
        maxBytes=1 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    handler_arquivo.setFormatter(formato)

    # Handler console
    handler_console = logging.StreamHandler()
    handler_console.setFormatter(formato)

    # Configura o logger raiz
    logger_raiz = logging.getLogger()
    logger_raiz.setLevel(logging.INFO)
    logger_raiz.addHandler(handler_arquivo)
    logger_raiz.addHandler(handler_console)
