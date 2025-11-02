# services/report_service.py
import logging
import datetime
import os
import io
import re # Para limpar texto do resumo
from typing import Optional, Dict, List, Tuple

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import seaborn as sns
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.colors import Color, black

from db import crud
# --- IMPORTA FUNÇÕES DO NOVO UTILS ---
from services.utils import format_currency # Importa apenas o formatador de moeda
import config

sns.set_theme(style="whitegrid")

PRIMARY_COLOR_DARK = "#006400"
ACCENT_COLOR_YELLOW = "#FFD700"

# --- Funções de Geração de Gráficos ---

def _create_spending_pie_chart(category_data: List[Tuple[str, float]], total_spending: float) -> Optional[io.BytesIO]:
    """Cria um gráfico de pizza (donut) dos gastos por categoria."""
    if not category_data or total_spending <= 0:
        logging.warning("Dados insuficientes para gráfico de pizza.")
        return None

    labels = [cat.capitalize() for cat, _ in category_data]
    sizes = [amount for _, amount in category_data]
    threshold = 0.03
    other_sum = 0.0
    final_labels, final_sizes = [], []
    for label, size in zip(labels, sizes):
        if size / total_spending < threshold: other_sum += size
        else: final_labels.append(label); final_sizes.append(size)
    if other_sum > 0: final_labels.append("Outros"); final_sizes.append(other_sum)

    fig, ax = plt.subplots(figsize=(6, 4))
    colors = sns.color_palette("viridis", len(final_labels))

    wedges, _, autotexts = ax.pie(
        final_sizes, labels=None, autopct='%1.0f%%', startangle=90, colors=colors,
        pctdistance=0.85, wedgeprops=dict(width=0.4, edgecolor='w')
    )

    plt.setp(autotexts, size=8, weight="bold", color="white")
    ax.legend(wedges, final_labels, title="Categorias", loc="center left",
              bbox_to_anchor=(1.05, 0.5), fontsize='small', frameon=False)
    ax.set_title("Distribuição de Gastos por Categoria", fontsize=12, weight='bold', color=PRIMARY_COLOR_DARK)

    buf = io.BytesIO()
    try:
        plt.savefig(buf, format='png', bbox_inches='tight', dpi=150)
        plt.close(fig); buf.seek(0)
        return buf
    except Exception as e:
        logging.error(f"Erro ao salvar gráfico de pizza: {e}", exc_info=True)
        plt.close(fig); return None

def _create_daily_trend_chart(daily_data: Dict[datetime.date, Dict[str, float]],
                              start_date: datetime.datetime, end_date: datetime.datetime) -> Optional[io.BytesIO]:
    """Cria um gráfico de linha: gastos vs. recebimentos diários."""
    if not daily_data:
        logging.warning("Dados insuficientes para gráfico de linha.")
        return None

    dates = sorted(daily_data.keys())
    spending = [daily_data[d]['gasto'] for d in dates]
    income = [daily_data[d]['entrada'] for d in dates]

    fig, ax = plt.subplots(figsize=(7.5, 3.5))

    ax.plot(dates, spending, label="Gastos", color=PRIMARY_COLOR_DARK, marker='o', linestyle='-', linewidth=1.5, markersize=4)
    ax.plot(dates, income, label="Recebimentos", color=ACCENT_COLOR_YELLOW, marker='x', linestyle='--', linewidth=1.5, markersize=5)

    formatter = mticker.FormatStrFormatter('R$%.0f')
    ax.yaxis.set_major_formatter(formatter)
    fig.autofmt_xdate(rotation=30, ha='right')
    ax.xaxis.set_major_locator(plt.MaxNLocator(integer=True, nbins=min(len(dates), 10)))

    ax.set_title("Evolução Diária: Gastos vs. Recebimentos", fontsize=12, weight='bold', color=PRIMARY_COLOR_DARK)
    ax.legend(fontsize='x-small')
    ax.set_ylabel("Valor (R$)", fontsize=9)
    ax.grid(True, linestyle=':', alpha=0.6)
    ax.tick_params(axis='both', which='major', labelsize=8)

    buf = io.BytesIO()
    try:
        plt.savefig(buf, format='png', bbox_inches='tight', dpi=150)
        plt.close(fig); buf.seek(0)
        return buf
    except Exception as e:
        logging.error(f"Erro ao salvar gráfico de linha: {e}", exc_info=True)
        plt.close(fig); return None

