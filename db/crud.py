# db/crud.py
import logging
import datetime
from collections import defaultdict
from sqlmodel import Session, select, text
from sqlalchemy import func
from typing import List, Dict, Any, Optional, Tuple

from db.database import getDbSession
from models.models import Transacao, Agendamento, Categoria, UserSettings

# --- Funções de Transação ---

def createTransaction(transacao: Transacao) -> Transacao:
    """Cria uma nova transação no banco."""
    with getDbSession() as session:
        session.add(transacao); session.commit(); session.refresh(transacao)
        return transacao

def getPendingTransaction(userId: str) -> Optional[Transacao]:
    """Busca a última transação pendente de categoria para um usuário."""
    with getDbSession() as session:
        stmt = select(Transacao).where(
            Transacao.userId == userId, Transacao.status == "pendente_categoria"
        ).order_by(Transacao.receivedAt.desc())
        return session.exec(stmt).first()

def updateTransaction(transacao: Transacao):
    """Atualiza um objeto Transacao existente no banco."""
    with getDbSession() as session:
        session.add(transacao); session.commit(); session.refresh(transacao)

def findTransactionById(userId: str, transactionId: str) -> Optional[Transacao]:
    """Busca uma transação específica pelo seu ID único (case-insensitive)."""
    with getDbSession() as session:
        stmt = select(Transacao).where(
            Transacao.userId == userId,
            func.upper(Transacao.transactionId) == transactionId.upper()
        )
        return session.exec(stmt).first()

def deleteTransactionById(userId: str, transactionId: str) -> bool:
    """Deleta uma transação pelo seu ID único."""
    with getDbSession() as session:
        tx = findTransactionById(userId, transactionId)
        if tx: session.delete(tx); session.commit(); return True
        return False

def updateTransactionFieldById(userId: str, transactionId: str, fieldName: str, newValue: Any) -> Optional[Transacao]:
    """Atualiza um campo específico de uma transação pelo ID."""
    with getDbSession() as session:
        tx = findTransactionById(userId, transactionId)
        if tx:
            if hasattr(tx, fieldName):
                logging.info(f"Atualizando {fieldName} de {transactionId} para {newValue}")
                setattr(tx, fieldName, newValue)
                session.add(tx); session.commit(); session.refresh(tx)
                return tx
            else:
                logging.error(f"Campo inexistente '{fieldName}' em Transacao {transactionId}")
                return None
        return None

# --- Funções de Agendamento ---

def createAlert(agendamento: Agendamento) -> Agendamento:
    with getDbSession() as session:
        session.add(agendamento); session.commit(); session.refresh(agendamento)
        return agendamento

def getPendingAlerts() -> List[Agendamento]:
    hoje = datetime.date.today()
    with getDbSession() as session:
        stmt = select(Agendamento).where(Agendamento.scheduledDate == hoje, Agendamento.reminderSent == False)
        return session.exec(stmt).all()

def markAlertAsSent(alertId: int):
    with getDbSession() as session:
        alert = session.get(Agendamento, alertId)
        if alert: alert.reminderSent = True; session.add(alert); session.commit()

# --- Funções de Categoria ---

def getDefaultCategories() -> List[Categoria]:
    """Retorna a lista de categorias padrão (objetos temporários)."""
    return [
        Categoria(nome="Comida/Bebida"), Categoria(nome="Transporte"), Categoria(nome="Moradia"),
        Categoria(nome="Lazer"), Categoria(nome="Roupas"), Categoria(nome="Saúde"),
        Categoria(nome="Outros")
    ]

def getUserCategories(userId: str) -> List[Categoria]:
    """Busca as categorias personalizadas de um usuário."""
    with getDbSession() as session:
        stmt = select(Categoria).where(Categoria.userId == userId).order_by(Categoria.nome)
        return session.exec(stmt).all()

def _findCategoryByName(session: Session, userId: str, nome: str) -> Optional[Categoria]:
    """Helper: Busca categoria. Padrão retorna obj temporário, user busca no DB (case-insensitive)."""
    default_cats_map = {cat.nome.lower(): cat for cat in getDefaultCategories()}
    nome_lower = nome.lower()
    if nome_lower in default_cats_map: return Categoria(nome=default_cats_map[nome_lower].nome)
    stmt_user = select(Categoria).where(Categoria.nome.ilike(nome), Categoria.userId == userId)
    return session.exec(stmt_user).first()

