
# Importa nossa função de conexão
from database import conectar

# Importa o tratamento de erros do MySQL
from mysql.connector import Error


# Inicializa a conexão
conexao = None

try:

    # Tenta conectar ao banco
    conexao = conectar()

    print("Conexão com MySQL realizada com sucesso!")

    # Cria um cursor para executar SQL
    cursor = conexao.cursor()

    # Consulta o banco e a versão do MySQL
    cursor.execute("SELECT DATABASE(), VERSION()")

    # Recebe o resultado
    resultado = cursor.fetchone()

    print("Banco conectado:", resultado[0])
    print("Versão MySQL:", resultado[1])

    cursor.close()

except (Error, ValueError) as erro:

    print("Erro na conexão:", erro)

finally:

    # Fecha a conexão ao terminar
    if conexao is not None and conexao.is_connected():
        conexao.close()
        print("Conexão encerrada.")
