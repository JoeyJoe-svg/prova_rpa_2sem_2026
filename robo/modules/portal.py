import csv
import logging
import os

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager

logger = logging.getLogger(__name__)

PORTAL_URL = "http://localhost:8000/portal/login.html"
FATURAS_URL = "http://localhost:8000/portal/faturas.html"

CENTRO_CUSTO = {
    "Tecnologia": "CC-100",
    "Limpeza": "CC-200",
    "Logistica": "CC-300",
    "Escritorio": "CC-400",
    "Marketing": "CC-500",
}


def fazer_login(driver: webdriver.Chrome, wait: WebDriverWait, usuario: str, senha: str) -> None:
    driver.get(PORTAL_URL)
    wait.until(EC.presence_of_element_located((By.ID, "usuario")))
    driver.find_element(By.ID, "usuario").send_keys(usuario)
    driver.find_element(By.ID, "senha").send_keys(senha)
    driver.find_element(By.ID, "entrar").click()
    wait.until(EC.url_contains("faturas.html"))
    logger.info("Login realizado com sucesso.")


def extrair_faturas_pagina(driver: webdriver.Chrome, wait: WebDriverWait) -> list:
    wait.until(EC.visibility_of_element_located((By.ID, "conteudo")))
    linhas = driver.find_elements(By.CSS_SELECTOR, "#tabela-faturas tbody tr")
    faturas = []
    for linha in linhas:
        faturas.append({
            "numero": linha.find_element(By.CSS_SELECTOR, ".numero").text.strip(),
            "fornecedor": linha.find_element(By.CSS_SELECTOR, ".fornecedor").text.strip(),
            "cnpj": linha.find_element(By.CSS_SELECTOR, ".cnpj").text.strip(),
            "categoria": linha.find_element(By.CSS_SELECTOR, ".categoria").text.strip(),
            "valor": linha.find_element(By.CSS_SELECTOR, ".valor").text.strip().replace(".", "").replace(",", "."),
            "vencimento": linha.find_element(By.CSS_SELECTOR, ".vencimento").text.strip(),
        })
    return faturas


def extrair_todas_faturas(driver: webdriver.Chrome, wait: WebDriverWait) -> list:
    todas = []
    while True:
        faturas = extrair_faturas_pagina(driver, wait)
        todas.extend(faturas)
        try:
            btn_proxima = driver.find_element(By.ID, "proxima")
            if btn_proxima.get_attribute("disabled"):
                break
            btn_proxima.click()
            wait.until(EC.staleness_of(driver.find_elements(By.CSS_SELECTOR, "#tabela-faturas tbody tr")[0]))
        except Exception:
            break
    logger.info(f"Total de faturas extraídas: {len(todas)}")
    return todas


def aprovar_fatura(driver: webdriver.Chrome, wait: WebDriverWait, numero: str, categoria: str, ra: str, limite: float, valor: float) -> dict:
    if valor > limite:
        logger.info(f"{numero}: AGUARDANDO_HUMANO (valor {valor} > limite {limite})")
        return {"numero": numero, "centro_custo": "", "status": "AGUARDANDO_HUMANO", "protocolo": ""}

    centro = CENTRO_CUSTO.get(categoria, "")
    if not centro:
        logger.warning(f"{numero}: categoria '{categoria}' sem centro de custo mapeado")
        return {"numero": numero, "centro_custo": "", "status": "AGUARDANDO_HUMANO", "protocolo": ""}

    try:
        driver.get(f"http://localhost:8000/portal/aprovar.html?numero={numero}")

        # Aguarda o select ficar habilitado
        wait.until(EC.element_to_be_clickable((By.ID, "centro-custo")))
        select = Select(driver.find_element(By.ID, "centro-custo"))
        select.select_by_value(centro)

        # Entra no iframe de observação
        iframe = wait.until(EC.presence_of_element_located((By.ID, "frame-observacao")))
        driver.switch_to.frame(iframe)
        campo_obs = wait.until(EC.presence_of_element_located((By.ID, "observacao")))
        campo_obs.clear()
        campo_obs.send_keys(f"Aprovado pelo robo - RA {ra}")
        driver.switch_to.default_content()

        # Clica em aprovar
        driver.find_element(By.ID, "aprovar").click()

        # Aceita o confirm
        wait.until(EC.alert_is_present())
        driver.switch_to.alert().accept()

        # Aguarda link do comprovante
        link_comp = wait.until(EC.presence_of_element_located((By.ID, "link-comprovante")))
        comp_url = link_comp.get_attribute("href")

        # Abre comprovante em nova aba
        aba_original = driver.current_window_handle
        driver.execute_script(f"window.open('{comp_url}', '_blank');")
        wait.until(EC.number_of_windows_to_be(2))
        nova_aba = [w for w in driver.window_handles if w != aba_original][0]
        driver.switch_to.window(nova_aba)

        # Lê o protocolo
        protocolo_el = wait.until(EC.presence_of_element_located((By.ID, "protocolo")))
        protocolo = protocolo_el.text.strip()

        # Fecha a aba e volta
        driver.close()
        driver.switch_to.window(aba_original)

        logger.info(f"{numero}: APROVADA protocolo={protocolo}")
        return {"numero": numero, "centro_custo": centro, "status": "APROVADA", "protocolo": protocolo}

    except Exception as e:
        logger.error(f"{numero}: erro na aprovação — {e}")
        return {"numero": numero, "centro_custo": "", "status": "AGUARDANDO_HUMANO", "protocolo": ""}


def cmd_portal(cfg: dict) -> None:
    usuario = cfg.get("PORTAL_USUARIO", "")
    senha = cfg.get("PORTAL_SENHA", "")
    limite = cfg.get("LIMITE_ALCADA", 10000.0)
    ra = cfg.get("BOT_RA", "000000")

    options = Options()
    options.add_argument("--start-maximized")

    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=options)
    wait = WebDriverWait(driver, 20)

    try:
        fazer_login(driver, wait, usuario, senha)
        faturas = extrair_todas_faturas(driver, wait)

        # Salva pendências
        caminho_pend = os.path.join(os.path.dirname(__file__), "..", "saida", "portal_pendencias.csv")
        os.makedirs(os.path.dirname(caminho_pend), exist_ok=True)
        with open(caminho_pend, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["numero", "fornecedor", "cnpj", "categoria", "valor", "vencimento"])
            writer.writeheader()
            for fat in faturas:
                writer.writerow({
                    "numero": fat["numero"],
                    "fornecedor": fat["fornecedor"],
                    "cnpj": fat["cnpj"],
                    "categoria": fat["categoria"],
                    "valor": fat["valor"],
                    "vencimento": fat["vencimento"],
                })

        # Aprova cada fatura
        aprovacoes = []
        for fat in faturas:
            try:
                valor = float(fat["valor"])
            except ValueError:
                valor = 0.0
            resultado = aprovar_fatura(driver, wait, fat["numero"], fat["categoria"], ra, limite, valor)
            aprovacoes.append(resultado)

        # Salva aprovações
        caminho_aprov = os.path.join(os.path.dirname(__file__), "..", "saida", "portal_aprovacoes.csv")
        with open(caminho_aprov, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["numero", "centro_custo", "status", "protocolo"])
            writer.writeheader()
            writer.writerows(aprovacoes)

        aprovadas = sum(1 for a in aprovacoes if a["status"] == "APROVADA")
        aguardando = sum(1 for a in aprovacoes if a["status"] == "AGUARDANDO_HUMANO")
        print(f"\nPortal concluído! {aprovadas} aprovadas, {aguardando} aguardando humano.")

    finally:
        driver.quit()
