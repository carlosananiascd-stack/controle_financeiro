
# Importa as ferramentas necessárias


from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    send_file,
    session,
    flash,
    jsonify
)

from database import conectar

from assistente_ia import gerar_resposta

from excel_export import gerar_planilha_financeira

from datetime import date, timedelta

import calendar

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from mysql.connector import Error

# Segurança e autenticação dos usuários

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

import os
import re
import secrets
import hashlib
import smtplib
import ssl
from email.message import EmailMessage


# Cria a aplicação Flask

app = Flask(__name__)

# Atualiza automaticamente os templates HTML modificados
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.jinja_env.auto_reload = True


# =====================================
# CONFIGURAÇÕES DE SEGURANÇA
# =====================================

# Chave usada para proteger as sessões
app.config["SECRET_KEY"] = (
    os.environ.get("MEU_FINANCEIRO_SECRET_KEY")
    or os.urandom(32)
)

# Proteção do cookie de sessão
app.config["SESSION_COOKIE_HTTPONLY"] = True

app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

# Expiração da sessão após 5 minutos
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(minutes=5)

# Renova a validade enquanto houver atividade
app.config["SESSION_REFRESH_EACH_REQUEST"] = True

# =====================================
# PROTEÇÃO DOS FORMULÁRIOS DE AUTENTICAÇÃO
# =====================================

@app.context_processor
def disponibilizar_token_csrf():

    if "csrf_auth_token" not in session:

        session["csrf_auth_token"] = secrets.token_urlsafe(32)

    return {
        "csrf_auth_token": session["csrf_auth_token"]
    }


def validar_token_csrf():

    token_formulario = request.form.get("csrf_token", "")

    token_sessao = session.get("csrf_auth_token", "")

    return (
        bool(token_formulario)
        and bool(token_sessao)
        and secrets.compare_digest(
            token_formulario,
            token_sessao
        )
    )

# =====================================
# FUNÇÃO PARA FORMATAR VALORES EM REAIS
# =====================================

def enviar_email_redefinicao(destinatario, nome, link):

    servidor = os.getenv("MAIL_SERVER", "smtp.gmail.com").strip()
    porta = int(os.getenv("MAIL_PORT", "587"))

    usar_tls = os.getenv(
        "MAIL_USE_TLS", "true"
    ).strip().lower() in ("1", "true", "yes", "sim")

    usuario = os.getenv("MAIL_USERNAME", "").strip()
    senha = os.getenv("MAIL_PASSWORD", "")
    remetente = os.getenv(
        "MAIL_DEFAULT_SENDER", usuario
    ).strip()

    if not usuario or not senha or not remetente:
        raise RuntimeError(
            "As configurações de e-mail estão incompletas."
        )

    mensagem = EmailMessage()

    mensagem["Subject"] = "Redefinição de senha - Meu Financeiro"
    mensagem["From"] = remetente
    mensagem["To"] = destinatario

    mensagem.set_content(f"""
Olá, {nome}!

Recebemos uma solicitação para redefinir sua senha no Meu Financeiro.

Para cadastrar uma nova senha, acesse o link abaixo:

{link}

Este link é válido por 30 minutos e poderá ser utilizado apenas uma vez.

Se você não solicitou a redefinição, ignore este e-mail.

Atenciosamente,
Equipe Meu Financeiro
""")

    contexto_ssl = ssl.create_default_context()

    with smtplib.SMTP(servidor, porta, timeout=20) as smtp:

        smtp.ehlo()

        if usar_tls:
            smtp.starttls(context=contexto_ssl)
            smtp.ehlo()

        smtp.login(usuario, senha)
        smtp.send_message(mensagem)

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
# CALCULAR AS DATAS DAS FATURAS
# =====================================

def calcular_datas_fatura(
    data_compra,
    dia_fechamento,
    dia_vencimento,
    numero_parcela
):
    # Define em qual mês será o primeiro fechamento
    if data_compra.day <= dia_fechamento:
        deslocamento = 0
    else:
        deslocamento = 1

    # Avança um mês para cada parcela seguinte
    indice_mes = (
        data_compra.year * 12
        + data_compra.month - 1
        + deslocamento
        + numero_parcela - 1
    )

    ano_fechamento = indice_mes // 12
    mes_fechamento = indice_mes % 12 + 1

    # Ajusta o dia de fechamento ao último dia do mês
    ultimo_dia = calendar.monthrange(
        ano_fechamento,
        mes_fechamento
    )[1]

    data_fechamento = date(
        ano_fechamento,
        mes_fechamento,
        min(dia_fechamento, ultimo_dia)
    )

    # Calcula o vencimento inicialmente no mesmo mês
    ultimo_dia = calendar.monthrange(
        ano_fechamento,
        mes_fechamento
    )[1]

    vencimento = date(
        ano_fechamento,
        mes_fechamento,
        min(dia_vencimento, ultimo_dia)
    )

    # Se o vencimento não for posterior ao fechamento,
    # transfere o vencimento para o mês seguinte
    if vencimento <= data_fechamento:
        indice_vencimento = indice_mes + 1

        ano_vencimento = indice_vencimento // 12
        mes_vencimento = indice_vencimento % 12 + 1

        ultimo_dia = calendar.monthrange(
            ano_vencimento,
            mes_vencimento
        )[1]

        vencimento = date(
            ano_vencimento,
            mes_vencimento,
            min(dia_vencimento, ultimo_dia)
        )

    # A referência da fatura será o mês do vencimento
    mes_referencia = vencimento.replace(day=1)

    return data_fechamento, vencimento, mes_referencia


# =====================================
# CONSULTAR DADOS FINANCEIROS PARA A IA
# =====================================


def obter_historico_mensal(cursor, usuario_id, hoje):

    meses = [
        "Janeiro", "Fevereiro", "Março",
        "Abril", "Maio", "Junho",
        "Julho", "Agosto", "Setembro",
        "Outubro", "Novembro", "Dezembro"
    ]

    # Calcula o início dos seis meses de consulta
    mes_inicio = hoje.month - 5
    ano_inicio = hoje.year

    if mes_inicio <= 0:
        mes_inicio += 12
        ano_inicio -= 1

    inicio_periodo = date(ano_inicio, mes_inicio, 1)

    if hoje.month == 12:
        fim_periodo = date(hoje.year + 1, 1, 1)
    else:
        fim_periodo = date(hoje.year, hoje.month + 1, 1)

    # Cria a estrutura dos seis meses
    historico = {}
    data_mes = inicio_periodo

    while data_mes < fim_periodo:

        chave = (data_mes.year, data_mes.month)

        historico[chave] = {
            "ano": data_mes.year,
            "mes": data_mes.month,
            "mes_referencia": (
                f"{meses[data_mes.month - 1]} de {data_mes.year}"
            ),
            "situacao": (
                "Em andamento"
                if chave == (hoje.year, hoje.month)
                else "Encerrado"
            ),
            "receitas_total": Decimal("0.00"),
            "despesas_essenciais": Decimal("0.00"),
            "despesas_nao_essenciais": Decimal("0.00"),
            "despesas_total": Decimal("0.00"),
            "saldo": Decimal("0.00"),
            "despesas_por_categoria": []
        }

        if data_mes.month == 12:
            data_mes = date(data_mes.year + 1, 1, 1)
        else:
            data_mes = date(
                data_mes.year,
                data_mes.month + 1,
                1
            )

    # Consulta as receitas de cada mês
    cursor.execute("""
        SELECT
            YEAR(data_recebimento) AS ano,
            MONTH(data_recebimento) AS mes,
            COALESCE(SUM(valor), 0) AS total
        FROM receitas
        WHERE data_recebimento >= %s
          AND data_recebimento < %s
          AND usuario_id = %s
        GROUP BY
            YEAR(data_recebimento),
            MONTH(data_recebimento)
        ORDER BY ano, mes
    """, (
        inicio_periodo,
        fim_periodo,
        usuario_id
    ))

    receitas = cursor.fetchall()

    for registro in receitas:

        chave = (registro["ano"], registro["mes"])

        if chave in historico:
            historico[chave]["receitas_total"] = Decimal(
                str(registro["total"] or 0)
            )

    # Consulta despesas diretas e parcelas de cartão
    cursor.execute("""
        SELECT
            YEAR(m.data_referencia) AS ano,
            MONTH(m.data_referencia) AS mes,
            c.tipo,
            c.nome AS categoria,
            COALESCE(SUM(m.valor), 0) AS total
        FROM (
            SELECT
                d.categoria_id,
                d.valor,
                d.data_despesa AS data_referencia
            FROM despesas d
            WHERE d.data_despesa >= %s
              AND d.data_despesa < %s
              AND d.usuario_id = %s

            UNION ALL

            SELECT
                cc.categoria_id,
                pc.valor,
                f.mes_referencia AS data_referencia
            FROM parcelas_cartao pc
            INNER JOIN faturas f
                ON f.id = pc.fatura_id
            INNER JOIN compras_cartao cc
                ON cc.id = pc.compra_id
            WHERE f.mes_referencia >= %s
              AND f.mes_referencia < %s
              AND pc.usuario_id = %s
              AND f.usuario_id = %s
              AND cc.usuario_id = %s
        ) AS m
        INNER JOIN categorias c
            ON c.id = m.categoria_id
        GROUP BY
            YEAR(m.data_referencia),
            MONTH(m.data_referencia),
            c.tipo,
            c.nome
        ORDER BY ano, mes, c.tipo, c.nome
    """, (
        inicio_periodo,
        fim_periodo,
        usuario_id,
        inicio_periodo,
        fim_periodo,
        usuario_id,
        usuario_id,
        usuario_id
    ))

    despesas = cursor.fetchall()

    for registro in despesas:

        chave = (registro["ano"], registro["mes"])

        if chave not in historico:
            continue

        total = Decimal(str(registro["total"] or 0))

        if registro["tipo"] == "ESSENCIAL":
            historico[chave]["despesas_essenciais"] += total
            tipo_label = "Essencial"

        elif registro["tipo"] == "NAO_ESSENCIAL":
            historico[chave]["despesas_nao_essenciais"] += total
            tipo_label = "Não essencial"

        else:
            tipo_label = registro["tipo"]

        historico[chave]["despesas_por_categoria"].append({
            "categoria": registro["categoria"],
            "tipo": tipo_label,
            "valor": str(total)
        })

    # Calcula os totais e prepara os dados para a IA
    resultado = []

    for dados in historico.values():

        dados["despesas_total"] = (
            dados["despesas_essenciais"]
            + dados["despesas_nao_essenciais"]
        )

        dados["saldo"] = (
            dados["receitas_total"]
            - dados["despesas_total"]
        )

        dados["receitas_total"] = str(dados["receitas_total"])
        dados["despesas_essenciais"] = str(
            dados["despesas_essenciais"]
        )
        dados["despesas_nao_essenciais"] = str(
            dados["despesas_nao_essenciais"]
        )
        dados["despesas_total"] = str(dados["despesas_total"])
        dados["saldo"] = str(dados["saldo"])

        resultado.append(dados)

    return resultado


def obter_contexto_financeiro(usuario_id):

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

        # Conecta ao banco de dados
        conexao = conectar()
        cursor = conexao.cursor(dictionary=True)

        # Busca o histórico financeiro dos últimos seis meses
        historico_mensal = obter_historico_mensal(
            cursor,
            usuario_id,
            hoje
        )
        
       
        # Localiza o mês atual dentro do histórico
        dados_mes_atual = next(
            (
                mes for mes in historico_mensal
                if mes["ano"] == hoje.year
                and mes["mes"] == hoje.month
            ),
            None
        )

        # Verifica se o mês atual foi encontrado
        if dados_mes_atual is None:
            raise RuntimeError(
                "O mês atual não foi encontrado no histórico financeiro."
            )

        # Prepara os dados que serão enviados à IA
        contexto = {
            "mes_referencia": dados_mes_atual["mes_referencia"],
            "historico_mensal": historico_mensal,
            "data_atualizacao": hoje.strftime("%d/%m/%Y"),
            "moeda": "Real brasileiro (BRL)",

            "receitas_total": dados_mes_atual["receitas_total"],
            "despesas_essenciais": dados_mes_atual["despesas_essenciais"],
            "despesas_nao_essenciais": dados_mes_atual["despesas_nao_essenciais"],
            "despesas_total": dados_mes_atual["despesas_total"],
            "saldo": dados_mes_atual["saldo"],

            "despesas_por_categoria": dados_mes_atual["despesas_por_categoria"]
        }

        return contexto


    finally:

        # Fecha os recursos utilizados
        if cursor is not None:
            cursor.close()

        if conexao is not None and conexao.is_connected():
            conexao.close()


# =====================================
# ASSISTENTE FINANCEIRO COM IA
# =====================================

# =====================================
# PÁGINA DO ASSISTENTE FINANCEIRO
# =====================================

@app.route("/assistente", methods=["GET"])
def pagina_assistente():

    return render_template("assistente.html")


@app.route("/assistente/perguntar", methods=["POST"])
def perguntar_assistente():

    # Recebe a pergunta enviada pelo navegador
    pergunta = request.form.get("pergunta", "").strip()

    # Verifica se a pergunta foi preenchida
    if not pergunta:
        return jsonify({
            "erro": "Digite uma pergunta."
        }), 400

    # Limita o tamanho da pergunta
    if len(pergunta) > 1000:
        return jsonify({
            "erro": "A pergunta deve ter no máximo 1.000 caracteres."
        }), 400

    try:

        # Identifica o usuário autenticado na sessão
        usuario_id = session.get("usuario_id")

        if not usuario_id:
            return jsonify({
                "erro": "Sua sessão expirou. Faça login novamente."
            }), 401

        # Busca os dados financeiros somente desse usuário
        contexto_financeiro = obter_contexto_financeiro(usuario_id)

        # Envia a pergunta e os dados financeiros para a IA
        resposta = gerar_resposta(
            pergunta,
            contexto_financeiro
        )

        # Devolve a resposta ao navegador
        return jsonify({
            "resposta": resposta
        })

    except Exception as erro:

        # Registra o tipo do erro para diagnóstico
        print(
            "Erro no assistente financeiro:",
            type(erro).__name__
        )

        return jsonify({
            "erro": (
                "Não foi possível obter uma resposta agora. "
                "Tente novamente."
            )
        }), 500



# =====================================
# CADASTRO DE USUÁRIOS
# =====================================

