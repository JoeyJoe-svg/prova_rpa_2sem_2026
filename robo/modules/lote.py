import csv
import logging
import os
from datetime import datetime
from typing import Optional

import pandas as pd

logger = logging.getLogger(__name__)

CAMINHO_LOTES = os.path.join(os.path.dirname(__file__), "..", "..", "dados", "lotes")
CAMINHO_FORNECEDORES = os.path.join(os.path.dirname(__file__), "..", "..", "dados", "fornecedores.xlsx")


# ── Normalização ────────────────────────────────────────────────────────────────

def normalizar_valor(texto: str) -> Optional[float]:
    """Converte texto de valor monetário para float. Retorna None se inválido."""
    if not texto or not texto.strip():
        return None
    t = texto.strip().replace("R$", "").strip()
    if "," in t:
        # ponto é milhar, vírgula é decimal
        t = t.replace(".", "").replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def normalizar_data(texto: str) -> Optional[str]:
    """Converte data para dd/mm/aaaa. Retorna None se inválido."""
    texto = texto.strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(texto, fmt).strftime("%d/%m/%Y")
        except ValueError:
            continue
    return None


def formatar_cnpj(digitos: str) -> str:
    """Formata 14 dígitos como 00.000.000/0000-00."""
    return f"{digitos[:2]}.{digitos[2:5]}.{digitos[5:8]}/{digitos[8:12]}-{digitos[12:]}"


def validar_cnpj(texto: str) -> Optional[str]:
    """
    Valida CNPJ e retorna os 14 dígitos limpos se válido, ou None se inválido.
    """
    digitos = "".join(c for c in texto if c.isdigit())
    if len(digitos) != 14:
        return None
    if len(set(digitos)) == 1:
        return None

    def calcular_digito(d: str, pesos: list) -> int:
        soma = sum(int(d[i]) * pesos[i] for i in range(len(pesos)))
        resto = soma % 11
        return 0 if resto < 2 else 11 - resto

    pesos1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    pesos2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]

    d1 = calcular_digito(digitos, pesos1)
    d2 = calcular_digito(digitos, pesos2)

    if int(digitos[12]) == d1 and int(digitos[13]) == d2:
        return digitos
    return None


# ── Carregamento de fornecedores ────────────────────────────────────────────────

def carregar_fornecedores() -> dict:
    """Lê fornecedores.xlsx e retorna dicionário {cnpj_14_digitos: {categoria, ...}}."""
    try:
        df = pd.read_excel(CAMINHO_FORNECEDORES, dtype=str)
        resultado = {}
        for _, row in df.iterrows():
            cnpj_limpo = "".join(c for c in str(row.get("documento", "")) if c.isdigit())
            if len(cnpj_limpo) == 14:
                resultado[cnpj_limpo] = {
                    "razao_social": str(row.get("razao_social", "")),
                    "categoria": str(row.get("categoria", "")),
                    "moeda": str(row.get("moeda", "BRL")),
                }
        return resultado
    except Exception as e:
        logger.error(f"Erro ao carregar fornecedores: {e}")
        return {}


# ── Processamento de lote ───────────────────────────────────────────────────────

