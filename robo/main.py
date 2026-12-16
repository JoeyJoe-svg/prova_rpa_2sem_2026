import sys
from config import carregar_config
from modules.lote import cmd_lote
from modules.faturas import cmd_faturas
from modules.catalogo import cmd_catalogo
from modules.portal import cmd_portal
from modules.erp import cmd_erp
from modules.email_sender import cmd_email
from modules.desktop import cmd_desktop

SEGREDOS = ["SENHA", "TOKEN", "USUARIO", "KEY"]


def cmd_config():
    cfg = carregar_config()
    print("\n--- Configuração carregada ---")
    for chave, valor in cfg.items():
        mascara = any(s in chave for s in SEGREDOS)
        valor_exibido = "****" if mascara else valor
        print(f"  {chave} = {valor_exibido}  {type(valor)}")
    print()


def menu():
    while True:
        print("\n=== RoboContaFacil ===")
        print("  config   - mostra configuração")
        print("  lote     - processa os lotes de pagamento")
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
}

if __name__ == "__main__":
    if len(sys.argv) > 1:
        comando = sys.argv[1].lower()
        if comando in COMANDOS:
            cfg = carregar_config()
            COMANDOS[comando](cfg)
        else:
            print(f"Comando '{comando}' ainda não implementado.")
            sys.exit(1)
    else:
        menu()
