
# Importa as ferramentas necessárias


from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for
)

from database import conectar

from datetime import date

from decimal import Decimal, InvalidOperation

from mysql.connector import Error



# Cria a aplicação Flask

app = Flask(__name__)



# =====================================
# FUNÇÃO PARA FORMATAR VALORES EM REAIS
# =====================================

def formatar_moeda(valor):

    valor = Decimal(str(valor or 0))

    valor_formatado = f"{valor:,.2f}"

    valor_formatado = (
        valor_formatado
        .replace(",", "X")
        .replace(".", ",")
        .replace("X", ".")
    )

    return f"R$ {valor_formatado}"


# =====================================
# CONVERTER VALORES NO PADRÃO BRASILEIRO
# =====================================

def converter_valor(valor_texto):

    texto = valor_texto.strip()

    texto = texto.replace("R$", "").replace(" ", "")

    if not texto:
        raise ValueError("Informe o valor da receita.")

    if "." in texto and "," in texto:

        if texto.rfind(",") > texto.rfind("."):

            texto = texto.replace(".", "").replace(",", ".")

        else:

            texto = texto.replace(",", "")

    elif "," in texto:

        partes = texto.split(",")

        if len(partes) == 2 and len(partes[1]) == 3:

            texto = "".join(partes)

        elif len(partes) == 2:

            texto = partes[0] + "." + partes[1]

        else:

            texto = "".join(partes)

    elif "." in texto:

        partes = texto.split(".")

        if len(partes) == 2 and len(partes[1]) == 3:

            texto = "".join(partes)

        elif len(partes) > 2:

            texto = "".join(partes)

    valor = Decimal(texto)

    return valor.quantize(Decimal("0.01"))


# =====================================
# PÁGINA INICIAL
# =====================================

