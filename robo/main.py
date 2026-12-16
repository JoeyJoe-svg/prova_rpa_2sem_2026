import sys
import logging

from config import carregar_config
from config.logging_setup import configurar_logging
from config.estado import carregar_estado, salvar_estado, limpar_estado
from modules.lote import cmd_lote
from modules.faturas import cmd_faturas
from modules.catalogo import cmd_catalogo
from modules.portal import cmd_portal
from modules.erp import cmd_erp
from modules.email_sender import cmd_email
from modules.desktop import cmd_desktop

configurar_logging()
logger = logging.getLogger(__name__)

SEGREDOS = ["SENHA", "TOKEN", "USUARIO", "KEY"]


def cmd_config():
    cfg = carregar_config()
    print("\n--- Configuração carregada ---")
    for chave, valor in cfg.items():
        mascara = any(s in chave for s in SEGREDOS)
        valor_exibido = "****" if mascara else valor
        print(f"  {chave} = {valor_exibido}  {type(valor)}")
    print()


def cmd_tudo(cfg: dict, limpar: bool = False) -> None:
    """Executa todos os comandos em sequência, respeitando o estado."""
    if limpar:
        limpar_estado()

    estado = carregar_estado()

    passos = [
        ("lote", cmd_lote),
        ("catalogo", cmd_catalogo),
        ("faturas", cmd_faturas),
        ("erp", cmd_erp),
        ("portal", cmd_portal),
        ("email", cmd_email),
    ]

    for nome, func in passos:
        if estado.get(nome):
            logger.info(f"Passo '{nome}' já concluído, pulando.")
            print(f"  [{nome}] já concluído, pulando.")
            continue
        try:
            logger.info(f"Iniciando passo: {nome}")
            func(cfg)
            estado[nome] = True
            salvar_estado(estado)
        except Exception as e:
            logger.error(f"Erro no passo '{nome}': {e}")
            print(f"  ERRO em '{nome}': {e}")


def menu():
    while True:
        print("\n=== RoboContaFacil ===")
        print("  config   - mostra configuração")
        print("  lote     - processa os lotes de pagamento")
        print("  faturas  - lê os PDFs e gera o relatório Excel")
        print("  catalogo - raspa o catálogo de preços")
        print("  portal   - extrai e aprova faturas no portal")
        print("  erp      - lança faturas na API do ERP")
        print("  email    - envia resumo por e-mail")
        print("  desktop  - lança pagamentos no ERP desktop")
        print("  tudo     - executa tudo em sequência")
        print("  0        - sair")
        opcao = input("Escolha: ").strip().lower()

        cfg = carregar_config()

        if opcao == "0":
            print("Saindo...")
            break
        elif opcao == "config":
            cmd_config()
        elif opcao == "lote":
            cmd_lote(cfg)
        elif opcao == "faturas":
            cmd_faturas(cfg)
        elif opcao == "catalogo":
            cmd_catalogo(cfg)
        elif opcao == "portal":
            cmd_portal(cfg)
        elif opcao == "erp":
            cmd_erp(cfg)
        elif opcao == "email":
            cmd_email(cfg)
        elif opcao == "desktop":
            cmd_desktop(cfg)
        elif opcao == "tudo":
            cmd_tudo(cfg)
        else:
            print("Opção inválida, tente novamente.")


COMANDOS = {
    "config": lambda cfg: cmd_config(),
    "lote": lambda cfg: cmd_lote(cfg),
    "faturas": lambda cfg: cmd_faturas(cfg),
    "catalogo": lambda cfg: cmd_catalogo(cfg),
    "portal": lambda cfg: cmd_portal(cfg),
    "erp": lambda cfg: cmd_erp(cfg),
    "email": lambda cfg: cmd_email(cfg),
    "desktop": lambda cfg: cmd_desktop(cfg),
    "tudo": lambda cfg: cmd_tudo(cfg),
}

if __name__ == "__main__":
    if len(sys.argv) > 1:
        comando = sys.argv[1].lower()
        limpar = "--limpar-estado" in sys.argv

        if comando == "tudo":
            cfg = carregar_config()
            cmd_tudo(cfg, limpar=limpar)
        elif comando in COMANDOS:
            cfg = carregar_config()
            COMANDOS[comando](cfg)
        else:
            print(f"Comando '{comando}' não reconhecido.")
            sys.exit(1)
    else:
        menu()