@app.route("/cadastro", methods=["GET", "POST"])
def cadastro_usuario():

    # Se já estiver conectado, volta ao painel
    if session.get("usuario_id"):
        return redirect(url_for("inicio"))

    erro = None
    nome = ""
    email = ""

    if request.method == "POST":

        nome = request.form.get("nome", "").strip()
        email = request.form.get("email", "").strip().lower()

        senha = request.form.get("senha", "")
        confirmar_senha = request.form.get(
            "confirmar_senha", ""
        )

        conexao = None
        cursor = None
        bloqueio_cadastro_adquirido = False

        try:

            # Verifica a proteção do formulário
            if not validar_token_csrf():
                raise ValueError(
                    "Formulário expirado. Atualize a página."
                )

            # Valida o nome
            if not nome or len(nome) > 100:
                raise ValueError(
                    "Informe um nome com até 100 caracteres."
                )

            # Valida o e-mail
            if (
                not email
                or len(email) > 254
                or not re.fullmatch(
                    r"[^@\s]+@[^@\s]+\.[^@\s]+",
                    email
                )
            ):
                raise ValueError(
                    "Informe um endereço de e-mail válido."
                )

            # Valida a senha
            if len(senha) < 8:
                raise ValueError(
                    "A senha precisa ter pelo menos 8 caracteres."
                )

            if len(senha) > 128:
                raise ValueError(
                    "A senha deve ter no máximo 128 caracteres."
                )

            if senha != confirmar_senha:
                raise ValueError(
                    "As senhas informadas não coincidem."
                )

            # Conecta ao banco de dados
            conexao = conectar()

            cursor = conexao.cursor(dictionary=True)

            # Serializa cadastros para que somente uma requisição seja a primeira.
            cursor.execute("SELECT GET_LOCK('meu_financeiro_registro_usuario', 15) AS obtido")
            bloqueio = cursor.fetchone()
            if not bloqueio or bloqueio["obtido"] != 1:
                raise ValueError("Não foi possível iniciar o cadastro. Tente novamente.")
            bloqueio_cadastro_adquirido = True

            # Verifica se o e-mail já está cadastrado
            cursor.execute("""
                SELECT id
                FROM usuarios
                WHERE email = %s
            """, (email,))

            usuario_existente = cursor.fetchone()

            if usuario_existente:
                raise ValueError(
                    "Este e-mail já está cadastrado."
                )

            # Verifica se será o primeiro usuário
            cursor.execute("""
                SELECT COUNT(*) AS total
                FROM usuarios
            """)

            total_usuarios = cursor.fetchone()["total"]

            primeiro_usuario = total_usuarios == 0

            # Gera o hash seguro da senha
            senha_hash = generate_password_hash(senha)

            # Cadastra o usuário
            cursor.execute("""
                INSERT INTO usuarios (
                    nome,
                    email,
                    senha_hash
                )
                VALUES (%s, %s, %s)
            """, (
                nome,
                email,
                senha_hash
            ))

            usuario_id = cursor.lastrowid

            # Vincula os dados antigos ao primeiro usuário
            if primeiro_usuario:

                tabelas_financeiras = [
                    "receitas",
                    "despesas",
                    "cartoes",
                    "compras_cartao",
                    "faturas",
                    "pagamentos_fatura",
                    "parcelas_cartao",
                    "orcamentos_categoria",
                    "metas_financeiras",
                    "aportes_metas"
                ]

                for tabela in tabelas_financeiras:

                    cursor.execute(
                        f"""
                        UPDATE {tabela}
                        SET usuario_id = %s
                        WHERE usuario_id IS NULL
                        """,
                        (usuario_id,)
                    )

            # Confirma o cadastro e a associação dos dados
            conexao.commit()

            # Inicia a sessão do usuário
            session.clear()
            session.permanent = True

            session["usuario_id"] = usuario_id


            session["usuario_id"] = usuario_id
            session["usuario_nome"] = nome

            return redirect(url_for("inicio"))

        except ValueError as erro_validacao:

            if conexao is not None and conexao.is_connected():
                conexao.rollback()

            erro = str(erro_validacao)

        except Error as erro_banco:

            if conexao is not None and conexao.is_connected():
                conexao.rollback()

            print("Erro ao cadastrar usuário:", erro_banco)

            if getattr(erro_banco, "errno", None) == 1062:
                erro = "Este e-mail já está cadastrado."
            else:
                erro = "Não foi possível realizar o cadastro."

        finally:

            if cursor is not None and bloqueio_cadastro_adquirido:
                try:
                    cursor.execute("SELECT RELEASE_LOCK('meu_financeiro_registro_usuario')")
                    cursor.fetchone()
                except Error:
                    pass

            if cursor is not None:
                cursor.close()

            if conexao is not None and conexao.is_connected():
                conexao.close()

    return render_template(
        "cadastro.html",
        erro=erro,
        nome=nome,
        email=email
    )



# =====================================
# LOGIN DE USUÁRIOS
# =====================================


@app.route("/esqueci-minha-senha", methods=["GET", "POST"])
def solicitar_redefinicao_senha():

    erro = None
    mensagem = None

    if request.method == "POST":

        if not validar_token_csrf():
            erro = "Formulário expirado. Atualize a página."
            return render_template(
                "recuperar_senha.html",
                erro=erro
            ), 400

        email = request.form.get("email", "").strip().lower()

        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            erro = "Informe um endereço de e-mail válido."
            return render_template(
                "recuperar_senha.html",
                erro=erro
            ), 400

        conexao = None
        cursor = None

        try:

            conexao = conectar()
            cursor = conexao.cursor(dictionary=True)

            cursor.execute("""
                SELECT id, nome, email
                FROM usuarios
                WHERE email = %s AND ativo = 1
                LIMIT 1
            """, (email,))

            usuario = cursor.fetchone()

            if usuario:

                token = secrets.token_urlsafe(32)

                token_hash = hashlib.sha256(
                    token.encode("utf-8")
                ).hexdigest()

                cursor.execute("""
                    UPDATE tokens_recuperacao_senha
                    SET usado_em = UTC_TIMESTAMP()
                    WHERE usuario_id = %s
                    AND usado_em IS NULL
                """, (usuario["id"],))

                cursor.execute("""
                    INSERT INTO tokens_recuperacao_senha
                    (usuario_id, token_hash, expira_em)
                    VALUES (
                        %s,
                        %s,
                        DATE_ADD(UTC_TIMESTAMP(), INTERVAL 30 MINUTE)
                    )
                """, (usuario["id"], token_hash))

                conexao.commit()

                base_url = os.getenv(
                    "APP_BASE_URL", request.host_url
                ).rstrip("/")

                link = (
                    base_url
                    + url_for("redefinir_senha", token=token)
                )

                try:

                    enviar_email_redefinicao(
                        usuario["email"],
                        usuario["nome"],
                        link
                    )

                except Exception as erro_email:

                    print(
                        "Erro ao enviar e-mail de recuperação:",
                        erro_email
                    )

                    cursor.execute("""
                        UPDATE tokens_recuperacao_senha
                        SET usado_em = UTC_TIMESTAMP()
                        WHERE token_hash = %s
                    """, (token_hash,))

                    conexao.commit()

            mensagem = (
                "Se o e-mail estiver cadastrado e ativo, "
                "você receberá instruções para redefinir sua senha."
            )

        except Error as erro_banco:

            print("Erro na recuperação de senha:", erro_banco)

            if conexao is not None and conexao.is_connected():
                conexao.rollback()

            erro = "Não foi possível processar a solicitação agora."

        finally:

            if cursor is not None:
                cursor.close()

            if conexao is not None and conexao.is_connected():
                conexao.close()

    return render_template(
        "recuperar_senha.html",
        erro=erro,
        mensagem=mensagem
    )



@app.route("/redefinir-senha/<token>", methods=["GET", "POST"])
def redefinir_senha(token):

    erro = None
    sucesso = False

    token_hash = hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()

    if request.method == "POST":

        if not validar_token_csrf():
            erro = "Formulário expirado. Atualize a página."
            return render_template(
                "redefinir_senha.html",
                token=token,
                erro=erro
            ), 400

        nova_senha = request.form.get("nova_senha", "")
        confirmar_senha = request.form.get("confirmar_senha", "")

        if len(nova_senha) < 8 or len(nova_senha) > 128:
            erro = "A senha deve ter entre 8 e 128 caracteres."

        elif nova_senha != confirmar_senha:
            erro = "As senhas informadas não são iguais."

        else:

            conexao = None
            cursor = None

            try:

                conexao = conectar()
                cursor = conexao.cursor(dictionary=True)

                cursor.execute("""
                    SELECT
                        t.usuario_id,
                        u.ativo
                    FROM tokens_recuperacao_senha t
                    INNER JOIN usuarios u
                        ON u.id = t.usuario_id
                    WHERE t.token_hash = %s
                      AND t.usado_em IS NULL
                      AND t.expira_em > UTC_TIMESTAMP()
                      AND u.ativo = 1
                    LIMIT 1
                    FOR UPDATE
                """, (token_hash,))

                registro = cursor.fetchone()

                if registro is None:
                    raise ValueError(
                        "Link inválido, expirado ou já utilizado. "
                        "Solicite uma nova recuperação."
                    )

                senha_hash = generate_password_hash(nova_senha)

                cursor.execute("""
                    UPDATE usuarios
                    SET senha_hash = %s
                    WHERE id = %s AND ativo = 1
                """, (senha_hash, registro["usuario_id"]))

                if cursor.rowcount != 1:
                    raise ValueError(
                        "Não foi possível atualizar a senha."
                    )

                cursor.execute("""
                    UPDATE tokens_recuperacao_senha
                    SET usado_em = UTC_TIMESTAMP()
                    WHERE usuario_id = %s
                      AND usado_em IS NULL
                """, (registro["usuario_id"],))

                conexao.commit()
                session.clear()
                sucesso = True

            except ValueError as erro_validacao:

                if conexao is not None and conexao.is_connected():
                    conexao.rollback()

                erro = str(erro_validacao)

            except Error as erro_banco:

                print("Erro ao redefinir senha:", erro_banco)

                if conexao is not None and conexao.is_connected():
                    conexao.rollback()

                erro = "Não foi possível redefinir a senha agora."

            finally:

                if cursor is not None:
                    cursor.close()

                if conexao is not None and conexao.is_connected():
                    conexao.close()

    else:

        conexao = None
        cursor = None

        try:

            conexao = conectar()
            cursor = conexao.cursor()

            cursor.execute("""
                SELECT id
                FROM tokens_recuperacao_senha
                WHERE token_hash = %s
                  AND usado_em IS NULL
                  AND expira_em > UTC_TIMESTAMP()
                LIMIT 1
            """, (token_hash,))

            if cursor.fetchone() is None:
                erro = (
                    "Link inválido, expirado ou já utilizado. "
                    "Solicite uma nova recuperação."
                )

        except Error as erro_banco:

            print("Erro ao validar token:", erro_banco)
            erro = "Não foi possível validar o link agora."

        finally:

            if cursor is not None:
                cursor.close()

            if conexao is not None and conexao.is_connected():
                conexao.close()

    return render_template(
        "redefinir_senha.html",
        token=token,
        erro=erro,
        sucesso=sucesso
    )



@app.route("/voltar-ao-login", methods=["GET"])
def limpar_sessao_e_voltar_login():

    session.clear()

    return redirect(url_for("login_usuario"))


@app.route("/login", methods=["GET", "POST"])
def login_usuario():

    # Se já estiver conectado, volta ao painel
    if session.get("usuario_id"):
        return redirect(url_for("inicio"))

    erro = None
    email = ""

    if request.method == "POST":

        conexao = None
        cursor = None

        try:

            # Valida o token de segurança
            if not validar_token_csrf():
                raise ValueError(
                    "Formulário expirado. Atualize a página."
                )

            email = request.form.get(
                "email", ""
            ).strip().lower()

            senha = request.form.get("senha", "")

            if not email or not senha:
                raise ValueError(
                    "Informe seu e-mail e sua senha."
                )

            # Conecta ao banco de dados
            conexao = conectar()

            cursor = conexao.cursor(dictionary=True)

            # Busca o usuário pelo e-mail
            cursor.execute("""
                SELECT
                    id,
                    nome,
                    email,
                    senha_hash,
                    ativo

                FROM usuarios

                WHERE email = %s

                LIMIT 1
            """, (email,))

            usuario = cursor.fetchone()

            # Confere a senha e a situação da conta
            if (
                usuario is None
                or not usuario["ativo"]
                or not check_password_hash(
                    usuario["senha_hash"],
                    senha
                )
            ):

                raise ValueError(
                    "E-mail ou senha inválidos."
                )

            # Inicia uma nova sessão
            session.clear()
            session.permanent = True

            session["usuario_id"] = usuario["id"]
            session["usuario_nome"] = usuario["nome"]

            # Gera um novo token de segurança
            session["csrf_auth_token"] = (
                secrets.token_urlsafe(32)
            )

            return redirect(url_for("inicio"))

        except ValueError as erro_validacao:

            erro = str(erro_validacao)

        except Error as erro_banco:

            print("Erro ao realizar login:", erro_banco)

            erro = "Não foi possível realizar o login."

        finally:

            if cursor is not None:
                cursor.close()

            if conexao is not None and conexao.is_connected():
                conexao.close()

    return render_template(
        "login.html",
        erro=erro,
        email=email
    )


# =====================================
# LOGOUT DE USUÁRIOS
# =====================================

@app.route("/logout", methods=["POST"])
def logout_usuario():

    # Protege a solicitação de encerramento da sessão
    if not validar_token_csrf():
        return "Solicitação inválida.", 400

    # Encerra a sessão atual
    session.clear()

    return redirect(url_for("login_usuario"))

# =====================================
# INICIALIZAÇÃO DO APLICATIVO PWA
# =====================================

@app.route("/abrir-app", methods=["GET"])
def abrir_aplicativo():

    # Encerra qualquer sessão anterior
    session.clear()

    # Direciona para a tela de login
    return redirect(url_for("login_usuario"))

# =====================================
# PROTEÇÃO GLOBAL DAS ROTAS
# =====================================

@app.before_request
def exigir_autenticacao():

    # Páginas que podem ser acessadas sem login
    rotas_publicas = [
        "login_usuario",
        "cadastro_usuario",
        "abrir_aplicativo",
        "solicitar_redefinicao_senha",
        "redefinir_senha",
        "limpar_sessao_e_voltar_login",
        "static"
    ]

    # Permite páginas inexistentes seguirem para o erro 404
    if request.endpoint is None:
        return None

    # Libera login, cadastro e arquivos estáticos
    if request.endpoint in rotas_publicas:
        return None

    # Verifica se existe usuário autenticado
    if not session.get("usuario_id"):

        return redirect(
            url_for("login_usuario")
        )

    # Exige um token CSRF válido em todas as operações POST
    # das rotas protegidas por autenticação.
    if request.method == "POST" and not validar_token_csrf():

        return (
            "Solicitação inválida ou formulário expirado. "
            "Atualize a página e tente novamente.",
            400
        )

# =====================================
# PÁGINA INICIAL
# =====================================

@app.route("/")
def inicio():
    # Identifica e valida o usuário conectado
    usuario_id = session.get("usuario_id")
    if not usuario_id:
        return redirect(url_for("login_usuario"))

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
    alertas_orcamento = []

    try:
        conexao = conectar()
        cursor = conexao.cursor(dictionary=True)

        # Receitas do mês pertencentes ao usuário
        cursor.execute("""
            SELECT COALESCE(SUM(valor), 0) AS total
            FROM receitas
            WHERE data_recebimento >= %s
              AND data_recebimento < %s
              AND usuario_id = %s
        """, (inicio_mes, proximo_mes, usuario_id))
        receitas_total = cursor.fetchone()["total"] or Decimal("0.00")

        # Despesas diretas e parcelas de cartão por tipo de categoria
        cursor.execute("""
            SELECT
                c.tipo,
                COALESCE(SUM(m.valor), 0) AS total
            FROM (
                SELECT d.categoria_id, d.valor
                FROM despesas d
                WHERE d.data_despesa >= %s
                  AND d.data_despesa < %s
                  AND d.usuario_id = %s

                UNION ALL

                SELECT cc.categoria_id, pc.valor
                FROM parcelas_cartao pc
                INNER JOIN faturas f
                    ON f.id = pc.fatura_id
                INNER JOIN compras_cartao cc
                    ON cc.id = pc.compra_id
                WHERE f.mes_referencia >= %s
                  AND f.mes_referencia < %s
                  AND pc.usuario_id = %s
                  AND f.usuario_id = %s
                  AND cc.usuario_id = %s
            ) AS m
            INNER JOIN categorias c
                ON c.id = m.categoria_id
            GROUP BY c.tipo
        """, (
            inicio_mes, proximo_mes, usuario_id,
            inicio_mes, proximo_mes, usuario_id, usuario_id, usuario_id
        ))
        categorias = cursor.fetchall()

        essenciais = Decimal("0.00")
        nao_essenciais = Decimal("0.00")
        for categoria in categorias:
            if categoria["tipo"] == "ESSENCIAL":
                essenciais = categoria["total"] or Decimal("0.00")
            elif categoria["tipo"] == "NAO_ESSENCIAL":
                nao_essenciais = categoria["total"] or Decimal("0.00")

        # Total das parcelas de cartões do usuário no mês
        cursor.execute("""
            SELECT COALESCE(SUM(pc.valor), 0) AS total
            FROM parcelas_cartao pc
            INNER JOIN faturas f
                ON f.id = pc.fatura_id
            INNER JOIN compras_cartao cc
                ON cc.id = pc.compra_id
            WHERE f.mes_referencia >= %s
              AND f.mes_referencia < %s
              AND pc.usuario_id = %s
              AND f.usuario_id = %s
              AND cc.usuario_id = %s
        """, (
            inicio_mes, proximo_mes,
            usuario_id, usuario_id, usuario_id
        ))
        compras_cartao = cursor.fetchone()["total"] or Decimal("0.00")

        # Resultado financeiro do mês
        despesas_total = essenciais + nao_essenciais
        resultado_mes = receitas_total - despesas_total

        # Gráfico de despesas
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
            grafico_despesas = "conic-gradient(#E8EDF3 0deg 360deg)"

        # Orçamentos do mês e gastos associados às categorias
        cursor.execute("""
            SELECT
                c.nome AS categoria,
                oc.valor_orcado,
                COALESCE(g.total_gasto, 0) AS total_gasto
            FROM orcamentos_categoria oc
            INNER JOIN categorias c
                ON c.id = oc.categoria_id
            LEFT JOIN (
                SELECT
                    movimentacoes.categoria_id,
                    SUM(movimentacoes.valor) AS total_gasto
                FROM (
                    SELECT d.categoria_id, d.valor
                    FROM despesas d
                    WHERE d.data_despesa >= %s
                      AND d.data_despesa < %s
                      AND d.usuario_id = %s

                    UNION ALL

                    SELECT cc.categoria_id, pc.valor
                    FROM parcelas_cartao pc
                    INNER JOIN faturas f
                        ON f.id = pc.fatura_id
                    INNER JOIN compras_cartao cc
                        ON cc.id = pc.compra_id
                    WHERE f.mes_referencia >= %s
                      AND f.mes_referencia < %s
                      AND pc.usuario_id = %s
                      AND f.usuario_id = %s
                      AND cc.usuario_id = %s
                ) AS movimentacoes
                GROUP BY movimentacoes.categoria_id
            ) AS g
                ON g.categoria_id = oc.categoria_id
            WHERE oc.mes_referencia = %s
              AND oc.usuario_id = %s
            ORDER BY c.nome
        """, (
            inicio_mes, proximo_mes, usuario_id,
            inicio_mes, proximo_mes, usuario_id, usuario_id, usuario_id,
            inicio_mes, usuario_id
        ))
        orcamentos_painel = cursor.fetchall()

        # Calcula os alertas dos orçamentos
        for orcamento in orcamentos_painel:
            valor = Decimal(str(orcamento["valor_orcado"] or 0))
            gasto = Decimal(str(orcamento["total_gasto"] or 0))

            if valor > 0:
                percentual = (gasto / valor) * Decimal("100")
            else:
                percentual = Decimal("0.00")

            percentual_formatado = f"{percentual:.1f}".replace(".", ",")

            if percentual >= Decimal("100"):
                if gasto > valor:
                    titulo_alerta = "Orçamento ultrapassado"
                    mensagem_alerta = (
                        f"Você já gastou {formatar_moeda(gasto)} "
                        f"na categoria {orcamento['categoria']}, "
                        f"ultrapassando o limite de {formatar_moeda(valor)}."
                    )
                else:
                    titulo_alerta = "Orçamento atingido"
                    mensagem_alerta = (
                        f"Você atingiu 100% do orçamento de "
                        f"{orcamento['categoria']}."
                    )

                alertas_orcamento.append({
                    "categoria": orcamento["categoria"],
                    "titulo": titulo_alerta,
                    "mensagem": mensagem_alerta,
                    "classe": "excedido" if gasto > valor else "atencao"
                })
            elif percentual >= Decimal("80"):
                alertas_orcamento.append({
                    "categoria": orcamento["categoria"],
                    "titulo": "Atenção ao orçamento",
                    "mensagem": (
                        f"Você já utilizou {percentual_formatado}% "
                        f"do orçamento de {orcamento['categoria']}."
                    ),
                    "classe": "atencao"
                })

        # Últimas receitas e despesas do usuário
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
                WHERE r.usuario_id = %s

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
                WHERE d.usuario_id = %s
            ) AS movimentacoes
            ORDER BY data_movimentacao DESC, ordem_id DESC
            LIMIT 10
        """, (usuario_id, usuario_id))
        movimentacoes = cursor.fetchall()

        # Formata as movimentações para o painel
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
            movimentacoes=movimentacoes,
            alertas_orcamento=alertas_orcamento
        )

    finally:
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
    # Identifica o usuário conectado
    usuario_id = session.get("usuario_id")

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
                    usuario_id,
                    descricao,
                    tipo,
                    valor,
                    data_recebimento,
                    observacoes
                )
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (
                usuario_id,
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

            WHERE usuario_id = %s

            ORDER BY data_recebimento DESC, id DESC

            LIMIT 50

        """, (usuario_id,))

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


    if request.args.get("excluido") == "1":

        mensagem = "Receita excluída com sucesso!"

    elif request.args.get("atualizado") == "1":

        mensagem = "Receita atualizada com sucesso!"

    elif request.args.get("salvo") == "1":

        mensagem = "Receita cadastrada com sucesso!"

    elif request.args.get("erro_exclusao"):

        erro = request.args.get("erro_exclusao")

    elif request.args.get("erro"):

        erro = erro or request.args.get("erro")


    return render_template(
        "receitas.html",
        receitas=receitas,
        hoje=date.today().isoformat(),
        mensagem=mensagem,
        erro=erro
    )

