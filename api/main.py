# api/main.py
import os
import logging
from fastapi import FastAPI
import uvicorn

from api.webhooks import router as webhookRouter
from db.database import createDbAndTables
from jobs.scheduler import startScheduler
import config 

app = FastAPI(
    title="BotFin API",
    description="Backend para o assistente financeiro do WhatsApp.",
    version="1.0.0"
)

@app.on_event("startup")
def onStartup():
    logging.info("--- Iniciando Aplicação ---")
    createDbAndTables()
    logging.info("Banco de dados e tabelas verificados.")
    
    if not os.path.exists(config.uploadsFolder):
        os.makedirs(config.uploadsFolder)
        logging.info(f"Pasta '{config.uploadsFolder}' criada.")
        
    startScheduler()
    logging.info("--- Aplicação iniciada com sucesso ---")

# Inclui as rotas do arquivo webhooks.py
app.include_router(webhookRouter)

@app.get("/")
def readRoot():
    return {"status": "BotFin API online."}

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)