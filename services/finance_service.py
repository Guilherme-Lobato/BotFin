# services/finance_service.py
import logging
import datetime
import re
import os
from typing import List, Dict, Any, Optional, Tuple
from dateutil.relativedelta import relativedelta

# Tenta importar PyMuPDF
try:
    import fitz
    PYMUPDF_INSTALLED = True
except ImportError:
    PYMUPDF_INSTALLED = False
    logging.warning("PyMuPDF (fitz) não instalado. Análise de PDF textual desativada. pip install PyMuPDF")

from models.models import Transacao, Agendamento
from adapters import openai_adapter, whatsapp_adapter
# --- IMPORTA FUNÇÕES DO UTILS ---
from services.utils import format_currency, parse_dates_from_query
from services import report_service # Importa o serviço de relatório
from db import crud

# --- FUNÇÕES HELPER DE FORMATAÇÃO ---

def _formatRegistrationDetails(transacao: Transacao) -> str:
    """Formata detalhes de Transacao para exibição (com ID)."""
    tipo = transacao.tipo.capitalize(); emoji = "🏷️"
    if transacao.tipo == "gasto": emoji = "💸"
    elif transacao.tipo == "entrada": emoji = "💰"
    tipoFormatado = f"{tipo} {emoji}"

    dataFormatada = transacao.receivedAt.strftime('%d/%m/%Y %H:%M')
    valorFormatado = format_currency(transacao.valor) # Usa utils
    desc = transacao.descricao or "Não informado"
    banco = transacao.banco.capitalize() if transacao.banco else "Não informado"
    categoria = transacao.categoria.capitalize() if transacao.categoria else "Não informada"
    transactionId = transacao.transactionId

    return (
        f"Detalhes do registro:\n\n"
        f"🆔 *ID:* `{transactionId}`\n"
        f"📅 *Data:* {dataFormatada}\n"
        f"🏷️ *Tipo:* {tipoFormatado}\n"
        f"💰 *Valor:* {valorFormatado}\n"
        f"📝 *Descrição:* {desc}\n"
        f"🏦 *Banco:* {banco}\n"
        f"🗂️ *Categoria:* {categoria}"
    )

# --- FUNÇÕES DE LÓGICA DE CATEGORIA E REGISTRO ---

def _askForCategory(userId: str):
    """Monta e envia a pergunta de seleção de categoria."""
    defaultCategories = crud.getDefaultCategories(); userCategories = crud.getUserCategories(userId)
    allCategories = defaultCategories + userCategories
    messageLines = ["Qual a categoria deste registro? 🗂️\n\n*Padrão:*\n"]; num = 1
    for cat in defaultCategories: messageLines.append(f"{num}. {cat.nome}"); num += 1
    if userCategories:
        messageLines.append("\n*Suas Categorias:*\n")
        for cat in userCategories: messageLines.append(f"{num}. {cat.nome}"); num += 1
    messageLines.append("\nResponda nº ou nome. `cancelar` para anular.")
    whatsapp_adapter.sendMessage(userId, "\n".join(messageLines))