def createCategory(userId: str, nome: str) -> Categoria | None:
    """Cria uma nova categoria personalizada se não existir."""
    with getDbSession() as session:
        if _findCategoryByName(session, userId, nome):
            logging.warning(f"Tentativa de criar categoria '{nome}' que já existe."); return None
        novaCategoria = Categoria(userId=userId, nome=nome)
        session.add(novaCategoria); session.commit(); session.refresh(novaCategoria)
        return novaCategoria

def deleteCategory(userId: str, categoryName: str) -> bool:
    """Deleta uma categoria personalizada (não deleta padrão)."""
    default_cats = {cat.nome.lower() for cat in getDefaultCategories()}
    if categoryName.lower() in default_cats: return False
    with getDbSession() as session:
        stmt = select(Categoria).where(Categoria.userId == userId, Categoria.nome.ilike(categoryName))
        cat_to_delete = session.exec(stmt).first()
        if cat_to_delete: session.delete(cat_to_delete); session.commit(); return True
        return False

def renameCategory(userId: str, oldName: str, newName: str) -> str:
    """Renomeia uma categoria personalizada. Retorna status."""
    default_cats = {cat.nome.lower() for cat in getDefaultCategories()}
    if oldName.lower() in default_cats: return "is_default"
    with getDbSession() as session:
        if _findCategoryByName(session, userId, newName): return "exists"
        stmt = select(Categoria).where(Categoria.userId == userId, Categoria.nome.ilike(oldName))
        cat_to_rename = session.exec(stmt).first()
        if cat_to_rename:
            cat_to_rename.nome = newName; session.add(cat_to_rename); session.commit()
            return "success"
        return "not_found"

# --- Funções de Limite ---

def getSpendingLimits(userId: str) -> Optional[UserSettings]:
    """Busca o objeto de configurações (limites) do usuário."""
    with getDbSession() as session:
        return session.exec(select(UserSettings).where(UserSettings.userId == userId)).first()

def setSpendingLimit(userId: str, limitType: str, limitValue: float):
    """Define ou atualiza (upsert) um limite de gasto."""
    with getDbSession() as session:
        setting = session.exec(select(UserSettings).where(UserSettings.userId == userId)).first()
        if not setting: setting = UserSettings(userId=userId)
        limit_field_map = {'diario': 'dailySpendingLimit', 'semanal': 'weeklySpendingLimit',
                           'mensal': 'monthlySpendingLimit', 'anual': 'annualSpendingLimit'}
        field_name = limit_field_map.get(limitType)
        if field_name: setattr(setting, field_name, limitValue); session.add(setting); session.commit()
        else: logging.error(f"Tipo de limite inválido '{limitType}' em setSpendingLimit")

# --- Funções de Resumo e Consulta ---

def getSpendingTotalsAndTopCategory(userId: str, startDate: datetime.datetime, endDate: datetime.datetime) -> dict:
    """Busca totais de gastos, recebimentos e categoria principal em um período."""
    with getDbSession() as session:
        # --- CORREÇÃO AQUI: usar scalar_one_or_none() ---
        spending_stmt = select(func.ifnull(func.sum(Transacao.valor), 0.0)).where(
            Transacao.userId == userId, Transacao.tipo == 'gasto', Transacao.status == 'completa',
            Transacao.receivedAt.between(startDate, endDate))
        totalSpending = session.exec(spending_stmt).scalar_one_or_none() or 0.0

        income_stmt = select(func.ifnull(func.sum(Transacao.valor), 0.0)).where(
            Transacao.userId == userId, Transacao.tipo == 'entrada', Transacao.status == 'completa',
            Transacao.receivedAt.between(startDate, endDate))
        totalIncome = session.exec(income_stmt).scalar_one_or_none() or 0.0
        # --- FIM DA CORREÇÃO ---

        top_category_stmt = select(Transacao.categoria, func.sum(Transacao.valor).label('total')).where(
            Transacao.userId == userId, Transacao.tipo == 'gasto', Transacao.status == 'completa',
            Transacao.categoria != None, Transacao.receivedAt.between(startDate, endDate)
        ).group_by(Transacao.categoria).order_by(func.sum(Transacao.valor).desc()).limit(1)
        topCategoryResult = session.exec(top_category_stmt).first()
        topCategory = topCategoryResult[0] if topCategoryResult and topCategoryResult[0] else "Nenhuma"
        return {"totalSpending": totalSpending, "totalIncome": totalIncome, "topCategory": topCategory}

