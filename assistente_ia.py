
import json
import os

from dotenv import load_dotenv
from openai import OpenAI


# Carrega as configurações do arquivo .env
load_dotenv()


def gerar_resposta(pergunta, contexto_financeiro=None):
    """
    Envia uma pergunta e os dados financeiros para a IA.
    Retorna a resposta em texto.
    """

    # Verifica se a pergunta foi preenchida
    if not isinstance(pergunta, str) or not pergunta.strip():
        raise ValueError("A pergunta não pode estar vazia.")

    # Recupera o modelo configurado no .env
    modelo = os.getenv("OPENAI_MODEL")

    if not modelo:
        raise RuntimeError(
            "A variável OPENAI_MODEL não está configurada."
        )

    # Converte os dados financeiros para JSON
    contexto = json.dumps(
        contexto_financeiro or {},
        ensure_ascii=False,
        default=str
    )

    # Cria o cliente de comunicação com a OpenAI
    cliente = OpenAI()

    # Envia a solicitação para a inteligência artificial
    resposta = cliente.responses.create(
        model=modelo,

        instructions=(
            "Você é o Assistente Financeiro do Meu Financeiro. "
            "Responda em português do Brasil, com clareza e objetividade. "
            "Utilize somente os dados fornecidos no contexto. "
            "Nunca invente valores, datas ou movimentações. "
            "Se não houver informações suficientes, explique isso ao usuário. "
            "Não execute operações financeiras nem altere registros."
        ),

        input=(
            "Dados financeiros do usuário:\n"
            f"{contexto}\n\n"
            "Pergunta do usuário:\n"
            f"{pergunta.strip()}"
        ),

        max_output_tokens=500,
        store=False
    )

    # Retorna somente o texto produzido pela IA
    return resposta.output_text