def handleRegistration(userId: str, textToAnalyze: Optional[str], filePath: Optional[str]):
    """Processa novo registro (texto, audio, img, pdf), salva pendente e pede categoria."""
    itemIa, initialInfo = None, None
    if textToAnalyze:
        logging.info("Analisando texto/legenda..."); iaItems = openai_adapter.analyzeTextForTransactions(textToAnalyze)
        if iaItems:
            if len(iaItems) > 1: whatsapp_adapter.sendMessage(userId, "Ops! Um item por vez. 🙏"); return
            initialInfo = iaItems[0]; logging.info(f"Info inicial: {initialInfo}")
        else: logging.info("Nada no texto/legenda.")
    if filePath:
        logging.info(f"Analisando arquivo: {filePath}..."); fileInfo = openai_adapter.analyzeImageOrPdf(filePath, existingInfo=initialInfo)
        if fileInfo:
            if initialInfo: # Merge: prioriza legenda p/ tipo/valor, arquivo p/ desc/banco
                itemIa = {"tipo": initialInfo.get("tipo") or fileInfo.get("tipo"),
                          "valor": initialInfo.get("valor") if initialInfo.get("valor") is not None else fileInfo.get("valor"),
                          "descricao": fileInfo.get("descricao") or initialInfo.get("descricao"),
                          "banco": fileInfo.get("banco") or initialInfo.get("banco"),
                          "data_agendada": initialInfo.get("data_agendada")}
                logging.info(f"Info arquivo: {fileInfo}. Mesclado: {itemIa}")
            else: itemIa = fileInfo; logging.info(f"Info arquivo: {fileInfo}. Usando só arquivo.")
        elif initialInfo: itemIa = initialInfo; logging.warning("Análise arquivo falhou, usando legenda.")
        try: os.remove(filePath); logging.info(f"Arquivo local removido: {filePath}")
        except Exception as e: logging.warning(f"Não removeu arquivo local: {e}")
    elif initialInfo: itemIa = initialInfo # Só texto/legenda
    if not itemIa or not isinstance(itemIa, dict) or not (itemIa.get("tipo") or itemIa.get("valor") is not None):
        logging.warning(f"Infos insuficientes: {itemIa}")
        if not crud.getPendingTransaction(userId): whatsapp_adapter.sendMessage(userId, "🤔 Não extraí infos suficientes."); return
        return
    tipoItem = itemIa.get("tipo")
    try: valorItem = float(str(itemIa.get("valor")).replace(",",".")) if itemIa.get("valor") is not None else None
    except (ValueError, TypeError): valorItem = None
    if not tipoItem or valorItem is None:
         logging.warning(f"Tipo/Valor faltando: T={tipoItem}, V={valorItem}")
         if not crud.getPendingTransaction(userId): whatsapp_adapter.sendMessage(userId, "🤔 Faltou tipo ou valor."); return
         return
    if tipoItem in ["gasto", "entrada"]:
        try:
            tx = Transacao(userId=userId, messageText=textToAnalyze, filePath=None, receivedAt=datetime.datetime.now(),
                           tipo=tipoItem, valor=valorItem, descricao=itemIa.get("descricao"),
                           banco=itemIa.get("banco"), status="pendente_categoria")
            savedTx = crud.createTransaction(tx)
            logging.info(f"Tx pendente salva: ID={savedTx.transactionId}")
            _askForCategory(userId)
        except Exception as e: logging.error(f"Erro salvar pendente: {e}", exc_info=True); whatsapp_adapter.sendMessage(userId, "❌ Erro ao salvar.")
    elif tipoItem in ["agendamento_pagamento", "agendamento_recebimento"]:
        whatsapp_adapter.sendMessage(userId, "✅ Agendamento! (Salvar agendamentos ainda não impl.).")


def handleCategorySelection(pendingTx: Transacao, messageText: str, userId: str):
    """Processa resposta de categoria, completa o registro e verifica limites."""
    allCategories = crud.getDefaultCategories() + crud.getUserCategories(userId)
    selectedCategoryName = None
    try: # Tenta por número
        num = int(messageText.strip()); idx = num - 1
        if 0 <= idx < len(allCategories): selectedCategoryName = allCategories[idx].nome
    except ValueError: # Tenta por nome (case-insensitive)
        for cat in allCategories:
            if cat.nome.lower().strip() == messageText.lower().strip(): selectedCategoryName = cat.nome; break
    if not selectedCategoryName:
        whatsapp_adapter.sendMessage(userId, f"❌ Categoria *'{messageText}'* inválida."); _askForCategory(userId); return

    pendingTx.categoria = selectedCategoryName; pendingTx.status = "completa"
    crud.updateTransaction(pendingTx)

    try: # Verifica limites
        if pendingTx.tipo == 'gasto' and pendingTx.valor is not None and pendingTx.valor > 0:
            _checkAllSpendingLimits(userId, pendingTx.valor)
    except Exception as e: logging.error(f"Erro verificar limites: {e}")

    detailsMessage = _formatRegistrationDetails(pendingTx)
    whatsapp_adapter.sendMessage(userId, "✅ OK! Registro salvo e categorizado!")
    whatsapp_adapter.sendMessage(userId, detailsMessage)
    whatsapp_adapter.sendMessage(userId, "Algo mais? 😉")


