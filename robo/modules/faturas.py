import asyncio
import logging
import os
import re
import time
from typing import Optional

import aiohttp
import pandas as pd
import PyPDF2
from openpyxl import Workbook
from openpyxl.styles import Font

logger = logging.getLogger(__name__)

CAMINHO_FATURAS = os.path.join(os.path.dirname(__file__), "..", "..", "dados", "faturas")
CAMINHO_FORNECEDORES = os.path.join(os.path.dirname(__file__), "..", "..", "dados", "fornecedores.xlsx")


# ── Leitura de PDF ──────────────────────────────────────────────────────────────

def ler_pdf(caminho: str) -> Optional[str]:
    """Lê o texto de um PDF. Retorna None se ilegível."""
    try:
        reader = PyPDF2.PdfReader(caminho)
        texto = ""
        for page in reader.pages:
            texto += page.extract_text() or ""
        return texto
    except Exception as e:
        logger.error(f"Erro ao ler PDF {caminho}: {e}")
        return None


# ── Extração por Regex ──────────────────────────────────────────────────────────

def extrair_campos(texto: str) -> dict:
    """Extrai campos do texto do PDF usando regex."""
    campos = {}

    # Número da nota: NF-2026-0000
    m = re.search(r"(NF-\d{4}-\d{4})", texto)
    campos["numero"] = m.group(1) if m else None

    # Documento: CNPJ (14 dígitos com ou sem máscara) ou NIF estrangeiro (9 dígitos)
    m = re.search(r"\b(\d{2}[\.\s]?\d{3}[\.\s]?\d{3}[\/\s]?\d{4}[-\s]?\d{2})\b", texto)
    if m:
        campos["documento"] = "".join(c for c in m.group(1) if c.isdigit())
    else:
        m = re.search(r"\b(\d{9})\b", texto)
        campos["documento"] = m.group(1) if m else None

    # Datas: dd/mm/aaaa ou aaaa-mm-dd
    datas = re.findall(r"\b(\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})\b", texto)
    from modules.lote import normalizar_data
    datas_norm = [normalizar_data(d) for d in datas if normalizar_data(d)]
    campos["emissao"] = datas_norm[0] if len(datas_norm) > 0 else None
    campos["vencimento"] = datas_norm[1] if len(datas_norm) > 1 else None

    # Valor: R$ 1.500,00 ou Total: 1500.00 ou Total: USD 1,200.00
    m = re.search(r"(?:VALOR TOTAL|Total)[:\s]+(?:(USD|EUR)\s+)?([\d,\.]+)", texto, re.IGNORECASE)
    if m:
        moeda_inline = m.group(1)
        valor_txt = m.group(2).strip()
        campos["_moeda_inline"] = moeda_inline
        campos["valor_original"] = valor_txt
    else:
        m = re.search(r"R\$\s*([\d\.,]+)", texto)
        campos["valor_original"] = m.group(1).strip() if m else None
        campos["_moeda_inline"] = None

    # E-mail
    m = re.search(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}", texto)
    campos["email_contato"] = m.group(0) if m else None

    return campos


def normalizar_valor_fatura(texto: str, moeda: str) -> Optional[float]:
    """Converte texto de valor para float considerando a moeda."""
    if not texto:
        return None
    t = texto.strip()
    if moeda == "BRL":
        # Formato R$ 1.500,00
        if "," in t:
            t = t.replace(".", "").replace(",", ".")
    else:
        # Formato USD/EUR: 1,200.00 (vírgula é milhar, ponto é decimal)
        t = t.replace(",", "")
    try:
        return float(t)
    except ValueError:
        return None


# ── Cotações assíncronas ────────────────────────────────────────────────────────

async def buscar_cotacao(session: aiohttp.ClientSession, moeda: str, timeout: float) -> tuple:
    url = f"http://localhost:8000/api/cotacao/{moeda}-BRL"
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
            resp.raise_for_status()
            data = await resp.json()
            bid = float(list(data.values())[0]["bid"])
            logger.info(f"Cotação {moeda}-BRL: {bid}")
            return moeda, bid
    except Exception as e:
        logger.error(f"Erro ao buscar cotação {moeda}: {e}")
        return moeda, 1.0