def getTransactionsBetweenDates(userId: str, startDate: datetime.datetime, endDate: datetime.datetime) -> List[Transacao]:
    """Busca todas as transações completas em um período, ordenadas por data."""
    with getDbSession() as session:
        stmt = select(Transacao).where(
            Transacao.userId == userId, Transacao.status == 'completa',
            Transacao.receivedAt.between(startDate, endDate)
        ).order_by(Transacao.receivedAt.desc())
        return session.exec(stmt).all()

def getSpendingByCategory(userId: str, startDate: datetime.datetime, endDate: datetime.datetime) -> List[Tuple[str, float]]:
    """Retorna lista de (categoria, total_gasto) no período, ordenada por gasto decrescente."""
    with getDbSession() as session:
        stmt = select(Transacao.categoria, func.sum(Transacao.valor).label('total_gasto')).where(
            Transacao.userId == userId, Transacao.tipo == 'gasto', Transacao.status == 'completa',
            Transacao.categoria != None, Transacao.receivedAt.between(startDate, endDate)
        ).group_by(Transacao.categoria).order_by(func.sum(Transacao.valor).desc())
        results = session.exec(stmt).all()
        # Garante categoria "Sem Categoria" e total 0.0
        return [(cat if cat else "Sem Categoria", total or 0.0) for cat, total in results]

def getTotalIncome(userId: str, startDate: datetime.datetime, endDate: datetime.datetime) -> float:
    """Retorna o valor total de recebimentos no período."""
    with getDbSession() as session:
        stmt = select(func.sum(Transacao.valor)).where(
            Transacao.userId == userId, Transacao.tipo == 'entrada', Transacao.status == 'completa',
            Transacao.receivedAt.between(startDate, endDate))
        # --- CORREÇÃO AQUI: usar scalar_one_or_none() ---
        total = session.exec(stmt).scalar_one_or_none()
        return total if total is not None else 0.0

def getDailyTotals(userId: str, startDate: datetime.datetime, endDate: datetime.datetime) -> Dict[datetime.date, Dict[str, float]]:
    """Retorna um dicionário {data: {'gasto': total, 'entrada': total}} para cada dia no período."""
    with getDbSession() as session:
        # Usa func.date para agrupar por dia
        stmt = select(
            func.date(Transacao.receivedAt).label('dia'),
            Transacao.tipo,
            func.sum(Transacao.valor).label('total_dia')
        ).where(
            Transacao.userId == userId,
            Transacao.status == 'completa',
            Transacao.receivedAt.between(startDate, endDate)
        ).group_by('dia', Transacao.tipo).order_by('dia') # Agrupa e ordena

        results = session.exec(stmt).all()

        # Organiza os resultados em um dicionário por data
        daily_data = defaultdict(lambda: {'gasto': 0.0, 'entrada': 0.0})
        for date_str, tipo, total in results:
            # Converte a string YYYY-MM-DD de volta para objeto date
            dia = datetime.datetime.strptime(date_str, '%Y-%m-%d').date()
            if tipo in daily_data[dia]: daily_data[dia][tipo] = total or 0.0

        # Preenche dias sem transações com 0 (importante para o gráfico de linha)
        all_days_data = {}
        current_date = startDate.date()
        while current_date <= endDate.date():
            all_days_data[current_date] = daily_data[current_date] # Pega o dict {'gasto':X, 'entrada':Y}
            current_date += datetime.timedelta(days=1)

        return all_days_data

def executeQuery(sqlQuery: str) -> List[Dict[str, Any]]:
    """Executa uma consulta SQL bruta."""
    try:
        with getDbSession() as session:
            statement = text(sqlQuery); result = session.exec(statement)
            try:
                keys = result.keys() # Tenta pegar as chaves do resultado
                return [dict(zip(keys, row)) for row in result.all()]
            except Exception: # Fallback para resultados simples
                rows = result.all()
                if rows and isinstance(rows[0], (tuple, list)) and len(rows[0]) == 1:
                    return [{"Resultado": row[0]} for row in rows]
                elif rows: return [{"Dados": row} for row in rows]
                else: return []
    except Exception as e:
        logging.error(f"Erro ao executar SQL: {e}", exc_info=True)
        return [{"Erro": f"Houve um erro ao executar a consulta SQL."}]