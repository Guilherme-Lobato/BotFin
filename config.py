# config.py
import os
import logging
from dotenv import load_dotenv
from openai import OpenAI

# Carrega variáveis do .env
load_dotenv()

# --- Configuração de Logging ---
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# --- Credenciais e Constantes ---
openaiApiKey = os.getenv("OPENAI_API_KEY")
metaVerifyToken = os.getenv("MEU_TOKEN_DE_VERIFICACAO")
metaAccessToken = os.getenv("TOKEN_ACESSO_META")
botNumberId = "879539185243148"
apiVersion = "v24.0"
apiWhatsapp = f"https://graph.facebook.com/{apiVersion}/{botNumberId}/messages"
uploadsFolder = "uploads"

# --- Validação de Credenciais ---
if not all([openaiApiKey, metaVerifyToken, metaAccessToken]):
    logging.error("Erro: Credenciais não encontradas no .env.")
    raise ValueError("Erro: Credenciais não encontradas.")

# --- Clientes de API ---
try:
    openAiClient = OpenAI(api_key=openaiApiKey)
    logging.info("Cliente OpenAI configurado.")
except Exception as e:
    logging.error(f"Erro ao configurar cliente OpenAI: {e}")
    raise e