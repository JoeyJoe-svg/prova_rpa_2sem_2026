# RoboContaFacil - Documentação da Solução

**RA:** 6326075  
**Disciplina:** RPA  
**Semestre:** 2º/2026

---

## Arquitetura

```
robo/
├── main.py              # ponto de entrada, menu e comandos
├── config/
│   ├── __init__.py      # carrega e converte variáveis de ambiente
│   ├── logging_setup.py # configura logs rotativos
│   └── estado.py        # gerencia estado/idempotência
├── modules/
│   ├── lote.py          # processamento de lotes CSV
│   ├── faturas.py       # leitura de PDFs e relatório Excel
│   ├── catalogo.py      # raspagem do catálogo de preços
│   ├── portal.py        # automação do portal web (Selenium)
│   ├── erp.py           # lançamento via API REST
│   ├── email_sender.py  # envio de e-mail com resumo
│   └── desktop.py       # ERP desktop (PyAutoGUI)
├── saida/               # arquivos gerados pelo robô
├── docs/                # PDD e uso de IA
├── tests/               # testes automatizados
└── estado/              # estado da execução (não versionado)
```

### Fluxo do comando `tudo`

```
lote → catalogo → faturas → erp → portal → email
```

---

## Instalação

```bash
cd robo
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

---

## Configuração do `.env`

Copie `.env.example` para `.env` e preencha os valores:

```
PORTAL_USUARIO=robo.contas
PORTAL_SENHA=Rpa@2026
ERP_TOKEN=tk-contafacil-2026
SMTP_HOST=localhost
SMTP_PORTA=1025
SMTP_USA_TLS=false
EMAIL_REMETENTE=robo@contafacil.com
EMAIL_DESTINATARIO=gestor@contafacil.com
BOT_RA=6326075
LIMITE_ALCADA=10000.00
LIMITE_MARKETING=5000.00
MAX_RETRIES=3
TIMEOUT_SEGUNDOS=10.0
MODO_PRODUCAO=false
```

---

## Como executar

```bash
# Menu interativo
python main.py

# Comandos diretos
python main.py config
python main.py lote
python main.py faturas
python main.py catalogo
python main.py portal
python main.py erp
python main.py email
python main.py desktop
python main.py tudo
python main.py tudo --limpar-estado
```

**Antes de rodar**, inicie o servidor:
```bash
python sistema/servidor.py --reset
```

Para o ERP desktop, abra em outro terminal:
```bash
python sistema/erp_desktop.py
```

---

## Decisões e limitações

### Decisões técnicas

1. **Dicionários em vez de dataclasses:** optei por dicionários para os registros porque são mais simples de serializar para CSV/JSON. A alternativa seria dataclasses tipadas, que dariam mais segurança de tipo mas exigiriam mais código de conversão.

2. **asyncio para cotações:** as cotações de USD e EUR são buscadas em paralelo com `asyncio.gather`, reduzindo o tempo de ~2s para ~1s. A alternativa seria `threading`, que funcionaria mas é mais verbosa para I/O.

3. **queue.Queue com 2 workers para o ERP:** a fila garante que as faturas são processadas em paralelo sem condição de corrida nos resultados. A alternativa seria `ThreadPoolExecutor`, mas a fila dá mais controle sobre o encerramento dos workers.

4. **estado.json por etapa:** o estado salva apenas se a etapa inteira foi concluída. A alternativa seria salvar item por item (fatura por fatura), o que seria mais granular mas mais complexo de implementar.

5. **WebDriverWait em vez de time.sleep:** o Selenium usa `expected_conditions` para aguardar elementos, o que é mais robusto que sleeps fixos. Um sleep fixo quebraria em máquinas mais lentas.

### Limitações conhecidas

1. **ERP desktop frágil:** o PyAutoGUI depende da posição da janela na tela. Se o ERP estiver minimizado ou atrás de outra janela, o robô digita no lugar errado. A correção seria usar uma biblioteca de automação mais robusta como `pywinauto`, que interage com os elementos da janela diretamente.

2. **PDFs com layouts não mapeados:** o módulo de faturas usa regex para 3 layouts conhecidos. Se o professor testar com um quarto layout diferente, o robô vai marcar a fatura como `CAMPO_AUSENTE`. A correção seria usar um modelo de extração mais genérico ou machine learning para identificar campos.
