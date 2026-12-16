![Meu Financeiro](https://img.shields.io/badge/MEU%20FINANCEIRO-CONTROLE%20PESSOAL-16A36A?style=for-the-badge&logo=wallet&logoColor=white)

![Python](https://img.shields.io/badge/Python-3.x-6C757D?style=flat-square&logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-Web%20Framework-16A36A?style=flat-square&logo=flask&logoColor=white)
![MySQL](https://img.shields.io/badge/MySQL-Database-6C757D?style=flat-square&logo=mysql&logoColor=white)
![Status](https://img.shields.io/badge/Projeto-Uso%20Pessoal-16A36A?style=flat-square)

# MEU FINANCEIRO

**Organização financeira. Planejamento. Controle.**

Sistema pessoal de controle financeiro desenvolvido em Python, Flask e MySQL, com interface web e assistente financeiro integrado à inteligência artificial.

O projeto é de uso exclusivamente pessoal, com foco em organização financeira, acompanhamento de despesas, planejamento mensal e análise dos hábitos de consumo.

---

## 01. Objetivo do projeto

Centralizar o controle das finanças pessoais em um único sistema, permitindo acompanhar receitas, despesas, cartões de crédito, orçamentos e metas financeiras.

O sistema está sendo desenvolvido de forma incremental, priorizando segurança, facilidade de utilização e preservação dos dados financeiros.

## 02. Tecnologias utilizadas

| Tecnologia | Aplicação |
|---|---|
| Python | Linguagem principal |
| Flask | Aplicação web |
| MySQL 8.0 | Banco de dados |
| HTML5 e CSS3 | Interface |
| JavaScript | Interatividade |
| OpenAI API | Assistente financeiro |
| Python-dotenv | Variáveis de ambiente |

## 03. Funcionalidades implementadas

### 💰 Controle financeiro
- Cadastro e gerenciamento de usuários.
- Sistema de login.
- Recuperação de senha por e-mail.
- Cadastro de salário e outras receitas.
- Registro de gastos essenciais.
- Registro de gastos não essenciais.
- Organização por categorias.

### 💳 Cartões de crédito
- Cadastro e gerenciamento de cartões.
- Registro de compras.
- Controle de parcelas.
- Organização das faturas mensais.

### 📊 Orçamento mensal
- Definição de limites por categoria.
- Consulta por mês e ano.
- Cálculo automático dos valores utilizados.
- Exibição do saldo disponível.
- Barras de progresso.
- Alertas de utilização em 80%, 100% e acima de 100%.
- Separação entre gastos essenciais e não essenciais.
- Edição de orçamentos cadastrados.
- Exclusão individual de orçamentos com confirmação.
- Preservação das despesas, receitas e compras no cartão ao excluir um orçamento.

### 🎯 Metas financeiras
- Área de gerenciamento de metas.
- Acompanhamento dos objetivos financeiros.

### 📈 Relatórios
- Área de relatórios financeiros.
- Consulta e acompanhamento das movimentações.

### 🤖 Assistente financeiro com IA
- Integração com a API da OpenAI.
- Assistente para análise das informações financeiras.
- Histórico de conversas.
- Consultas financeiras em modo de leitura, sem autorização para modificar lançamentos.

---

## 04. Identidade visual

O sistema utiliza uma identidade visual própria, com cores associadas à organização e ao acompanhamento financeiro.

| Cor | Código | Aplicação |
|---|---|---|
| Verde | `#16A36A` | Identidade e progresso normal |
| Amarelo/laranja | `#E9A23B` | Alertas e atenção |
| Vermelho | `#DC3545` | Limites ultrapassados |
| Cinza | `#6C757D` | Textos secundários |
| Verde-claro | `#F0FAF5` | Destaques positivos |
| Branco | `#FFFFFF` | Fundo dos painéis |

---

## 05. Estrutura do projeto

Principais arquivos e diretórios:

```text
Meu Financeiro/
│
├── app.py
├── database.py
├── assistente_ia.py
├── excel_export.py
├── requirements.txt
├── .env.example
├── .gitignore
│
├── templates/
│   └── páginas HTML
│
├── static/
│   ├── css/
│   ├── js/
│   └── imagens/
│
└── arquivos auxiliares
```

- `app.py`: aplicação principal e rotas Flask.
- `database.py`: conexão e funcionalidades relacionadas ao banco.
- `assistente_ia.py`: integração com o assistente financeiro.
- `excel_export.py`: exportação para Excel.
- `templates/`: páginas HTML.
- `static/`: estilos, scripts e recursos visuais.
- `requirements.txt`: dependências Python.
- `.env.example`: modelo das variáveis de ambiente.
- `.env`: configurações privadas locais, não versionadas no GitHub.

## 06. Configuração do ambiente

### Pré-requisitos

- Windows 11.
- Python.
- MySQL Server 8.0.
- MySQL Workbench.
- Visual Studio Code.
- Git.

### Criar ambiente virtual

```powershell
python -m venv .venv
```

### Ativar ambiente virtual

```powershell
.\.venv\Scripts\Activate.ps1
```

### Instalar dependências

```powershell
python -m pip install -r requirements.txt
```

### Configurar variáveis de ambiente

Criar o arquivo `.env` com base no `.env.example`.

Variáveis utilizadas:

```text
DB_HOST
DB_PORT
DB_USER
DB_PASSWORD
DB_NAME
MEU_FINANCEIRO_SECRET_KEY

MAIL_SERVER
MAIL_PORT
MAIL_USE_TLS
MAIL_USERNAME
MAIL_PASSWORD
MAIL_DEFAULT_SENDER
APP_BASE_URL

OPENAI_API_KEY
OPENAI_MODEL
```

Os valores reais devem ser configurados somente no arquivo `.env` local.

## 07. Banco de dados

O sistema utiliza MySQL 8.0.

Banco de dados principal:

`meu_financeiro`

Existe um backup SQL para restauração dos dados e recuperação do ambiente.

Antes de qualquer alteração estrutural no banco, realizar backup atualizado.

## 08. Executar o sistema

Com o ambiente virtual ativado e o banco de dados configurado:

```powershell
python app.py
```

Endereço local utilizado:

`http://127.0.0.1:5001`

Para encerrar a aplicação, pressionar `Ctrl + C` no terminal.

> O comando acima é utilizado atualmente para desenvolvimento local. O acesso remoto definitivo utilizará um servidor adequado para produção.

## 09. Segurança e proteção dos dados

Como o sistema armazena informações financeiras pessoais, alguns cuidados são obrigatórios:

- Não enviar o arquivo `.env` ao GitHub.
- Não publicar senhas, tokens ou chaves de API.
- Manter backups do banco de dados.
- Restringir o acesso ao MySQL.
- Preservar os dados existentes durante as atualizações.
- Não disponibilizar o sistema publicamente sem as medidas de segurança necessárias.

## 10. Controle de versão

O projeto é versionado no GitHub.

Cada implementação deve seguir este fluxo:

1. Realizar uma alteração por vez.
2. Testar a funcionalidade.
3. Verificar se os recursos existentes continuam funcionando.
4. Criar um commit com mensagem descritiva.
5. Sincronizar as alterações com o GitHub.

## 11. Próximas melhorias planejadas

### Aperfeiçoamento do sistema
- Implementar edição e exclusão de orçamentos.
- Melhorar o acompanhamento financeiro.
- Aprimorar relatórios e indicadores.
- Evoluir o assistente financeiro.

### Versão para iPhone

**Implementado:**
- Manifesto PWA.
- Ícones próprios de 192x192 e 512x512.
- Identidade visual verde do Meu Financeiro.
- Abertura em formato de aplicativo.
- Configuração de inicialização direcionada à tela de login.
- Teste de instalação e utilização no iPhone.

**Próximas etapas:**
- Configurar HTTPS.
- Implementar acesso remoto privado utilizando Tailscale.
- Permitir utilização pela internet móvel.
- Configurar servidor para execução contínua.

### Segurança e manutenção
- Automatizar backups.
- Testar a restauração dos dados.
- Revisar autenticação e sessões.
- Reforçar a segurança do acesso remoto.

## 12. Diretriz do projeto

O **Meu Financeiro** é um sistema privado, desenvolvido exclusivamente para uso pessoal.

A prioridade é construir uma ferramenta confiável, segura, prática e integrada à rotina financeira, mantendo o controle dos dados sob responsabilidade do proprietário.

---

<sub>MEU FINANCEIRO · CONTROLE PESSOAL · ORGANIZAÇÃO FINANCEIRA</sub>

![Organização](https://img.shields.io/badge/ORGANIZAÇÃO-16A36A?style=flat-square)
![Planejamento](https://img.shields.io/badge/PLANEJAMENTO-E9A23B?style=flat-square)
![Privacidade](https://img.shields.io/badge/PRIVACIDADE-6C757D?style=flat-square)