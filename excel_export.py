"""Gera uma pasta de trabalho XLSX sem dependencias externas."""

from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED
from xml.sax.saxutils import escape

NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
CONTENT_TYPES = "http://schemas.openxmlformats.org/package/2006/content-types"


def _texto_xml(valor):
    texto = str(valor)
    texto = "".join(
        caractere for caractere in texto
        if caractere in "\t\n\r" or ord(caractere) >= 32
    )
    return escape(texto)


def _coluna_excel(numero):
    letras = ""
    while numero:
        numero, resto = divmod(numero - 1, 26)
        letras = chr(65 + resto) + letras
    return letras


def _serial_data(valor):
    if isinstance(valor, datetime):
        valor = valor.date()
    return (valor - date(1899, 12, 30)).days


def _celula(endereco, especificacao):
    if not isinstance(especificacao, dict):
        especificacao = {"valor": especificacao}

    estilo = especificacao.get("estilo", 0)
    atributo_estilo = f' s="{estilo}"' if estilo else ""

    if "formula" in especificacao:
        formula = _texto_xml(especificacao["formula"])
        calculado = especificacao.get("calculado", 0)
        return (
            f'<c r="{endereco}"{atributo_estilo}>'
            f'<f>{formula}</f><v>{calculado}</v></c>'
        )

    valor = especificacao.get("valor")
    if valor is None:
        return ""

    if isinstance(valor, (date, datetime)):
        return (
            f'<c r="{endereco}" s="3">'
            f'<v>{_serial_data(valor)}</v></c>'
        )

    if isinstance(valor, (Decimal, int, float)) and not isinstance(valor, bool):
        return f'<c r="{endereco}"{atributo_estilo}><v>{valor}</v></c>'

    texto = _texto_xml(valor)
    return (
        f'<c r="{endereco}" t="inlineStr"{atributo_estilo}>'
        f'<is><t xml:space="preserve">{texto}</t></is></c>'
    )


def _planilha(linhas, larguras, filtro=None, mesclagens=None, congelar=0):
    ultima_coluna = max((len(linha) for linha in linhas), default=1)
    ultima_linha = max(1, len(linhas))
    dimensao = f'A1:{_coluna_excel(ultima_coluna)}{ultima_linha}'

    xml = [
        f'<worksheet xmlns="{NS}">',
        f'<dimension ref="{dimensao}"/>',
        '<sheetViews><sheetView showGridLines="0" workbookViewId="0">'
    ]

    if congelar:
        xml.append(
            f'<pane ySplit="{congelar}" topLeftCell="A{congelar + 1}" '
            'activePane="bottomLeft" state="frozen"/>'
        )
        xml.append(
            f'<selection pane="bottomLeft" activeCell="A{congelar + 1}" '
            f'sqref="A{congelar + 1}"/>'
        )

    xml.extend([
        '</sheetView></sheetViews>',
        '<sheetFormatPr defaultRowHeight="18"/>',
        '<cols>'
    ])

    for indice, largura in enumerate(larguras, start=1):
        xml.append(
            f'<col min="{indice}" max="{indice}" width="{largura}" customWidth="1"/>'
        )

    xml.append('</cols><sheetData>')

    for numero_linha, valores in enumerate(linhas, start=1):
        if numero_linha == 1:
            xml.append(f'<row r="{numero_linha}" ht="28" customHeight="1">')
        else:
            xml.append(f'<row r="{numero_linha}">')

        for numero_coluna, especificacao in enumerate(valores, start=1):
            xml.append(
                _celula(
                    f'{_coluna_excel(numero_coluna)}{numero_linha}',
                    especificacao
                )
            )

        xml.append('</row>')

    xml.append('</sheetData>')

    if filtro:
        xml.append(f'<autoFilter ref="{filtro}"/>')

    if mesclagens:
        xml.append(f'<mergeCells count="{len(mesclagens)}">')
        for intervalo in mesclagens:
            xml.append(f'<mergeCell ref="{intervalo}"/>')
        xml.append('</mergeCells>')

    xml.append(
        '<pageMargins left="0.25" right="0.25" top="0.5" bottom="0.5" '
        'header="0.2" footer="0.2"/>'
    )
    xml.append('</worksheet>')
    return ''.join(xml)