# =====================================
# EDIÇÃO DE RECEITAS
# =====================================

@app.route("/receitas/<int:receita_id>/editar", methods=["GET", "POST"])
def editar_receita(receita_id):

    conexao = None
    cursor = None
    receita = None
    erro = None
    usuario_id = session.get("usuario_id")

    try:

        # Conecta ao banco de dados
        conexao = conectar()

        cursor = conexao.cursor(dictionary=True)

                # Busca somente uma receita pertencente ao usuário conectado
        cursor.execute("""
            SELECT
                id,
                descricao,
                tipo,
                valor,
                data_recebimento,
                observacoes

            FROM receitas

            WHERE id = %s
              AND usuario_id = %s

        """, (receita_id, usuario_id))

        receita = cursor.fetchone()

        # Verifica se a receita existe
        if receita is None:
            return redirect(
                url_for(
                    "gerenciar_receitas",
                    erro="Receita não encontrada."
                )
            )

        # Processa o formulário de edição
        if request.method == "POST":

            descricao = request.form.get(
                "descricao", ""
            ).strip()

            tipo = request.form.get("tipo", "")

            valor_texto = request.form.get("valor", "")

            data_texto = request.form.get(
                "data_recebimento", ""
            )

            observacoes = request.form.get(
                "observacoes", ""
            ).strip()

            # Valida a descrição
            if not descricao:
                raise ValueError(
                    "Informe a descrição da receita."
                )

            # Valida o tipo
            if tipo not in [
                "SALARIO",
                "RENDA_EXTRA",
                "OUTRA"
            ]:
                raise ValueError(
                    "Selecione um tipo de receita válido."
                )

            # Converte o valor
            valor = converter_valor(valor_texto)

            if valor <= 0:
                raise ValueError(
                    "O valor precisa ser maior que zero."
                )

            # Valida a data
            try:
                data_recebimento = date.fromisoformat(
                    data_texto
                )
            except ValueError:
                raise ValueError(
                    "Informe uma data de recebimento válida."
                )

                       # Atualiza somente a receita pertencente ao usuário conectado
            cursor.execute("""
                UPDATE receitas

                SET
                    descricao = %s,
                    tipo = %s,
                    valor = %s,
                    data_recebimento = %s,
                    observacoes = %s

                WHERE id = %s
                  AND usuario_id = %s

            """, (
                descricao,
                tipo,
                valor,
                data_recebimento,
                observacoes or None,
                receita_id,
                usuario_id
            ))

            # Confirma a atualização
            conexao.commit()

            # Retorna à página de receitas
            return redirect(
                url_for(
                    "gerenciar_receitas",
                    atualizado="1"
                )
            )

    except (InvalidOperation, ValueError) as erro_validacao:

        erro = str(erro_validacao)

    except Error as erro_banco:

        print("Erro ao editar receita:", erro_banco)

        erro = "Não foi possível atualizar a receita."

    finally:

        if cursor is not None:
            cursor.close()

        if conexao is not None and conexao.is_connected():
            conexao.close()

    # Preserva os dados digitados caso exista um erro
    if receita is not None:

        if request.method == "POST":

            receita["descricao"] = request.form.get(
                "descricao", ""
            )

            receita["tipo"] = request.form.get("tipo", "")

            receita["valor_input"] = request.form.get(
                "valor", ""
            )

            receita["data_recebimento_input"] = (
                request.form.get("data_recebimento", "")
            )

            receita["observacoes"] = request.form.get(
                "observacoes", ""
            )

        else:

            receita["valor_input"] = str(
                receita["valor"]
            ).replace(".", ",")

            receita["data_recebimento_input"] = (
                receita["data_recebimento"].isoformat()
            )

    # Abre a página de edição
    return render_template(
        "editar_receita.html",
        receita=receita,
        erro=erro
    )

# =====================================
# EXCLUIR RECEITAS
# =====================================

@app.route("/receitas/<int:receita_id>/excluir", methods=["POST"])
def excluir_receita(receita_id):
    usuario_id = session.get("usuario_id")
    conexao = None
    cursor = None

    try:

        # Conecta ao banco de dados
        conexao = conectar()
        cursor = conexao.cursor(dictionary=True)

                # Verifica se a receita pertence ao usuário conectado
        cursor.execute("""
            SELECT id
            FROM receitas
            WHERE id = %s
              AND usuario_id = %s
            FOR UPDATE
        """, (receita_id, usuario_id))

        receita = cursor.fetchone()

        if receita is None:
            raise ValueError("Receita não encontrada.")

        # Exclui somente a receita pertencente ao usuário conectado
        cursor.execute("""
            DELETE FROM receitas
            WHERE id = %s
              AND usuario_id = %s
        """, (receita_id, usuario_id))

        # Confirma a exclusão
        conexao.commit()

        return redirect(
            url_for("gerenciar_receitas", excluido="1")
        )

    except ValueError as erro_validacao:

        if conexao is not None and conexao.is_connected():
            conexao.rollback()

        return redirect(
            url_for(
                "gerenciar_receitas",
                erro_exclusao=str(erro_validacao)
            )
        )

    except Error as erro_banco:

        print("Erro ao excluir receita:", erro_banco)

        if conexao is not None and conexao.is_connected():
            conexao.rollback()

        return redirect(
            url_for(
                "gerenciar_receitas",
                erro_exclusao="Não foi possível excluir a receita."
            )
        )

    finally:

        if cursor is not None:
            cursor.close()

        if conexao is not None and conexao.is_connected():
            conexao.close()

# =====================================
# CADASTRO DE GASTOS ESSENCIAIS
# =====================================

@app.route("/gastos-essenciais", methods=["GET", "POST"])
def gerenciar_gastos_essenciais():

    mensagem = None
    erro = None

     # Identifica o usuário conectado
    usuario_id = session.get("usuario_id")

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

            # Registra a despesa vinculada ao usuário conectado
            cursor.execute("""
                INSERT INTO despesas (
                    usuario_id,
                    categoria_id,
                    descricao,
                    valor,
                    data_despesa,
                    forma_pagamento,
                    observacoes
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (
                usuario_id,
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
              AND d.usuario_id = %s

            ORDER BY d.data_despesa DESC, d.id DESC

            LIMIT 50

        """, (usuario_id,))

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

    if request.args.get("excluido") == "1":

        mensagem = "Despesa excluída com sucesso!"

    if request.args.get("erro_exclusao"):

        erro = erro or request.args.get("erro_exclusao")

    if request.args.get("atualizado") == "1":

        mensagem = "Despesa essencial atualizada com sucesso!"

    elif request.args.get("salvo") == "1":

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

    # Identifica o usuário conectado
    usuario_id = session.get("usuario_id")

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

                        # Registra a despesa vinculada ao usuário conectado
            cursor.execute("""
                INSERT INTO despesas (
                    usuario_id,
                    categoria_id,
                    descricao,
                    valor,
                    data_despesa,
                    forma_pagamento,
                    observacoes
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (
                usuario_id,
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
              AND d.usuario_id = %s

            ORDER BY d.data_despesa DESC, d.id DESC

            LIMIT 50

        """, (usuario_id,))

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

    if request.args.get("excluido") == "1":

        mensagem = "Despesa excluída com sucesso!"

    if request.args.get("erro_exclusao"):

        erro = erro or request.args.get("erro_exclusao")

    if request.args.get("atualizado") == "1":

        mensagem = "Despesa não essencial atualizada com sucesso!"

    elif request.args.get("salvo") == "1":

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
# EDIÇÃO DE DESPESAS
# =====================================

@app.route("/despesas/<int:despesa_id>/editar", methods=["GET", "POST"])
def editar_despesa(despesa_id):

    conexao = None
    cursor = None
    despesa = None
    categorias = []
    erro = None
    tipo_categoria = None

    # Identifica o usuário conectado
    usuario_id = session.get("usuario_id")

    try:
        conexao = conectar()
        cursor = conexao.cursor(dictionary=True)

        # Busca a despesa e identifica seu tipo
        cursor.execute("""
            SELECT
                d.id,
                d.descricao,
                d.categoria_id,
                d.valor,
                d.data_despesa,
                d.forma_pagamento,
                d.observacoes,
                c.tipo AS categoria_tipo

            FROM despesas d

            INNER JOIN categorias c
                ON c.id = d.categoria_id

            WHERE d.id = %s
                AND d.usuario_id = %s
                """, (despesa_id, usuario_id))

        despesa = cursor.fetchone()

        if despesa is None:
            return redirect(url_for("inicio"))

        tipo_categoria = despesa["categoria_tipo"]

        # Busca somente categorias do mesmo tipo
        cursor.execute("""
            SELECT id, nome
            FROM categorias
            WHERE tipo = %s
            AND (ativa = TRUE OR id = %s)
            ORDER BY nome
        """, (tipo_categoria, despesa["categoria_id"]))

        categorias = cursor.fetchall()

        # Processa o formulário de edição
        if request.method == "POST":

            descricao = request.form.get("descricao", "").strip()
            categoria_id = int(request.form.get("categoria_id", ""))
            valor = converter_valor(request.form.get("valor", ""))
            data_despesa = date.fromisoformat(
                request.form.get("data_despesa", "")
            )
            forma_pagamento = request.form.get("forma_pagamento", "")
            observacoes = request.form.get("observacoes", "").strip()

            if not descricao:
                raise ValueError("Informe a descrição da despesa.")

            if valor <= 0:
                raise ValueError("O valor precisa ser maior que zero.")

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

            # Confirma que a categoria pertence ao mesmo grupo
            cursor.execute("""
                SELECT id
                FROM categorias
                WHERE id = %s
                AND tipo = %s
                AND ativa = TRUE
            """, (categoria_id, tipo_categoria))

            categoria = cursor.fetchone()

            if categoria is None:
                raise ValueError("Selecione uma categoria válida.")

            # Atualiza a despesa
            cursor.execute("""
                UPDATE despesas
                SET
                    categoria_id = %s,
                    descricao = %s,
                    valor = %s,
                    data_despesa = %s,
                    forma_pagamento = %s,
                    observacoes = %s
                WHERE id = %s
                    AND usuario_id = %s
            """, (
                categoria_id,
                descricao,
                valor,
                data_despesa,
                forma_pagamento,
                observacoes or None,
                despesa_id,
                usuario_id
            ))

            conexao.commit()

            if tipo_categoria == "ESSENCIAL":
                return redirect(
                    url_for("gerenciar_gastos_essenciais", atualizado="1")
                )

            return redirect(
                url_for("gerenciar_gastos_nao_essenciais", atualizado="1")
            )

    except (InvalidOperation, ValueError) as erro_validacao:
        erro = str(erro_validacao)

    except Error as erro_banco:
        print("Erro ao editar despesa:", erro_banco)

        if conexao is not None and conexao.is_connected():
            conexao.rollback()

        erro = "Não foi possível atualizar a despesa."

    finally:
        if cursor is not None:
            cursor.close()

        if conexao is not None and conexao.is_connected():
            conexao.close()

    # Preserva os dados digitados caso ocorra algum erro
    if despesa is not None:

        if request.method == "POST":
            despesa["descricao"] = request.form.get("descricao", "")

            try:
                despesa["categoria_id"] = int(
                    request.form.get("categoria_id", "")
                )
            except ValueError:
                pass

            despesa["valor_input"] = request.form.get("valor", "")
            despesa["data_despesa_input"] = request.form.get(
                "data_despesa", ""
            )
            despesa["forma_pagamento"] = request.form.get(
                "forma_pagamento", ""
            )
            despesa["observacoes"] = request.form.get("observacoes", "")

        else:
            despesa["valor_input"] = str(despesa["valor"]).replace(".", ",")
            despesa["data_despesa_input"] = (
                despesa["data_despesa"].isoformat()
            )

    return render_template(
        "editar_despesa.html",
        despesa=despesa,
        categorias=categorias,
        tipo_categoria=tipo_categoria,
        erro=erro
    )


# =====================================
# EXCLUIR DESPESAS
# =====================================

