# BotFin

Assistente financeiro automatizado para WhatsApp, com registro, consulta e agendamento de transações.

## Descrição
O BotFin é um assistente financeiro pessoal que utiliza FastAPI, SQLModel, OpenAI e integração com WhatsApp para registrar, consultar e notificar transações financeiras de forma automatizada.

## Estrutura do Projeto
- `app/` — Código principal da aplicação
- `app/database/` — Modelos e conexão com banco de dados
- `app/services/`, `app/utils/`, `app/schemas/`, `app/api/` — Organização para lógica, utilitários, schemas e rotas
- `uploads/` — Arquivos enviados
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
uvicorn app.main:app --reload
```

4. (Opcional) Inicie o ngrok para expor o webhook:
```bash
ngrok http 8000
```

## Observações
- O banco de dados será criado automaticamente na primeira execução.
- Não compartilhe seu arquivo `.env`.
- Para produção, ajuste as configurações de segurança e variáveis de ambiente.

---

Desenvolvido com ❤️ para automação financeira.

# Documentação do projeto BotFin

Este projeto está organizado para facilitar a escalabilidade e manutenção.

## Estrutura de Pastas

- `app/`: Código principal da aplicação
- `app/database/`: Modelos e conexão com banco de dados
- `app/services/`: Lógica de negócio
- `app/utils/`: Funções utilitárias
- `app/schemas/`: Schemas de dados
- `app/api/`: Rotas e endpoints
- `tests/`: Testes automatizados
- `uploads/`: Arquivos enviados

Siga os padrões de boas práticas para nomes, comentários e organização.
