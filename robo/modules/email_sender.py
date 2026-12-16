import csv
import logging
import os
import smtplib
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

logger = logging.getLogger(__name__)

CAMINHO_SAIDA = os.path.join(os.path.dirname(__file__), "..", "saida")


def contar_csv(caminho: str, coluna: str) -> dict:
    """Conta ocorrências de cada valor numa coluna de um CSV."""
    contagem = {}
    try:
        with open(caminho, encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                val = row.get(coluna, "")
                contagem[val] = contagem.get(val, 0) + 1
    except Exception:
        pass
    return contagem


def cmd_email(cfg: dict) -> None:
    """Monta e envia o e-mail de resumo com o relatório em anexo."""
    remetente = cfg.get("EMAIL_REMETENTE", "")
    destinatario = cfg.get("EMAIL_DESTINATARIO", "")
    smtp_host = cfg.get("SMTP_HOST", "localhost")
    smtp_porta = cfg.get("SMTP_PORTA", 1025)
    smtp_tls = cfg.get("SMTP_USA_TLS", False)
    smtp_usuario = cfg.get("SMTP_USUARIO", "")
    smtp_senha = cfg.get("SMTP_SENHA", "")

    # Coleta dados para o resumo
    lote_status = contar_csv(os.path.join(CAMINHO_SAIDA, "lote_resultado.csv"), "status")
    erp_status = contar_csv(os.path.join(CAMINHO_SAIDA, "lancamentos_erp.csv"), "status")
    portal_status = contar_csv(os.path.join(CAMINHO_SAIDA, "portal_aprovacoes.csv"), "status")

    # Conta faturas e pendências do Excel
    try:
        import pandas as pd
        xl = pd.ExcelFile(os.path.join(CAMINHO_SAIDA, "relatorio_faturas.xlsx"))
        qtd_faturas = len(pd.read_excel(xl, sheet_name="faturas"))
        qtd_pendencias = len(pd.read_excel(xl, sheet_name="pendencias"))
        qtd_anomalias = len(pd.read_excel(xl, sheet_name="anomalias"))
    except Exception:
        qtd_faturas = qtd_pendencias = qtd_anomalias = 0

    # Conta produtos do catálogo
    try:
        with open(os.path.join(CAMINHO_SAIDA, "catalogo.csv"), encoding="utf-8") as f:
            qtd_produtos = sum(1 for _ in f) - 1
    except Exception:
        qtd_produtos = 0

    # Monta o corpo do e-mail
    corpo = f"""
Olá,

Segue o resumo da execução do RoboContaFacil:

=== LOTES DE PAGAMENTO ===
"""
    for status, qtd in sorted(lote_status.items()):
        corpo += f"  {status}: {qtd}\n"

    corpo += f"""
=== FATURAS (PDF) ===
  Faturas processadas: {qtd_faturas}
  Pendências: {qtd_pendencias}
  Anomalias: {qtd_anomalias}

=== LANÇAMENTOS ERP ===
"""
    for status, qtd in sorted(erp_status.items()):
        corpo += f"  {status}: {qtd}\n"

    corpo += f"""
=== PORTAL DE APROVAÇÕES ===
"""
    for status, qtd in sorted(portal_status.items()):
        corpo += f"  {status}: {qtd}\n"

    corpo += f"""
=== CATÁLOGO DE PREÇOS ===
  Produtos catalogados: {qtd_produtos}

Relatório completo em anexo.

Atenciosamente,
RoboContaFacil
"""

    # Monta o e-mail
    msg = MIMEMultipart()
    msg["From"] = remetente
    msg["To"] = destinatario
    msg["Subject"] = "[RPA ContaFacil] Resumo da execucao"
    msg.attach(MIMEText(corpo, "plain", "utf-8"))

    # Anexa o Excel
    caminho_excel = os.path.join(CAMINHO_SAIDA, "relatorio_faturas.xlsx")
    try:
        with open(caminho_excel, "rb") as f:
            anexo = MIMEApplication(f.read(), Name="relatorio_faturas.xlsx")
            anexo["Content-Disposition"] = 'attachment; filename="relatorio_faturas.xlsx"'
            msg.attach(anexo)
    except Exception as e:
        logger.warning(f"Não foi possível anexar o relatório: {e}")

    # Envia
    try:
        with smtplib.SMTP(smtp_host, smtp_porta) as servidor:
            if smtp_tls:
                servidor.starttls()
            if smtp_usuario and smtp_senha:
                servidor.login(smtp_usuario, smtp_senha)
            servidor.sendmail(remetente, destinatario, msg.as_string())
        logger.info("E-mail enviado com sucesso.")
        print(f"\nE-mail enviado para {destinatario}!")
    except Exception as e:
        logger.error(f"Erro ao enviar e-mail: {e}")
        print(f"Erro ao enviar e-mail: {e}")