@app.route("/")
def inicio():

    # Identifica o mês atual

    hoje = date.today()

    inicio_mes = hoje.replace(day=1)

    if hoje.month == 12:
        proximo_mes = date(hoje.year + 1, 1, 1)
    else:
        proximo_mes = date(hoje.year, hoje.month + 1, 1)

    meses = [
        "Janeiro", "Fevereiro", "Março",
        "Abril", "Maio", "Junho",
        "Julho", "Agosto", "Setembro",
        "Outubro", "Novembro", "Dezembro"
    ]

    mes_atual = f"{meses[hoje.month - 1]} de {hoje.year}"

    conexao = None
    cursor = None

    try:

        # Conecta ao MySQL

        conexao = conectar()

        cursor = conexao.cursor(dictionary=True)


        # =====================================
        # CONSULTA AS RECEITAS DO MÊS
        # =====================================

        cursor.execute("""
            SELECT COALESCE(SUM(valor), 0) AS total
            FROM receitas
            WHERE data_recebimento >= %s
            AND data_recebimento < %s
        """, (inicio_mes, proximo_mes))

        receitas_total = cursor.fetchone()["total"] or Decimal("0.00")


        # =====================================
        # CONSULTA AS DESPESAS POR CATEGORIA
        # =====================================

        cursor.execute("""
            SELECT
                c.tipo,
                COALESCE(SUM(m.valor), 0) AS total

            FROM (

                SELECT
                    d.categoria_id,
                    d.valor

                FROM despesas d

                WHERE d.data_despesa >= %s
                AND d.data_despesa < %s

                UNION ALL

                SELECT
                    cc.categoria_id,
                    pc.valor

                FROM parcelas_cartao pc

                INNER JOIN faturas f
                    ON f.id = pc.fatura_id

                INNER JOIN compras_cartao cc
                    ON cc.id = pc.compra_id

                WHERE f.mes_referencia >= %s
                AND f.mes_referencia < %s

            ) AS m

            INNER JOIN categorias c
                ON c.id = m.categoria_id

            GROUP BY c.tipo

        """, (
            inicio_mes,
            proximo_mes,
            inicio_mes,
            proximo_mes
        ))

        categorias = cursor.fetchall()

        essenciais = Decimal("0.00")
        nao_essenciais = Decimal("0.00")

        for categoria in categorias:

            if categoria["tipo"] == "ESSENCIAL":
                essenciais = categoria["total"]

            elif categoria["tipo"] == "NAO_ESSENCIAL":
                nao_essenciais = categoria["total"]


        # =====================================
        # CONSULTA AS PARCELAS DOS CARTÕES
        # =====================================

        cursor.execute("""
            SELECT COALESCE(SUM(pc.valor), 0) AS total

            FROM parcelas_cartao pc

            INNER JOIN faturas f
                ON f.id = pc.fatura_id

            WHERE f.mes_referencia >= %s
            AND f.mes_referencia < %s

        """, (inicio_mes, proximo_mes))

        compras_cartao = cursor.fetchone()["total"] or Decimal("0.00")


        # =====================================
        # CALCULA O RESULTADO FINANCEIRO
        # =====================================

        despesas_total = essenciais + nao_essenciais

        resultado_mes = receitas_total - despesas_total


  
        # =====================================
        # CALCULA O GRÁFICO
        # =====================================

        if despesas_total > 0:

            essenciais_graus = float(
                (essenciais / despesas_total) * Decimal("360")
            )

            grafico_despesas = (
                f"conic-gradient("
                f"#16A36A 0deg {essenciais_graus}deg, "
                f"#E9A23B {essenciais_graus}deg 360deg)"
            )

        else:

            grafico_despesas = (
                "conic-gradient(#E8EDF3 0deg 360deg)"
            )


        # =====================================
        # CONSULTA AS ÚLTIMAS MOVIMENTAÇÕES
        # =====================================

        cursor.execute("""
            SELECT
                tipo_movimentacao,
                descricao,
                valor,
                data_movimentacao,
                categoria

            FROM (

                SELECT
                    'RECEITA' AS tipo_movimentacao,
                    r.descricao,
                    r.valor,
                    r.data_recebimento AS data_movimentacao,
                    'Receita' AS categoria,
                    r.id AS ordem_id

                FROM receitas r

                UNION ALL

                SELECT
                    'DESPESA' AS tipo_movimentacao,
                    d.descricao,
                    d.valor,
                    d.data_despesa AS data_movimentacao,
                    c.nome AS categoria,
                    d.id AS ordem_id

                FROM despesas d

                INNER JOIN categorias c
                    ON c.id = d.categoria_id

            ) AS movimentacoes

            ORDER BY data_movimentacao DESC, ordem_id DESC

            LIMIT 10
        """)

        movimentacoes = cursor.fetchall()


        # =====================================
        # FORMATA AS MOVIMENTAÇÕES
        # =====================================

        for movimentacao in movimentacoes:

            movimentacao["valor_formatado"] = formatar_moeda(
                movimentacao["valor"]
            )

            movimentacao["data_formatada"] = (
                movimentacao["data_movimentacao"].strftime("%d/%m/%Y")
            )

            if movimentacao["tipo_movimentacao"] == "RECEITA":

                movimentacao["tipo_label"] = "Receita"
                movimentacao["sinal"] = "+"

            else:

                movimentacao["tipo_label"] = "Despesa"
                movimentacao["sinal"] = "-"


        # =====================================
        # ENVIA OS DADOS PARA O HTML
        # =====================================

        return render_template(
            "index.html",
            mes_atual=mes_atual,
            receitas_total=formatar_moeda(receitas_total),
            despesas_total=formatar_moeda(despesas_total),
            resultado_mes=formatar_moeda(resultado_mes),
            essenciais_total=formatar_moeda(essenciais),
            nao_essenciais_total=formatar_moeda(nao_essenciais),
            compras_cartao_total=formatar_moeda(compras_cartao),
            grafico_despesas=grafico_despesas,
            movimentacoes=movimentacoes
        )


    finally:
        # Fecha o cursor e a conexão
        if cursor is not None:
            cursor.close()

        if conexao is not None and conexao.is_connected():
            conexao.close()


# =====================================
# CADASTRO DE SALARIOS E RECEITAS
# =====================================

