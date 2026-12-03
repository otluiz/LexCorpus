"""Testa a lógica de parsing do spider FGV sem rede."""
from scrapy.http import HtmlResponse, Request

from lexcorpus.spiders.fgv import FgvSpider


HTML = """
<html>
  <head><title>CPNU 2 | FGV Conhecimento</title></head>
  <body>
    <p class="Indent1"><strong>Bloco Temático 1: Seguridade Social</strong></p>
    <p class="Indent2">
      <a href="/sites/default/files/concursos/cpnu2/b1101.pdf">Tipo 1</a>
    </p>
    <p class="Indent2">
      <a href="/sites/default/files/concursos/cpnu2/b1102.pdf">Tipo 2</a>
    </p>
    <p class="Indent2">
      <a href="/sites/default/files/concursos/cpnu2/b1101.pdf">Tipo 1 duplicado</a>
    </p>
    <p>
      <a href="/sites/default/files/concursos/cpnu2/ic7i2fda65.pdf">
        Gabarito Oficial Preliminar da Prova Objetiva
      </a>
    </p>
    <p>
      <a href="/sites/default/files/concursos/cpnu2/cpnu_gabarito_oficial_definitivo_retificado.pdf">
        Gabarito Oficial Definitivo da Prova Objetiva
      </a>
    </p>
    <p>
      <a href="/sites/default/files/concursos/cpnu2/edital_resultado.pdf">
        Resultado preliminar
      </a>
    </p>
    <p>
      <a href="/sites/default/files/termos-de-uso.pdf">Termos de uso</a>
    </p>
    <p>
      <a href="https://inscricao-cpnu.conhecimento.fgv.br/consulta">
        Vista de Prova
      </a>
    </p>
  </body>
</html>
"""


def make_response(url, body):
    return HtmlResponse(
        url=url,
        body=body.encode("utf-8"),
        request=Request(url=url),
        encoding="utf-8",
    )


def test_parse_fgv_cnu_com_blocos_e_gabaritos():
    spider = FgvSpider(
        url="https://conhecimento.fgv.br/cpnu2",
        concurso="cnu_2025",
        concurso_rotulo="Concurso Público Nacional Unificado 2025",
    )
    resp = make_response(spider.start_url, HTML)
    items = list(spider.parse_concurso(resp))

    assert len(items) == 4
    papeis = sorted(item["papel"] for item in items)
    assert papeis == [
        "gabarito_definitivo",
        "gabarito_preliminar",
        "prova",
        "prova",
    ]

    for item in items:
        assert item["banca"] == "fgv"
        assert item["concurso"] == "cnu_2025"
        assert item["concurso_rotulo"] == "Concurso Público Nacional Unificado 2025"
        assert "/" not in item["nome"]
        assert item["fonte_url"].startswith("https://conhecimento.fgv.br/")

    provas = sorted(
        (item for item in items if item["papel"] == "prova"),
        key=lambda item: item["tipo_prova"],
    )
    assert [item["tipo_prova"] for item in provas] == ["1", "2"]
    assert provas[0]["cargos"] == ["bloco_tematico_1_seguridade_social"]
    assert provas[0]["cargos_rotulo"] == {
        "bloco_tematico_1_seguridade_social": "Bloco Temático 1: Seguridade Social"
    }
    assert provas[0]["nome"] == (
        "cnu_2025_bloco_tematico_1_seguridade_social_tipo_1.pdf"
    )

    preliminar = next(item for item in items if item["papel"] == "gabarito_preliminar")
    definitivo = next(item for item in items if item["papel"] == "gabarito_definitivo")
    assert preliminar["multi_cargo"] is True
    assert preliminar["cargos"] == ["*"]
    assert definitivo["multi_cargo"] is True
    assert definitivo["nome"] == (
        "cnu_2025_gabarito_definitivo_cpnu_gabarito_oficial_definitivo_retificado.pdf"
    )


HTML_LISTAGEM_P1 = """
<html>
  <body>
    <a href="/concursos" class="active is-active">Concursos</a>
    <a href="https://conhecimento.fgv.br/concursos/nosso-portfolio#tabs">
      Nosso portfólio
    </a>
    <a href="/concursos/dataprev26" hreflang="pt-br">
      Concurso Público para a DATAPREV
    </a>
    <a href="/concursos/tjpe26" hreflang="pt-br">
      Concurso   Público para o   TJPE
    </a>
    <a href="/concursos/dataprev26" hreflang="pt-br">
      Concurso Público para a DATAPREV
    </a>
    <nav class="pager">
      <a href="?page=1" title="Ir para a próxima página" rel="next">próxima</a>
    </nav>
  </body>
</html>
"""

HTML_LISTAGEM_P2 = """
<html>
  <body>
    <a href="/concursos/seducsp26tecnico" hreflang="pt-br">
      Processo Seletivo SEDUC SP
    </a>
  </body>
</html>
"""