async def buscar_cotacoes(timeout: float) -> dict:
    inicio = time.time()
    async with aiohttp.ClientSession() as session:
        resultados = await asyncio.gather(
            buscar_cotacao(session, "USD", timeout),
            buscar_cotacao(session, "EUR", timeout),
        )
    fim = time.time()
    logger.info(f"Cotações buscadas em {fim - inicio:.2f}s")
    cotacoes = {"BRL": 1.0}
    for moeda, bid in resultados:
        cotacoes[moeda] = bid
    return cotacoes


# ── Carregamento de fornecedores ────────────────────────────────────────────────

def carregar_fornecedores_faturas() -> dict:
    try:
        df = pd.read_excel(CAMINHO_FORNECEDORES, dtype=str)
        resultado = {}
        for _, row in df.iterrows():
            doc = "".join(c for c in str(row.get("documento", "")) if c.isdigit())
            if doc:
                resultado[doc] = {
                    "razao_social": str(row.get("razao_social", "")),
                    "categoria": str(row.get("categoria", "")),
                    "moeda": str(row.get("moeda", "BRL")),
                }
        return resultado
    except Exception as e:
        logger.error(f"Erro ao carregar fornecedores: {e}")
        return {}


def formatar_documento(doc: str) -> str:
    """Formata CNPJ com máscara ou retorna 9 dígitos do NIF."""
    if len(doc) == 14:
        return f"{doc[:2]}.{doc[2:5]}.{doc[5:8]}/{doc[8:12]}-{doc[12:]}"
    return doc


# ── Processamento principal ─────────────────────────────────────────────────────

def cmd_faturas(cfg: dict) -> None:
    timeout = cfg.get("TIMEOUT_SEGUNDOS", 10.0)
    limite_alcada = cfg.get("LIMITE_ALCADA", 10000.0)

    fornecedores = carregar_fornecedores_faturas()
    cotacoes = asyncio.run(buscar_cotacoes(timeout))

    faturas = []
    pendencias = []

    arquivos = sorted([
        f for f in os.listdir(CAMINHO_FATURAS) if f.endswith(".pdf")
    ])

    for arquivo in arquivos:
        caminho = os.path.join(CAMINHO_FATURAS, arquivo)
        texto = ler_pdf(caminho)

        if texto is None or not texto.strip():
            pendencias.append({"arquivo": arquivo, "motivo": "ARQUIVO_ILEGIVEL"})
            logger.error(f"{arquivo}: ARQUIVO_ILEGIVEL")
            continue

        campos = extrair_campos(texto)

        # Verificar campos obrigatórios
        campos_obrigatorios = ["numero", "documento", "emissao", "vencimento", "valor_original", "email_contato"]
        campo_faltando = None
        for c in campos_obrigatorios:
            if not campos.get(c):
                campo_faltando = c
                break

        if campo_faltando:
            pendencias.append({"arquivo": arquivo, "motivo": f"CAMPO_AUSENTE:{campo_faltando}"})
            logger.error(f"{arquivo}: CAMPO_AUSENTE:{campo_faltando}")
            continue

        documento = campos["documento"]
        fornecedor = fornecedores.get(documento)

        if not fornecedor:
            pendencias.append({"arquivo": arquivo, "motivo": "FORNECEDOR_NAO_CADASTRADO"})
            logger.error(f"{arquivo}: FORNECEDOR_NAO_CADASTRADO")
            continue

        moeda = fornecedor.get("moeda", "BRL")
        moeda_inline = campos.get("_moeda_inline")
        if moeda_inline:
            moeda = moeda_inline

        valor_original = normalizar_valor_fatura(campos["valor_original"], moeda)
        cotacao = cotacoes.get(moeda, 1.0)
        valor_brl = round(valor_original * cotacao, 2) if valor_original else 0.0

        faturas.append({
            "arquivo": arquivo,
            "numero": campos["numero"],
            "documento": formatar_documento(documento),
            "razao_social": fornecedor["razao_social"],
            "categoria": fornecedor["categoria"],
            "emissao": campos["emissao"],
            "vencimento": campos["vencimento"],
            "moeda": moeda,
            "valor_original": valor_original,
            "cotacao": cotacao,
            "valor_brl": valor_brl,
            "email_contato": campos["email_contato"],
        })
        logger.info(f"{arquivo}: OK — {campos['numero']} valor_brl={valor_brl}")

    _gerar_excel(faturas, pendencias, limite_alcada)
    print(f"\nFaturas processadas: {len(faturas)} OK, {len(pendencias)} pendências.")