@app.route("/receitas", methods=["GET", "POST"])
def gerenciar_receitas():

    mensagem = None
    erro = None

    # Verifica se o formulário foi enviado

    if request.method == "POST":

        descricao = request.form.get("descricao", "").strip()

        tipo = request.form.get("tipo", "")

        valor_texto = request.form.get("valor", "")

        data_texto = request.form.get("data_recebimento", "")

        observacoes = request.form.get("observacoes", "").strip()

        conexao = None
        cursor = None

        try:

            # Valida a descrição

            if not descricao:
                raise ValueError("Informe a descrição da receita.")

            # Valida o tipo de receita

            if tipo not in ["SALARIO", "RENDA_EXTRA", "OUTRA"]:
                raise ValueError("Selecione um tipo de receita válido.")

            # Converte o valor para decimal

            valor = converter_valor(valor_texto)

            if valor <= 0:
                raise ValueError("O valor precisa ser maior que zero.")

            # Converte a data

            data_recebimento = date.fromisoformat(data_texto)

            # Conecta ao banco de dados

            conexao = conectar()

            cursor = conexao.cursor()

            # Insere a receita no MySQL

            cursor.execute("""
                INSERT INTO receitas (
                    descricao,
                    tipo,
                    valor,
                    data_recebimento,
                    observacoes
                )
                VALUES (%s, %s, %s, %s, %s)
            """, (
                descricao,
                tipo,
                valor,
                data_recebimento,
                observacoes or None
            ))

            # Confirma a gravação

            conexao.commit()

            # Redireciona após salvar

            return redirect(
                url_for("gerenciar_receitas", salvo="1")
            )

        except (InvalidOperation, ValueError) as erro_validacao:

            erro = str(erro_validacao)

        except Error as erro_banco:

            print("Erro MySQL:", erro_banco)

            erro = "Não foi possível salvar. Verifique o banco de dados."

        finally:

            if cursor is not None:
                cursor.close()

            if conexao is not None and conexao.is_connected():
                conexao.close()


    # =====================================
    # CONSULTA AS RECEITAS CADASTRADAS
    # =====================================

    conexao = None
    cursor = None

    receitas = []

    try:

        conexao = conectar()

        cursor = conexao.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                id,
                descricao,
                tipo,
                valor,
                data_recebimento,
                observacoes

            FROM receitas

            ORDER BY data_recebimento DESC, id DESC

            LIMIT 50
        """)

        receitas = cursor.fetchall()

    except Error as erro_banco:

        print("Erro ao consultar receitas:", erro_banco)

        erro = erro or "Não foi possível consultar as receitas."

    finally:

        if cursor is not None:
            cursor.close()

        if conexao is not None and conexao.is_connected():
            conexao.close()


    # Prepara os valores para exibição

    tipos = {
        "SALARIO": "Salário",
        "RENDA_EXTRA": "Renda extra",
        "OUTRA": "Outra receita"
    }

    for receita in receitas:

        receita["valor_formatado"] = formatar_moeda(
            receita["valor"]
        )

        receita["data_formatada"] = (
            receita["data_recebimento"].strftime("%d/%m/%Y")
        )

        receita["tipo_label"] = tipos.get(
            receita["tipo"],
            receita["tipo"]
        )


    if request.args.get("salvo") == "1":
        mensagem = "Receita cadastrada com sucesso!"


    return render_template(
        "receitas.html",
        receitas=receitas,
        hoje=date.today().isoformat(),
        mensagem=mensagem,
        erro=erro
    )


# =====================================
# CADASTRO DE GASTOS ESSENCIAIS
# =====================================

@app.route("/gastos-essenciais", methods=["GET", "POST"])
def gerenciar_gastos_essenciais():

    mensagem = None
    erro = None

    # Verifica se o formulário foi enviado

    if request.method == "POST":

        descricao = request.form.get("descricao", "").strip()

        categoria_id_texto = request.form.get("categoria_id", "")

        valor_texto = request.form.get("valor", "")

        data_despesa_texto = request.form.get("data_despesa", "")

        forma_pagamento = request.form.get("forma_pagamento", "")

        observacoes = request.form.get("observacoes", "").strip()

        conexao = None
        cursor = None

        try:

            # Valida a descrição

            if not descricao:
                raise ValueError("Informe a descrição da despesa.")

            # Valida a categoria

            categoria_id = int(categoria_id_texto)

            # Converte o valor para decimal

            valor = converter_valor(valor_texto)

            if valor <= 0:
                raise ValueError("O valor precisa ser maior que zero.")

            # Converte a data

            data_despesa = date.fromisoformat(data_despesa_texto)

            # Valida a forma de pagamento

            formas_validas = [
                "PIX",
                "DEBITO",
                "DINHEIRO",
                "TRANSFERENCIA",
                "BOLETO",
                "OUTRO"
            ]

            if forma_pagamento not in formas_validas:
                raise ValueError("Selecione uma forma de pagamento válida.")

            # Conecta ao MySQL

            conexao = conectar()

            cursor = conexao.cursor()

            # Confirma que a categoria é essencial

            cursor.execute("""
                SELECT id
                FROM categorias
                WHERE id = %s
                AND tipo = 'ESSENCIAL'
                AND ativa = TRUE
            """, (categoria_id,))

            categoria = cursor.fetchone()

            if categoria is None:
                raise ValueError("Selecione uma categoria essencial válida.")

            # Registra a despesa

            cursor.execute("""
                INSERT INTO despesas (
                    categoria_id,
                    descricao,
                    valor,
                    data_despesa,
                    forma_pagamento,
                    observacoes
                )
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (
                categoria_id,
                descricao,
                valor,
                data_despesa,
                forma_pagamento,
                observacoes or None
            ))

            # Confirma a gravação

            conexao.commit()

            return redirect(
                url_for("gerenciar_gastos_essenciais", salvo="1")
            )

        except (InvalidOperation, ValueError) as erro_validacao:

            erro = str(erro_validacao)

        except Error as erro_banco:

            print("Erro MySQL:", erro_banco)

            if conexao is not None and conexao.is_connected():
                conexao.rollback()

            erro = "Não foi possível salvar a despesa."

        finally:

            if cursor is not None:
                cursor.close()

            if conexao is not None and conexao.is_connected():
                conexao.close()


    # =====================================
    # CONSULTAR CATEGORIAS ESSENCIAIS
    # =====================================

    conexao = None
    cursor = None

    categorias = []
    despesas = []

    try:

        conexao = conectar()

        cursor = conexao.cursor(dictionary=True)

        # Busca as categorias cadastradas

        cursor.execute("""
            SELECT id, nome
            FROM categorias
            WHERE tipo = 'ESSENCIAL'
            AND ativa = TRUE
            ORDER BY nome
        """)

        categorias = cursor.fetchall()


        # Busca as últimas despesas

        cursor.execute("""
            SELECT
                d.id,
                d.descricao,
                d.valor,
                d.data_despesa,
                d.forma_pagamento,
                c.nome AS categoria

            FROM despesas d

            INNER JOIN categorias c
                ON c.id = d.categoria_id

            WHERE c.tipo = 'ESSENCIAL'

            ORDER BY d.data_despesa DESC, d.id DESC

            LIMIT 50
        """)

        despesas = cursor.fetchall()

    except Error as erro_banco:

        print("Erro ao consultar despesas:", erro_banco)

        erro = erro or "Não foi possível consultar as despesas."

    finally:

        if cursor is not None:
            cursor.close()

        if conexao is not None and conexao.is_connected():
            conexao.close()


    # =====================================
    # FORMATAR INFORMAÇÕES
    # =====================================

    formas = {
        "PIX": "PIX",
        "DEBITO": "Débito",
        "DINHEIRO": "Dinheiro",
        "TRANSFERENCIA": "Transferência",
        "BOLETO": "Boleto",
        "OUTRO": "Outro"
    }

    for despesa in despesas:

        despesa["valor_formatado"] = formatar_moeda(
            despesa["valor"]
        )

        despesa["data_formatada"] = (
            despesa["data_despesa"].strftime("%d/%m/%Y")
        )

        despesa["forma_label"] = formas.get(
            despesa["forma_pagamento"],
            despesa["forma_pagamento"]
        )


    if request.args.get("salvo") == "1":

        mensagem = "Despesa essencial cadastrada com sucesso!"


    return render_template(
        "gastos_essenciais.html",
        categorias=categorias,
        despesas=despesas,
        hoje=date.today().isoformat(),
        mensagem=mensagem,
        erro=erro
    )

