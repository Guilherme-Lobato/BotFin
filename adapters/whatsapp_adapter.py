# adapters/whatsapp_adapter.py
import requests
import logging
import datetime
import re
import os
import config
from typing import Optional # Para tipagem

def sendMessage(recipientId: str, text: str):
    """Envia uma mensagem de texto simples."""
    headers = {"Authorization": f"Bearer {config.metaAccessToken}", "Content-Type": "application/json"}
    data = {"messaging_product": "whatsapp", "to": recipientId, "type": "text", "text": {"body": text}}
    try:
        logging.info(f"Enviando mensagem para {recipientId}...")
        response = requests.post(config.apiWhatsapp, headers=headers, json=data)
        response_data = response.json()
        logging.info(f"Resposta da Meta (sendMessage): {response_data}")
        # Verifica se há erro na resposta da Meta
        if response.status_code >= 400 or 'error' in response_data:
             error_info = response_data.get('error', {})
             logging.error(f"Falha ao enviar mensagem: Status={response.status_code}, "
                           f"Code={error_info.get('code')}, Message={error_info.get('message')}")
        else:
             logging.info(f"Mensagem enviada com sucesso para {recipientId}.")
    except requests.exceptions.RequestException as e:
        logging.error(f"Erro de conexão ao enviar mensagem: {e}")
    except Exception as e:
        logging.error(f"Erro inesperado em sendMessage: {e}", exc_info=True)

def getMediaUrl(mediaId: str) -> Optional[str]:
    """Obtém a URL temporária para baixar uma mídia."""
    url = f"https://graph.facebook.com/{config.apiVersion}/{mediaId}/"
    headers = {"Authorization": f"Bearer {config.metaAccessToken}"}
    try:
        response = requests.get(url, headers=headers, timeout=15) # Timeout um pouco maior
        response.raise_for_status()
        media_info = response.json()
        logging.info(f"Informações da mídia {mediaId}: {media_info}")
        return media_info.get("url")
    except requests.exceptions.RequestException as e:
        logging.error(f"Erro ao obter URL da mídia {mediaId}: {e}")
        return None
    except Exception as e:
        logging.error(f"Erro inesperado em getMediaUrl: {e}", exc_info=True)
        return None

def downloadMedia(mediaUrl: str, senderId: str, mimeType: str) -> Optional[str]:
    """Baixa a mídia da URL fornecida e salva localmente."""
    headers = {"Authorization": f"Bearer {config.metaAccessToken}"}
    try:
        logging.info(f"Baixando mídia da URL para {senderId}...")
        response = requests.get(mediaUrl, headers=headers, timeout=45) # Timeout maior para download
        response.raise_for_status()

        # Determina a extensão segura do arquivo
        extensao = mimetypes.guess_extension(mimeType) or mimetypes.guess_extension(mimeType.split(';')[0]) # Tenta adivinhar extensão
        if not extensao or extensao == '.bin': # Fallback
             ext_part = mimeType.split('/')[-1].lower()
             if 'ogg' in ext_part: extensao = '.ogg'
             elif 'pdf' in ext_part: extensao = '.pdf'
             elif 'jpeg' in ext_part: extensao = '.jpg'
             elif 'png' in ext_part: extensao = '.png'
             else: extensao = ".dat" # Último recurso

        # Cria a pasta de uploads se não existir
        os.makedirs(config.uploadsFolder, exist_ok=True)

        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f") # Adiciona microsegundos
        # Usa um nome genérico + timestamp + extensão segura
        nomeArquivo = f"media_{senderId}_{timestamp}{extensao}"
        caminhoCompleto = os.path.join(config.uploadsFolder, nomeArquivo)

        with open(caminhoCompleto, 'wb') as f:
            f.write(response.content)
        logging.info(f"Mídia salva em: {caminhoCompleto}")
        return caminhoCompleto
    except requests.exceptions.RequestException as e:
        logging.error(f"Erro de rede ao baixar mídia: {e}")
        return None
    except IOError as e:
        logging.error(f"Erro de IO ao salvar mídia: {e}")
        return None
    except Exception as e:
        logging.error(f"Erro inesperado em downloadMedia: {e}", exc_info=True)
        return None