@app.route("/despesas/<int:despesa_id>/excluir", methods=["POST"])
def excluir_despesa(despesa_id):

    conexao = None
    cursor = None

    # Identifica o usuário conectado
    usuario_id = session.get("usuario_id")

    # Identifica de qual página veio a solicitação
    tipo_solicitado = request.form.get("tipo_categoria", "")

    rotas_retorno = {
        "ESSENCIAL": "gerenciar_gastos_essenciais",
        "NAO_ESSENCIAL": "gerenciar_gastos_nao_essenciais"
    }

    rota_retorno = rotas_retorno.get(tipo_solicitado, "inicio")

    try:

        if tipo_solicitado not in rotas_retorno:
            raise ValueError("Tipo de despesa inválido.")

        # Conecta ao banco de dados
        conexao = conectar()
        cursor = conexao.cursor(dictionary=True)

        # Verifica se a despesa existe e identifica sua categoria
        cursor.execute("""
            SELECT
                d.id,
                d.descricao,
                c.tipo AS categoria_tipo

            FROM despesas d

            INNER JOIN categorias c
                ON c.id = d.categoria_id

            WHERE d.id = %s
              AND d.usuario_id = %s

            FOR UPDATE
        """, (despesa_id, usuario_id))

        despesa = cursor.fetchone()

        if despesa is None:
            raise ValueError("Despesa não encontrada.")

        # Impede excluir uma despesa pela página errada
        if despesa["categoria_tipo"] != tipo_solicitado:
            raise ValueError("Esta despesa não pertence a esta categoria.")

        # Exclui somente a despesa selecionada
        cursor.execute("""
            DELETE FROM despesas
            WHERE id = %s
              AND usuario_id = %s
        """, (despesa_id, usuario_id))

        # Confirma a exclusão no banco
        conexao.commit()

        return redirect(
            url_for(rota_retorno, excluido="1")
        )

    except ValueError as erro_validacao:

        if conexao is not None and conexao.is_connected():
            conexao.rollback()

        return redirect(
            url_for(
                rota_retorno,
                erro_exclusao=str(erro_validacao)
            )
        )

    except Error as erro_banco:

        print("Erro ao excluir despesa:", erro_banco)

        if conexao is not None and conexao.is_connected():
            conexao.rollback()

        return redirect(
            url_for(
                rota_retorno,
                erro_exclusao="Não foi possível excluir a despesa."
            )
        )

    finally:

        if cursor is not None:
            cursor.close()

        if conexao is not None and conexao.is_connected():
            conexao.close()

# =====================================
# CADASTRO E CONSULTA DE CARTÕES
# =====================================

@app.route("/cartoes", methods=["GET", "POST"])
def gerenciar_cartoes():
    usuario_id = session.get("usuario_id")
    mensagem = None
    erro = None

    filtro_cartao = request.args.get("filtro_cartao", "").strip()
    filtro_data_inicial = request.args.get("data_inicial", "").strip()
    filtro_data_final = request.args.get("data_final", "").strip()
    filtro_cartao_id = None
    filtro_data_inicial_obj = None
    filtro_data_final_obj = None

    # Cadastro de um cartão novo, sempre vinculado ao usuário da sessão.
    if request.method == "POST":
        conexao = None
        cursor = None
        try:
            nome = request.form.get("nome", "").strip()
            bandeira = request.form.get("bandeira", "")
            ultimos_quatro = request.form.get("ultimos_quatro", "").strip()
            limite_texto = request.form.get("limite", "")
            dia_fechamento_texto = request.form.get("dia_fechamento", "")
            dia_vencimento_texto = request.form.get("dia_vencimento", "")

            if not nome:
                raise ValueError("Informe o nome do cartão.")

            bandeiras_validas = [
                "Visa", "Mastercard", "Elo", "American Express",
                "Hipercard", "Outra"
            ]
            if bandeira not in bandeiras_validas:
                raise ValueError("Selecione uma bandeira válida.")

            if len(ultimos_quatro) != 4 or not ultimos_quatro.isdigit():
                raise ValueError("Informe exatamente quatro números.")

            limite = converter_valor(limite_texto)
            if limite <= 0:
                raise ValueError("O limite precisa ser maior que zero.")

            try:
                dia_fechamento = int(dia_fechamento_texto)
                dia_vencimento = int(dia_vencimento_texto)
            except ValueError:
                raise ValueError("Informe os dias de fechamento e vencimento.")

            if not 1 <= dia_fechamento <= 31:
                raise ValueError("O fechamento deve ser entre 1 e 31.")
            if not 1 <= dia_vencimento <= 31:
                raise ValueError("O vencimento deve ser entre 1 e 31.")

            conexao = conectar()
            cursor = conexao.cursor()
            cursor.execute("""
                INSERT INTO cartoes (
                    usuario_id,
                    nome,
                    bandeira,
                    ultimos_quatro,
                    limite,
                    dia_fechamento,
                    dia_vencimento,
                    ativo
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, TRUE)
            """, (
                usuario_id,
                nome,
                bandeira,
                ultimos_quatro,
                limite,
                dia_fechamento,
                dia_vencimento
            ))
            conexao.commit()
            return redirect(url_for("gerenciar_cartoes", salvo="1"))

        except (InvalidOperation, ValueError) as erro_validacao:
            erro = str(erro_validacao)
            if conexao is not None and conexao.is_connected():
                conexao.rollback()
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

    cartoes = []
    categorias = []
    compras = []
    faturas = []
    pagamentos = []

    conexao = None
    cursor = None
    try:
        conexao = conectar()
        cursor = conexao.cursor(dictionary=True)

        # Cartões do usuário e totais calculados somente com seus próprios registros.
        cursor.execute("""
            SELECT
                c.id,
                c.nome,
                c.bandeira,
                c.ultimos_quatro,
                c.limite,
                c.dia_fechamento,
                c.dia_vencimento,
                c.ativo,
                COALESCE((
                    SELECT SUM(pc.valor)
                    FROM parcelas_cartao pc
                    INNER JOIN faturas f
                        ON f.id = pc.fatura_id
                       AND f.cartao_id = c.id
                       AND f.usuario_id = %s
                    INNER JOIN compras_cartao cc
                        ON cc.id = pc.compra_id
                       AND cc.cartao_id = c.id
                       AND cc.usuario_id = %s
                    WHERE pc.usuario_id = %s
                ), 0) AS total_parcelas,
                COALESCE((
                    SELECT SUM(pf.valor)
                    FROM pagamentos_fatura pf
                    INNER JOIN faturas f
                        ON f.id = pf.fatura_id
                       AND f.cartao_id = c.id
                       AND f.usuario_id = %s
                    WHERE pf.usuario_id = %s
                ), 0) AS total_pago
            FROM cartoes c
            WHERE c.usuario_id = %s
            ORDER BY c.ativo DESC, c.nome ASC
        """, (
            usuario_id,
            usuario_id,
            usuario_id,
            usuario_id,
            usuario_id,
            usuario_id
        ))
        cartoes = cursor.fetchall()

        # Valida filtros do histórico. O ID selecionado precisa estar na lista do usuário.
        try:
            if filtro_cartao:
                if not filtro_cartao.isdigit():
                    raise ValueError("Selecione um cartão válido.")
                filtro_cartao_id = int(filtro_cartao)
                ids_cartoes = {int(cartao["id"]) for cartao in cartoes}
                if filtro_cartao_id not in ids_cartoes:
                    raise ValueError("O cartão selecionado não existe.")

            if filtro_data_inicial:
                try:
                    filtro_data_inicial_obj = date.fromisoformat(filtro_data_inicial)
                except ValueError:
                    raise ValueError("Informe uma data inicial válida.")

            if filtro_data_final:
                try:
                    filtro_data_final_obj = date.fromisoformat(filtro_data_final)
                except ValueError:
                    raise ValueError("Informe uma data final válida.")

            if (
                filtro_data_inicial_obj
                and filtro_data_final_obj
                and filtro_data_inicial_obj > filtro_data_final_obj
            ):
                raise ValueError("A data inicial não pode ser posterior à data final.")
        except ValueError as erro_filtro:
            erro = erro or str(erro_filtro)
            filtro_cartao_id = None
            filtro_data_inicial_obj = None
            filtro_data_final_obj = None

        # Histórico de compras: tanto a compra quanto o cartão precisam ser do usuário.
        condicoes_compras = ["cc.usuario_id = %s", "c.usuario_id = %s"]
        parametros_compras = [usuario_id, usuario_id]

        if filtro_cartao_id is not None:
            condicoes_compras.append("cc.cartao_id = %s")
            parametros_compras.append(filtro_cartao_id)
        if filtro_data_inicial_obj is not None:
            condicoes_compras.append("cc.data_compra >= %s")
            parametros_compras.append(filtro_data_inicial_obj)
        if filtro_data_final_obj is not None:
            condicoes_compras.append("cc.data_compra <= %s")
            parametros_compras.append(filtro_data_final_obj)

        where_compras = "WHERE " + " AND ".join(condicoes_compras)
        cursor.execute(f"""
            SELECT
                cc.id,
                cc.descricao,
                cc.valor_total,
                cc.data_compra,
                cc.numero_parcelas,
                c.nome AS cartao_nome,
                c.bandeira,
                c.ultimos_quatro,
                cat.nome AS categoria_nome,
                cat.tipo AS categoria_tipo
            FROM compras_cartao cc
            INNER JOIN cartoes c
                ON c.id = cc.cartao_id
            INNER JOIN categorias cat
                ON cat.id = cc.categoria_id
            {where_compras}
            ORDER BY cc.data_compra DESC, cc.id DESC
            LIMIT 50
        """, tuple(parametros_compras))
        compras = cursor.fetchall()

        # Faturas e totais de parcelas/pagamentos somente do usuário conectado.
        cursor.execute("""
            SELECT
                f.id,
                c.nome AS cartao_nome,
                c.bandeira,
                c.ultimos_quatro,
                f.mes_referencia,
                f.data_fechamento,
                f.data_vencimento,
                COALESCE(parcelas.total_fatura, 0) AS total_fatura,
                COALESCE(pagamentos.total_pago, 0) AS total_pago
            FROM faturas f
            INNER JOIN cartoes c
                ON c.id = f.cartao_id
               AND c.usuario_id = %s
            LEFT JOIN (
                SELECT fatura_id, SUM(valor) AS total_fatura
                FROM parcelas_cartao
                WHERE usuario_id = %s
                GROUP BY fatura_id
            ) parcelas
                ON parcelas.fatura_id = f.id
            LEFT JOIN (
                SELECT fatura_id, SUM(valor) AS total_pago
                FROM pagamentos_fatura
                WHERE usuario_id = %s
                GROUP BY fatura_id
            ) pagamentos
                ON pagamentos.fatura_id = f.id
            WHERE f.usuario_id = %s
            ORDER BY f.data_vencimento ASC, c.nome ASC
            LIMIT 36
        """, (usuario_id, usuario_id, usuario_id, usuario_id))
        faturas = cursor.fetchall()

        # Só executa a consulta de pagamentos quando houver faturas do usuário.
        fatura_ids = [fatura["id"] for fatura in faturas]
        if fatura_ids:
            marcadores = ", ".join(["%s"] * len(fatura_ids))
            cursor.execute(f"""
                SELECT
                    id,
                    fatura_id,
                    valor,
                    data_pagamento,
                    forma_pagamento,
                    observacoes
                FROM pagamentos_fatura
                WHERE fatura_id IN ({marcadores})
                  AND usuario_id = %s
                ORDER BY data_pagamento DESC, id DESC
            """, tuple(fatura_ids) + (usuario_id,))
            pagamentos = cursor.fetchall()

        # Catálogo de categorias compartilhado entre os usuários.
        cursor.execute("""
            SELECT id, nome, tipo
            FROM categorias
            WHERE ativa = TRUE
              AND tipo IN ('ESSENCIAL', 'NAO_ESSENCIAL')
            ORDER BY tipo, nome
        """)
        categorias = cursor.fetchall()

    except Error as erro_banco:
        print("Erro ao consultar cartões:", erro_banco)
        erro = erro or "Não foi possível consultar os cartões."
    finally:
        if cursor is not None:
            cursor.close()
        if conexao is not None and conexao.is_connected():
            conexao.close()

    # Formata limites e calcula disponibilidade de cada cartão.
    limite_total_cartoes = Decimal("0.00")
    comprometido_total_cartoes = Decimal("0.00")

    for cartao in cartoes:
        limite = Decimal(str(cartao["limite"] or 0))
        total_parcelas = Decimal(str(cartao["total_parcelas"] or 0))
        total_pago = Decimal(str(cartao["total_pago"] or 0))

        comprometido = max(total_parcelas - total_pago, Decimal("0.00"))
        disponivel = limite - comprometido

        if limite > 0:
            percentual = (comprometido / limite) * Decimal("100")
            percentual = percentual.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        else:
            percentual = Decimal("0.0")

        if percentual >= Decimal("100"):
            if comprometido > limite:
                status_limite, classe_limite = "Limite excedido", "over-limit"
            else:
                status_limite, classe_limite = "Limite atingido", "critical"
        elif percentual >= Decimal("95"):
            status_limite, classe_limite = "Crítico", "critical"
        elif percentual >= Decimal("85"):
            status_limite, classe_limite = "Alto", "high"
        elif percentual >= Decimal("70"):
            status_limite, classe_limite = "Atenção", "attention"
        else:
            status_limite, classe_limite = "Normal", "normal"

        cartao["limite_formatado"] = formatar_moeda(limite)
        cartao["comprometido_formatado"] = formatar_moeda(comprometido)
        cartao["disponivel_formatado"] = formatar_moeda(disponivel)
        cartao["percentual_utilizado"] = float(percentual)
        cartao["status_limite"] = status_limite
        cartao["classe_limite"] = classe_limite

        limite_total_cartoes += limite
        comprometido_total_cartoes += comprometido

    disponivel_total_cartoes = limite_total_cartoes - comprometido_total_cartoes
    if limite_total_cartoes > 0:
        percentual_total_cartoes = (
            comprometido_total_cartoes / limite_total_cartoes
        ) * Decimal("100")
        percentual_total_cartoes = percentual_total_cartoes.quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP
        )
    else:
        percentual_total_cartoes = Decimal("0.0")

    # Formata compras.
    for compra in compras:
        compra["valor_formatado"] = formatar_moeda(compra["valor_total"])
        compra["data_formatada"] = compra["data_compra"].strftime("%d/%m/%Y")
        compra["parcelamento_label"] = (
            f'{compra["numero_parcelas"]} parcelas'
            if compra["numero_parcelas"] > 1 else "À vista"
        )
        compra["categoria_tipo_label"] = (
            "Essencial" if compra["categoria_tipo"] == "ESSENCIAL"
            else "Não essencial"
        )

    pagamentos_por_fatura = {fatura["id"]: [] for fatura in faturas}
    formas_pagamento = {
        "PIX": "PIX",
        "DEBITO": "Débito",
        "DINHEIRO": "Dinheiro",
        "TRANSFERENCIA": "Transferência",
        "BOLETO": "Boleto",
        "OUTRO": "Outro"
    }
    for pagamento in pagamentos:
        pagamento["valor_formatado"] = formatar_moeda(pagamento["valor"])
        pagamento["data_formatada"] = pagamento["data_pagamento"].strftime("%d/%m/%Y")
        pagamento["forma_label"] = formas_pagamento.get(
            pagamento["forma_pagamento"], pagamento["forma_pagamento"]
        )
        if pagamento["fatura_id"] in pagamentos_por_fatura:
            pagamentos_por_fatura[pagamento["fatura_id"]].append(pagamento)

    nomes_meses = [
        "Janeiro", "Fevereiro", "Março", "Abril",
        "Maio", "Junho", "Julho", "Agosto",
        "Setembro", "Outubro", "Novembro", "Dezembro"
    ]
    hoje = date.today()
    for fatura in faturas:
        fatura["pagamentos"] = pagamentos_por_fatura[fatura["id"]]
        total_fatura = Decimal(str(fatura["total_fatura"] or 0))
        total_pago = Decimal(str(fatura["total_pago"] or 0))
        saldo_restante = max(total_fatura - total_pago, Decimal("0.00"))
        percentual_pago = (
            min((total_pago / total_fatura) * Decimal("100"), Decimal("100"))
            if total_fatura > 0 else Decimal("0.0")
        )

        fatura["saldo_restante"] = saldo_restante
        fatura["percentual_pago"] = float(
            percentual_pago.quantize(Decimal("0.1"))
        )
        fatura["total_formatado"] = formatar_moeda(total_fatura)
        fatura["total_pago_formatado"] = formatar_moeda(total_pago)
        fatura["saldo_formatado"] = formatar_moeda(saldo_restante)
        fatura["mes_formatado"] = (
            f'{nomes_meses[fatura["mes_referencia"].month - 1]} '
            f'de {fatura["mes_referencia"].year}'
        )
        fatura["fechamento_formatado"] = fatura["data_fechamento"].strftime("%d/%m/%Y")
        fatura["vencimento_formatado"] = fatura["data_vencimento"].strftime("%d/%m/%Y")

        if total_fatura > 0 and saldo_restante == 0:
            fatura["status"], fatura["status_classe"] = "QUITADA", "paid"
        elif fatura["data_vencimento"] < hoje and saldo_restante > 0:
            fatura["status"], fatura["status_classe"] = "VENCIDA", "overdue"
        elif total_pago > 0:
            fatura["status"], fatura["status_classe"] = "PARCIAL", "partial"
        else:
            fatura["status"], fatura["status_classe"] = "EM ABERTO", "open"

    cartoes_ativos = [cartao for cartao in cartoes if cartao["ativo"]]

    # Mensagens da página.
    if request.args.get("cartao_atualizado") == "1":
        mensagem = "Cartão atualizado com sucesso!"
    elif request.args.get("erro_cartao_edicao"):
        erro = request.args.get("erro_cartao_edicao")
    elif request.args.get("cartao_excluido") == "1":
        mensagem = "Cartão excluído com sucesso!"
    elif request.args.get("erro_cartao_exclusao"):
        erro = request.args.get("erro_cartao_exclusao")

    if request.args.get("compra_atualizada") == "1":
        mensagem = "Compra atualizada com sucesso e parcelas recalculadas!"
    elif request.args.get("erro_edicao"):
        erro = erro or request.args.get("erro_edicao")

    if request.args.get("compra_excluida") == "1":
        mensagem = "Compra excluída com sucesso!"
    elif request.args.get("erro_exclusao"):
        erro = erro or request.args.get("erro_exclusao")

    if request.args.get("pagamento_salvo") == "1":
        mensagem = "Pagamento registrado com sucesso!"
    elif request.args.get("erro_pagamento"):
        erro = erro or request.args.get("erro_pagamento")
    elif request.args.get("compra_salva") == "1":
        mensagem = "Compra cadastrada e parcelas distribuídas nas faturas!"
    elif request.args.get("erro_compra"):
        erro = erro or request.args.get("erro_compra")
    elif request.args.get("salvo") == "1":
        mensagem = "Cartão cadastrado com sucesso!"

    return render_template(
        "cartoes.html",
        cartoes=cartoes,
        limite_total_cartoes=formatar_moeda(limite_total_cartoes),
        comprometido_total_cartoes=formatar_moeda(comprometido_total_cartoes),
        disponivel_total_cartoes=formatar_moeda(disponivel_total_cartoes),
        percentual_total_cartoes=float(percentual_total_cartoes),
        cartoes_ativos=cartoes_ativos,
        categorias=categorias,
        compras=compras,
        faturas=faturas,
        hoje=date.today().isoformat(),
        filtro_cartao=filtro_cartao,
        filtro_data_inicial=filtro_data_inicial,
        filtro_data_final=filtro_data_final,
        mensagem=mensagem,
        erro=erro
    )


