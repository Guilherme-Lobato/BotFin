# adapters/openai_adapter.py
import json
import logging
import datetime
import re
import base64
import mimetypes
from typing import Optional, List, Dict, Any
from openai import APIError
import config

try:
    import fitz # PyMuPDF
    PYMUPDF_INSTALLED = True
except ImportError:
    PYMUPDF_INSTALLED = False
    logging.warning("PyMuPDF (fitz) não está instalado. Análise de PDF textual desativada. pip install PyMuPDF")


def analyzeTextForTransactions(fullText: str) -> List[Dict[str, Any]]:
    """Analisa texto (potencialmente multi-linhas) e extrai transações/agendamentos."""
    promptSistema = """
    Você é um assistente financeiro. Analise CUIDADOSAMENTE o texto do usuário, linha por linha ou por evento financeiro distinto.
    Extraia TODAS as transações e agendamentos mencionados como um array JSON []. Mesmo que haja múltiplos itens em uma linha, extraia cada um.
    REGRAS:
    - Tipos: "gasto", "entrada", "agendamento_pagamento", "agendamento_recebimento".
    - Datas: Apenas para agendamentos (YYYY-MM-DD). Use o ano atual ou próximo se não especificado.
    - Bancos: Padronize minúsculas.
    - Valores: Extraia apenas números, ignore R$.
    - Se nada financeiro for encontrado em TODO o texto, retorne [].
    - Exemplo multi-linha: "gastei 50 ifood\nrecebi 100 pix" -> extrair DOIS itens.
    - Exemplo mesma linha: "paguei 30 no lanche e 15 no uber" -> extrair DOIS itens.
    """
    responseSchema = {
        "type": "object", "properties": {"transacoes": {"type": "array", "items": {
        "type": "object", "properties": {
            "tipo": {"type": "string", "enum": ["gasto", "entrada", "agendamento_pagamento", "agendamento_recebimento"]},
            "valor": {"type": ["number", "null"]}, "descricao": {"type": ["string", "null"]},
            "banco": {"type": ["string", "null"]}, "data_agendada": {"type": ["string", "null"]}
        }, "required": ["tipo"] } } }, "required": ["transacoes"]
    }
    try:
        response = config.openAiClient.chat.completions.create(
            # --- MODELO ATUALIZADO ---
            model="gpt-4o",
            response_format={"type": "json_object"},
            messages=[ {"role": "system", "content": promptSistema}, {"role": "user", "content": fullText} ],
            tool_choice={"type": "function", "function": {"name": "extractor"}},
            tools=[{"type": "function", "function": {"name": "extractor", "parameters": responseSchema}}]
        )
        if response.choices and response.choices[0].message.tool_calls:
            jsonStr = response.choices[0].message.tool_calls[0].function.arguments
            logging.info(f"IA (Texto/gpt-4o) extraiu: {jsonStr}")
            data = json.loads(jsonStr); return data.get("transacoes", [])
        logging.warning("IA (Texto) não retornou tool_calls."); return []
    except APIError as e: logging.error(f"ERRO API OPENAI (Texto): {e.message}"); return []
    except json.JSONDecodeError as e: logging.error(f"Erro decodificar JSON IA (Texto): {e}"); return []
    except Exception as e: logging.error(f"Erro IA (Texto): {e}", exc_info=True); return []


def transcribeAudio(filePath: str) -> Optional[str]:
    """Transcreve um arquivo de áudio usando Whisper."""
    logging.info(f"Iniciando transcrição para: {filePath}")
    try:
        with open(filePath, "rb") as audioFile:
            transcription = config.openAiClient.audio.transcriptions.create(
                model="whisper-1",
                file=audioFile,
                language="pt"
            )
        logging.info(f"Texto transcrito: {transcription.text}")
        return transcription.text
    except APIError as e:
        logging.error(f"ERRO API OPENAI (Whisper): {e.message}")
        return None
    except Exception as e:
        logging.error(f"Erro inesperado na transcrição: {e}", exc_info=True)
        return None