@app.route("/gastos-nao-essenciais", methods=["GET", "POST"])
def gerenciar_gastos_nao_essenciais():
    mensagem = None
    erro = None

    # Verifica se o formulário foi enviado

    if request.method == "POST":

        descricao = request.form.get("descricao", "").strip()

        categoria_id_texto = request.form.get("categoria_id", "")

        valor_texto = request.form.get("valor", "")

        data_despesa_texto = request.form.get("data_despesa", "")

        forma_pagamento = request.form.get("forma_pagamento", "")

        observacoes = request.form.get("observacoes", "").strip()

        conexao = None
        cursor = None

        try:

            # Valida a descrição

            if not descricao:
                raise ValueError("Informe a descrição da despesa.")

            # Valida a categoria

            categoria_id = int(categoria_id_texto)

            # Converte o valor para decimal

            valor = converter_valor(valor_texto)

            if valor <= 0:
                raise ValueError("O valor precisa ser maior que zero.")

            # Converte a data

            data_despesa = date.fromisoformat(data_despesa_texto)

            # Valida a forma de pagamento

            formas_validas = [
                "PIX",
                "DEBITO",
                "DINHEIRO",
                "TRANSFERENCIA",
                "BOLETO",
                "OUTRO"
            ]

            if forma_pagamento not in formas_validas:
                raise ValueError("Selecione uma forma de pagamento válida.")

            # Conecta ao MySQL

            conexao = conectar()

            cursor = conexao.cursor()

            # Confirma que a categoria é essencial

            cursor.execute("""
                SELECT id
                FROM categorias
                WHERE id = %s
                AND tipo = 'NAO_ESSENCIAL'
                AND ativa = TRUE
            """, (categoria_id,))

            categoria = cursor.fetchone()

            if categoria is None:
                raise ValueError("Selecione uma categoria não essencial válida.")

            # Registra a despesa

            cursor.execute("""
                INSERT INTO despesas (
                    categoria_id,
                    descricao,
                    valor,
                    data_despesa,
                    forma_pagamento,
                    observacoes
                )
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (
                categoria_id,
                descricao,
                valor,
                data_despesa,
                forma_pagamento,
                observacoes or None
            ))

            # Confirma a gravação

            conexao.commit()

            return redirect(
                url_for("gerenciar_gastos_nao_essenciais", salvo="1")
            )

        except (InvalidOperation, ValueError) as erro_validacao:

            erro = str(erro_validacao)

        except Error as erro_banco:

            print("Erro MySQL:", erro_banco)

            if conexao is not None and conexao.is_connected():
                conexao.rollback()

            erro = "Não foi possível salvar a despesa."

        finally:

            if cursor is not None:
                cursor.close()

            if conexao is not None and conexao.is_connected():
                conexao.close()


    # =====================================
    # CONSULTAR CATEGORIAS ESSENCIAIS
    # =====================================

    conexao = None
    cursor = None

    categorias = []
    despesas = []

    try:

        conexao = conectar()

        cursor = conexao.cursor(dictionary=True)

        # Busca as categorias cadastradas

        cursor.execute("""
            SELECT id, nome
            FROM categorias
            WHERE tipo = 'NAO_ESSENCIAL'
            AND ativa = TRUE
            ORDER BY nome
        """)

        categorias = cursor.fetchall()


        # Busca as últimas despesas

        cursor.execute("""
            SELECT
                d.id,
                d.descricao,
                d.valor,
                d.data_despesa,
                d.forma_pagamento,
                c.nome AS categoria

            FROM despesas d

            INNER JOIN categorias c
                ON c.id = d.categoria_id

            WHERE c.tipo = 'NAO_ESSENCIAL'

            ORDER BY d.data_despesa DESC, d.id DESC

            LIMIT 50
        """)

        despesas = cursor.fetchall()

    except Error as erro_banco:

        print("Erro ao consultar despesas:", erro_banco)

        erro = erro or "Não foi possível consultar as despesas."

    finally:

        if cursor is not None:
            cursor.close()

        if conexao is not None and conexao.is_connected():
            conexao.close()


    # =====================================
    # FORMATAR INFORMAÇÕES
    # =====================================

    formas = {
        "PIX": "PIX",
        "DEBITO": "Débito",
        "DINHEIRO": "Dinheiro",
        "TRANSFERENCIA": "Transferência",
        "BOLETO": "Boleto",
        "OUTRO": "Outro"
    }

    for despesa in despesas:

        despesa["valor_formatado"] = formatar_moeda(
            despesa["valor"]
        )

        despesa["data_formatada"] = (
            despesa["data_despesa"].strftime("%d/%m/%Y")
        )

        despesa["forma_label"] = formas.get(
            despesa["forma_pagamento"],
            despesa["forma_pagamento"]
        )


    if request.args.get("salvo") == "1":

        mensagem = "Despesa não essencial cadastrada com sucesso!"


    return render_template(
        "gastos_nao_essenciais.html",
        categorias=categorias,
        despesas=despesas,
        hoje=date.today().isoformat(),
        mensagem=mensagem,
        erro=erro
    )


# =====================================
# CADASTRO E CONSULTA DE CARTÕES
# =====================================

@app.route("/cartoes", methods=["GET", "POST"])
def gerenciar_cartoes():

    mensagem = None
    erro = None

    # Processa o formulário quando enviado
    if request.method == "POST":

        nome = request.form.get("nome", "").strip()
        bandeira = request.form.get("bandeira", "")
        ultimos_quatro = request.form.get("ultimos_quatro", "").strip()
        limite_texto = request.form.get("limite", "")
        dia_fechamento_texto = request.form.get("dia_fechamento", "")
        dia_vencimento_texto = request.form.get("dia_vencimento", "")

        conexao = None
        cursor = None

        try:

            # Valida o nome
            if not nome:
                raise ValueError("Informe o nome do cartão.")

            # Valida a bandeira
            bandeiras_validas = [
                "Visa",
                "Mastercard",
                "Elo",
                "American Express",
                "Hipercard",
                "Outra"
            ]

            if bandeira not in bandeiras_validas:
                raise ValueError("Selecione uma bandeira válida.")

            # Valida os últimos quatro dígitos
            if len(ultimos_quatro) != 4 or not ultimos_quatro.isdigit():
                raise ValueError("Informe exatamente quatro números.")

            # Converte e valida o limite
            limite = converter_valor(limite_texto)

            if limite <= 0:
                raise ValueError("O limite precisa ser maior que zero.")

            # Converte os dias
            try:
                dia_fechamento = int(dia_fechamento_texto)
                dia_vencimento = int(dia_vencimento_texto)
            except ValueError:
                raise ValueError("Informe os dias de fechamento e vencimento.")

            # Valida os dias
            if not 1 <= dia_fechamento <= 31:
                raise ValueError("O fechamento deve ser entre 1 e 31.")

            if not 1 <= dia_vencimento <= 31:
                raise ValueError("O vencimento deve ser entre 1 e 31.")

            # Conecta ao banco de dados
            conexao = conectar()
            cursor = conexao.cursor()

            # Salva o cartão no MySQL
            cursor.execute("""
                INSERT INTO cartoes (
                    nome,
                    bandeira,
                    ultimos_quatro,
                    limite,
                    dia_fechamento,
                    dia_vencimento,
                    ativo
                )
                VALUES (%s, %s, %s, %s, %s, %s, TRUE)
            """, (
                nome,
                bandeira,
                ultimos_quatro,
                limite,
                dia_fechamento,
                dia_vencimento
            ))

            conexao.commit()

            return redirect(
                url_for("gerenciar_cartoes", salvo="1")
            )

        except (InvalidOperation, ValueError) as erro_validacao:

            erro = str(erro_validacao)

        except Error as erro_banco:

            print("Erro ao cadastrar cartão:", erro_banco)

            if conexao is not None and conexao.is_connected():
                conexao.rollback()

            erro = "Não foi possível cadastrar o cartão."

        finally:

            if cursor is not None:
                cursor.close()

            if conexao is not None and conexao.is_connected():
                conexao.close()

    # Consulta os cartões cadastrados
    conexao = None
    cursor = None
    cartoes = []

    try:

        conexao = conectar()
        cursor = conexao.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                id,
                nome,
                bandeira,
                ultimos_quatro,
                limite,
                dia_fechamento,
                dia_vencimento,
                ativo
            FROM cartoes
            ORDER BY ativo DESC, nome ASC
        """)

        cartoes = cursor.fetchall()

    except Error as erro_banco:

        print("Erro ao consultar cartões:", erro_banco)

        erro = erro or "Não foi possível consultar os cartões."

    finally:

        if cursor is not None:
            cursor.close()

        if conexao is not None and conexao.is_connected():
            conexao.close()

    # Formata os limites para exibição
    for cartao in cartoes:
        cartao["limite_formatado"] = formatar_moeda(
            cartao["limite"]
        )

    if request.args.get("salvo") == "1":
        mensagem = "Cartão cadastrado com sucesso!"

    return render_template(
        "cartoes.html",
        cartoes=cartoes,
        mensagem=mensagem,
        erro=erro
    )