def _checkAllSpendingLimits(userId: str, latestSpendValue: float):
    """Verifica todos os limites (D, S, M, A) após um gasto."""
    limits = crud.getSpendingLimits(userId)
    if not limits: return
    now = datetime.datetime.now(); alerts = {}

    # Diário
    if limits.dailySpendingLimit and limits.dailySpendingLimit > 0:
        start=now.replace(hour=0,minute=0,second=0); end=now.replace(hour=23,minute=59,second=59)
        total = crud.getSpendingTotalsAndTopCategory(userId, start, end)['totalSpending']
        if total > limits.dailySpendingLimit and (total - latestSpendValue) <= limits.dailySpendingLimit:
            alerts['diario'] = f"...diário de *{format_currency(limits.dailySpendingLimit)}*. Total hoje: *{format_currency(total)}*."
    # Semanal
    if limits.weeklySpendingLimit and limits.weeklySpendingLimit > 0:
        start=(now - datetime.timedelta(days=now.weekday())).replace(hour=0,minute=0,second=0)
        end=(start + datetime.timedelta(days=6)).replace(hour=23,minute=59,second=59)
        total = crud.getSpendingTotalsAndTopCategory(userId, start, end)['totalSpending']
        if total > limits.weeklySpendingLimit and (total - latestSpendValue) <= limits.weeklySpendingLimit:
             alerts['semanal'] = f"...semanal de *{format_currency(limits.weeklySpendingLimit)}*. Total semana: *{format_currency(total)}*."
    # Mensal
    if limits.monthlySpendingLimit and limits.monthlySpendingLimit > 0:
        start=now.replace(day=1, hour=0,minute=0,second=0)
        end=(start + relativedelta(months=1)) - relativedelta(microseconds=1)
        total = crud.getSpendingTotalsAndTopCategory(userId, start, end)['totalSpending']
        if total > limits.monthlySpendingLimit and (total - latestSpendValue) <= limits.monthlySpendingLimit:
            alerts['mensal'] = f"...mensal de *{format_currency(limits.monthlySpendingLimit)}*. Total mês: *{format_currency(total)}*."
    # Anual
    if limits.annualSpendingLimit and limits.annualSpendingLimit > 0:
        start=now.replace(month=1,day=1, hour=0,minute=0,second=0)
        end=(start + relativedelta(years=1)) - relativedelta(microseconds=1)
        total = crud.getSpendingTotalsAndTopCategory(userId, start, end)['totalSpending']
        if total > limits.annualSpendingLimit and (total - latestSpendValue) <= limits.annualSpendingLimit:
            alerts['anual'] = f"...anual de *{format_currency(limits.annualSpendingLimit)}*. Total ano: *{_format_currency(total)}*."

    # Envia o alerta (prioriza D > S > M > A)
    msg = alerts.get('diario') or alerts.get('semanal') or alerts.get('mensal') or alerts.get('anual')
    if msg: whatsapp_adapter.sendMessage(userId, f"🚨 *ALERTA DE LIMITE!* 🚨\n\nCom esse gasto, você ultrapassou seu limite {msg}")


# --- FUNÇÕES DE GERENCIAMENTO DE CATEGORIA ---

def createNewCategory(userId: str, messageText: str):
    match = re.search(r'criar categoria (.*)', messageText, re.IGNORECASE)
    if not match: whatsapp_adapter.sendMessage(userId, "🤔 Uso: `Criar categoria [Nome]`"); return
    categoryName = match.group(1).strip().capitalize()
    if not categoryName: whatsapp_adapter.sendMessage(userId, "🤔 Dê um nome! Ex: `Criar categoria Viagem`"); return
    novaCat = crud.createCategory(userId=userId, nome=categoryName)
    if novaCat: whatsapp_adapter.sendMessage(userId, f"🚀 Categoria *'{novaCat.nome}'* criada!")
    else: whatsapp_adapter.sendMessage(userId, f"❌ Categoria *'{categoryName}'* já existe.")


def handleDeleteCategory(userId: str, messageText: str):
    match = re.search(r'deletar categoria (.*)', messageText, re.IGNORECASE)
    if not match: whatsapp_adapter.sendMessage(userId, "🤔 Uso: `deletar categoria [Nome]`"); return
    categoryName = match.group(1).strip()
    if crud.deleteCategory(userId, categoryName): whatsapp_adapter.sendMessage(userId, f"🗑️ Categoria *'{categoryName.capitalize()}'* deletada.")
    else: whatsapp_adapter.sendMessage(userId, f"❌ Categoria *'{categoryName}'* não encontrada ou é padrão.")