def test_parse_listagem_extrai_slugs_e_pagina():
    spider = FgvSpider(descoberta="1")
    url = "https://conhecimento.fgv.br/concursos"

    saida_p1 = list(spider.parse_listagem(make_response(url, HTML_LISTAGEM_P1)))

    # nav (/concursos, nosso-portfolio) fica de fora; duplicado conta uma vez
    assert sorted(spider._descobertos) == ["dataprev26", "tjpe26"]
    d = spider._descobertos["dataprev26"]
    assert d["banca"] == "fgv"
    assert d["rotulo"] == "Concurso Público para a DATAPREV"
    assert d["url"] == "https://conhecimento.fgv.br/concursos/dataprev26"
    # whitespace interno do rótulo é normalizado
    assert spider._descobertos["tjpe26"]["rotulo"] == (
        "Concurso Público para o TJPE"
    )

    # página 1 rende um follow para a próxima página
    assert len(saida_p1) == 1
    assert saida_p1[0].url == url + "?page=1"

    # última página (sem rel=next) não gera follow
    saida_p2 = list(
        spider.parse_listagem(make_response(url + "?page=1", HTML_LISTAGEM_P2))
    )
    assert saida_p2 == []
    assert "seducsp26tecnico" in spider._descobertos


def _link(nome, texto, classe="Indent2"):
    return (f'<p class="{classe}"><a href="/sites/default/files/concursos/{nome}.pdf">'
            f'{texto}</a></p>')


# Estrutura real de tjscservidor26, sefazmt23 e tjgo2025 (03/12/2026)
HTML_CARGOS = "<html><body>" + "".join([
    '<p>Provas Escritas</p>',
    _link("sentenca-civel", "Juiz Substituto", "Indent1"),
    '<p>Prova Discursiva</p><p class="Indent1">Auditor Fiscal (Manhã)</p>',
    _link("disc-a", "Tipo 1"),
    _link("comunicado", "COMUNICADO", ""),
    '<p>Prova Objetiva</p><p>Nível Superior</p>',
    '<p class="Indent1">Auditor Fiscal (Manhã)</p>',
    _link("prova-1", "Tipo 1"), _link("prova-2", "Tipo 2"),
    '<p class="Indent1">Auditor Fiscal (Tarde)</p>',
    _link("prova-3", "Tipo 1"),
    '<p class="Indent1">Analista</p>',
    _link("analista-recursos-humanos-tipo-1", "Tipo 1"),
    _link("prova-21", "Engenheiro Eletricista", "Indent1"),
    _link("edital-n-15", "Edital n. 15/2026", ""),
    _link("lista", "Engenheiro Eletricista", "Indent1"),
    # reaplicação: mesmo cargo, turno e tipo em outra seção da página
    '<p>Prova Objetiva (Reaplicação)</p><p class="Indent1">Auditor Fiscal (Manhã)</p>',
    _link("reaplicacao-1", "Tipo 1"),
]) + "</body></html>"


def test_cargo_e_turno_entram_no_nome_e_nenhum_caderno_se_perde():
    spider = FgvSpider(slug="sefazxx26")
    items = list(spider.parse_concurso(make_response(spider.start_url, HTML_CARGOS)))

    assert [(i["nome"], i["cargos"], i["tipo_prova"]) for i in items] == [
        ("sefazxx26_auditor_fiscal_manha_tipo_1.pdf", ["auditor_fiscal_manha"], "1"),
        ("sefazxx26_auditor_fiscal_manha_tipo_2.pdf", ["auditor_fiscal_manha"], "2"),
        ("sefazxx26_auditor_fiscal_tarde_tipo_1.pdf", ["auditor_fiscal_tarde"], "1"),
        # "recursos" na URL é o cargo, não recurso contra gabarito
        ("sefazxx26_analista_tipo_1.pdf", ["analista"], "1"),
        # caderno único: o link é o nome do cargo
        ("sefazxx26_prova_21.pdf", ["engenheiro_eletricista"], "1"),
        ("sefazxx26_auditor_fiscal_manha_tipo_1_reaplicacao_1.pdf",
         ["auditor_fiscal_manha"], "1"),
    ]
    assert items[0]["cargos_rotulo"] == {"auditor_fiscal_manha": "Auditor Fiscal (Manhã)"}


def test_sem_cabecalho_de_cargo_fica_geral():
    spider = FgvSpider(slug="estagio")
    html = "<p>Prova Objetiva</p>" + _link("x-tipo-1", "Tipo 1")
    (item,) = spider.parse_concurso(make_response(spider.start_url, html))
    assert (item["nome"], item["cargos"]) == ("estagio_tipo_1.pdf", ["geral"])