# =====================================
# RELATÓRIOS FINANCEIROS
# =====================================

@app.route("/relatorios")
def relatorios():

    # Identifica o mês e o ano selecionados
    hoje = date.today()

    mes_selecionado = request.args.get(
        "mes",
        default=hoje.month,
        type=int
    )

    ano_selecionado = request.args.get(
        "ano",
        default=hoje.year,
        type=int
    )

    # Valida os filtros recebidos
    if mes_selecionado < 1 or mes_selecionado > 12:
        mes_selecionado = hoje.month

    if ano_selecionado < 2000 or ano_selecionado > 2100:
        ano_selecionado = hoje.year

    # Define o início e o fim do período
    inicio_mes = date(ano_selecionado, mes_selecionado, 1)

    if mes_selecionado == 12:
        proximo_mes = date(ano_selecionado + 1, 1, 1)
    else:
        proximo_mes = date(
            ano_selecionado,
            mes_selecionado + 1,
            1
        )

    # Lista de meses para o filtro
    meses = [
        (1, "Janeiro"),
        (2, "Fevereiro"),
        (3, "Março"),
        (4, "Abril"),
        (5, "Maio"),
        (6, "Junho"),
        (7, "Julho"),
        (8, "Agosto"),
        (9, "Setembro"),
        (10, "Outubro"),
        (11, "Novembro"),
        (12, "Dezembro")
    ]

    # Lista de anos disponíveis
    anos = list(range(hoje.year - 5, hoje.year + 2))

    if ano_selecionado not in anos:
        anos.append(ano_selecionado)
        anos.sort()

    # Valores iniciais
    receitas_total = Decimal("0.00")
    essenciais = Decimal("0.00")
    nao_essenciais = Decimal("0.00")
    compras_cartao = Decimal("0.00")

    despesas_por_categoria = []
    movimentacoes = []
    erro = None

    conexao = None
    cursor = None

    try:

        # Conecta ao banco de dados
        conexao = conectar()
        cursor = conexao.cursor(dictionary=True)

        # =====================================
        # CONSULTA AS RECEITAS
        # =====================================

        cursor.execute("""
            SELECT COALESCE(SUM(valor), 0) AS total
            FROM receitas
            WHERE data_recebimento >= %s
            AND data_recebimento < %s
        """, (inicio_mes, proximo_mes))

        receitas_total = (
            cursor.fetchone()["total"] or Decimal("0.00")
        )

        # =====================================
        # CONSULTA AS DESPESAS POR CATEGORIA
        # =====================================

        cursor.execute("""
            SELECT
                c.id AS categoria_id,
                c.nome AS categoria,
                c.tipo,
                SUM(m.valor) AS total

            FROM (

                SELECT
                    d.categoria_id,
                    d.valor

                FROM despesas d

                WHERE d.data_despesa >= %s
                AND d.data_despesa < %s

                UNION ALL

                SELECT
                    cc.categoria_id,
                    pc.valor

                FROM parcelas_cartao pc

                INNER JOIN faturas f
                    ON f.id = pc.fatura_id

                INNER JOIN compras_cartao cc
                    ON cc.id = pc.compra_id

                WHERE f.mes_referencia >= %s
                AND f.mes_referencia < %s

            ) AS m

            INNER JOIN categorias c
                ON c.id = m.categoria_id

            GROUP BY c.id, c.nome, c.tipo

            ORDER BY total DESC

        """, (
            inicio_mes,
            proximo_mes,
            inicio_mes,
            proximo_mes
        ))

        despesas_por_categoria = cursor.fetchall()

        # Calcula os totais de cada tipo de despesa
        for categoria in despesas_por_categoria:

            total = categoria["total"] or Decimal("0.00")

            categoria["tipo_label"] = (
                "Essencial"
                if categoria["tipo"] == "ESSENCIAL"
                else "Não essencial"
            )

            categoria["total_formatado"] = formatar_moeda(total)

            if categoria["tipo"] == "ESSENCIAL":
                essenciais += total

            elif categoria["tipo"] == "NAO_ESSENCIAL":
                nao_essenciais += total

        # =====================================
        # CONSULTA AS PARCELAS DOS CARTÕES
        # =====================================

        cursor.execute("""
            SELECT COALESCE(SUM(pc.valor), 0) AS total

            FROM parcelas_cartao pc

            INNER JOIN faturas f
                ON f.id = pc.fatura_id

            WHERE f.mes_referencia >= %s
            AND f.mes_referencia < %s

        """, (inicio_mes, proximo_mes))

        compras_cartao = (
            cursor.fetchone()["total"] or Decimal("0.00")
        )

        # =====================================
        # CALCULA OS RESULTADOS
        # =====================================

        despesas_total = essenciais + nao_essenciais

        resultado_mes = receitas_total - despesas_total

        # =====================================
        # CALCULA O GRÁFICO
        # =====================================

        if despesas_total > 0:

            essenciais_graus = float(
                (essenciais / despesas_total) * Decimal("360")
            )

            grafico_despesas = (
                f"conic-gradient("
                f"#16A36A 0deg {essenciais_graus}deg, "
                f"#E9A23B {essenciais_graus}deg 360deg)"
            )

        else:

            grafico_despesas = (
                "conic-gradient(#E8EDF3 0deg 360deg)"
            )

        # =====================================
        # CONSULTA AS MOVIMENTAÇÕES DO PERÍODO
        # =====================================

        cursor.execute("""
            SELECT
                tipo_movimentacao,
                descricao,
                valor,
                data_movimentacao,
                categoria,
                ordem_id

            FROM (

                SELECT
                    'RECEITA' AS tipo_movimentacao,
                    r.descricao,
                    r.valor,
                    r.data_recebimento AS data_movimentacao,
                    'Receita' AS categoria,
                    r.id AS ordem_id

                FROM receitas r

                WHERE r.data_recebimento >= %s
                AND r.data_recebimento < %s

                UNION ALL

                SELECT
                    'DESPESA' AS tipo_movimentacao,
                    d.descricao,
                    d.valor,
                    d.data_despesa AS data_movimentacao,
                    c.nome AS categoria,
                    d.id AS ordem_id

                FROM despesas d

                INNER JOIN categorias c
                    ON c.id = d.categoria_id

                WHERE d.data_despesa >= %s
                AND d.data_despesa < %s

                UNION ALL

                SELECT
                    'DESPESA' AS tipo_movimentacao,

                    CONCAT(
                        cc.descricao,
                        ' - parcela ',
                        pc.numero_parcela,
                        '/',
                        cc.numero_parcelas
                    ) AS descricao,

                    pc.valor,
                    f.mes_referencia AS data_movimentacao,
                    c.nome AS categoria,
                    pc.id AS ordem_id

                FROM parcelas_cartao pc

                INNER JOIN faturas f
                    ON f.id = pc.fatura_id

                INNER JOIN compras_cartao cc
                    ON cc.id = pc.compra_id

                INNER JOIN categorias c
                    ON c.id = cc.categoria_id

                WHERE f.mes_referencia >= %s
                AND f.mes_referencia < %s

            ) AS movimentacoes

            ORDER BY data_movimentacao DESC, ordem_id DESC

        """, (
            inicio_mes,
            proximo_mes,
            inicio_mes,
            proximo_mes,
            inicio_mes,
            proximo_mes
        ))

        movimentacoes = cursor.fetchall()

        # =====================================
        # FORMATA AS MOVIMENTAÇÕES
        # =====================================

        for movimentacao in movimentacoes:

            movimentacao["valor_formatado"] = formatar_moeda(
                movimentacao["valor"]
            )

            movimentacao["data_formatada"] = (
                movimentacao["data_movimentacao"].strftime("%d/%m/%Y")
            )

            if movimentacao["tipo_movimentacao"] == "RECEITA":

                movimentacao["tipo_label"] = "Receita"
                movimentacao["sinal"] = "+"

            else:

                movimentacao["tipo_label"] = "Despesa"
                movimentacao["sinal"] = "-"

    except Error as erro_banco:

        print("Erro ao gerar relatório:", erro_banco)

        erro = "Não foi possível carregar os dados do relatório."

    finally:

        # Fecha o cursor e a conexão
        if cursor is not None:
            cursor.close()

        if conexao is not None and conexao.is_connected():
            conexao.close()

    # =====================================
    # ENVIA OS DADOS PARA O HTML
    # =====================================

    despesas_total = essenciais + nao_essenciais
    resultado_mes = receitas_total - despesas_total

    return render_template(
        "relatorios.html",

        meses=meses,
        anos=anos,

        mes_selecionado=mes_selecionado,
        ano_selecionado=ano_selecionado,

        receitas_total=formatar_moeda(receitas_total),
        despesas_total=formatar_moeda(despesas_total),
        resultado_mes=formatar_moeda(resultado_mes),

        essenciais_total=formatar_moeda(essenciais),
        nao_essenciais_total=formatar_moeda(nao_essenciais),
        compras_cartao_total=formatar_moeda(compras_cartao),

        grafico_despesas=grafico_despesas,

        despesas_por_categoria=despesas_por_categoria,
        movimentacoes=movimentacoes,

        erro=erro
    )

# =====================================
# INICIA O SERVIDOR
# =====================================

if __name__ == "__main__":

    app.run(debug=True)