def sendDocument(recipientId: str, filePath: str, caption: Optional[str] = None, filename: Optional[str] = None):
    """Envia um documento (PDF) para o usuário."""
    
    # 1. Faz o upload da mídia para a Meta obter um ID
    upload_url = f"https://graph.facebook.com/{config.apiVersion}/{config.botNumberId}/media"
    headers = {"Authorization": f"Bearer {config.metaAccessToken}"}
    files = {
        'file': (os.path.basename(filePath), open(filePath, 'rb'), mimetypes.guess_type(filePath)[0] or 'application/pdf'),
        'messaging_product': (None, 'whatsapp'),
        'type': (None, mimetypes.guess_type(filePath)[0] or 'application/pdf')
    }
    
    media_id = None
    try:
        logging.info(f"Fazendo upload do documento {filePath} para a Meta...")
        response_upload = requests.post(upload_url, headers=headers, files=files, timeout=60)
        response_upload.raise_for_status()
        upload_data = response_upload.json()
        media_id = upload_data.get('id')
        if not media_id:
             logging.error(f"Upload para Meta falhou, não retornou ID. Resposta: {upload_data}")
             sendMessage(recipientId, f"❌ Erro ao preparar o envio do relatório PDF.") # Mensagem de erro genérica
             return
        logging.info(f"Documento '{filePath}' uploadeado com ID: {media_id}")
        
        # Fecha o arquivo aberto em 'files'
        files['file'][1].close() 
        
    except requests.exceptions.RequestException as e:
        logging.error(f"Erro de rede ao fazer upload do documento para Meta: {e}")
        sendMessage(recipientId, f"❌ Erro de rede ao enviar o relatório PDF.")
        if 'files' in locals() and files.get('file'): files['file'][1].close() # Garante fechar o arquivo
        return
    except Exception as e:
        logging.error(f"Erro inesperado durante upload para Meta: {e}", exc_info=True)
        sendMessage(recipientId, f"❌ Erro inesperado ao enviar o relatório PDF.")
        if 'files' in locals() and files.get('file'): files['file'][1].close() # Garante fechar o arquivo
        return

    # 2. Envia a mensagem com o ID da mídia
    send_url = config.apiWhatsapp
    headers_send = {"Authorization": f"Bearer {config.metaAccessToken}", "Content-Type": "application/json"}
    data_send = {
        "messaging_product": "whatsapp",
        "to": recipientId,
        "type": "document",
        "document": {
            "id": media_id,
            "filename": filename or os.path.basename(filePath) # Usa nome customizado ou original
        }
    }
    # Adiciona a legenda apenas se ela foi fornecida
    if caption:
        data_send["document"]["caption"] = caption

    try:
        logging.info(f"Enviando documento (ID: {media_id}) para {recipientId}...")
        response_send = requests.post(send_url, headers=headers_send, json=data_send)
        response_data = response_send.json()
        logging.info(f"Resposta da Meta (sendDocument): {response_data}")
        if response_send.status_code >= 400 or 'error' in response_data:
             error_info = response_data.get('error', {})
             logging.error(f"Falha ao enviar documento: Status={response_send.status_code}, "
                           f"Code={error_info.get('code')}, Message={error_info.get('message')}")
        else:
             logging.info(f"Documento enviado com sucesso para {recipientId}.")
             
    except requests.exceptions.RequestException as e:
        logging.error(f"Erro de conexão ao enviar documento: {e}")
    except Exception as e:
        logging.error(f"Erro inesperado em sendDocument: {e}", exc_info=True)
        
    # 3. (Opcional, mas recomendado) Deleta o arquivo PDF local após o envio
    try:
        os.remove(filePath)
        logging.info(f"Arquivo PDF local removido: {filePath}")
    except Exception as e:
        logging.warning(f"Não foi possível remover o arquivo PDF local: {e}")