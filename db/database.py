# db/database.py
from sqlmodel import SQLModel, create_engine, Session

sqliteFileName = "bot.db"
sqliteUrl = f"sqlite:///{sqliteFileName}"

engine = create_engine(sqliteUrl, connect_args={"check_same_thread": False})

def createDbAndTables():
    """Cria todas as tabelas no banco de dados se elas não existirem."""
    from models.models import Transacao, Agendamento, Categoria, UserSettings
    SQLModel.metadata.create_all(engine)

def getDbSession() -> Session:
    """Retorna uma nova sessão do banco de dados."""
    return Session(engine)