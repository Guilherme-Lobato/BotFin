# api/webhooks.py
import logging
from fastapi import APIRouter, Request, Response, HTTPException
import config
from core.processor import processMessage

router = APIRouter()

@router.get("/webhook")
def verifyWebhook(request: Request):
    mode = request.query_params.get("hub.mode")
    token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")
    
    if mode == "subscribe" and token == config.metaVerifyToken:
        logging.info("Webhook verificado com sucesso!")
        return Response(content=challenge, media_type="text/plain")
    else:
        logging.error(f"Falha na verificação do Webhook. Token recebido: {token}")
        raise HTTPException(status_code=403, detail="Token de verificação inválido")


@router.post("/webhook")
async def receiveMessage(request: Request):
    data = await request.json()
    logging.info("Webhook recebido:")
    
    try:
        processMessage(data)
        
    except Exception as e:
        logging.error(f"Erro inesperado no endpoint /webhook: {e}", exc_info=True)
    return Response(status_code=200)