def _gerar_excel(faturas: list, pendencias: list, limite_alcada: float) -> None:
    caminho = os.path.join(os.path.dirname(__file__), "..", "saida", "relatorio_faturas.xlsx")
    os.makedirs(os.path.dirname(caminho), exist_ok=True)

    wb = Workbook()

    # Aba faturas
    ws_fat = wb.active
    ws_fat.title = "faturas"
    colunas_fat = ["arquivo", "numero", "documento", "razao_social", "categoria",
                   "emissao", "vencimento", "moeda", "valor_original", "cotacao", "valor_brl", "email_contato"]
    ws_fat.append(colunas_fat)
    for f in sorted(faturas, key=lambda x: x["numero"]):
        ws_fat.append([f[c] for c in colunas_fat])

    # Aba pendencias
    ws_pend = wb.create_sheet("pendencias")
    ws_pend.append(["arquivo", "motivo"])
    for p in sorted(pendencias, key=lambda x: x["arquivo"]):
        ws_pend.append([p["arquivo"], p["motivo"]])

    # Aba resumo_fornecedor
    ws_res = wb.create_sheet("resumo_fornecedor")
    ws_res.append(["razao_social", "qtd_faturas", "total_brl"])
    resumo = {}
    for f in faturas:
        rs = f["razao_social"]
        if rs not in resumo:
            resumo[rs] = {"qtd_faturas": 0, "total_brl": 0.0}
        resumo[rs]["qtd_faturas"] += 1
        resumo[rs]["total_brl"] += f["valor_brl"]
    for rs, dados in sorted(resumo.items(), key=lambda x: x[1]["total_brl"], reverse=True):
        ws_res.append([rs, dados["qtd_faturas"], round(dados["total_brl"], 2)])

    # Aba anomalias
    ws_anom = wb.create_sheet("anomalias")
    ws_anom.append(["arquivo", "tipo", "detalhe"])
    anomalias = []

    # NUMERO_DUPLICADO
    from collections import Counter
    contagem_num = Counter(f["numero"] for f in faturas)
    for f in faturas:
        if contagem_num[f["numero"]] > 1:
            anomalias.append({
                "arquivo": f["arquivo"],
                "tipo": "NUMERO_DUPLICADO",
                "detalhe": f"Número {f['numero']} aparece em {contagem_num[f['numero']]} arquivos",
            })

    # VENCIMENTO_ANTES_EMISSAO
    from datetime import datetime
    for f in faturas:
        try:
            emissao = datetime.strptime(f["emissao"], "%d/%m/%Y")
            vencimento = datetime.strptime(f["vencimento"], "%d/%m/%Y")
            if vencimento < emissao:
                anomalias.append({
                    "arquivo": f["arquivo"],
                    "tipo": "VENCIMENTO_ANTES_EMISSAO",
                    "detalhe": f"Vencimento {f['vencimento']} antes da emissão {f['emissao']}",
                })
        except Exception:
            pass

    # VALOR_ACIMA_ALCADA
    for f in faturas:
        if f["valor_brl"] > limite_alcada:
            anomalias.append({
                "arquivo": f["arquivo"],
                "tipo": "VALOR_ACIMA_ALCADA",
                "detalhe": f"valor_brl={f['valor_brl']:.2f} acima de {limite_alcada:.2f}",
            })

    for a in sorted(anomalias, key=lambda x: (x["arquivo"], x["tipo"])):
        ws_anom.append([a["arquivo"], a["tipo"], a["detalhe"]])

    wb.save(caminho)
    logger.info(f"Relatório salvo em {caminho}")
    print(f"Relatório salvo em saida/relatorio_faturas.xlsx")