def handleRenameCategory(userId: str, messageText: str):
    match = re.search(r'mudar nome da categoria (.*) para (.*)', messageText, re.IGNORECASE)
    if not match: whatsapp_adapter.sendMessage(userId, "🤔 Uso:\n`mudar nome da categoria [Antigo] para [Novo]`"); return
    oldName, newName = match.group(1).strip(), match.group(2).strip().capitalize()
    status = crud.renameCategory(userId, oldName, newName)
    if status == "success": whatsapp_adapter.sendMessage(userId, f"✅ Categoria *'{oldName.capitalize()}'* -> *'{newName}'*!")
    elif status == "exists": whatsapp_adapter.sendMessage(userId, f"❌ Nome *'{newName}'* já existe.")
    elif status == "not_found": whatsapp_adapter.sendMessage(userId, f"❌ Categoria *'{oldName}'* não encontrada.")
    elif status == "is_default": whatsapp_adapter.sendMessage(userId, f"❌ Categoria padrão *'{oldName.capitalize()}'* não pode ser renomeada.")


# --- FUNÇÕES DE DELETAR E EDITAR REGISTRO ---

def handleDeleteTransaction(userId: str, messageText: str):
    """Processa o comando para deletar um registro pelo ID (8 hex)."""
    match = re.search(r'([A-F0-9]{8})', messageText, re.IGNORECASE) # Busca ID Hex
    if not match: whatsapp_adapter.sendMessage(userId, "🤔 ID inválido. Uso:\n`deletar registro [ID]`"); return
    transactionId = match.group(1).upper()
    if crud.deleteTransactionById(userId, transactionId): whatsapp_adapter.sendMessage(userId, f"🗑️ Registro `{transactionId}` deletado.")
    else: whatsapp_adapter.sendMessage(userId, f"❌ Registro `{transactionId}` não encontrado.")


def handleUpdateTransactionField(userId: str, messageText: str):
    """Processa o comando para editar um campo específico de um registro."""
    pattern = r'editar registro\s+([A-F0-9]{8})\s+campo\s+(data|tipo|valor|descrição|descricao|banco|categoria)\s+para\s+(.*)'
    match = re.search(pattern, messageText, re.IGNORECASE | re.DOTALL)
    if not match:
        whatsapp_adapter.sendMessage(userId, "🤔 Formato inválido. Use:\n`editar registro [ID] campo [NOME] para [VALOR]`\n\n*Campos:* data, tipo, valor, descrição, banco, categoria.")
        return
    transactionId, fieldNameRaw, newValueRaw = match.group(1).upper(), match.group(2).lower().replace("çã", "ca"), match.group(3).strip()

    fieldMapping = {"data": "receivedAt", "tipo": "tipo", "valor": "valor", "descricao": "descricao", "banco": "banco", "categoria": "categoria"}
    if fieldNameRaw not in fieldMapping:
        whatsapp_adapter.sendMessage(userId, f"❌ Campo *'{fieldNameRaw}'* inválido."); return
    fieldNameModel = fieldMapping[fieldNameRaw]

    # --- Validação e Conversão ---
    newValueConverted, errorMessage = None, None
    tx_original = crud.findTransactionById(userId, transactionId) # Busca antes para validar ID e pegar hora
    if not tx_original: whatsapp_adapter.sendMessage(userId, f"❌ Registro `{transactionId}` não encontrado."); return

    if fieldNameModel == "receivedAt":
        try:
            original_time = tx_original.receivedAt.time() # Mantém hora original
            now = datetime.datetime.now()
            if '/' in newValueRaw:
                 parts = newValueRaw.split('/')
                 if len(parts) == 2: newValueRaw += f'/{now.year}' # Add ano se faltar
                 if len(parts) == 3 and len(parts[2]) == 2: newValueRaw = f"{parts[0]}/{parts[1]}/20{parts[2]}" # Add século
                 parsed_date = datetime.datetime.strptime(newValueRaw, '%d/%m/%Y').date()
                 newValueConverted = datetime.datetime.combine(parsed_date, original_time) # Combina data com hora original
            else: errorMessage = "Formato data inválido. Use `dd/mm/aaaa`."
        except ValueError: errorMessage = "Data inválida. Use `dd/mm/aaaa`."
    elif fieldNameModel == "tipo":
        if newValueRaw.lower() in ["gasto", "entrada"]: newValueConverted = newValueRaw.lower()
        else: errorMessage = "Tipo inválido. Use `gasto` ou `entrada`."
    elif fieldNameModel == "valor":
        try: newValueConverted = float(newValueRaw.replace(',', '.')); assert newValueConverted >= 0
        except (ValueError, AssertionError): errorMessage = "Valor inválido (ex: `150` ou `99.50`). >= 0."
    elif fieldNameModel == "categoria":
        newCategoryName = newValueRaw.capitalize()
        with crud.getDbSession() as temp_session: # Usa sessão temporária
             found_cat = crud._findCategoryByName(temp_session, userId, newCategoryName)
        if found_cat: newValueConverted = found_cat.nome # Usa o nome com case correto
        else: errorMessage = f"Categoria *'{newCategoryName}'* não existe."
    elif fieldNameModel in ["descricao", "banco"]:
        newValueConverted = newValueRaw.capitalize() if fieldNameModel == "banco" else newValueRaw # Capitaliza banco

    # --- Aplica a Atualização ---
    if errorMessage: whatsapp_adapter.sendMessage(userId, f"❌ Erro: {errorMessage}"); return
    # None só é permitido para banco/descrição
    if fieldNameModel not in ["banco", "descricao"] and newValueConverted is None:
         whatsapp_adapter.sendMessage(userId, f"❌ Valor inválido para '{fieldNameRaw}'."); return

    # Reusa o objeto tx_original que já buscamos e atualizamos
    if hasattr(tx_original, fieldNameModel):
        setattr(tx_original, fieldNameModel, newValueConverted)
        crud.updateTransaction(tx_original) # Salva a transação atualizada
        details = _formatRegistrationDetails(tx_original)
        whatsapp_adapter.sendMessage(userId, f"✅ Campo *'{fieldNameRaw}'* atualizado!")
        whatsapp_adapter.sendMessage(userId, details)
    else: # Este erro não deveria acontecer
         logging.error(f"Erro interno: Tentativa de setar campo {fieldNameModel} inválido.")
         whatsapp_adapter.sendMessage(userId, "❌ Erro interno ao atualizar.")


