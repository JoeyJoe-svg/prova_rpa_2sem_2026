import csv
import json
import logging
import os
import queue
import threading
from typing import Optional

import requests
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception

logger = logging.getLogger(__name__)

ERP_URL = "http://localhost:8000/api/erp/lancamentos"
CAMINHO_FATURAS_EXCEL = os.path.join(os.path.dirname(__file__), "..", "saida", "relatorio_faturas.xlsx")
CAMINHO_SAIDA = os.path.join(os.path.dirname(__file__), "..", "saida", "lancamentos_erp.csv")


class ErroRetentavel(Exception):
    pass


def deve_retentar(exception) -> bool:
    return isinstance(exception, ErroRetentavel)


def lancar_fatura(numero: str, documento: str, vencimento: str, valor_brl: float, token: str, timeout: float, max_retries: int) -> dict:
    """Envia uma fatura para a API do ERP com retry em 503."""

    @retry(
        stop=stop_after_attempt(max_retries),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception(deve_retentar),
        reraise=True,
    )
    def _enviar(tentativa_atual: list) -> dict:
        tentativa_atual[0] += 1
        try:
            resp = requests.post(
                ERP_URL,
                json={
                    "numero": numero,
                    "documento": documento,
                    "vencimento": vencimento,
                    "valor_brl": round(float(valor_brl), 2),
                },
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
                timeout=timeout,
            )
        except requests.exceptions.ConnectionError as e:
            raise ErroRetentavel(f"Erro de conexão: {e}")

        if resp.status_code == 201:
            data = resp.json()
            return {"status": "LANCADO", "id_erp": data.get("id", "")}
        elif resp.status_code == 409:
            data = resp.json()
            return {"status": "JA_LANCADO", "id_erp": data.get("id", "")}
        elif resp.status_code == 503:
            raise ErroRetentavel(f"503 instabilidade")
        else:
            return {"status": "FALHA", "id_erp": ""}

    tentativa = [0]
    try:
        resultado = _enviar(tentativa)
        resultado["tentativas"] = tentativa[0]
        return resultado
    except Exception as e:
        logger.error(f"{numero}: FALHA após {tentativa[0]} tentativas — {e}")
        return {"status": "FALHA", "id_erp": "", "tentativas": tentativa[0]}


def worker(fila: queue.Queue, resultados: list, token: str, timeout: float, max_retries: int, lock: threading.Lock) -> None:
    """Worker que consome faturas da fila e as lança no ERP."""
    while True:
        try:
            item = fila.get(timeout=5)
        except queue.Empty:
            break

        numero = item["numero"]
        try:
            resultado = lancar_fatura(
                numero=numero,
                documento=item["documento"],
                vencimento=item["vencimento"],
                valor_brl=item["valor_brl"],
                token=token,
                timeout=timeout,
                max_retries=max_retries,
            )
            resultado["numero"] = numero
            logger.info(f"{numero}: {resultado['status']} tentativas={resultado['tentativas']}")
        except Exception as e:
            logger.error(f"{numero}: erro inesperado — {e}")
            resultado = {"numero": numero, "status": "FALHA", "id_erp": "", "tentativas": 0}

        with lock:
            resultados.append(resultado)

        fila.task_done()


def cmd_erp(cfg: dict) -> None:
    """Lança faturas na API do ERP usando fila com 2 workers e retry."""
    import pandas as pd

    token = cfg.get("ERP_TOKEN", "")
    timeout = cfg.get("TIMEOUT_SEGUNDOS", 10.0)
    max_retries = cfg.get("MAX_RETRIES", 3)

    # Lê aba faturas do Excel
    try:
        df = pd.read_excel(CAMINHO_FATURAS_EXCEL, sheet_name="faturas", dtype=str)
    except Exception as e:
        logger.error(f"Erro ao ler relatorio_faturas.xlsx: {e}")
        print(f"Erro: {e}")
        return

    # Monta a fila
    fila: queue.Queue = queue.Queue()
    for _, row in df.iterrows():
        fila.put({
            "numero": str(row.get("numero", "")),
            "documento": str(row.get("documento", "")),
            "vencimento": str(row.get("vencimento", "")),
            "valor_brl": row.get("valor_brl", 0),
        })

    resultados = []
    lock = threading.Lock()

    # Inicia 2 workers
    workers = []
    for _ in range(2):
        t = threading.Thread(target=worker, args=(fila, resultados, token, timeout, max_retries, lock), daemon=True)
        t.start()
        workers.append(t)

    fila.join()
    for t in workers:
        t.join(timeout=5)

    # Ordena pelo número da fatura
    resultados.sort(key=lambda x: x["numero"])

    # Salva CSV
    os.makedirs(os.path.dirname(CAMINHO_SAIDA), exist_ok=True)
    with open(CAMINHO_SAIDA, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["numero", "status", "id_erp", "tentativas"])
        writer.writeheader()
        writer.writerows(resultados)

    lancados = sum(1 for r in resultados if r["status"] == "LANCADO")
    ja_lancados = sum(1 for r in resultados if r["status"] == "JA_LANCADO")
    falhas = sum(1 for r in resultados if r["status"] == "FALHA")
    print(f"\nERP concluído! Lançados: {lancados}, Já lançados: {ja_lancados}, Falhas: {falhas}")