# =====================================
# EDIÇÃO DE CARTÕES
# =====================================

@app.route("/cartoes/<int:cartao_id>/editar", methods=["GET", "POST"])
def editar_cartao(cartao_id):

    conexao = None
    cursor = None
    cartao = None
    erro = None

    # Identifica o usuário conectado
    usuario_id = session.get("usuario_id")

    try:

        conexao = conectar()
        cursor = conexao.cursor(dictionary=True)

        # Busca o cartão selecionado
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
            WHERE id = %s
              AND usuario_id = %s
        """, (cartao_id, usuario_id))
        cartao = cursor.fetchone()

        if cartao is None:
            raise ValueError("Cartão não encontrado.")

        if request.method == "POST":

            nome = request.form.get("nome", "").strip()
            bandeira = request.form.get("bandeira", "")
            ultimos_quatro = request.form.get(
                "ultimos_quatro", ""
            ).strip()
            limite_texto = request.form.get("limite", "")
            dia_fechamento_texto = request.form.get(
                "dia_fechamento", ""
            )
            dia_vencimento_texto = request.form.get(
                "dia_vencimento", ""
            )
            ativo_texto = request.form.get("ativo", "1")

            if not nome:
                raise ValueError("Informe o nome do cartão.")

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

            if len(ultimos_quatro) != 4 or not ultimos_quatro.isdigit():
                raise ValueError("Informe exatamente quatro números.")

            limite = converter_valor(limite_texto)

            if limite <= 0:
                raise ValueError("O limite precisa ser maior que zero.")

            try:
                dia_fechamento = int(dia_fechamento_texto)
                dia_vencimento = int(dia_vencimento_texto)
            except ValueError:
                raise ValueError(
                    "Informe os dias de fechamento e vencimento."
                )

            if not 1 <= dia_fechamento <= 31:
                raise ValueError("O fechamento deve ser entre 1 e 31.")

            if not 1 <= dia_vencimento <= 31:
                raise ValueError("O vencimento deve ser entre 1 e 31.")

            if ativo_texto not in ("0", "1"):
                raise ValueError("Selecione um status válido.")

            # Atualiza os dados do cartão
            cursor.execute("""
                UPDATE cartoes
                SET
                    nome = %s,
                    bandeira = %s,
                    ultimos_quatro = %s,
                    limite = %s,
                    dia_fechamento = %s,
                    dia_vencimento = %s,
                    ativo = %s
                WHERE id = %s
                  AND usuario_id = %s
            """, (
                nome,
                bandeira,
                ultimos_quatro,
                limite,
                dia_fechamento,
                dia_vencimento,
                ativo_texto == "1",
                cartao_id,
                usuario_id
            ))

            conexao.commit()

            return redirect(
                url_for("gerenciar_cartoes", cartao_atualizado="1")
            )

    except (InvalidOperation, ValueError) as erro_validacao:

        if conexao is not None and conexao.is_connected():
            conexao.rollback()

        erro = str(erro_validacao)

    except Error as erro_banco:

        print("Erro ao editar cartão:", erro_banco)

        if conexao is not None and conexao.is_connected():
            conexao.rollback()

        erro = "Não foi possível atualizar o cartão."

    finally:

        if cursor is not None:
            cursor.close()

        if conexao is not None and conexao.is_connected():
            conexao.close()

    if cartao is None:
        return redirect(
            url_for(
                "gerenciar_cartoes",
                erro_cartao_edicao=erro or "Cartão não encontrado."
            )
        )

    # Preserva os campos digitados em caso de erro
    if request.method == "POST":

        cartao["nome_input"] = request.form.get("nome", "")
        cartao["bandeira_input"] = request.form.get("bandeira", "")
        cartao["ultimos_quatro_input"] = request.form.get(
            "ultimos_quatro", ""
        )
        cartao["limite_input"] = request.form.get("limite", "")
        cartao["dia_fechamento_input"] = request.form.get(
            "dia_fechamento", ""
        )
        cartao["dia_vencimento_input"] = request.form.get(
            "dia_vencimento", ""
        )
        cartao["ativo_input"] = request.form.get("ativo", "1")

    else:

        cartao["nome_input"] = cartao["nome"]
        cartao["bandeira_input"] = cartao["bandeira"]
        cartao["ultimos_quatro_input"] = cartao["ultimos_quatro"]
        cartao["limite_input"] = str(cartao["limite"]).replace(".", ",")
        cartao["dia_fechamento_input"] = str(cartao["dia_fechamento"])
        cartao["dia_vencimento_input"] = str(cartao["dia_vencimento"])
        cartao["ativo_input"] = "1" if cartao["ativo"] else "0"

    return render_template(
        "editar_cartao.html",
        cartao=cartao,
        erro=erro
    )


# =====================================
# EXCLUSÃO DE CARTÕES
# =====================================

@app.route("/cartoes/<int:cartao_id>/excluir", methods=["POST"])
def excluir_cartao(cartao_id):
    usuario_id = session.get("usuario_id")
    conexao = None
    cursor = None

    try:
        conexao = conectar()
        cursor = conexao.cursor(dictionary=True)

        cursor.execute("""
            SELECT id, nome
            FROM cartoes
            WHERE id = %s
              AND usuario_id = %s
            FOR UPDATE
        """, (cartao_id, usuario_id))
        cartao = cursor.fetchone()
        if cartao is None:
            raise ValueError("Cartão não encontrado.")

        cursor.execute("""
            SELECT id
            FROM compras_cartao
            WHERE cartao_id = %s
              AND usuario_id = %s
            LIMIT 1
        """, (cartao_id, usuario_id))
        if cursor.fetchone() is not None:
            raise ValueError(
                "Este cartão possui compras registradas. "
                "Para preservar seu histórico financeiro, "
                "não é possível excluí-lo. Você pode marcá-lo como inativo."
            )

        cursor.execute("""
            SELECT id
            FROM faturas
            WHERE cartao_id = %s
              AND usuario_id = %s
            LIMIT 1
        """, (cartao_id, usuario_id))
        if cursor.fetchone() is not None:
            raise ValueError(
                "Este cartão possui faturas registradas e não pode ser excluído."
            )

        cursor.execute("""
            DELETE FROM cartoes
            WHERE id = %s
              AND usuario_id = %s
        """, (cartao_id, usuario_id))
        conexao.commit()
        return redirect(url_for("gerenciar_cartoes", cartao_excluido="1"))

    except ValueError as erro_validacao:
        if conexao is not None and conexao.is_connected():
            conexao.rollback()
        return redirect(url_for(
            "gerenciar_cartoes",
            erro_cartao_exclusao=str(erro_validacao)
        ))

    except Error as erro_banco:
        print("Erro ao excluir cartão:", erro_banco)
        if conexao is not None and conexao.is_connected():
            conexao.rollback()
        return redirect(url_for(
            "gerenciar_cartoes",
            erro_cartao_exclusao="Não foi possível excluir o cartão."
        ))

    finally:
        if cursor is not None:
            cursor.close()
        if conexao is not None and conexao.is_connected():
            conexao.close()


# =====================================
# CADASTRO DE COMPRAS NO CARTÃO
# =====================================

@app.route("/compras-cartao", methods=["POST"])
def registrar_compra_cartao():
    usuario_id = session.get("usuario_id")
    conexao = None
    cursor = None

    try:
        cartao_id_texto = request.form.get("cartao_id", "")
        categoria_id_texto = request.form.get("categoria_id", "")
        descricao = request.form.get("descricao", "").strip()
        valor_texto = request.form.get("valor_total", "")
        data_texto = request.form.get("data_compra", "")
        parcelas_texto = request.form.get("numero_parcelas", "")
        observacoes = request.form.get("observacoes", "").strip()

        if not descricao:
            raise ValueError("Informe a descrição da compra.")

        try:
            cartao_id = int(cartao_id_texto)
            categoria_id = int(categoria_id_texto)
            numero_parcelas = int(parcelas_texto)
        except ValueError:
            raise ValueError(
                "Selecione o cartão, a categoria e o número de parcelas."
            )

        if not 1 <= numero_parcelas <= 48:
            raise ValueError("A compra deve ter entre 1 e 48 parcelas.")

        valor_total = converter_valor(valor_texto)
        if valor_total <= 0:
            raise ValueError("O valor da compra precisa ser maior que zero.")

        if valor_total < Decimal("0.01") * numero_parcelas:
            raise ValueError(
                "O valor total não permite dividir a compra "
                "em parcelas de pelo menos R$ 0,01."
            )

        try:
            data_compra = date.fromisoformat(data_texto)
        except ValueError:
            raise ValueError("Informe uma data de compra válida.")

        conexao = conectar()
        cursor = conexao.cursor(dictionary=True)

        # O cartão precisa pertencer ao usuário e estar ativo.
        cursor.execute("""
            SELECT dia_fechamento, dia_vencimento
            FROM cartoes
            WHERE id = %s
              AND usuario_id = %s
              AND ativo = TRUE
        """, (cartao_id, usuario_id))
        cartao = cursor.fetchone()

        if cartao is None:
            raise ValueError("Selecione um cartão ativo válido.")

        # Categorias são um catálogo compartilhado.
        cursor.execute("""
            SELECT id
            FROM categorias
            WHERE id = %s
              AND ativa = TRUE
              AND tipo IN ('ESSENCIAL', 'NAO_ESSENCIAL')
        """, (categoria_id,))
        categoria = cursor.fetchone()

        if categoria is None:
            raise ValueError("Selecione uma categoria válida.")

        cursor.execute("""
            INSERT INTO compras_cartao (
                usuario_id,
                cartao_id,
                categoria_id,
                descricao,
                valor_total,
                data_compra,
                numero_parcelas,
                observacoes
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            usuario_id,
            cartao_id,
            categoria_id,
            descricao,
            valor_total,
            data_compra,
            numero_parcelas,
            observacoes or None
        ))
        compra_id = cursor.lastrowid

        valor_parcela = (
            valor_total / Decimal(numero_parcelas)
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        for numero in range(1, numero_parcelas + 1):
            data_fechamento, data_vencimento, mes_referencia = (
                calcular_datas_fatura(
                    data_compra,
                    cartao["dia_fechamento"],
                    cartao["dia_vencimento"],
                    numero
                )
            )

            # Só reutiliza uma fatura do mesmo usuário e do mesmo cartão.
            cursor.execute("""
                SELECT id
                FROM faturas
                WHERE cartao_id = %s
                  AND mes_referencia = %s
                  AND usuario_id = %s
                LIMIT 1
            """, (cartao_id, mes_referencia, usuario_id))
            fatura = cursor.fetchone()

            if fatura is None:
                cursor.execute("""
                    INSERT INTO faturas (
                        usuario_id,
                        cartao_id,
                        mes_referencia,
                        data_fechamento,
                        data_vencimento
                    )
                    VALUES (%s, %s, %s, %s, %s)
                """, (
                    usuario_id,
                    cartao_id,
                    mes_referencia,
                    data_fechamento,
                    data_vencimento
                ))
                fatura_id = cursor.lastrowid
            else:
                fatura_id = fatura["id"]

            if numero == numero_parcelas:
                valor_atual = (
                    valor_total - valor_parcela * (numero_parcelas - 1)
                )
            else:
                valor_atual = valor_parcela

            cursor.execute("""
                INSERT INTO parcelas_cartao (
                    usuario_id,
                    compra_id,
                    fatura_id,
                    numero_parcela,
                    valor
                )
                VALUES (%s, %s, %s, %s, %s)
            """, (
                usuario_id,
                compra_id,
                fatura_id,
                numero,
                valor_atual
            ))

        conexao.commit()
        return redirect(
            url_for("gerenciar_cartoes", compra_salva="1")
        )

    except (InvalidOperation, ValueError) as erro_validacao:
        if conexao is not None and conexao.is_connected():
            conexao.rollback()
        return redirect(
            url_for("gerenciar_cartoes", erro_compra=str(erro_validacao))
        )

    except Error as erro_banco:
        print("Erro ao registrar compra no cartão:", erro_banco)
        if conexao is not None and conexao.is_connected():
            conexao.rollback()
        return redirect(
            url_for(
                "gerenciar_cartoes",
                erro_compra="Não foi possível registrar a compra."
            )
        )

    finally:
        if cursor is not None:
            cursor.close()
        if conexao is not None and conexao.is_connected():
            conexao.close()


# =====================================
# REGISTRO DE PAGAMENTOS DAS FATURAS
# =====================================

@app.route("/pagamentos-fatura", methods=["POST"])
def registrar_pagamento_fatura():
    usuario_id = session.get("usuario_id")
    conexao = None
    cursor = None

    try:
        fatura_id_texto = request.form.get("fatura_id", "")
        valor_texto = request.form.get("valor", "")
        data_texto = request.form.get("data_pagamento", "")
        forma_pagamento = request.form.get("forma_pagamento", "")
        observacoes = request.form.get("observacoes", "").strip()

        try:
            fatura_id = int(fatura_id_texto)
        except ValueError:
            raise ValueError("Selecione uma fatura válida.")

        valor = converter_valor(valor_texto)
        if valor <= 0:
            raise ValueError("O pagamento precisa ser maior que zero.")

        try:
            data_pagamento = date.fromisoformat(data_texto)
        except ValueError:
            raise ValueError("Informe uma data de pagamento válida.")

        formas_validas = [
            "PIX", "DEBITO", "DINHEIRO",
            "TRANSFERENCIA", "BOLETO", "OUTRO"
        ]
        if forma_pagamento not in formas_validas:
            raise ValueError("Selecione uma forma de pagamento válida.")

        conexao = conectar()
        cursor = conexao.cursor(dictionary=True)

        # Só calcula saldo de fatura e de registros pertencentes ao usuário.
        cursor.execute("""
            SELECT
                COALESCE((
                    SELECT SUM(pc.valor)
                    FROM parcelas_cartao pc
                    WHERE pc.fatura_id = f.id
                      AND pc.usuario_id = %s
                ), 0) AS total_fatura,
                COALESCE((
                    SELECT SUM(pf.valor)
                    FROM pagamentos_fatura pf
                    WHERE pf.fatura_id = f.id
                      AND pf.usuario_id = %s
                ), 0) AS total_pago
            FROM faturas f
            INNER JOIN cartoes c
                ON c.id = f.cartao_id
               AND c.usuario_id = %s
            WHERE f.id = %s
              AND f.usuario_id = %s
            FOR UPDATE
        """, (
            usuario_id,
            usuario_id,
            usuario_id,
            fatura_id,
            usuario_id
        ))
        fatura = cursor.fetchone()

        if fatura is None:
            raise ValueError("A fatura selecionada não foi encontrada.")

        total_fatura = fatura["total_fatura"] or Decimal("0.00")
        total_pago = fatura["total_pago"] or Decimal("0.00")
        saldo_restante = total_fatura - total_pago

        if saldo_restante <= 0:
            raise ValueError("Esta fatura já está totalmente quitada.")

        if valor > saldo_restante:
            raise ValueError(
                "O pagamento ultrapassa o saldo restante de "
                + formatar_moeda(saldo_restante)
            )

        cursor.execute("""
            INSERT INTO pagamentos_fatura (
                usuario_id,
                fatura_id,
                valor,
                data_pagamento,
                forma_pagamento,
                observacoes
            )
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (
            usuario_id,
            fatura_id,
            valor,
            data_pagamento,
            forma_pagamento,
            observacoes or None
        ))

        conexao.commit()
        return redirect(
            url_for("gerenciar_cartoes", pagamento_salvo="1")
        )

    except (InvalidOperation, ValueError) as erro_validacao:
        if conexao is not None and conexao.is_connected():
            conexao.rollback()
        return redirect(
            url_for("gerenciar_cartoes", erro_pagamento=str(erro_validacao))
        )

    except Error as erro_banco:
        print("Erro ao registrar pagamento:", erro_banco)
        if conexao is not None and conexao.is_connected():
            conexao.rollback()
        return redirect(
            url_for(
                "gerenciar_cartoes",
                erro_pagamento="Não foi possível registrar o pagamento."
            )
        )

    finally:
        if cursor is not None:
            cursor.close()
        if conexao is not None and conexao.is_connected():
            conexao.close()


# =====================================
# EDIÇÃO DE COMPRAS NO CARTÃO
# =====================================

@app.route("/compras-cartao/<int:compra_id>/editar", methods=["GET", "POST"])
def editar_compra_cartao(compra_id):
    usuario_id = session.get("usuario_id")
    conexao = None
    cursor = None
    compra = None
    cartoes = []
    categorias = []
    erro = None

    try:
        conexao = conectar()
        cursor = conexao.cursor(dictionary=True)

        # A compra só pode ser carregada pelo seu proprietário.
        cursor.execute("""
            SELECT
                id, cartao_id, categoria_id, descricao,
                valor_total, data_compra, numero_parcelas, observacoes
            FROM compras_cartao
            WHERE id = %s
              AND usuario_id = %s
            FOR UPDATE
        """, (compra_id, usuario_id))
        compra = cursor.fetchone()

        if compra is None:
            raise ValueError("A compra não foi encontrada.")

        # Lista apenas os cartões do usuário conectado.
        cursor.execute("""
            SELECT
                id, nome, bandeira, ultimos_quatro,
                ativo, dia_fechamento, dia_vencimento
            FROM cartoes
            WHERE usuario_id = %s
              AND (ativo = TRUE OR id = %s)
            ORDER BY ativo DESC, nome
        """, (usuario_id, compra["cartao_id"]))
        cartoes = cursor.fetchall()

        # As categorias pertencem ao catálogo compartilhado.
        cursor.execute("""
            SELECT id, nome, tipo, ativa
            FROM categorias
            WHERE ativa = TRUE OR id = %s
            ORDER BY tipo, nome
        """, (compra["categoria_id"],))
        categorias = cursor.fetchall()

        if request.method == "POST":
            cartao_id_texto = request.form.get("cartao_id", "")
            categoria_id_texto = request.form.get("categoria_id", "")
            descricao = request.form.get("descricao", "").strip()
            valor_texto = request.form.get("valor_total", "")
            data_texto = request.form.get("data_compra", "")
            parcelas_texto = request.form.get("numero_parcelas", "")
            observacoes = request.form.get("observacoes", "").strip()

            try:
                cartao_id = int(cartao_id_texto)
                categoria_id = int(categoria_id_texto)
                numero_parcelas = int(parcelas_texto)
            except ValueError:
                raise ValueError(
                    "Selecione o cartão, a categoria e o número de parcelas."
                )

            if not descricao:
                raise ValueError("Informe a descrição da compra.")
            if not 1 <= numero_parcelas <= 48:
                raise ValueError("A compra deve ter entre 1 e 48 parcelas.")

            valor_total = converter_valor(valor_texto)
            if valor_total <= 0:
                raise ValueError("O valor da compra precisa ser maior que zero.")
            if valor_total < Decimal("0.01") * numero_parcelas:
                raise ValueError(
                    "O valor total não permite dividir a compra "
                    "em parcelas de pelo menos R$ 0,01."
                )

            try:
                data_compra = date.fromisoformat(data_texto)
            except ValueError:
                raise ValueError("Informe uma data de compra válida.")

            # O novo cartão precisa pertencer ao usuário conectado.
            cursor.execute("""
                SELECT dia_fechamento, dia_vencimento
                FROM cartoes
                WHERE id = %s
                  AND usuario_id = %s
                  AND (ativo = TRUE OR id = %s)
            """, (cartao_id, usuario_id, compra["cartao_id"]))
            cartao = cursor.fetchone()
            if cartao is None:
                raise ValueError("Selecione um cartão ativo válido.")

            cursor.execute("""
                SELECT id
                FROM categorias
                WHERE id = %s
                  AND (ativa = TRUE OR id = %s)
                  AND tipo IN ('ESSENCIAL', 'NAO_ESSENCIAL')
            """, (categoria_id, compra["categoria_id"]))
            categoria = cursor.fetchone()
            if categoria is None:
                raise ValueError("Selecione uma categoria válida.")

            # Recupera somente parcelas que pertencem à compra e ao usuário.
            cursor.execute("""
                SELECT DISTINCT fatura_id
                FROM parcelas_cartao
                WHERE compra_id = %s
                  AND usuario_id = %s
            """, (compra_id, usuario_id))
            faturas_relacionadas = cursor.fetchall()
            fatura_ids = [item["fatura_id"] for item in faturas_relacionadas]

            # Verifica pagamentos das faturas antigas do próprio usuário.
            if fatura_ids:
                marcadores = ", ".join(["%s"] * len(fatura_ids))
                cursor.execute(f"""
                    SELECT id
                    FROM faturas
                    WHERE id IN ({marcadores})
                      AND usuario_id = %s
                    FOR UPDATE
                """, tuple(fatura_ids) + (usuario_id,))
                cursor.fetchall()

                cursor.execute(f"""
                    SELECT id
                    FROM pagamentos_fatura
                    WHERE fatura_id IN ({marcadores})
                      AND usuario_id = %s
                    LIMIT 1
                """, tuple(fatura_ids) + (usuario_id,))
                pagamento = cursor.fetchone()

                if pagamento is not None:
                    raise ValueError(
                        "Esta compra não pode ser editada porque "
                        "uma das faturas relacionadas já possui pagamentos. "
                        "Isso preserva o histórico financeiro."
                    )

            # Calcula as novas datas e impede usar faturas já pagas.
            distribuicao = []
            for numero in range(1, numero_parcelas + 1):
                data_fechamento, data_vencimento, mes_referencia = (
                    calcular_datas_fatura(
                        data_compra,
                        cartao["dia_fechamento"],
                        cartao["dia_vencimento"],
                        numero
                    )
                )

                cursor.execute("""
                    SELECT pf.id
                    FROM faturas f
                    INNER JOIN pagamentos_fatura pf
                        ON pf.fatura_id = f.id
                    WHERE f.cartao_id = %s
                      AND f.mes_referencia = %s
                      AND f.usuario_id = %s
                      AND pf.usuario_id = %s
                    LIMIT 1
                """, (cartao_id, mes_referencia, usuario_id, usuario_id))
                pagamento_destino = cursor.fetchone()

                if pagamento_destino is not None:
                    raise ValueError(
                        "Uma das faturas do novo parcelamento já possui "
                        "pagamentos. A edição não foi realizada."
                    )

                distribuicao.append({
                    "numero": numero,
                    "data_fechamento": data_fechamento,
                    "data_vencimento": data_vencimento,
                    "mes_referencia": mes_referencia
                })

            # Remove parcelas antigas da compra, sempre com filtro de usuário.
            cursor.execute("""
                DELETE FROM parcelas_cartao
                WHERE compra_id = %s
                  AND usuario_id = %s
            """, (compra_id, usuario_id))

            # Remove apenas faturas do usuário que ficaram sem parcelas.
            for fatura_id in fatura_ids:
                cursor.execute("""
                    SELECT COUNT(*) AS quantidade
                    FROM parcelas_cartao
                    WHERE fatura_id = %s
                      AND usuario_id = %s
                """, (fatura_id, usuario_id))
                resultado = cursor.fetchone()

                if resultado["quantidade"] == 0:
                    cursor.execute("""
                        DELETE FROM faturas
                        WHERE id = %s
                          AND usuario_id = %s
                    """, (fatura_id, usuario_id))

            cursor.execute("""
                UPDATE compras_cartao
                SET
                    cartao_id = %s,
                    categoria_id = %s,
                    descricao = %s,
                    valor_total = %s,
                    data_compra = %s,
                    numero_parcelas = %s,
                    observacoes = %s
                WHERE id = %s
                  AND usuario_id = %s
            """, (
                cartao_id,
                categoria_id,
                descricao,
                valor_total,
                data_compra,
                numero_parcelas,
                observacoes or None,
                compra_id,
                usuario_id
            ))

            valor_parcela = (
                valor_total / Decimal(numero_parcelas)
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

            for item in distribuicao:
                cursor.execute("""
                    SELECT id
                    FROM faturas
                    WHERE cartao_id = %s
                      AND mes_referencia = %s
                      AND usuario_id = %s
                    LIMIT 1
                """, (cartao_id, item["mes_referencia"], usuario_id))
                fatura = cursor.fetchone()

                if fatura is None:
                    cursor.execute("""
                        INSERT INTO faturas (
                            usuario_id,
                            cartao_id,
                            mes_referencia,
                            data_fechamento,
                            data_vencimento
                        )
                        VALUES (%s, %s, %s, %s, %s)
                    """, (
                        usuario_id,
                        cartao_id,
                        item["mes_referencia"],
                        item["data_fechamento"],
                        item["data_vencimento"]
                    ))
                    fatura_id = cursor.lastrowid
                else:
                    fatura_id = fatura["id"]

                if item["numero"] == numero_parcelas:
                    valor_atual = (
                        valor_total - valor_parcela * (numero_parcelas - 1)
                    )
                else:
                    valor_atual = valor_parcela

                cursor.execute("""
                    INSERT INTO parcelas_cartao (
                        usuario_id,
                        compra_id,
                        fatura_id,
                        numero_parcela,
                        valor
                    )
                    VALUES (%s, %s, %s, %s, %s)
                """, (
                    usuario_id,
                    compra_id,
                    fatura_id,
                    item["numero"],
                    valor_atual
                ))

            conexao.commit()
            return redirect(
                url_for("gerenciar_cartoes", compra_atualizada="1")
            )

    except (InvalidOperation, ValueError) as erro_validacao:
        if conexao is not None and conexao.is_connected():
            conexao.rollback()
        erro = str(erro_validacao)

    except Error as erro_banco:
        print("Erro ao editar compra do cartão:", erro_banco)
        if conexao is not None and conexao.is_connected():
            conexao.rollback()
        erro = "Não foi possível atualizar a compra."

    finally:
        if cursor is not None:
            cursor.close()
        if conexao is not None and conexao.is_connected():
            conexao.close()

    if compra is None:
        return redirect(
            url_for(
                "gerenciar_cartoes",
                erro_edicao=erro or "A compra não foi encontrada."
            )
        )

    if request.method == "POST":
        compra["cartao_id_input"] = request.form.get(
            "cartao_id", str(compra["cartao_id"])
        )
        compra["categoria_id_input"] = request.form.get(
            "categoria_id", str(compra["categoria_id"])
        )
        compra["valor_input"] = request.form.get(
            "valor_total", str(compra["valor_total"])
        )
        compra["data_input"] = request.form.get(
            "data_compra", compra["data_compra"].isoformat()
        )
        compra["numero_parcelas_input"] = request.form.get(
            "numero_parcelas", str(compra["numero_parcelas"])
        )
        compra["observacoes_input"] = request.form.get(
            "observacoes", compra["observacoes"] or ""
        )
    else:
        compra["cartao_id_input"] = str(compra["cartao_id"])
        compra["categoria_id_input"] = str(compra["categoria_id"])
        compra["valor_input"] = str(compra["valor_total"])
        compra["data_input"] = compra["data_compra"].isoformat()
        compra["numero_parcelas_input"] = str(compra["numero_parcelas"])
        compra["observacoes_input"] = compra["observacoes"] or ""

    return render_template(
        "editar_compra_cartao.html",
        compra=compra,
        cartoes=cartoes,
        categorias=categorias,
        erro=erro
    )


# =====================================
# EXCLUIR COMPRA DO CARTÃO
# =====================================

@app.route("/compras-cartao/<int:compra_id>/excluir", methods=["POST"])
def excluir_compra_cartao(compra_id):
    usuario_id = session.get("usuario_id")
    conexao = None
    cursor = None

    try:
        conexao = conectar()
        cursor = conexao.cursor(dictionary=True)

        cursor.execute("""
            SELECT id, descricao
            FROM compras_cartao
            WHERE id = %s
              AND usuario_id = %s
            FOR UPDATE
        """, (compra_id, usuario_id))
        compra = cursor.fetchone()

        if compra is None:
            raise ValueError("A compra não foi encontrada.")

        cursor.execute("""
            SELECT DISTINCT fatura_id
            FROM parcelas_cartao
            WHERE compra_id = %s
              AND usuario_id = %s
        """, (compra_id, usuario_id))
        faturas_relacionadas = cursor.fetchall()
        fatura_ids = [item["fatura_id"] for item in faturas_relacionadas]

        if fatura_ids:
            marcadores = ", ".join(["%s"] * len(fatura_ids))

            cursor.execute(f"""
                SELECT id
                FROM faturas
                WHERE id IN ({marcadores})
                  AND usuario_id = %s
                FOR UPDATE
            """, tuple(fatura_ids) + (usuario_id,))
            cursor.fetchall()

            cursor.execute(f"""
                SELECT id
                FROM pagamentos_fatura
                WHERE fatura_id IN ({marcadores})
                  AND usuario_id = %s
                LIMIT 1
            """, tuple(fatura_ids) + (usuario_id,))
            pagamento = cursor.fetchone()

            if pagamento is not None:
                raise ValueError(
                    "Esta compra não pode ser excluída porque "
                    "uma das faturas relacionadas possui pagamentos. "
                    "Isso preserva a integridade do histórico financeiro."
                )

        cursor.execute("""
            DELETE FROM parcelas_cartao
            WHERE compra_id = %s
              AND usuario_id = %s
        """, (compra_id, usuario_id))

        cursor.execute("""
            DELETE FROM compras_cartao
            WHERE id = %s
              AND usuario_id = %s
        """, (compra_id, usuario_id))

        for fatura_id in fatura_ids:
            cursor.execute("""
                SELECT COUNT(*) AS quantidade
                FROM parcelas_cartao
                WHERE fatura_id = %s
                  AND usuario_id = %s
            """, (fatura_id, usuario_id))
            resultado = cursor.fetchone()

            if resultado["quantidade"] == 0:
                cursor.execute("""
                    DELETE FROM faturas
                    WHERE id = %s
                      AND usuario_id = %s
                """, (fatura_id, usuario_id))

        conexao.commit()
        return redirect(
            url_for("gerenciar_cartoes", compra_excluida="1")
        )

    except ValueError as erro_validacao:
        if conexao is not None and conexao.is_connected():
            conexao.rollback()
        return redirect(
            url_for("gerenciar_cartoes", erro_exclusao=str(erro_validacao))
        )

    except Error as erro_banco:
        print("Erro ao excluir compra:", erro_banco)
        if conexao is not None and conexao.is_connected():
            conexao.rollback()
        return redirect(
            url_for(
                "gerenciar_cartoes",
                erro_exclusao="Não foi possível excluir a compra."
            )
        )

    finally:
        if cursor is not None:
            cursor.close()
        if conexao is not None and conexao.is_connected():
            conexao.close()


# =====================================
# ORÇAMENTO MENSAL POR CATEGORIA
# =====================================

@app.route("/orcamentos", methods=["GET", "POST"])
def gerenciar_orcamentos():
    usuario_id = session.get("usuario_id")
    hoje = date.today()

    mes_selecionado = request.values.get("mes", default=hoje.month, type=int)
    ano_selecionado = request.values.get("ano", default=hoje.year, type=int)

    if mes_selecionado < 1 or mes_selecionado > 12:
        mes_selecionado = hoje.month
    if ano_selecionado < 2000 or ano_selecionado > 2100:
        ano_selecionado = hoje.year

    inicio_mes = date(ano_selecionado, mes_selecionado, 1)
    if mes_selecionado == 12:
        proximo_mes = date(ano_selecionado + 1, 1, 1)
    else:
        proximo_mes = date(ano_selecionado, mes_selecionado + 1, 1)

    meses = [
        (1, "Janeiro"), (2, "Fevereiro"), (3, "Março"),
        (4, "Abril"), (5, "Maio"), (6, "Junho"),
        (7, "Julho"), (8, "Agosto"), (9, "Setembro"),
        (10, "Outubro"), (11, "Novembro"), (12, "Dezembro")
    ]
    anos = list(range(hoje.year - 5, hoje.year + 2))
    if ano_selecionado not in anos:
        anos.append(ano_selecionado)
        anos.sort()

    mensagem = None
    erro = None
    if request.args.get("salvo") == "1":
        mensagem = "Orçamento salvo com sucesso!"
    elif request.args.get("atualizado") == "1":
        mensagem = "Orçamento atualizado com sucesso!"
    elif request.args.get("excluido") == "1":
        mensagem = "Orçamento excluído com sucesso!"

    # Grava orçamento sempre associado à conta autenticada.
    
    if request.method == "POST":
        conexao = None
        cursor = None

        try:
            acao = request.form.get("acao", "salvar")

            if acao not in ("salvar", "editar", "excluir"):
                raise ValueError("Operação inválida.")

            conexao = conectar()
            cursor = conexao.cursor(dictionary=True)

            # EDIÇÃO E EXCLUSÃO DE ORÇAMENTOS
            if acao in ("editar", "excluir"):
                orcamento_id = request.form.get(
                    "orcamento_id", type=int
                )

                if not orcamento_id:
                    raise ValueError("Orçamento não informado.")

                # Confere se o orçamento pertence ao usuário
                # e ao mês selecionado.
                cursor.execute("""
                    SELECT id
                    FROM orcamentos_categoria
                    WHERE id = %s
                      AND usuario_id = %s
                      AND mes_referencia = %s
                    FOR UPDATE
                """, (
                    orcamento_id,
                    usuario_id,
                    inicio_mes
                ))

                if cursor.fetchone() is None:
                    raise ValueError(
                        "Orçamento não encontrado ou não disponível."
                    )

                # EXCLUIR ORÇAMENTO
                if acao == "excluir":
                    cursor.execute("""
                        DELETE FROM orcamentos_categoria
                        WHERE id = %s
                          AND usuario_id = %s
                          AND mes_referencia = %s
                    """, (
                        orcamento_id,
                        usuario_id,
                        inicio_mes
                    ))

                    conexao.commit()

                    return redirect(url_for(
                        "gerenciar_orcamentos",
                        mes=mes_selecionado,
                        ano=ano_selecionado,
                        excluido="1"
                    ))

                # EDITAR ORÇAMENTO
                valor_texto = request.form.get(
                    "valor_orcado", ""
                ).strip()

                if not valor_texto:
                    raise ValueError(
                        "Informe o novo valor do orçamento."
                    )

                valor = converter_valor(valor_texto)

                if valor <= Decimal("0.00"):
                    raise ValueError(
                        "O orçamento precisa ser maior que zero."
                    )

                cursor.execute("""
                    UPDATE orcamentos_categoria
                    SET valor_orcado = %s
                    WHERE id = %s
                      AND usuario_id = %s
                      AND mes_referencia = %s
                """, (
                    valor,
                    orcamento_id,
                    usuario_id,
                    inicio_mes
                ))

                conexao.commit()

                return redirect(url_for(
                    "gerenciar_orcamentos",
                    mes=mes_selecionado,
                    ano=ano_selecionado,
                    atualizado="1"
                ))

            # CADASTRAR NOVO ORÇAMENTO
            categoria_id = request.form.get(
                "categoria_id", type=int
            )

            valor_texto = request.form.get(
                "valor_orcado", ""
            ).strip()

            if not categoria_id:
                raise ValueError("Selecione uma categoria.")

            if not valor_texto:
                raise ValueError("Informe o valor do orçamento.")

            valor = converter_valor(valor_texto)

            if valor <= Decimal("0.00"):
                raise ValueError(
                    "O orçamento precisa ser maior que zero."
                )

            cursor.execute("""
                SELECT id
                FROM categorias
                WHERE id = %s
                  AND ativa = TRUE
                  AND tipo IN ('ESSENCIAL', 'NAO_ESSENCIAL')
            """, (categoria_id,))

            if cursor.fetchone() is None:
                raise ValueError(
                    "A categoria selecionada não está disponível."
                )

            cursor.execute("""
                INSERT INTO orcamentos_categoria (
                    usuario_id,
                    categoria_id,
                    mes_referencia,
                    valor_orcado
                )
                VALUES (%s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    valor_orcado = %s
            """, (
                usuario_id,
                categoria_id,
                inicio_mes,
                valor,
                valor
            ))

            conexao.commit()

            return redirect(url_for(
                "gerenciar_orcamentos",
                mes=mes_selecionado,
                ano=ano_selecionado,
                salvo="1"
            ))

        except (InvalidOperation, ValueError) as erro_validacao:
            erro = str(erro_validacao)

            if conexao is not None and conexao.is_connected():
                conexao.rollback()

        except Error as erro_banco:
            print("Erro ao gerenciar orçamento:", erro_banco)
            erro = (
                "Não foi possível realizar a operação. "
                "Verifique o banco de dados."
            )

            if conexao is not None and conexao.is_connected():
                conexao.rollback()

        finally:
            if cursor is not None:
                cursor.close()

            if conexao is not None and conexao.is_connected():
                conexao.close()


    categorias = []
    orcamentos = []
    alertas_orcamento = []
    gastos_por_categoria = {}
    total_orcado = Decimal("0.00")
    total_gasto = Decimal("0.00")
    total_disponivel = Decimal("0.00")

    conexao = None
    cursor = None
    try:
        conexao = conectar()
        cursor = conexao.cursor(dictionary=True)

        # Catálogo de categorias compartilhado.
        cursor.execute("""
            SELECT id, nome, tipo
            FROM categorias
            WHERE ativa = TRUE
            ORDER BY tipo, nome
        """)
        categorias = cursor.fetchall()

        # Orçamentos visíveis apenas para o usuário conectado.
        cursor.execute("""
            SELECT
                oc.id,
                oc.categoria_id,
                c.nome AS categoria,
                c.tipo,
                oc.valor_orcado
            FROM orcamentos_categoria oc
            INNER JOIN categorias c
                ON c.id = oc.categoria_id
            WHERE oc.usuario_id = %s
              AND oc.mes_referencia = %s
            ORDER BY c.tipo, c.nome
        """, (usuario_id, inicio_mes))
        orcamentos = cursor.fetchall()

        # Gastos diretos e parcelas só da conta ativa.
        cursor.execute("""
            SELECT
                movimentacoes.categoria_id,
                SUM(movimentacoes.valor) AS total_gasto
            FROM (
                SELECT d.categoria_id, d.valor
                FROM despesas d
                WHERE d.data_despesa >= %s
                  AND d.data_despesa < %s
                  AND d.usuario_id = %s

                UNION ALL

                SELECT cc.categoria_id, pc.valor
                FROM parcelas_cartao pc
                INNER JOIN faturas f
                    ON f.id = pc.fatura_id
                INNER JOIN compras_cartao cc
                    ON cc.id = pc.compra_id
                WHERE f.mes_referencia >= %s
                  AND f.mes_referencia < %s
                  AND pc.usuario_id = %s
                  AND f.usuario_id = %s
                  AND cc.usuario_id = %s
            ) AS movimentacoes
            GROUP BY movimentacoes.categoria_id
        """, (
            inicio_mes, proximo_mes, usuario_id,
            inicio_mes, proximo_mes, usuario_id, usuario_id, usuario_id
        ))
        resultado_gastos = cursor.fetchall()
        gastos_por_categoria = {
            item["categoria_id"]: item["total_gasto"]
            for item in resultado_gastos
        }

        for orcamento in orcamentos:
            valor = Decimal(str(orcamento["valor_orcado"] or 0))
            gasto = Decimal(str(
                gastos_por_categoria.get(orcamento["categoria_id"], 0) or 0
            ))
            restante = valor - gasto
            percentual = (
                (gasto / valor) * Decimal("100")
                if valor > 0 else Decimal("0.00")
            )

            orcamento["valor_orcado_formatado"] = formatar_moeda(valor)
            orcamento["total_gasto_formatado"] = formatar_moeda(gasto)
            orcamento["restante_formatado"] = formatar_moeda(restante)
            orcamento["percentual_utilizado"] = float(percentual)
            orcamento["percentual_formatado"] = f"{percentual:.1f}".replace(".", ",")
            orcamento["largura_barra"] = min(float(percentual), 100.0)

            if percentual > Decimal("100"):
                orcamento["classe_progresso"] = "excedido"
            elif percentual >= Decimal("80"):
                orcamento["classe_progresso"] = "atencao"
            else:
                orcamento["classe_progresso"] = "normal"

            if percentual >= Decimal("100"):
                if gasto > valor:
                    titulo_alerta = "Orçamento ultrapassado"
                    mensagem_alerta = (
                        f"Você já gastou {formatar_moeda(gasto)} na categoria "
                        f"{orcamento['categoria']}, ultrapassando o limite de "
                        f"{formatar_moeda(valor)}."
                    )
                else:
                    titulo_alerta = "Orçamento atingido"
                    mensagem_alerta = (
                        f"Você atingiu 100% do orçamento de {orcamento['categoria']}."
                    )
                alertas_orcamento.append({
                    "categoria": orcamento["categoria"],
                    "titulo": titulo_alerta,
                    "mensagem": mensagem_alerta,
                    "classe": "excedido"
                })
            elif percentual >= Decimal("80"):
                alertas_orcamento.append({
                    "categoria": orcamento["categoria"],
                    "titulo": "Atenção ao orçamento",
                    "mensagem": (
                        f"Você já utilizou {orcamento['percentual_formatado']}% "
                        f"do orçamento de {orcamento['categoria']}."
                    ),
                    "classe": "atencao"
                })

            orcamento["tipo_label"] = (
                "Essencial" if orcamento["tipo"] == "ESSENCIAL"
                else "Não essencial"
            )
            total_orcado += valor
            total_gasto += gasto

        total_disponivel = total_orcado - total_gasto

    except Error as erro_banco:
        print("Erro ao consultar orçamentos:", erro_banco)
        erro = erro or "Não foi possível carregar os orçamentos."
    finally:
        if cursor is not None:
            cursor.close()
        if conexao is not None and conexao.is_connected():
            conexao.close()

    percentual_total = (
        float((total_gasto / total_orcado) * Decimal("100"))
        if total_orcado > 0 else 0.0
    )

    return render_template(
        "orcamentos.html",
        categorias=categorias,
        orcamentos=orcamentos,
        alertas_orcamento=alertas_orcamento,
        meses=meses,
        anos=anos,
        mes_selecionado=mes_selecionado,
        ano_selecionado=ano_selecionado,
        total_orcado_formatado=formatar_moeda(total_orcado),
        total_gasto_formatado=formatar_moeda(total_gasto),
        total_disponivel_formatado=formatar_moeda(total_disponivel),
        percentual_total=percentual_total,
        mensagem=mensagem,
        erro=erro
    )


# =====================================
# RELATÓRIOS FINANCEIROS
# =====================================

@app.route("/relatorios")
def relatorios():
    usuario_id = session.get("usuario_id")
    hoje = date.today()
    mes_selecionado = request.args.get("mes", default=hoje.month, type=int)
    ano_selecionado = request.args.get("ano", default=hoje.year, type=int)

    if mes_selecionado < 1 or mes_selecionado > 12:
        mes_selecionado = hoje.month
    if ano_selecionado < 2000 or ano_selecionado > 2100:
        ano_selecionado = hoje.year

    inicio_mes = date(ano_selecionado, mes_selecionado, 1)
    if mes_selecionado == 12:
        proximo_mes = date(ano_selecionado + 1, 1, 1)
    else:
        proximo_mes = date(ano_selecionado, mes_selecionado + 1, 1)

    meses = [
        (1, "Janeiro"), (2, "Fevereiro"), (3, "Março"),
        (4, "Abril"), (5, "Maio"), (6, "Junho"),
        (7, "Julho"), (8, "Agosto"), (9, "Setembro"),
        (10, "Outubro"), (11, "Novembro"), (12, "Dezembro")
    ]
    anos = list(range(hoje.year - 5, hoje.year + 2))
    if ano_selecionado not in anos:
        anos.append(ano_selecionado)
        anos.sort()

    receitas_total = Decimal("0.00")
    essenciais = Decimal("0.00")
    nao_essenciais = Decimal("0.00")
    compras_cartao = Decimal("0.00")
    despesas_por_categoria = []
    movimentacoes = []
    evolucao_mensal = []
    erro = None
    conexao = None
    cursor = None

    try:
        conexao = conectar()
        cursor = conexao.cursor(dictionary=True)

        # Total de receitas somente da conta ativa.
        cursor.execute("""
            SELECT COALESCE(SUM(valor), 0) AS total
            FROM receitas
            WHERE data_recebimento >= %s
              AND data_recebimento < %s
              AND usuario_id = %s
        """, (inicio_mes, proximo_mes, usuario_id))
        receitas_total = cursor.fetchone()["total"] or Decimal("0.00")

        # Despesas por categoria, incluindo parcelas de cartão do usuário.
        cursor.execute("""
            SELECT
                c.id AS categoria_id,
                c.nome AS categoria,
                c.tipo,
                SUM(m.valor) AS total
            FROM (
                SELECT d.categoria_id, d.valor
                FROM despesas d
                WHERE d.data_despesa >= %s
                  AND d.data_despesa < %s
                  AND d.usuario_id = %s

                UNION ALL

                SELECT cc.categoria_id, pc.valor
                FROM parcelas_cartao pc
                INNER JOIN faturas f
                    ON f.id = pc.fatura_id
                INNER JOIN compras_cartao cc
                    ON cc.id = pc.compra_id
                WHERE f.mes_referencia >= %s
                  AND f.mes_referencia < %s
                  AND pc.usuario_id = %s
                  AND f.usuario_id = %s
                  AND cc.usuario_id = %s
            ) AS m
            INNER JOIN categorias c
                ON c.id = m.categoria_id
            GROUP BY c.id, c.nome, c.tipo
            ORDER BY total DESC
        """, (
            inicio_mes, proximo_mes, usuario_id,
            inicio_mes, proximo_mes, usuario_id, usuario_id, usuario_id
        ))
        despesas_por_categoria = cursor.fetchall()

        for categoria in despesas_por_categoria:
            total = categoria["total"] or Decimal("0.00")
            categoria["tipo_label"] = (
                "Essencial" if categoria["tipo"] == "ESSENCIAL"
                else "Não essencial"
            )
            categoria["total_formatado"] = formatar_moeda(total)
            if categoria["tipo"] == "ESSENCIAL":
                essenciais += total
            elif categoria["tipo"] == "NAO_ESSENCIAL":
                nao_essenciais += total

        # Total de parcelas do usuário no período.
        cursor.execute("""
            SELECT COALESCE(SUM(pc.valor), 0) AS total
            FROM parcelas_cartao pc
            INNER JOIN faturas f
                ON f.id = pc.fatura_id
            INNER JOIN compras_cartao cc
                ON cc.id = pc.compra_id
            WHERE f.mes_referencia >= %s
              AND f.mes_referencia < %s
              AND pc.usuario_id = %s
              AND f.usuario_id = %s
              AND cc.usuario_id = %s
        """, (
            inicio_mes, proximo_mes,
            usuario_id, usuario_id, usuario_id
        ))
        compras_cartao = cursor.fetchone()["total"] or Decimal("0.00")

        despesas_total = essenciais + nao_essenciais
        resultado_mes = receitas_total - despesas_total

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
            grafico_despesas = "conic-gradient(#E8EDF3 0deg 360deg)"

        # Estrutura fixa dos doze meses para o gráfico anual.
        nomes_meses_abreviados = [
            "Jan", "Fev", "Mar", "Abr", "Mai", "Jun",
            "Jul", "Ago", "Set", "Out", "Nov", "Dez"
        ]
        evolucao_mensal = [
            {
                "ano": ano_selecionado,
                "numero_mes": numero_mes,
                "mes_label": nomes_meses_abreviados[numero_mes - 1],
                "receitas": Decimal("0.00"),
                "despesas": Decimal("0.00")
            }
            for numero_mes in range(1, 13)
        ]
        inicio_evolucao = date(ano_selecionado, 1, 1)
        fim_evolucao = date(ano_selecionado + 1, 1, 1)

        cursor.execute("""
            SELECT
                YEAR(m.data_movimentacao) AS ano,
                MONTH(m.data_movimentacao) AS mes,
                m.tipo_movimentacao,
                COALESCE(SUM(m.valor), 0) AS total
            FROM (
                SELECT
                    r.data_recebimento AS data_movimentacao,
                    'RECEITA' AS tipo_movimentacao,
                    r.valor
                FROM receitas r
                WHERE r.data_recebimento >= %s
                  AND r.data_recebimento < %s
                  AND r.usuario_id = %s

                UNION ALL

                SELECT
                    d.data_despesa AS data_movimentacao,
                    'DESPESA' AS tipo_movimentacao,
                    d.valor
                FROM despesas d
                WHERE d.data_despesa >= %s
                  AND d.data_despesa < %s
                  AND d.usuario_id = %s

                UNION ALL

                SELECT
                    f.mes_referencia AS data_movimentacao,
                    'DESPESA' AS tipo_movimentacao,
                    pc.valor
                FROM parcelas_cartao pc
                INNER JOIN faturas f
                    ON f.id = pc.fatura_id
                INNER JOIN compras_cartao cc
                    ON cc.id = pc.compra_id
                WHERE f.mes_referencia >= %s
                  AND f.mes_referencia < %s
                  AND pc.usuario_id = %s
                  AND f.usuario_id = %s
                  AND cc.usuario_id = %s
            ) AS m
            GROUP BY
                YEAR(m.data_movimentacao),
                MONTH(m.data_movimentacao),
                m.tipo_movimentacao
            ORDER BY ano, mes
        """, (
            inicio_evolucao, fim_evolucao, usuario_id,
            inicio_evolucao, fim_evolucao, usuario_id,
            inicio_evolucao, fim_evolucao,
            usuario_id, usuario_id, usuario_id
        ))

        periodos_por_chave = {
            (periodo["ano"], periodo["numero_mes"]): periodo
            for periodo in evolucao_mensal
        }
        for registro in cursor.fetchall():
            chave = (registro["ano"], registro["mes"])
            periodo = periodos_por_chave.get(chave)
            if periodo is not None:
                total = registro["total"] or Decimal("0.00")
                if registro["tipo_movimentacao"] == "RECEITA":
                    periodo["receitas"] = total
                else:
                    periodo["despesas"] = total

        maior_valor = max(
            (max(periodo["receitas"], periodo["despesas"])
             for periodo in evolucao_mensal),
            default=Decimal("0.00")
        )
        for periodo in evolucao_mensal:
            periodo["saldo"] = periodo["receitas"] - periodo["despesas"]
            periodo["receitas_formatado"] = formatar_moeda(periodo["receitas"])
            periodo["despesas_formatado"] = formatar_moeda(periodo["despesas"])
            periodo["saldo_formatado"] = formatar_moeda(periodo["saldo"])
            if maior_valor > 0:
                periodo["receitas_largura"] = float(
                    periodo["receitas"] / maior_valor * Decimal("100")
                )
                periodo["despesas_largura"] = float(
                    periodo["despesas"] / maior_valor * Decimal("100")
                )
            else:
                periodo["receitas_largura"] = 0
                periodo["despesas_largura"] = 0

        # Movimentações do período, isoladas pela conta ativa.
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
                  AND r.usuario_id = %s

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
                  AND d.usuario_id = %s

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
                  AND pc.usuario_id = %s
                  AND f.usuario_id = %s
                  AND cc.usuario_id = %s
            ) AS movimentacoes
            ORDER BY data_movimentacao DESC, ordem_id DESC
        """, (
            inicio_mes, proximo_mes, usuario_id,
            inicio_mes, proximo_mes, usuario_id,
            inicio_mes, proximo_mes, usuario_id, usuario_id, usuario_id
        ))
        movimentacoes = cursor.fetchall()

        for movimentacao in movimentacoes:
            movimentacao["valor_formatado"] = formatar_moeda(movimentacao["valor"])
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
        if cursor is not None:
            cursor.close()
        if conexao is not None and conexao.is_connected():
            conexao.close()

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
        evolucao_mensal=evolucao_mensal,
        despesas_por_categoria=despesas_por_categoria,
        movimentacoes=movimentacoes,
        erro=erro
    )


# =====================================
# EXPORTAR RELATÓRIO PARA EXCEL
# =====================================

@app.route("/relatorios/exportar-excel")
def exportar_relatorio_excel():
    usuario_id = session.get("usuario_id")
    hoje = date.today()
    mes_selecionado = request.args.get("mes", default=hoje.month, type=int)
    ano_selecionado = request.args.get("ano", default=hoje.year, type=int)

    if mes_selecionado < 1 or mes_selecionado > 12:
        mes_selecionado = hoje.month
    if ano_selecionado < 2000 or ano_selecionado > 2100:
        ano_selecionado = hoje.year

    inicio_mes = date(ano_selecionado, mes_selecionado, 1)
    if mes_selecionado == 12:
        proximo_mes = date(ano_selecionado + 1, 1, 1)
    else:
        proximo_mes = date(ano_selecionado, mes_selecionado + 1, 1)

    conexao = None
    cursor = None
    movimentacoes = []
    try:
        conexao = conectar()
        cursor = conexao.cursor(dictionary=True)

        # Exporta somente receitas, despesas e parcelas da conta ativa.
        cursor.execute("""
            SELECT
                r.data_recebimento AS data,
                'Receita' AS movimento,
                r.descricao,
                'Receita' AS categoria,
                'Receita' AS classificacao,
                r.valor,
                'Receita' AS origem,
                CASE r.tipo
                    WHEN 'SALARIO' THEN 'Salário'
                    WHEN 'RENDA_EXTRA' THEN 'Renda extra'
                    ELSE 'Outra receita'
                END AS referencia,
                r.observacoes
            FROM receitas r
            WHERE r.data_recebimento >= %s
              AND r.data_recebimento < %s
              AND r.usuario_id = %s

            UNION ALL

            SELECT
                d.data_despesa AS data,
                'Despesa' AS movimento,
                d.descricao,
                c.nome AS categoria,
                CASE c.tipo
                    WHEN 'ESSENCIAL' THEN 'Essencial'
                    ELSE 'Não essencial'
                END AS classificacao,
                d.valor,
                'Despesa' AS origem,
                CASE d.forma_pagamento
                    WHEN 'PIX' THEN 'PIX'
                    WHEN 'DEBITO' THEN 'Cartão de débito'
                    WHEN 'DINHEIRO' THEN 'Dinheiro'
                    WHEN 'TRANSFERENCIA' THEN 'Transferência'
                    WHEN 'BOLETO' THEN 'Boleto'
                    ELSE 'Outro'
                END AS referencia,
                d.observacoes
            FROM despesas d
            INNER JOIN categorias c
                ON c.id = d.categoria_id
            WHERE d.data_despesa >= %s
              AND d.data_despesa < %s
              AND d.usuario_id = %s

            UNION ALL

            SELECT
                f.mes_referencia AS data,
                'Despesa' AS movimento,
                CONCAT(
                    cc.descricao,
                    ' - parcela ',
                    pc.numero_parcela,
                    '/',
                    cc.numero_parcelas
                ) AS descricao,
                cat.nome AS categoria,
                CASE cat.tipo
                    WHEN 'ESSENCIAL' THEN 'Essencial'
                    ELSE 'Não essencial'
                END AS classificacao,
                pc.valor,
                'Cartão de crédito' AS origem,
                CONCAT(
                    cart.nome,
                    ' - ',
                    cart.bandeira,
                    ' final ',
                    cart.ultimos_quatro
                ) AS referencia,
                cc.observacoes
            FROM parcelas_cartao pc
            INNER JOIN faturas f
                ON f.id = pc.fatura_id
            INNER JOIN compras_cartao cc
                ON cc.id = pc.compra_id
            INNER JOIN categorias cat
                ON cat.id = cc.categoria_id
            INNER JOIN cartoes cart
                ON cart.id = cc.cartao_id
            WHERE f.mes_referencia >= %s
              AND f.mes_referencia < %s
              AND pc.usuario_id = %s
              AND f.usuario_id = %s
              AND cc.usuario_id = %s
              AND cart.usuario_id = %s
            ORDER BY data ASC, descricao ASC
        """, (
            inicio_mes, proximo_mes, usuario_id,
            inicio_mes, proximo_mes, usuario_id,
            inicio_mes, proximo_mes,
            usuario_id, usuario_id, usuario_id, usuario_id
        ))
        movimentacoes = cursor.fetchall()

    except Error as erro_banco:
        print("Erro ao exportar relatório:", erro_banco)
        return (
            "Não foi possível gerar o relatório. "
            "Verifique a conexão com o banco de dados.",
            500
        )
    finally:
        if cursor is not None:
            cursor.close()
        if conexao is not None and conexao.is_connected():
            conexao.close()

    nomes_meses = [
        "Janeiro", "Fevereiro", "Março", "Abril",
        "Maio", "Junho", "Julho", "Agosto",
        "Setembro", "Outubro", "Novembro", "Dezembro"
    ]
    periodo = f"{nomes_meses[mes_selecionado - 1]} de {ano_selecionado}"
    arquivo = gerar_planilha_financeira(movimentacoes, periodo)

    return send_file(
        arquivo,
        as_attachment=True,
        download_name=(
            f"relatorio_financeiro_{ano_selecionado}_"
            f"{mes_selecionado:02d}.xlsx"
        ),
        mimetype=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        )
    )