# --- FUNÇÕES DE RELATÓRIO (Texto) ---

def handleSpendingByCategoryReport(userId: str, messageText: str):
    """Gera e envia o relatório de gastos por categoria (texto)."""
    startDate, endDate, periodName = parse_dates_from_query(messageText) # Usa utils
    if not startDate: startDate, endDate, periodName = parse_dates_from_query("mensal")
    if not startDate: whatsapp_adapter.sendMessage(userId, "❌ Período inválido."); return
    logging.info(f"Gerando relatório gastos por categoria para {periodName}")
    spendingData = crud.getSpendingByCategory(userId, startDate, endDate)
    if not spendingData: whatsapp_adapter.sendMessage(userId, f"Sem gastos registrados ({periodName}). 🤷‍♂️"); return
    messageLines = [f"📊 *Gastos por Categoria ({periodName}):*\n"]; totalGeral = 0.0
    for category, total in spendingData:
        valorF = format_currency(total); messageLines.append(f"∙ *{category.capitalize()}:* {valorF}"); totalGeral += total
    messageLines.append(f"\n*Total Geral Gasto:* {format_currency(totalGeral)}")
    whatsapp_adapter.sendMessage(userId, "\n".join(messageLines))


def handleTotalIncomeReport(userId: str, messageText: str):
    """Gera e envia o relatório de total de recebimentos (texto)."""
    startDate, endDate, periodName = parse_dates_from_query(messageText) # Usa utils
    if not startDate: startDate, endDate, periodName = parse_dates_from_query("mensal")
    if not startDate: whatsapp_adapter.sendMessage(userId, "❌ Período inválido."); return
    logging.info(f"Gerando relatório total recebimentos para {periodName}")
    totalIncome = crud.getTotalIncome(userId, startDate, endDate)
    if totalIncome <= 0: whatsapp_adapter.sendMessage(userId, f"Sem recebimentos registrados ({periodName}). 📉"); return
    whatsapp_adapter.sendMessage(userId, f"💰 *Total de Recebimentos ({periodName}):* {format_currency(totalIncome)}")


# --- FUNÇÕES DE CONSULTA E RESUMO (Texto e Geração de dados para PDF) ---

