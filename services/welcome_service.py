# services/welcome_service.py
import logging
from adapters import whatsapp_adapter

def getWelcomeMessageText(userName: str) -> str:
    """Gera a mensagem de boas-vindas formatada."""
    return (
        f"👋 Olá, {userName}! Seja bem-vindo(a) ao *BotFin*!\n\n"
        f"Sou seu assistente financeiro pessoal!\n\n"
        f"O que eu faço:\n"
        f"🧾 Registro Transações (texto, áudio, img, pdf)\n"
        f"📊 Gero Resumos e *Relatórios em PDF* 📈\n"
        f"🎯 Defino Limites de Gastos\n"
        f"✏️ Edito/Deleto Registros\n\n"
        f"Digite `comandos` para ver tudo! 😉"
    )

def getCommandsMessageText() -> str:
    """Gera a mensagem de lista de comandos."""
    return (
        f"Aqui está a lista de comandos que eu entendo:\n\n"
        f"*----- REGISTROS -----*\n\n"
        f"► *Registrar:*\n"
        f"Envie o que você fez (texto, áudio, imagem/PDF com legenda).\n"
        f"   - `gastei 150 no mercado`\n"
        f"   - (Foto da nota + legenda: `Gasto mercado`)\n\n"
        f"► *Cancelar Registro Pendente:*\n"
        f"   - `cancelar` (quando eu perguntar a categoria)\n\n"
        f"► *Deletar Registro Salvo:*\n"
        f"   - `deletar registro [ID]` (ex: `deletar registro A1B2C3D4`)\n\n"
        f"► *Editar Registro Salvo:*\n"
        f"   - `editar registro [ID] campo [NOME] para [VALOR]`\n"
        f"   - *Campos:* data, tipo, valor, descrição, banco, categoria\n"
        f"   - *Ex:* `editar registro A1B2C3D4 campo valor para 130`\n\n"

        f"*----- CATEGORIAS -----*\n\n"
        f"► *Criar:*\n"
        f"   - `criar categoria [NOME]`\n\n"
        f"► *Renomear:*\n"
        f"   - `mudar nome da categoria [ANTIGO] para [NOVO]`\n\n"
        f"► *Deletar:*\n"
        f"   - `deletar categoria [NOME]`\n\n"

        f"*----- LIMITES DE GASTOS -----*\n\n"
        f"► *Definir/Alterar:*\n"
        f"   - `definir limite diario [VALOR]`\n"
        f"   - `definir limite semanal [VALOR]`\n"
        f"   - `definir limite mensal [VALOR]`\n"
        f"   - `definir limite anual [VALOR]`\n\n"
        f"► *Ver Limites:*\n"
        f"   - `ver meus limites`\n\n"

        f"*----- CONSULTAS E RELATÓRIOS -----*\n\n"
        f"► *Resumos Rápidos (Texto):*\n"
        f"   - `resumo diario` / `resumo semanal` / `resumo mensal` / `resumo anual`\n"
        f"   - (Pode adicionar período: `resumo de 01/10 até 07/10`)\n\n"

        f"► *Relatórios (Texto):*\n"
        f"   - `gastos por categoria` (pode adicionar período)\n"
        f"   - `total recebido` (pode adicionar período)\n\n"
        
        f"► *Relatórios Visuais (PDF):*\n" 
        f"   - `pdf resumo diario`\n"
        f"   - `pdf resumo semanal`\n"
        f"   - `pdf resumo mensal`\n"
        f"   - `pdf resumo anual`\n"
        f"   - `pdf resumo de [DATA] até [DATA]`\n\n"

        f"► *Extrato por Período (Texto):*\n"
        f"   - `gastos de 10/10/2025 até 20/10/2025`\n\n"

        f"► *Consultas Específicas (Texto - Mês Atual):*\n"
        f"   - `quanto gastei com Comida/Bebida?`\n"
        f"   - `quanto gastei com ifood?`\n\n"

        f"*----- AJUDA -----*\n\n"
        f"   - `oi`, `ajuda`, `menu`, `comandos`"
    )

def sendWelcomeMessage(userId: str, userName: str):
    logging.info(f"Enviando BOAS-VINDAS para {userName} ({userId}).")
    firstName = userName.split()[0] if userName else "Usuário"
    message = getWelcomeMessageText(firstName)
    whatsapp_adapter.sendMessage(userId, message)
    logging.info(f"sendWelcomeMessage foi chamada.")

def sendCommandsMessage(userId: str):
    logging.info(f"Enviando lista de comandos para {userId}.")
    message = getCommandsMessageText()
    whatsapp_adapter.sendMessage(userId, message)