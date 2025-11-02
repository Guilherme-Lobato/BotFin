# services/utils.py
import datetime
import re
import logging
from typing import Optional, Tuple
from dateutil.relativedelta import relativedelta

def format_currency(value: Optional[float]) -> str:
    """Formata um valor float para R$ 0,00 (padrão brasileiro)."""
    if value is None: value = 0.0
    return f"R$ {value:,.2f}".replace(",", "_TEMP").replace(".", ",").replace("_TEMP", ".")

def parse_dates_from_query(text: str) -> Tuple[Optional[datetime.datetime], Optional[datetime.datetime], Optional[str]]:
    """Analisa texto para extrair datas (range ou período). Retorna (inicio, fim, nome_periodo)."""
    now = datetime.datetime.now()
    text = text.lower()

    # Padrão 1: Datas explícitas (dd/mm/yy ou dd/mm/yyyy)
    match_range = re.search(r'(?:de|entre)\s+(\d{1,2}/\d{1,2}(?:/\d{2,4})?)\s+até?\s+(\d{1,2}/\d{1,2}(?:/\d{2,4})?)', text)
    if match_range:
        try:
            d1_str, d2_str = match_range.group(1), match_range.group(2)
            # Normaliza datas (adiciona ano atual/século se necessário)
            if len(d1_str.split('/')) == 2: d1_str += f'/{now.year}'
            if len(d2_str.split('/')) == 2: d2_str += f'/{now.year}'
            parts1 = d1_str.split('/'); parts2 = d2_str.split('/')
            if len(parts1[2]) == 2: d1_str = f"{parts1[0]}/{parts1[1]}/20{parts1[2]}"
            if len(parts2[2]) == 2: d2_str = f"{parts2[0]}/{parts2[1]}/20{parts2[2]}"

            start_date = datetime.datetime.strptime(d1_str, '%d/%m/%Y').replace(hour=0, minute=0, second=0)
            end_date = datetime.datetime.strptime(d2_str, '%d/%m/%Y').replace(hour=23, minute=59, second=59)
            if end_date < start_date: end_date = start_date.replace(hour=23, minute=59, second=59) # Garante end >= start
            name = f"de {start_date.strftime('%d/%m/%y')} a {end_date.strftime('%d/%m/%y')}" # Formato dd/mm/aa
            return start_date, end_date, name
        except Exception as e:
            logging.warning(f"Erro ao parsear data range: {e}")
            return None, None, "Erro: Data inválida"

    # Padrão 2: Períodos relativos
    if "hoje" in text or "diario" in text or "diária" in text:
        start = now.replace(hour=0, minute=0, second=0); end = now.replace(hour=23, minute=59, second=59)
        return start, end, "de hoje"
    if "semanal" in text or "semana" in text:
        start = (now - datetime.timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0)
        end = (start + datetime.timedelta(days=6)).replace(hour=23, minute=59, second=59)
        return start, end, "desta semana"
    if "mensal" in text or "mês" in text:
        start = now.replace(day=1, hour=0, minute=0, second=0)
        end = (start + relativedelta(months=1)) - relativedelta(microseconds=1)
        return start, end, "deste mês"
    if "anual" in text or "ano" in text:
        start = now.replace(month=1, day=1, hour=0, minute=0, second=0)
        end = (start + relativedelta(years=1)) - relativedelta(microseconds=1)
        return start, end, "deste ano"

    return None, None, None # Nenhum período válido encontrado