# models/models.py
from sqlmodel import SQLModel, Field
from typing import Optional
import datetime
import uuid

def generate_short_random_id():
    """Gera um ID aleatório de 8 caracteres hexadecimais."""
    return uuid.uuid4().hex[:8].upper()

class Transacao(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    transactionId: str = Field(unique=True, index=True, default_factory=generate_short_random_id)
    userId: str = Field(index=True)
    messageText: Optional[str] = Field(default=None)
    receivedAt: datetime.datetime
    tipo: str = Field(default="indefinido") # "gasto" ou "entrada"
    valor: Optional[float] = Field(default=None)
    descricao: Optional[str] = Field(default=None)
    banco: Optional[str] = Field(default=None)
    filePath: Optional[str] = Field(default=None)
    categoria: Optional[str] = Field(default=None, index=True)
    status: str = Field(default="completa", index=True) # "completa", "pendente_categoria", "cancelada"

class Agendamento(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    userId: str = Field(index=True)
    messageText: Optional[str] = Field(default=None)
    createdAt: datetime.datetime
    scheduledDate: Optional[datetime.date] = Field(default=None, index=True)
    tipo: str = Field(default="indefinido") # "pagamento" ou "recebimento"
    valor: Optional[float] = Field(default=None)
    descricao: Optional[str] = Field(default=None)
    banco: Optional[str] = Field(default=None)
    filePath: Optional[str] = Field(default=None)
    reminderSent: bool = Field(default=False, index=True)

class Categoria(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    userId: Optional[str] = Field(default=None, index=True) # Null for default categories
    nome: str = Field(index=True)

class UserSettings(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    userId: str = Field(unique=True, index=True)
    dailySpendingLimit: Optional[float] = Field(default=None)
    weeklySpendingLimit: Optional[float] = Field(default=None)
    monthlySpendingLimit: Optional[float] = Field(default=None)
    annualSpendingLimit: Optional[float] = Field(default=None)