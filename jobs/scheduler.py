# jobs/scheduler.py
import logging
from apscheduler.schedulers.background import BackgroundScheduler
from services.alert_service import checkAndSendAlerts

scheduler = BackgroundScheduler()

def startScheduler():
    logging.info("Iniciando o agendador de tarefas (scheduler)...")
    # Roda o job uma vez na inicialização (opcional) e depois a cada 1 hora
    scheduler.add_job(checkAndSendAlerts, 'interval', hours=1, id='check_alerts_job')
    scheduler.start()
    logging.info("Scheduler iniciado.")