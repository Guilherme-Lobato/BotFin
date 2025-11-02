# core/processor.py
import logging
import os
import re
from typing import Optional # Adicionado para type hinting

from adapters import whatsapp_adapter, openai_adapter
from services import welcome_service, finance_service, user_service, report_service
from db import crud

def send_command_help(userId: str, attempted_command: str, correct_format: str, example: str):
    """Envia uma mensagem de ajuda padronizada para comandos mal formatados."""
    message = (
        f"🤔 Hmm, parece que você tentou usar o comando para *{attempted_command}*, mas o formato não está correto.\n\n"
        f"O formato certo é:\n`{correct_format}`\n\n"
        f"*Exemplo:*\n`{example}`"
    )
    whatsapp_adapter.sendMessage(userId, message)


def processMessage(data: dict):
    """Processa a mensagem recebida do webhook do WhatsApp e direciona para o serviço apropriado."""
    try:
        value = data.get('entry', [{}])[0].get('changes', [{}])[0].get('value', {})
        if not value or 'messages' not in value:
            logging.debug("Evento ignorado (não é mensagem de usuário).")
            return

        messageInfo = value['messages'][0]
        userId = messageInfo['from']
        userName = value.get('contacts', [{}])[0].get('profile', {}).get('name', 'Usuário')
        messageType = messageInfo['type']

        textToAnalyze: Optional[str] = None
        filePath: Optional[str] = None

        if messageType == 'text':
            textToAnalyze = messageInfo['text']['body']

        elif messageType in ['image', 'document', 'audio']:
            mediaData = messageInfo[messageType]
            mediaId = mediaData.get('id'); mimeType = mediaData.get('mime_type')
            caption = mediaData.get('caption')

            if mediaId and mimeType:
                mediaUrl = whatsapp_adapter.getMediaUrl(mediaId)
                if not mediaUrl:
                    logging.error(f"Não obteve URL da mídia {mediaId} ({messageType}).")
                    whatsapp_adapter.sendMessage(userId, f"❌ Ops! Não consegui buscar seu {messageType}. Tente enviar novamente."); return

                tempFilePath = whatsapp_adapter.downloadMedia(mediaUrl, userId, mimeType)
                if not tempFilePath:
                    logging.error(f"Falha ao baixar mídia {mediaId} ({messageType}).")
                    whatsapp_adapter.sendMessage(userId, f"❌ Ops! Tive um problema ao baixar seu {messageType}. Tente enviar novamente."); return

                if messageType == 'audio':
                    logging.info("Áudio recebido. 🎧 Transcrevendo...")
                    textToAnalyze = openai_adapter.transcribeAudio(tempFilePath)
                    try: os.remove(tempFilePath); logging.info(f"Áudio temporário removido: {tempFilePath}")
                    except Exception as e: logging.warning(f"Não removeu áudio temporário: {e}")
                    if not textToAnalyze:
                         logging.warning("Transcrição de áudio falhou.")
                         whatsapp_adapter.sendMessage(userId, "🤔 Hmm, não consegui entender o áudio."); return
                else: # Imagem ou Documento
                    filePath = tempFilePath; textToAnalyze = caption
                    if not textToAnalyze: logging.info(f"{messageType} sem legenda. Será analisado.")

            if not textToAnalyze and not filePath:
                 logging.warning(f"Erro no processamento de {messageType}: Sem legenda/path válido.")
                 whatsapp_adapter.sendMessage(userId, f"❌ Erro ao processar o {messageType}. Tente novamente."); return

        if textToAnalyze is None and filePath is None:
            if messageType in ['text', 'image', 'document', 'audio', 'interactive', 'button']:
                 logging.info("Mensagem sem conteúdo analisável.")
                 whatsapp_adapter.sendMessage(userId, "🤔 Não consegui processar. Tente texto, áudio ou img/PDF com legenda.")
            else:
                 logging.debug(f"Ignorando tipo de mensagem não relevante: {messageType}")
            return

        pendingTx = crud.getPendingTransaction(userId)
        if pendingTx:
            if messageType == 'text' and textToAnalyze:
                textCleanState = textToAnalyze.strip().lower()
                if textCleanState == "cancelar":
                    pendingTx.status = "cancelada"; crud.updateTransaction(pendingTx)
                    whatsapp_adapter.sendMessage(userId, "👍 Ok, registro cancelado."); return
                logging.info(f"Processando '{textToAnalyze}' como seleção de categoria para {userId}.")
                finance_service.handleCategorySelection(pendingTx, textToAnalyze, userId); return
            else:
                logging.info(f"Recebido {messageType} enquanto aguardava categoria. Re-perguntando."); finance_service._askForCategory(userId); return

        textClean = textToAnalyze.lower().strip() if textToAnalyze else ""

        if textClean in ["oi", "olá", "ajuda", "menu"]:
            logging.info(f"Comando: Ajuda/Boas vindas para {userId} ({userName})")
            welcome_service.sendWelcomeMessage(userId, userName); return
        if textClean == "comandos":
            logging.info(f"Comando: Listar comandos para {userId} ({userName})")
            welcome_service.sendCommandsMessage(userId); return
        if textClean in ["ver meus limites", "ver limites"]:
            logging.info(f"Comando: Ver Limites para {userId} ({userName})")
            user_service.handleGetLimits(userId); return

        if "criar categoria" in textClean:
            if re.match(r'^criar categoria\s+\S+(?:\s+\S+)*$', textClean, re.IGNORECASE):
                logging.info(f"Comando: Criar Categoria para {userId} ({userName})")
                finance_service.createNewCategory(userId, textToAnalyze); return
            else: send_command_help(userId, "criar categoria", "criar categoria [NOME]", "criar categoria Viagem"); return
        if "deletar categoria" in textClean:
            if re.match(r'^deletar categoria\s+\S+(?:\s+\S+)*$', textClean, re.IGNORECASE):
                logging.info(f"Comando: Deletar Categoria para {userId} ({userName})")
                finance_service.handleDeleteCategory(userId, textToAnalyze); return
            else: send_command_help(userId, "deletar categoria", "deletar categoria [NOME]", "deletar categoria Viagem"); return
        if "mudar nome da categoria" in textClean:
            if re.match(r'^mudar nome da categoria\s+\S+(?:\s+\S+)*\s+para\s+\S+(?:\s+\S+)*$', textClean, re.IGNORECASE):
                logging.info(f"Comando: Renomear Categoria para {userId} ({userName})")
                finance_service.handleRenameCategory(userId, textToAnalyze); return
            else: send_command_help(userId, "renomear categoria", "mudar nome da categoria [ANTIGO] para [NOVO]", "mudar nome da categoria Viagem para Férias"); return

        if "deletar registro" in textClean:
             if re.search(r'deletar registro\s+([A-F0-9]{8})', textClean, re.IGNORECASE):
                 logging.info(f"Comando: Deletar Registro para {userId} ({userName})")
                 finance_service.handleDeleteTransaction(userId, textToAnalyze); return
             else: send_command_help(userId, "deletar registro", "deletar registro [ID]", "deletar registro A1B2C3D4"); return
        if "alterar categoria registro" in textClean:
             if re.match(r'^alterar categoria registro\s+([A-F0-9]{8})\s+para\s+\S+(?:\s+\S+)*$', textClean, re.IGNORECASE):
                 logging.info(f"Comando: Alterar Categoria Registro para {userId} ({userName})")
                 finance_service.handleUpdateTransactionCategory(userId, textToAnalyze); return
             else: send_command_help(userId, "alterar categoria", "alterar categoria registro [ID] para [NOVA_CATEGORIA]", "alterar categoria registro A1B2C3D4 para Lazer"); return
        if "editar registro" in textClean:
             pattern = r'^editar registro\s+([A-F0-9]{8})\s+campo\s+(data|tipo|valor|descrição|descricao|banco|categoria)\s+para\s+(.*)$'
             if re.match(pattern, textClean, re.IGNORECASE | re.DOTALL):
                 logging.info(f"Comando: Editar Registro para {userId} ({userName})")
                 finance_service.handleUpdateTransactionField(userId, textToAnalyze); return
             else: send_command_help(userId, "editar registro", "editar registro [ID] campo [NOME] para [VALOR]", "editar registro A1B2C3D4 campo valor para 125.50"); return

        if "definir limite" in textClean or "alterar limite" in textClean:
            if re.match(r'^(definir|alterar)\s+limite\s+(diario|diária|semanal|mensal|anual)\s+(\d+(?:[.,]\d+)?)$', textClean, re.IGNORECASE):
                logging.info(f"Comando: Definir Limite para {userId} ({userName})")
                user_service.handleSetLimit(userId, textToAnalyze); return
            else: send_command_help(userId, "definir limite", "definir limite [TIPO] [VALOR]", "definir limite mensal 1500"); return

        if textClean.startswith("pdf resumo"):
            logging.info(f"Comando: Relatório PDF para {userId} ({userName}): {textToAnalyze}")
            startDate, endDate, periodName = finance_service._parse_dates_from_query(textClean) # Usa parse do finance
            if not startDate or not periodName or "Erro" in periodName:
                 startDate, endDate, periodName = finance_service._parse_dates_from_query("mensal")
                 if not startDate: whatsapp_adapter.sendMessage(userId, "❌ Erro ao determinar período para PDF."); return

            summary_caption = finance_service._generateSummaryMessage(userId, startDate, endDate, periodName)

            whatsapp_adapter.sendMessage(userId, f"Gerando seu relatório PDF para '{periodName}', aguarde... ⏳")
            pdf_path = report_service.generatePdfReport(userId, startDate, endDate, periodName, summary_caption)

            if pdf_path:
                safe_period_name = re.sub(r'[<>:"/\\|?*]', '_', periodName)
                pdf_filename = f"Resumo_BotFin_{safe_period_name}.pdf"
                whatsapp_adapter.sendDocument(userId, pdf_path, caption=summary_caption, filename=pdf_filename)
            else:
                whatsapp_adapter.sendMessage(userId, f"❌ Não consegui gerar o relatório PDF para '{periodName}'.")
            return

        queryKeywords = ["quanto", "qual", "quais", "o que", "mostre", "extrato", "balanço", "tenho", "resumo", "gastos de", "gastos por categoria", "total recebido"]
        isQuery = any(textClean.startswith(k) for k in queryKeywords) or \
                  '?' in textClean or \
                  (' de ' in textClean and ' até ' in textClean and ('/' in textClean or '-' in textClean))

        if isQuery and filePath is None:
            logging.info(f"Consulta/Relatório (Texto) para {userId} ({userName}): {textToAnalyze}")
            finance_service.handleQuery(userId, textToAnalyze); return

        logging.info(f"Intenção: Novo registro para {userId} ({userName}). T='{textToAnalyze}', F='{filePath}'")
        finance_service.handleRegistration(userId, textToAnalyze, filePath)

    except Exception as e:
        logging.error(f"ERRO CRÍTICO no processamento p/ {userId}: {e}", exc_info=True)
        try: whatsapp_adapter.sendMessage(userId, "🤯 Erro inesperado! A equipe foi notificada.")
        except: pass