
# Importa ferramentas do sistema operacional
import os

# Importa o conector MySQL
import mysql.connector

# Importa a ferramenta para ler o arquivo .env
from dotenv import load_dotenv


# Carrega as configurações do arquivo .env
load_dotenv()


# Cria a função de conexão
def conectar():

    # Lê as configurações do banco
    host = os.getenv("DB_HOST")
    porta = os.getenv("DB_PORT")
    usuario = os.getenv("DB_USER")
    senha = os.getenv("DB_PASSWORD")
    banco = os.getenv("DB_NAME")

    # Verifica se as configurações existem
    if not all([host, porta, usuario, senha, banco]):
        raise ValueError(
            "Verifique as configurações do arquivo .env"
        )

    # Estabelece a conexão com MySQL
    conexao = mysql.connector.connect(

        host=host,
        port=int(porta),
        user=usuario,
        password=senha,
        database=banco

    )

    # Retorna a conexão estabelecida
    return conexao