def _generateSummaryMessage(userId: str, startDate: datetime.datetime, endDate: datetime.datetime, periodName: str) -> str:
    """Busca os dados e formata a mensagem de resumo amigável (usada como legenda do PDF)."""
    data = crud.getSpendingTotalsAndTopCategory(userId, startDate, endDate)
    totalSpending, totalIncome = data['totalSpending'], data['totalIncome']
    profit = totalIncome - totalSpending
    num_days = max(1, (endDate.date() - startDate.date()).days + 1)
    dailyAverage = totalSpending / num_days if totalSpending > 0 else 0.0
    profitEmoji = "📈" if profit >= 0 else "📉"
    topCategoryF = data['topCategory'].capitalize() if data['topCategory'] != "Nenhuma" else "Nenhuma"
    return (
        f"📊 *Resumo ({periodName}):*\n\n"
        f"∙ Gastos: {format_currency(totalSpending)} 💸\n"
        f"∙ Recebimentos: {format_currency(totalIncome)} 💰\n"
        f"∙ Balanço: {format_currency(profit)} {profitEmoji}\n\n"
        f"∙ Principal Categoria (Gasto): {topCategoryF}\n"
        f"∙ Gasto Médio Diário: {format_currency(dailyAverage)}"
    )


def _formatTransactionsMessage(transactions: List[Transacao], periodName: str) -> str:
    """Formata extrato."""
    if not transactions: return f"Nenhuma transação registrada ({periodName}). 🤷‍♂️"
    lines = [f"📄 *Extrato ({periodName}):*\n"]
    for tx in transactions:
        emoji = "💸" if tx.tipo == 'gasto' else "💰"
        valorF = format_currency(tx.valor) # Usa utils
        dataF = tx.receivedAt.strftime('%d/%m') # dd/mm
        catF = tx.categoria.capitalize() if tx.categoria else "Sem Categoria"
        # Mostra ID no extrato também
        lines.append(f"\n*{dataF}* (`{tx.transactionId}`) - {tx.descricao or 'Registro'}\n  {emoji} {valorF} _({catF})_")
    return "\n".join(lines)


def formatQueryResult(resultados: List[Dict[str, Any]]) -> str:
    """Formata resultado de consulta SQL genérica (se IA for reativada)."""
    if not resultados or ('Erro' in resultados[0]):
        return f"❌ Erro: {resultados[0].get('Erro', 'Desconhecido')}" if resultados else "🤷‍♂️ Consulta sem resultados."
    if 'Resultado' in resultados[0]: # SUM, COUNT, etc.
        valor = resultados[0]['Resultado']
        if valor is None: return "📉 Resultado: Zero ou Nulo."
        try: return f"💰 *Resultado:* {format_currency(valor)}" if isinstance(valor, (int, float)) else f"📄 *Resultado:* {valor}" # Usa utils
        except: return f"📄 *Resultado:* {valor}"
    # Se for um extrato (múltiplas colunas)
    extratoLines = ["\n*Resultado da Consulta (Extrato):*"]
    chavesOrdenadas = ['receivedAt','transactionId','tipo','valor','descricao','banco','categoria'] # Ordem preferida
    for item in resultados:
        itemLines = []
        for key in chavesOrdenadas: # Adiciona chaves na ordem preferida
            if key in item and item[key] is not None:
                valor_f = format_currency(item[key]) if key == 'valor' else item[key] # Usa utils
                valor_f = valor_f.strftime('%d/%m/%Y %H:%M') if key == 'receivedAt' and isinstance(valor_f, datetime.datetime) else valor_f
                itemLines.append(f"  *{key.capitalize()}:* {valor_f}")
        for key, val in item.items(): # Adiciona outras chaves
            if key not in chavesOrdenadas and val is not None:
                valor_f = format_currency(val) if isinstance(val, (int, float)) else val # Usa utils
                valor_f = valor_f.strftime('%d/%m/%Y %H:%M') if key == 'receivedAt' and isinstance(valor_f, datetime.datetime) else valor_f
                itemLines.append(f"  *{key.capitalize()}:* {valor_f}")
        extratoLines.append("\n" + "\n".join(itemLines))
    return "\n".join(extratoLines)