def _estilos():
    return f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="{NS}">
  <numFmts count="2">
    <numFmt numFmtId="164" formatCode="&quot;R$&quot; #,##0.00;[Red]-&quot;R$&quot; #,##0.00"/>
    <numFmt numFmtId="165" formatCode="dd/mm/yyyy"/>
  </numFmts>
  <fonts count="4">
    <font><sz val="11"/><color theme="1"/><name val="Aptos"/></font>
    <font><b/><sz val="16"/><color rgb="FFFFFFFF"/><name val="Aptos Display"/></font>
    <font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Aptos"/></font>
    <font><b/><sz val="11"/><name val="Aptos"/></font>
  </fonts>
  <fills count="4">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF1F3A5F"/><bgColor indexed="64"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFE8F5EE"/><bgColor indexed="64"/></patternFill></fill>
  </fills>
  <borders count="2">
    <border/>
    <border><left/><right/><top/><bottom style="thin"><color rgb="FFD9E1EA"/></bottom><diagonal/></border>
  </borders>
  <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
  <cellXfs count="7">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
    <xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment horizontal="left" vertical="center"/></xf>
    <xf numFmtId="0" fontId="2" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
    <xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
    <xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
    <xf numFmtId="0" fontId="3" fillId="3" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1"/>
    <xf numFmtId="164" fontId="3" fillId="3" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyNumberFormat="1"/>
  </cellXfs>
  <cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>'''


def gerar_planilha_financeira(movimentacoes, periodo):
    """Retorna um XLSX em memoria com resumo e movimentacoes detalhadas."""
    zero = Decimal("0.00")

    receitas = sum(
        (Decimal(str(item["valor"])) for item in movimentacoes
         if item["movimento"] == "Receita"), zero
    )
    essenciais = sum(
        (Decimal(str(item["valor"])) for item in movimentacoes
         if item["movimento"] == "Despesa"
         and item["classificacao"] == "Essencial"), zero
    )
    nao_essenciais = sum(
        (Decimal(str(item["valor"])) for item in movimentacoes
         if item["movimento"] == "Despesa"
         and item["classificacao"] == "Não essencial"), zero
    )
    despesas = essenciais + nao_essenciais
    saldo = receitas - despesas
    cartao = sum(
        (Decimal(str(item["valor"])) for item in movimentacoes
         if item["origem"] == "Cartão de crédito"), zero
    )

    fim_dados = max(3, len(movimentacoes) + 2)
    linhas_resumo = [
        [{"valor": "Relatório Financeiro", "estilo": 1}, None],
        ["Período analisado", periodo],
        [None, None],
        [{"valor": "Indicador", "estilo": 2}, {"valor": "Valor", "estilo": 2}],
        ["Receitas totais", {"formula": f'SUMIF(Movimentacoes!$B$3:$B${fim_dados},"Receita",Movimentacoes!$F$3:$F${fim_dados})', "calculado": receitas, "estilo": 6}],
        ["Despesas essenciais", {"formula": f'SUMIFS(Movimentacoes!$F$3:$F${fim_dados},Movimentacoes!$B$3:$B${fim_dados},"Despesa",Movimentacoes!$E$3:$E${fim_dados},"Essencial")', "calculado": essenciais, "estilo": 6}],
        ["Despesas não essenciais", {"formula": f'SUMIFS(Movimentacoes!$F$3:$F${fim_dados},Movimentacoes!$B$3:$B${fim_dados},"Despesa",Movimentacoes!$E$3:$E${fim_dados},"Não essencial")', "calculado": nao_essenciais, "estilo": 6}],
        [{"valor": "Despesas totais", "estilo": 5}, {"formula": "SUM(B6:B7)", "calculado": despesas, "estilo": 6}],
        [{"valor": "Saldo do período", "estilo": 5}, {"formula": "B5-B8", "calculado": saldo, "estilo": 6}],
        ["Lançamentos no cartão (informativo)", {"formula": f'SUMIF(Movimentacoes!$G$3:$G${fim_dados},"Cartão de crédito",Movimentacoes!$F$3:$F${fim_dados})', "calculado": cartao, "estilo": 6}],
        [None, None],
        ["Observação: os lançamentos no cartão já estão incluídos nas despesas essenciais e não essenciais.", None]
    ]

    linhas_movimentacoes = [
        [{"valor": "Movimentações do Período", "estilo": 1}] + [None] * 8,
        [
            {"valor": "Data", "estilo": 2},
            {"valor": "Movimento", "estilo": 2},
            {"valor": "Descrição", "estilo": 2},
            {"valor": "Categoria", "estilo": 2},
            {"valor": "Classificação", "estilo": 2},
            {"valor": "Valor (R$)", "estilo": 2},
            {"valor": "Origem", "estilo": 2},
            {"valor": "Pagamento / Cartão", "estilo": 2},
            {"valor": "Observações", "estilo": 2}
        ]
    ]

    for item in movimentacoes:
        linhas_movimentacoes.append([
            {"valor": item["data"], "estilo": 3},
            item["movimento"],
            item["descricao"],
            item["categoria"],
            item["classificacao"],
            {"valor": Decimal(str(item["valor"])), "estilo": 4},
            item["origem"],
            item.get("referencia") or "-",
            item.get("observacoes") or "-"
        ])

    ultima_linha = max(2, len(linhas_movimentacoes))
    planilha_resumo = _planilha(
        linhas_resumo, [42, 24], mesclagens=["A1:B1"]
    )
    planilha_movimentacoes = _planilha(
        linhas_movimentacoes,
        [14, 16, 40, 24, 20, 18, 22, 30, 40],
        filtro=f"A2:I{ultima_linha}",
        mesclagens=["A1:I1"],
        congelar=2
    )

    arquivo = BytesIO()
    with ZipFile(arquivo, "w", ZIP_DEFLATED) as pacote:
        pacote.writestr("[Content_Types].xml", f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="{CONTENT_TYPES}">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
</Types>''')

        pacote.writestr("_rels/.rels", f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="{PKG_REL}">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>''')

        pacote.writestr("xl/workbook.xml", f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="{NS}" xmlns:r="{REL}">
  <bookViews><workbookView xWindow="0" yWindow="0" windowWidth="24000" windowHeight="12000"/></bookViews>
  <sheets>
    <sheet name="Resumo" sheetId="1" r:id="rId1"/>
    <sheet name="Movimentacoes" sheetId="2" r:id="rId2"/>
  </sheets>
  <calcPr calcId="191029" calcMode="auto" fullCalcOnLoad="1" forceFullCalc="1"/>
</workbook>''')

        pacote.writestr("xl/_rels/workbook.xml.rels", f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="{PKG_REL}">
  <Relationship Id="rId1" Type="{REL}/worksheet" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId2" Type="{REL}/worksheet" Target="worksheets/sheet2.xml"/>
  <Relationship Id="rId3" Type="{REL}/styles" Target="styles.xml"/>
</Relationships>''')

        pacote.writestr("xl/styles.xml", _estilos())
        pacote.writestr("xl/worksheets/sheet1.xml", planilha_resumo)
        pacote.writestr("xl/worksheets/sheet2.xml", planilha_movimentacoes)

    arquivo.seek(0)
    return arquivo