def analyzeImageOrPdf(filePath: str, existingInfo: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    """Analisa imagem (GPT Vision) ou PDF (extração + GPT)"""
    logging.info(f"Analisando arquivo: {filePath}")
    try:
        mime_type, _ = mimetypes.guess_type(filePath)
        api_content, is_pdf_with_text = [], False

        if mime_type and mime_type.startswith('image/'):
            content_type = "image_url"; model_to_use = "gpt-4o" # Vision usa gpt-4o
            try:
                with open(filePath, "rb") as f: encoded = base64.b64encode(f.read()).decode('utf-8')
                image_url = f"data:{mime_type};base64,{encoded}"
                api_content.append({"type": content_type, content_type: {"url": image_url}})
                logging.info(f"Imagem {filePath} codificada.")
            except Exception as e: logging.error(f"Erro codificar imagem: {e}"); return None
        
        elif mime_type == 'application/pdf' and PYMUPDF_INSTALLED:
            pdf_text = ""; model_to_use = "gpt-4o" # --- USA gpt-4o para analisar texto do PDF ---
            try:
                doc = fitz.open(filePath);
                for page in doc: pdf_text += page.get_text("text");
                doc.close()
                if pdf_text and pdf_text.strip():
                    is_pdf_with_text = True
                    pdf_cleaned = re.sub(r'\s+', ' ', pdf_text).strip()
                    api_content.append({"type": "text", "text": f"PDF:\n{pdf_cleaned[:4000]}"}) # Limite maior
                    logging.info(f"Texto extraído PDF: {filePath} ({len(pdf_cleaned)} chars)")
                else: logging.warning(f"PDF {filePath} sem texto."); return None
            except Exception as e: logging.error(f"Erro processar PDF: {e}"); return None
        else:
            if mime_type == 'application/pdf': logging.warning("PDF recebido, mas PyMuPDF não instalado.")
            else: logging.warning(f"Tipo arquivo não suportado: {mime_type}")
            return None

        # Monta prompt
        if is_pdf_with_text:
            prompt_text = """
            Analise o **texto extraído** deste PDF (boleto, fatura, comprovante).
            Extraia as seguintes informações:
            1.  **Tipo:** 'gasto' ou 'entrada'? (Fatura/Boleto = 'gasto').
            2.  **Valor:** O valor principal/total. APENAS o número.
            3.  **Descrição:** Curta e objetiva (ex: "Fatura CEEE", "Boleto Condomínio"). Max 50 chars.
            4.  **Banco:** Se mencionado (origem, destino, emissor).
            Retorne APENAS um objeto JSON com chaves "tipo", "valor", "descricao", "banco". Use null se não achar.
            """
        else: # Imagem
            prompt_text = """
            Analise esta **imagem** (nota fiscal, comprovante, tela de app).
            Extraia as seguintes informações:
            1.  **Tipo:** 'gasto' ou 'entrada'?
            2.  **Valor:** O valor principal/total. APENAS o número.
            3.  **Descrição:** Curta e objetiva (ex: "Mercado Zaffari", "Pagamento App XYZ"). Max 50 chars.
            4.  **Banco:** Se visível (origem, destino).
            Retorne APENAS um objeto JSON com chaves "tipo", "valor", "descricao", "banco". Use null se não achar.
            """

        if existingInfo:
            prompt_text += "\n\nContexto (usuário):\n"
            if existingInfo.get('tipo'): prompt_text += f"- Tipo: {existingInfo['tipo']}\n"
            if existingInfo.get('valor'): prompt_text += f"- Valor: {existingInfo['valor']}\n"
            if existingInfo.get('descricao'): prompt_text += f"- Descrição: {existingInfo['descricao']}\n"
            if existingInfo.get('banco'): prompt_text += f"- Banco: {existingInfo['banco']}\n"
            prompt_text += "Use o contexto para guiar a extração. Priorize o arquivo para detalhes (descrição, banco), mas priorize a legenda para tipo/valor se houver conflito."

        api_content.insert(0, {"type": "text", "text": prompt_text})

        # Chama a API
        logging.info(f"Chamando modelo '{model_to_use}' para análise do arquivo...")
        response = config.openAiClient.chat.completions.create(
            model=model_to_use, response_format={"type": "json_object"},
            messages=[{"role": "user", "content": api_content}], max_tokens=400
        )

        # Processa resposta
        if response.choices and response.choices[0].message.content:
            json_str = response.choices[0].message.content
            logging.info(f"Resposta IA ({'PDF' if is_pdf_with_text else 'Visão'}/ {model_to_use}): {json_str}")
            try:
                data = json.loads(json_str)
                if isinstance(data, dict) and ("tipo" in data or "valor" in data):
                     data.setdefault("tipo", None); data.setdefault("valor", None)
                     data.setdefault("descricao", None); data.setdefault("banco", None)
                     if data["valor"] is not None:
                         try:
                             valor_str = str(data["valor"]).replace("R$", "").replace(".", "").replace(",", ".").strip()
                             data["valor"] = float(valor_str)
                         except (ValueError, TypeError): data["valor"] = None
                     if data["tipo"] and data["tipo"].lower() not in ["gasto", "entrada"]: data["tipo"] = None
                     return data
                else: logging.warning("JSON IA incompleto."); return None
            except json.JSONDecodeError: logging.error(f"Não decodificou JSON IA: {json_str}"); return None
        logging.warning("IA não retornou conteúdo."); return None

    except APIError as e: logging.error(f"ERRO API OPENAI ({'PDF' if is_pdf_with_text else 'Visão'}): {e.message}"); return None
    except Exception as e: logging.error(f"Erro análise arquivo: {e}", exc_info=True); return None

def getSqlQueryFromText(queryText: str, userId: str) -> dict:
     """Função de fallback para consultas SQL complexas (atualmente desativada)."""
     logging.warning("Função getSqlQueryFromText (IA genérica SQL) chamada, mas desativada.")
     return {"sql_query": None, "explanation": "Desculpe, consultas genéricas complexas ainda não são suportadas."}