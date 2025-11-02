# services/user_service.py
import logging
import re
from db import crud
from adapters import whatsapp_adapter

def handleSetLimit(userId: str, messageText: str):
    """Define ou altera um limite de gasto (diario, mensal, anual)."""
    
    # 1. Descobre o tipo de limite
    textClean = messageText.lower()
    limitType = None
    if "diario" in textClean or "diária" in textClean:
        limitType = "diario"
    elif "semanal" in textClean:
        limitType = "semanal"
    elif "mensal" in textClean:
        limitType = "mensal"
    elif "anual" in textClean:
        limitType = "anual"
    
    if not limitType:
        whatsapp_adapter.sendMessage(userId, "🤔 Não entendi o tipo de limite. Tente `definir limite diario 100` ou `definir limite mensal 1500`.")
        return

    # 2. Descobre o valor
    match = re.search(r'(\d+[.,]?\d*)', messageText)
    if not match:
        whatsapp_adapter.sendMessage(userId, f"🤔 Não entendi o valor. Tente assim:\n\n`definir limite {limitType} 100.50`")
        return
    
    try:
        limitValue = float(match.group(1).replace(',', '.'))
        if limitValue <= 0:
            raise ValueError("Limite deve ser positivo")
        
        crud.setSpendingLimit(userId, limitType, limitValue)
        
        # Formata o valor para a mensagem
        limitFormatted = f"R$ {limitValue:,.2f}".replace(",", "_TEMP").replace(".", ",").replace("_TEMP", ".")
        
        mensagem = (
            f"✅ Limite salvo!\n\n"
            f"Seu novo *limite de gastos {limitType}* é *{limitFormatted}*.\n\n"
            f"Eu vou te avisar assim que um novo gasto fizer você ultrapassar esse valor!  watchful_eye" # Usei outro emoji aqui
        )
        whatsapp_adapter.sendMessage(userId, mensagem)
        
    except Exception as e:
        logging.error(f"Erro ao definir limite: {e}")
        whatsapp_adapter.sendMessage(userId, f"❌ Ops! Tive um erro ao salvar seu limite. Verifique se o valor é um número válido (ex: 150 ou 150,50).")

def handleGetLimits(userId: str):
    """Mostra os limites de gasto atuais."""
    limits = crud.getSpendingLimits(userId)
    
    def format_limit(value):
        if value is not None and value > 0:
            return f"R$ {value:,.2f}".replace(",", "_TEMP").replace(".", ",").replace("_TEMP", ".")
        return "*Não definido*" 

    if limits:
        daily = format_limit(limits.dailySpendingLimit)
        weekly = format_limit(limits.weeklySpendingLimit)
        monthly = format_limit(limits.monthlySpendingLimit)
        annual = format_limit(limits.annualSpendingLimit)
        
        mensagem = (
            f"🎯 *Seus Limites Atuais:*\n\n"
            f"∙ *Diário:* {daily}\n"
            f"∙ *Semanal:* {weekly}\n"
            f"∙ *Mensal:* {monthly}\n"
            f"∙ *Anual:* {annual}\n\n"
            f"Para alterar, mande:\n`definir limite diario 100`\n`definir limite mensal 1500`\n`definir limite anual 10000`" 
        )
        whatsapp_adapter.sendMessage(userId, mensagem)
    else:
        whatsapp_adapter.sendMessage(userId, "Você ainda não definiu nenhum limite de gastos. 🤷‍♂️\n\nPara definir um, mande por exemplo:\n`definir limite diario 150`")