def handleQuery(userId: str, queryText: str):
    """Roteia consultas/relatórios para a função apropriada OU retorna msg de erro."""
    textClean = queryText.lower()

    # --- Roteamento 1: Resumo/Balanço (AGORA GERA PDF) ---
    if "resumo" in textClean or "balanço" in textClean:
        startDate, endDate, periodName = parse_dates_from_query(textClean) # Usa utils
        if not startDate: startDate, endDate, periodName = parse_dates_from_query("mensal") # Default mensal
        if not startDate: whatsapp_adapter.sendMessage(userId, "❌ Período inválido para resumo."); return

        logging.info(f"Gerando Resumo (PDF+Legenda) para {periodName}")
        # Gera o texto ANTES para usar como legenda
        summary_caption = _generateSummaryMessage(userId, startDate, endDate, periodName)

        # Tenta gerar o PDF
        whatsapp_adapter.sendMessage(userId, f"Gerando seu resumo com gráficos para '{periodName}', aguarde... ⏳")
        pdf_path = report_service.generatePdfReport(userId, startDate, endDate, periodName, summary_caption) # Passa o texto gerado

        if pdf_path:
            pdf_filename = f"Resumo_BotFin_{periodName.replace(' ', '_').replace('/','-')}.pdf"
            whatsapp_adapter.sendDocument(userId, pdf_path, caption=summary_caption, filename=pdf_filename)
        else: # Fallback: Envia só o texto se PDF falhar
            whatsapp_adapter.sendMessage(userId, f"❌ Não consegui gerar o PDF, mas aqui está o resumo em texto:\n\n{summary_caption}")
        return
    # --- FIM ROTEAMENTO 1 ---

    # Roteamento 2: Gastos por Categoria (Texto)
    if "gastos por categoria" in textClean:
        handleSpendingByCategoryReport(userId, textClean); return

    # Roteamento 3: Total Recebido (Texto)
    if "total recebido" in textClean or "total de recebimentos" in textClean:
        handleTotalIncomeReport(userId, textClean); return

    # Roteamento 4: Extrato por período "[gastos] de [data] até [data]" (Texto)
    match_range = re.search(r'(?:gastos|extrato)?\s*(?:de|entre)\s+(\d{1,2}/\d{1,2}(?:/\d{2,4})?)\s+até?\s+(\d{1,2}/\d{1,2}(?:/\d{2,4})?)', textClean)
    if match_range:
        startDate, endDate, periodName = parse_dates_from_query(queryText) # Usa utils
        if startDate and endDate and periodName:
            logging.info(f"Gerando extrato para {periodName}")
            transactions = crud.getTransactionsBetweenDates(userId, startDate, endDate)
            message = _formatTransactionsMessage(transactions, periodName)
            whatsapp_adapter.sendMessage(userId, message)
        else: whatsapp_adapter.sendMessage(userId, f"❌ Data inválida! Use `dd/mm/aaaa`.")
        return

    # Roteamento 5: "quanto gastei com [termo]" (Categoria ou Descrição - Texto)
    match_term = re.search(r'quanto gastei com (.*)', textClean)
    if match_term:
        term = match_term.group(1).replace("?","").strip().capitalize()
        startDate, endDate, _ = parse_dates_from_query("mensal") # Default mensal
        if not startDate: whatsapp_adapter.sendMessage(userId, "❌ Erro período mensal."); return

        # 1. Tenta por Categoria (exata)
        sqlQuery_cat = f"SELECT SUM(valor) FROM transacao WHERE tipo = 'gasto' AND userId = '{userId}' AND lower(categoria) = '{term.lower()}' AND receivedAt BETWEEN '{startDate}' AND '{endDate}'"
        resultados_cat = crud.executeQuery(sqlQuery_cat)
        result_value_cat = resultados_cat[0].get('Resultado') if resultados_cat and 'Resultado' in resultados_cat[0] else None

        # 2. Se não der, tenta por Descrição (parcial)
        if not resultados_cat or result_value_cat is None:
            sqlQuery_desc = f"SELECT SUM(valor) FROM transacao WHERE tipo = 'gasto' AND userId = '{userId}' AND descricao LIKE '%{term}%' AND receivedAt BETWEEN '{startDate}' AND '{endDate}'"
            explanation = f"Mostrando gastos deste mês onde a *descrição* contém '{term}'."
            resultados = crud.executeQuery(sqlQuery_desc)
        else:
            explanation = f"Mostrando gastos deste mês para a *categoria* '{term}'."
            resultados = resultados_cat

        responseMessage = formatQueryResult(resultados)
        if explanation: responseMessage += f"\n\n*Nota:* _{explanation}_" # Só adiciona nota se tiver
        whatsapp_adapter.sendMessage(userId, responseMessage)
        return

    # Se não caiu em nenhum roteador específico
    logging.info(f"Consulta não reconhecida pelos roteadores: {queryText}")
    whatsapp_adapter.sendMessage(userId, "Desculpe, não entendi essa consulta específica. 😅 Tente `resumo`, `gastos por categoria` ou veja `comandos`.")