# --- Função Principal de Geração do PDF ---

def generatePdfReport(userId: str, startDate: datetime.datetime, endDate: datetime.datetime, periodName: str, summary_text: str) -> Optional[str]:
    """Gera relatório PDF com resumo (texto recebido) e gráficos. Retorna path do arquivo."""
    logging.info(f"Gerando PDF para {userId} ({periodName})...")
    try:
        # Busca apenas os dados para os GRÁFICOS
        summary_data_for_charts = crud.getSpendingTotalsAndTopCategory(userId, startDate, endDate)
        category_spending = crud.getSpendingByCategory(userId, startDate, endDate)
        daily_totals = crud.getDailyTotals(userId, startDate, endDate)

        # Gera as imagens dos gráficos
        pie_chart_buffer = _create_spending_pie_chart(category_spending, summary_data_for_charts['totalSpending'])
        line_chart_buffer = _create_daily_trend_chart(daily_totals, startDate, endDate)

        # Configura o documento PDF
        timestamp = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
        safe_period_name = re.sub(r'[<>:"/\\|?*]', '_', periodName) # Remove caracteres inválidos do nome
        pdf_filename = f"Relatorio_BotFin_{userId}_{safe_period_name}_{timestamp}.pdf"
        pdf_filepath = os.path.join(config.uploadsFolder, pdf_filename)

        doc = SimpleDocTemplate(pdf_filepath, pagesize=A4, topMargin=0.5*inch, bottomMargin=0.5*inch, leftMargin=0.75*inch, rightMargin=0.75*inch)
        styles = getSampleStyleSheet()
        story = []

        # Título
        title_style = styles['h1']; title_style.alignment = 1; title_style.textColor = Color(0, 0.39, 0) # Verde escuro
        story.append(Paragraph("BotFin - Relatório Financeiro", title_style))
        story.append(Spacer(1, 0.15*inch))

        # Período
        period_style = styles['h3']; period_style.alignment = 1; period_style.textColor = black
        story.append(Paragraph(f"Período: {periodName.replace('de ', '')}", period_style))
        story.append(Spacer(1, 0.25*inch))

        # Resumo em Texto (recebido como argumento)
        summary_parts = summary_text.split('\n\n')
        normal_style = styles['Normal']; normal_style.fontSize = 10; normal_style.leading = 14
        for part in summary_parts:
             part_cleaned = re.sub(r'📊 \*Resumo \([^)]+\):?\*?\n*', '', part).strip() # Remove título original
             if part_cleaned:
                 part_formatted = part_cleaned.replace("*", "<b>").replace("_", "<i>")
                 part_formatted = re.sub(r'[💸💰📈📉]', '', part_formatted).strip() # Remove emojis
                 story.append(Paragraph(part_formatted, normal_style))
                 story.append(Spacer(1, 0.1*inch))
        story.append(Spacer(1, 0.25*inch))

        # Gráfico de Pizza
        if pie_chart_buffer:
            logging.info("Adicionando gráfico de pizza..."); pie_img = Image(pie_chart_buffer, width=5*inch, height=3.3*inch, hAlign='CENTER')
            story.append(pie_img); story.append(Spacer(1, 0.25*inch))
        else:
            logging.info("Gráfico pizza não gerado."); story.append(Paragraph("<i>(Sem dados para gráfico de gastos por categoria)</i>", normal_style)); story.append(Spacer(1, 0.25*inch))

        # Gráfico de Linha
        if line_chart_buffer:
            logging.info("Adicionando gráfico de linha..."); line_img = Image(line_chart_buffer, width=7*inch, height=3.5*inch, hAlign='CENTER')
            story.append(line_img)
        else:
            logging.info("Gráfico linha não gerado."); story.append(Paragraph("<i>(Sem dados para gráfico de evolução diária)</i>", normal_style))

        # Constrói (salva) o PDF
        logging.info(f"Construindo PDF: {pdf_filepath}...")
        doc.build(story)
        logging.info("PDF gerado.")
        return pdf_filepath

    except Exception as e:
        logging.error(f"Erro CRÍTICO ao gerar PDF: {e}", exc_info=True)
        # Tenta limpar buffers se falhar
        if 'pie_chart_buffer' in locals() and pie_chart_buffer: pie_chart_buffer.close()
        if 'line_chart_buffer' in locals() and line_chart_buffer: line_chart_buffer.close()
        return None