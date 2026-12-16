import json
import logging
import os

logger = logging.getLogger(__name__)

CAMINHO_ESTADO = os.path.join(os.path.dirname(__file__), "..", "estado", "estado.json")


def carregar_estado() -> dict:
    """Carrega o estado salvo ou retorna um estado vazio."""
    try:
        if os.path.exists(CAMINHO_ESTADO):
            with open(CAMINHO_ESTADO, encoding="utf-8") as f:
                return json.load(f)
    except Exception as e:
        logger.warning(f"Erro ao carregar estado: {e}")
    return {
        "lote": False,
        "faturas": False,
        "catalogo": False,
        "erp": False,
        "portal": False,
        "email": False,
    }


def salvar_estado(estado: dict) -> None:
    """Salva o estado atual no disco."""
    try:
        os.makedirs(os.path.dirname(CAMINHO_ESTADO), exist_ok=True)
        with open(CAMINHO_ESTADO, "w", encoding="utf-8") as f:
            json.dump(estado, f, indent=2, ensure_ascii=False)
    except Exception as e:
        logger.error(f"Erro ao salvar estado: {e}")


def limpar_estado() -> None:
    """Apaga o arquivo de estado."""
    try:
        if os.path.exists(CAMINHO_ESTADO):
            os.remove(CAMINHO_ESTADO)
            logger.info("Estado limpo.")
    except Exception as e:
        logger.error(f"Erro ao limpar estado: {e}")
