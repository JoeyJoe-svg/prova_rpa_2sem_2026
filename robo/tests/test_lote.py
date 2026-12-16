import pytest
from modules.lote import normalizar_valor, normalizar_data, validar_cnpj, processar_lote


# ── Testes de normalizar_valor ──────────────────────────────────────────────────

def test_valor_ponto_milhar_virgula_decimal():
    assert normalizar_valor("1.250,00") == 1250.0

def test_valor_com_rs():
    assert normalizar_valor("R$ 12.500,00") == 12500.0

def test_valor_ponto_decimal():
    assert normalizar_valor("830.40") == 830.4

def test_valor_so_virgula():
    assert normalizar_valor("450,9") == 450.9

def test_valor_com_espacos():
    assert normalizar_valor("  7.000,00 ") == 7000.0

def test_valor_vazio():
    assert normalizar_valor("") is None

def test_valor_texto():
    assert normalizar_valor("abc") is None

def test_valor_zero():
    assert normalizar_valor("0,00") == 0.0

def test_valor_negativo():
    assert normalizar_valor("-50,00") == -50.0


# ── Testes de normalizar_data ───────────────────────────────────────────────────

def test_data_formato_br():
    assert normalizar_data("05/12/2026") == "05/12/2026"

def test_data_formato_iso():
    assert normalizar_data("2026-12-05") == "05/12/2026"

def test_data_invalida():
    assert normalizar_data("32/13/2026") is None

def test_data_vazia():
    assert normalizar_data("") is None


# ── Testes de validar_cnpj ──────────────────────────────────────────────────────

def test_cnpj_valido_com_mascara():
    assert validar_cnpj("11.222.333/0001-81") == "11222333000181"

def test_cnpj_valido_sem_mascara():
    assert validar_cnpj("11222333000181") == "11222333000181"

def test_cnpj_digito_errado():
    assert validar_cnpj("11.222.333/0001-00") is None

def test_cnpj_tamanho_errado():
    assert validar_cnpj("12.345.678/0001") is None

def test_cnpj_todos_iguais():
    assert validar_cnpj("00000000000000") is None

def test_cnpj_outro_valido():
    assert validar_cnpj("88.999.000/0001-98") == "88999000000198"


# ── Testes de regras do lote ────────────────────────────────────────────────────

FORNECEDORES_TESTE = {
    "11222333000181": {"razao_social": "Fornecedor A", "categoria": "Tecnologia", "moeda": "BRL"},
    "55666777000181": {"razao_social": "Fornecedor B", "categoria": "Marketing", "moeda": "BRL"},
}


def test_status_aprovado(tmp_path):
    csv = tmp_path / "lote_teste.csv"
    csv.write_text("id_pagamento;cnpj_fornecedor;valor;vencimento\nPG-001;11.222.333/0001-81;500,00;01/12/2026\n", encoding="utf-8")
    resultado = processar_lote(str(csv), FORNECEDORES_TESTE, 10000.0, 5000.0)
    assert resultado[0]["status"] == "APROVADO"


def test_status_auditoria_alcada(tmp_path):
    csv = tmp_path / "lote_teste.csv"
    csv.write_text("id_pagamento;cnpj_fornecedor;valor;vencimento\nPG-001;11.222.333/0001-81;15000,00;01/12/2026\n", encoding="utf-8")
    resultado = processar_lote(str(csv), FORNECEDORES_TESTE, 10000.0, 5000.0)
    assert resultado[0]["status"] == "AUDITORIA"


def test_status_auditoria_marketing(tmp_path):
    csv = tmp_path / "lote_teste.csv"
    csv.write_text("id_pagamento;cnpj_fornecedor;valor;vencimento\nPG-001;55.666.777/0001-81;6000,00;01/12/2026\n", encoding="utf-8")
    resultado = processar_lote(str(csv), FORNECEDORES_TESTE, 10000.0, 5000.0)
    assert resultado[0]["status"] == "AUDITORIA"


def test_status_marketing_abaixo_limite(tmp_path):
    csv = tmp_path / "lote_teste.csv"
    csv.write_text("id_pagamento;cnpj_fornecedor;valor;vencimento\nPG-001;55.666.777/0001-81;4000,00;01/12/2026\n", encoding="utf-8")
    resultado = processar_lote(str(csv), FORNECEDORES_TESTE, 10000.0, 5000.0)
    assert resultado[0]["status"] == "APROVADO"


def test_status_rejeitado_cnpj(tmp_path):
    csv = tmp_path / "lote_teste.csv"
    csv.write_text("id_pagamento;cnpj_fornecedor;valor;vencimento\nPG-001;11.222.333/0001-00;500,00;01/12/2026\n", encoding="utf-8")
    resultado = processar_lote(str(csv), FORNECEDORES_TESTE, 10000.0, 5000.0)
    assert resultado[0]["status"] == "REJEITADO_CADASTRO"


def test_erro_critico_para_lote(tmp_path):
    csv = tmp_path / "lote_teste.csv"
    csv.write_text(
        "id_pagamento;cnpj_fornecedor;valor;vencimento\n"
        "PG-001;11.222.333/0001-81;abc;01/12/2026\n"
        "PG-002;11.222.333/0001-81;500,00;01/12/2026\n",
        encoding="utf-8"
    )
    resultado = processar_lote(str(csv), FORNECEDORES_TESTE, 10000.0, 5000.0)
    assert resultado[0]["status"] == "ERRO_CRITICO"
    assert resultado[1]["status"] == "NAO_PROCESSADO"


def test_limite_alcada_customizado(tmp_path):
    csv = tmp_path / "lote_teste.csv"
    csv.write_text("id_pagamento;cnpj_fornecedor;valor;vencimento\nPG-001;11.222.333/0001-81;3000,00;01/12/2026\n", encoding="utf-8")
    # com limite de 2000, deve virar AUDITORIA
    resultado = processar_lote(str(csv), FORNECEDORES_TESTE, 2000.0, 5000.0)
    assert resultado[0]["status"] == "AUDITORIA"