def processar_lote(caminho_csv: str, fornecedores: dict, limite_alcada: float, limite_marketing: float) -> list:
    """
    Lê um arquivo CSV de lote e aplica as regras de negócio.
    Retorna lista de dicionários com o resultado de cada linha.
    """
    nome_lote = os.path.splitext(os.path.basename(caminho_csv))[0]
    resultados = []
    erro_critico = False

    try:
        with open(caminho_csv, encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f, delimiter=";")
            linhas = list(reader)
    except Exception as e:
        logger.error(f"Erro ao abrir {caminho_csv}: {e}")
        return []
    finally:
        logger.info(f"Tentativa de leitura do lote {nome_lote} concluída.")

    for linha in linhas:
        id_pag = linha.get("id_pagamento", "").strip()

        if erro_critico:
            logger.info(f"{id_pag}: NAO_PROCESSADO (lote com erro crítico anterior)")
            resultados.append({
                "lote": nome_lote,
                "id_pagamento": id_pag,
                "cnpj": "",
                "valor": "",
                "vencimento": "",
                "status": "NAO_PROCESSADO",
            })
            continue

        # Normaliza campos
        valor = normalizar_valor(linha.get("valor", ""))
        cnpj_raw = linha.get("cnpj_fornecedor", "").strip()
        venc_raw = linha.get("vencimento", "").strip()
        vencimento = normalizar_data(venc_raw)

        # Regra 1: valor inválido ou <= 0
        if valor is None or valor <= 0:
            logger.error(f"{id_pag}: ERRO_CRITICO — valor inválido '{linha.get('valor', '')}'")
            resultados.append({
                "lote": nome_lote,
                "id_pagamento": id_pag,
                "cnpj": "",
                "valor": "",
                "vencimento": "",
                "status": "ERRO_CRITICO",
            })
            erro_critico = True
            break

        # Regra 2: CNPJ inválido
        cnpj_valido = validar_cnpj(cnpj_raw)
        if cnpj_valido is None:
            logger.warning(f"{id_pag}: REJEITADO_CADASTRO — CNPJ inválido '{cnpj_raw}'")
            resultados.append({
                "lote": nome_lote,
                "id_pagamento": id_pag,
                "cnpj": cnpj_raw,  # valor original, só sem espaços das pontas
                "valor": f"{valor:.2f}",
                "vencimento": vencimento or venc_raw,
                "status": "REJEITADO_CADASTRO",
            })
            continue

        cnpj_formatado = formatar_cnpj(cnpj_valido)

        # Regra 3: valor acima da alçada
        if valor > limite_alcada:
            logger.warning(f"{id_pag}: AUDITORIA — valor {valor:.2f} acima do limite {limite_alcada:.2f}")
            resultados.append({
                "lote": nome_lote,
                "id_pagamento": id_pag,
                "cnpj": cnpj_formatado,
                "valor": f"{valor:.2f}",
                "vencimento": vencimento or venc_raw,
                "status": "AUDITORIA",
            })
            continue

        # Regra 4: categoria Marketing acima do limite_marketing
        fornecedor = fornecedores.get(cnpj_valido)
        if fornecedor and fornecedor.get("categoria", "").strip().lower() == "marketing":
            if valor > limite_marketing:
                logger.warning(f"{id_pag}: AUDITORIA — Marketing valor {valor:.2f} acima de {limite_marketing:.2f}")
                resultados.append({
                    "lote": nome_lote,
                    "id_pagamento": id_pag,
                    "cnpj": cnpj_formatado,
                    "valor": f"{valor:.2f}",
                    "vencimento": vencimento or venc_raw,
                    "status": "AUDITORIA",
                })
                continue

        # Regra 5: aprovado
        logger.info(f"{id_pag}: APROVADO")
        resultados.append({
            "lote": nome_lote,
            "id_pagamento": id_pag,
            "cnpj": cnpj_formatado,
            "valor": f"{valor:.2f}",
            "vencimento": vencimento or venc_raw,
            "status": "APROVADO",
        })

    # Preenche NAO_PROCESSADO para linhas restantes após break
    ids_processados = {r["id_pagamento"] for r in resultados}
    for linha in linhas:
        id_pag = linha.get("id_pagamento", "").strip()
        if id_pag not in ids_processados:
            resultados.append({
                "lote": nome_lote,
                "id_pagamento": id_pag,
                "cnpj": "",
                "valor": "",
                "vencimento": "",
                "status": "NAO_PROCESSADO",
            })

    return resultados


# ── Comando principal ───────────────────────────────────────────────────────────

def cmd_lote(cfg: dict) -> None:
    """Processa todos os lotes e gera lote_resultado.csv."""
    limite_alcada = cfg.get("LIMITE_ALCADA", 10000.0)
    limite_marketing = cfg.get("LIMITE_MARKETING", 5000.0)

    fornecedores = carregar_fornecedores()
    todos_resultados = []

    arquivos = sorted([
        os.path.join(CAMINHO_LOTES, f)
        for f in os.listdir(CAMINHO_LOTES)
        if f.endswith(".csv")
    ])

    for caminho in arquivos:
        logger.info(f"Processando {caminho}...")
        resultados = processar_lote(caminho, fornecedores, limite_alcada, limite_marketing)
        todos_resultados.extend(resultados)

    # Salva o CSV de saída
    caminho_saida = os.path.join(os.path.dirname(__file__), "..", "saida", "lote_resultado.csv")
    os.makedirs(os.path.dirname(caminho_saida), exist_ok=True)

    with open(caminho_saida, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["lote", "id_pagamento", "cnpj", "valor", "vencimento", "status"])
        writer.writeheader()
        writer.writerows(todos_resultados)

    print(f"\nLote processado! {len(todos_resultados)} registros salvos em saida/lote_resultado.csv")

    # Resumo
    from collections import Counter
    contagem = Counter(r["status"] for r in todos_resultados)
    for status, qtd in contagem.items():
        print(f"  {status}: {qtd}")
