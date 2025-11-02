# services/alert_service.py
import logging
from db import crud
from adapters import whatsapp_adapter

def checkAndSendAlerts():
    try:
        agendamentos = crud.getPendingAlerts()
        
        if agendamentos:
            logging.warning(f"🚨 ENCONTRADOS {len(agendamentos)} AGENDAMENTO(S) PARA HOJE! 🚨")
            
            for ag in agendamentos:
                tipoEvento = "pagamento 💸" if ag.tipo == 'pagamento' else "recebimento 💰"
                valorFormatado = f"R$ {ag.valor:,.2f}".replace(",", "_TEMP").replace(".", ",").replace("_TEMP", ".")
                bancoFormatado = ag.banco.capitalize() if ag.banco else 'Não especificado'
                
                mensagem = (
                    f"🔔 *LEMBRETE DE AGENDAMENTO!* 🔔\n\n"
                    f"Olá! Só passando para lembrar do seu {tipoEvento} agendado para hoje:\n\n"
                    f"📝 *O Quê:* {ag.descricao}\n"
                    f"💰 *Valor:* {valorFormatado}\n"
                    f"🏦 *Banco:* {bancoFormatado}\n\n"
                    f"Por favor, verifique se o valor foi processado em sua conta! 👍"
                )
                
                whatsapp_adapter.sendMessage(ag.userId, mensagem)
                crud.markAlertAsSent(ag.id)
        
        else:
            logging.info("Nenhum agendamento para hoje.")
            
    except Exception as e:
        logging.error(f"Erro no job 'checkAndSendAlerts': {e}", exc_info=True)