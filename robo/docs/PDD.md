# PDD - Process Design Document
## ContaFacil BPO - Robô de Contas a Pagar

**RA:** 6326075  
**Data:** Dezembro/2026

---

## 1. Matriz de Viabilidade

| Etapa | Regras claras | Dados estruturados | Volume | Repetição | Estabilidade | Decisão |
|---|---|---|---|---|---|---|
| Lote de pagamentos | Sim | Sim (CSV) | Alto | Diário | Alta | Automatizar |
| Leitura de PDFs | Sim | Médio (3 layouts) | Médio | Semanal | Alta | Automatizar |
| Catálogo de preços | Sim | Sim (HTML) | Médio | Semanal | Alta | Automatizar |
| Portal web | Sim | Sim (HTML) | Médio | Diário | Alta | Automatizar |
| ERP desktop | Sim | Sim (campos fixos) | Médio | Diário | Alta | Automatizar |
| Lançamento ERP API | Sim | Sim (JSON) | Alto | Diário | Média | Automatizar |
| E-mail resumo | Sim | Sim | Baixo | Diário | Alta | Automatizar |

---

## 2. AS-IS (processo humano)

1. Analista abre os CSVs de lote no Excel
2. Verifica CNPJ e valor de cada linha manualmente
3. Classifica cada pagamento (aprovado, auditoria, rejeitado)
4. Acessa o portal web, faz login e lista as faturas pendentes
5. Para cada fatura, abre a página de aprovação, preenche o centro de custo e observação
6. Abre os PDFs das faturas, copia os dados para uma planilha
7. Busca cotação do dólar/euro manualmente
8. Acessa o ERP desktop, digita cada pagamento aprovado
9. Envia e-mail para o gestor com o resumo do dia

**Tempo médio humano:** 4-6 horas por dia

---

## 3. TO-BE (processo automatizado)

1. Robô lê os CSVs de lote, normaliza os dados e aplica as regras de negócio
2. Gera `lote_resultado.csv` com o status de cada pagamento
3. Raspa o catálogo de preços respeitando o robots.txt
4. Lê os PDFs das faturas com regex, busca cotações em paralelo
5. Gera relatório Excel com 4 abas
6. Lança as faturas na API do ERP com fila e retry
7. Acessa o portal com Selenium, extrai e aprova as faturas dentro do limite
8. Lança pagamentos aprovados no ERP desktop via PyAutoGUI
9. Envia e-mail com resumo e relatório em anexo

**Tempo do robô:** 5-10 minutos

---

## 4. Regras de negócio e exceções

| Situação | Decisão do robô |
|---|---|
| Valor inválido ou zero | ERRO_CRITICO, interrompe o lote |
| CNPJ inválido | REJEITADO_CADASTRO, pula a linha |
| Valor acima de R$ 10.000 | AUDITORIA, devolve para humano |
| Marketing acima de R$ 5.000 | AUDITORIA, devolve para humano |
| Fatura acima do limite no portal | AGUARDANDO_HUMANO |
| PDF ilegível | ARQUIVO_ILEGIVEL, registra pendência |
| Fornecedor não cadastrado | FORNECEDOR_NAO_CADASTRADO |
| ERP retorna 503 | Retry com backoff exponencial |

---

## 5. Sistemas, credenciais e entradas/saídas

| Sistema | Credenciais | Entrada | Saída |
|---|---|---|---|
| Portal web | PORTAL_USUARIO, PORTAL_SENHA | Faturas pendentes | portal_pendencias.csv, portal_aprovacoes.csv |
| API ERP | ERP_TOKEN | relatorio_faturas.xlsx | lancamentos_erp.csv |
| API Cotação | Nenhuma | Moeda (USD/EUR) | Valor do bid |
| ERP Desktop | Nenhuma | lote_resultado.csv | erp_desktop.csv |
| SMTP | SMTP_USUARIO, SMTP_SENHA | Resumo da execução | E-mail enviado |

---

## 6. Controles e riscos

### Limite de alçada
O limite de alçada (`LIMITE_ALCADA`) é definido via variável de ambiente pelo gestor da empresa. O robô nunca aprova valores acima desse limite sozinho.

### Segregação de funções
O robô que lança também aprova, o que representa um risco de controle interno. Em produção, recomenda-se separar os papéis: um robô lança e outro, com credenciais diferentes e aprovação humana intermediária, aprova.

### Duplicidade entre execuções
O estado é salvo em `estado/estado.json` a cada etapa concluída. Em uma segunda execução, etapas já concluídas são puladas. A API do ERP retorna 409 para lançamentos duplicados, que o robô trata como sucesso sem reenvio.

### Interrupção no meio
Se o robô for interrompido (Ctrl+C, queda de rede), o `estado.json` preserva o progresso. Na próxima execução, o robô continua do ponto onde parou.

### Divergência entre estado e sistema
Se o `estado.json` marcar uma etapa como concluída mas o sistema não tiver o registro (por exemplo, o banco foi restaurado), o robô vai pular a etapa e o dado ficará ausente. A solução é rodar `python main.py tudo --limpar-estado` para forçar uma execução completa.
