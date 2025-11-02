
# BotFin

Assistente financeiro automatizado para WhatsApp, com registro, consulta e agendamento de transações.

## Descrição
O BotFin é um assistente financeiro pessoal que utiliza FastAPI, SQLModel, OpenAI e integração com WhatsApp para registrar, consultar e notificar transações financeiras de forma automatizada.

## Estrutura do Projeto

- `adapters/` — Integrações externas (ex: WhatsApp, OpenAI)
- `api/` — Rotas e endpoints da API (FastAPI)
- `core/` — Processamento central e lógica principal
- `db/` — Conexão, modelos e operações de banco de dados
- `jobs/` — Agendamento de tarefas e automações
- `models/` — Modelos de dados
- `services/` — Lógica de negócio, relatórios, alertas, utilidades
- `uploads/` — Arquivos enviados
- `config.py` — Configurações globais do projeto
- `requirements.txt` — Dependências Python
- `.env` — Variáveis de ambiente (não versionar)
- `bot.db` — Banco de dados SQLite
- `ngrok.exe` — Túnel para webhook WhatsApp

## Como rodar o projeto

1. Instale as dependências:
	```bash
	pip install -r requirements.txt
	```

2. Configure o arquivo `.env` com suas credenciais (OpenAI, tokens, etc).

3. Execute o servidor FastAPI:
	```bash
	uvicorn api.main:app --reload
	```

4. (Opcional) Inicie o ngrok para expor o webhook:
	```bash
	ngrok http 8000
	```

## Observações
- O banco de dados será criado automaticamente na primeira execução.
- Não compartilhe seu arquivo `.env`.
- Para produção, ajuste as configurações de segurança e variáveis de ambiente.