# =====================================
# METAS FINANCEIRAS
# =====================================

@app.route("/metas", methods=["GET", "POST"])
def gerenciar_metas():
    usuario_id = session.get("usuario_id")
    mensagem = None
    erro = None
    metas = []

    if request.args.get("salvo") == "1":
        mensagem = "Meta cadastrada com sucesso!"
    elif request.args.get("aporte_salvo") == "1":
        mensagem = "Aporte registrado com sucesso!"
    elif request.args.get("erro_aporte"):
        erro = request.args.get("erro_aporte")

    # Cadastro de meta vinculado ao usuário autenticado.
    if request.method == "POST":
        conexao = None
        cursor = None
        try:
            nome = request.form.get("nome", "").strip()
            descricao = request.form.get("descricao", "").strip()
            valor_texto = request.form.get("valor_objetivo", "").strip()
            data_limite_texto = request.form.get("data_limite", "").strip()

            if not nome:
                raise ValueError("Informe o nome da meta.")
            if not valor_texto:
                raise ValueError("Informe o valor da meta.")

            valor_objetivo = converter_valor(valor_texto)
            if valor_objetivo <= Decimal("0.00"):
                raise ValueError("O valor da meta precisa ser maior que zero.")

            if data_limite_texto:
                try:
                    data_limite = date.fromisoformat(data_limite_texto)
                except ValueError:
                    raise ValueError("Informe uma data limite válida.")
            else:
                data_limite = None

            conexao = conectar()
            cursor = conexao.cursor()
            cursor.execute("""
                INSERT INTO metas_financeiras (
                    usuario_id,
                    nome,
                    descricao,
                    valor_objetivo,
                    data_limite
                )
                VALUES (%s, %s, %s, %s, %s)
            """, (
                usuario_id,
                nome,
                descricao or None,
                valor_objetivo,
                data_limite
            ))
            conexao.commit()
            return redirect(url_for("gerenciar_metas", salvo="1"))

        except (InvalidOperation, ValueError) as erro_validacao:
            erro = str(erro_validacao)
            if conexao is not None and conexao.is_connected():
                conexao.rollback()
        except Error as erro_banco:
            print("Erro ao cadastrar meta:", erro_banco)
            erro = "Não foi possível cadastrar a meta."
            if conexao is not None and conexao.is_connected():
                conexao.rollback()
        finally:
            if cursor is not None:
                cursor.close()
            if conexao is not None and conexao.is_connected():
                conexao.close()

    conexao = None
    cursor = None
    try:
        conexao = conectar()
        cursor = conexao.cursor(dictionary=True)
        cursor.execute("""
            SELECT
                m.id,
                m.nome,
                m.descricao,
                m.valor_objetivo,
                m.data_limite,
                COALESCE(SUM(a.valor), 0) AS total_guardado
            FROM metas_financeiras m
            LEFT JOIN aportes_metas a
                ON a.meta_id = m.id
               AND a.usuario_id = %s
            WHERE m.ativa = TRUE
              AND m.usuario_id = %s
            GROUP BY
                m.id,
                m.nome,
                m.descricao,
                m.valor_objetivo,
                m.data_limite
            ORDER BY m.id DESC
        """, (usuario_id, usuario_id))
        metas = cursor.fetchall()

        for meta in metas:
            valor_objetivo = Decimal(str(meta["valor_objetivo"] or 0))
            total_guardado = Decimal(str(meta["total_guardado"] or 0))
            restante = max(valor_objetivo - total_guardado, Decimal("0.00"))
            percentual = (
                (total_guardado / valor_objetivo) * Decimal("100")
                if valor_objetivo > 0 else Decimal("0.00")
            )

            meta["valor_objetivo_formatado"] = formatar_moeda(valor_objetivo)
            meta["total_guardado_formatado"] = formatar_moeda(total_guardado)
            meta["valor_restante_formatado"] = formatar_moeda(restante)
            meta["percentual_formatado"] = f"{percentual:.1f}".replace(".", ",")
            meta["largura_barra"] = min(float(percentual), 100.0)
            meta["concluida"] = total_guardado >= valor_objetivo
            meta["data_limite_formatada"] = (
                meta["data_limite"].strftime("%d/%m/%Y")
                if meta["data_limite"] else "Sem prazo definido"
            )

    except Error as erro_banco:
        print("Erro ao consultar metas:", erro_banco)
        erro = erro or "Não foi possível carregar as metas."
    finally:
        if cursor is not None:
            cursor.close()
        if conexao is not None and conexao.is_connected():
            conexao.close()

    return render_template(
        "metas.html",
        metas=metas,
        mensagem=mensagem,
        erro=erro,
        hoje=date.today().isoformat()
    )


