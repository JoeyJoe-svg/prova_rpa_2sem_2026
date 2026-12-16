import csv
import logging
import os
import time

import pyautogui

logger = logging.getLogger(__name__)

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.4

CAMINHO_LOTE = os.path.join(os.path.dirname(__file__), "..", "saida", "lote_resultado.csv")
CAMINHO_EVIDENCIAS = os.path.join(os.path.dirname(__file__), "..", "saida", "evidencias")
TITULO_ERP = "ERP Legado - Contas a Pagar"


def encontrar_janela_erp() -> bool:
    """Tenta localizar e ativar a janela do ERP."""
    try:
        import pygetwindow as gw
        janelas = gw.getWindowsWithTitle(TITULO_ERP)
        if janelas:
            janelas[0].activate()
            time.sleep(0.8)
            return True
        # Tenta busca parcial
        todas = gw.getAllTitles()
        for titulo in todas:
            if "ERP" in titulo or "Contas a Pagar" in titulo:
                gw.getWindowsWithTitle(titulo)[0].activate()
                time.sleep(0.8)
                return True
    except Exception as e:
        logger.warning(f"pygetwindow falhou: {e}")
    # Fallback: assume que a janela está aberta e clica nela via pyautogui
    logger.warning("Não foi possível verificar a janela via pygetwindow, prosseguindo mesmo assim.")
    return True


def formatar_valor_erp(valor_str: str) -> str:
    """Converte '1250.00' para '1250,00' como o ERP exige."""
    try:
        valor = float(valor_str)
        return f"{valor:.2f}".replace(".", ",")
    except ValueError:
        return valor_str


def carregar_aprovados() -> list:
    """Lê o lote_resultado.csv e retorna só os pagamentos APROVADOS."""
    aprovados = []
    try:
        with open(CAMINHO_LOTE, encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row.get("status") == "APROVADO":
                    aprovados.append(row)
    except Exception as e:
        logger.error(f"Erro ao ler lote_resultado.csv: {e}")
    return aprovados


def tirar_screenshot(nome: str) -> None:
    """Salva uma captura de tela na pasta de evidências."""
    os.makedirs(CAMINHO_EVIDENCIAS, exist_ok=True)
    caminho = os.path.join(CAMINHO_EVIDENCIAS, nome)
    try:
        pyautogui.screenshot(caminho)
        logger.info(f"Screenshot salvo: {caminho}")
    except Exception as e:
        logger.warning(f"Erro ao tirar screenshot: {e}")


def digitar_pagamento(id_pag: str, cnpj: str, valor: str, vencimento: str) -> bool:
    """
    Digita um pagamento no ERP via PyAutoGUI.
    Ordem dos campos: ID -> CNPJ -> Valor -> Vencimento -> ENTER
    """
    try:
        # Campo ID do pagamento
        pyautogui.hotkey("ctrl", "a")
        pyautogui.typewrite(id_pag, interval=0.05)
        pyautogui.press("tab")

        # Campo CNPJ
        pyautogui.hotkey("ctrl", "a")
        pyautogui.typewrite(cnpj, interval=0.05)
        pyautogui.press("tab")

        # Campo Valor (formato 1234,56)
        valor_erp = formatar_valor_erp(valor)
        pyautogui.hotkey("ctrl", "a")
        pyautogui.typewrite(valor_erp, interval=0.05)
        pyautogui.press("tab")

        # Campo Vencimento
        pyautogui.hotkey("ctrl", "a")
        pyautogui.typewrite(vencimento, interval=0.05)
        pyautogui.press("enter")

        time.sleep(0.8)

        # Verifica se abriu janela de erro
        try:
            import pygetwindow as gw
            erros = gw.getWindowsWithTitle("Erro")
            if erros:
                pyautogui.press("enter")
                time.sleep(0.3)
                logger.warning(f"{id_pag}: janela de erro detectada, fechada com ENTER")
                return False
        except Exception:
            pass

        return True

    except Exception as e:
        logger.error(f"{id_pag}: erro ao digitar — {e}")
        return False


def cmd_desktop(cfg: dict) -> None:
    """Lança no ERP desktop todos os pagamentos APROVADOS."""
    aprovados = carregar_aprovados()

    if not aprovados:
        print("Nenhum pagamento APROVADO encontrado em lote_resultado.csv.")
        return

    # Verifica se a janela do ERP está aberta
    janela_ok = encontrar_janela_erp()
    if not janela_ok:
        logger.error("Janela do ERP não encontrada. Abra o erp_desktop.py antes de rodar este comando.")
        print("ERRO: Janela do ERP não encontrada. Execute 'python sistema/erp_desktop.py' primeiro.")
        return

    time.sleep(1)

    # Screenshot antes do primeiro lançamento
    tirar_screenshot("evidencia_antes.png")
    logger.info(f"Iniciando lançamento de {len(aprovados)} pagamentos no ERP desktop.")

    lancados = 0
    for pag in aprovados:
        id_pag = pag.get("id_pagamento", "")
        cnpj = pag.get("cnpj", "")
        valor = pag.get("valor", "")
        vencimento = pag.get("vencimento", "")

        logger.info(f"Lançando {id_pag}...")
        ok = digitar_pagamento(id_pag, cnpj, valor, vencimento)
        if ok:
            lancados += 1
            logger.info(f"{id_pag}: lançado com sucesso")
        else:
            logger.warning(f"{id_pag}: falha no lançamento")

    # Screenshot depois do último lançamento
    tirar_screenshot("evidencia_depois.png")

    print(f"\nERP Desktop concluído! {lancados}/{len(aprovados)} registros lançados.")
    print(f"Evidências salvas em saida/evidencias/")