# =====================================
# REGISTRAR APORTE EM UMA META
# =====================================

@app.route(
    "/metas/<int:meta_id>/aportes",
    methods=["POST"]
)
def registrar_aporte_meta(meta_id):
    usuario_id = session.get("usuario_id")
    conexao = None
    cursor = None

    try:
        valor_texto = request.form.get("valor", "").strip()
        data_texto = request.form.get("data_aporte", "").strip()
        descricao = request.form.get("descricao", "").strip()

        if not valor_texto:
            raise ValueError("Informe o valor do aporte.")
        valor = converter_valor(valor_texto)
        if valor <= Decimal("0.00"):
            raise ValueError("O aporte precisa ser maior que zero.")

        if not data_texto:
            raise ValueError("Informe a data do aporte.")
        try:
            data_aporte = date.fromisoformat(data_texto)
        except ValueError:
            raise ValueError("Informe uma data de aporte válida.")

        conexao = conectar()
        cursor = conexao.cursor(dictionary=True)

        # Só permite aportar em meta ativa pertencente ao usuário conectado.
        cursor.execute("""
            SELECT id
            FROM metas_financeiras
            WHERE id = %s
              AND usuario_id = %s
              AND ativa = TRUE
            FOR UPDATE
        """, (meta_id, usuario_id))
        if cursor.fetchone() is None:
            raise ValueError("Meta financeira não encontrada.")

        cursor.execute("""
            INSERT INTO aportes_metas (
                usuario_id,
                meta_id,
                valor,
                data_aporte,
                descricao
            )
            VALUES (%s, %s, %s, %s, %s)
        """, (
            usuario_id,
            meta_id,
            valor,
            data_aporte,
            descricao or None
        ))

        conexao.commit()
        return redirect(url_for("gerenciar_metas", aporte_salvo="1"))

    except (InvalidOperation, ValueError) as erro_validacao:
        if conexao is not None and conexao.is_connected():
            conexao.rollback()
        return redirect(url_for("gerenciar_metas", erro_aporte=str(erro_validacao)))

    except Error as erro_banco:
        print("Erro ao registrar aporte:", erro_banco)
        if conexao is not None and conexao.is_connected():
            conexao.rollback()
        return redirect(url_for(
            "gerenciar_metas",
            erro_aporte="Não foi possível registrar o aporte."
        ))

    finally:
        if cursor is not None:
            cursor.close()
        if conexao is not None and conexao.is_connected():
            conexao.close()


# =====================================
# INICIA O SERVIDOR
# =====================================

if __name__ == "__main__":

    app.run(debug=True)
