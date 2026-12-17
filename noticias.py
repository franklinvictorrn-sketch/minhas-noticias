"""Meu Jornal: lê os feeds RSS dos grandes portais, separa por tema e gera
uma página estática (site/index.html) e um arquivo de dados (site/noticias.json).

Uso:  python noticias.py            (lê config.yml e gera a pasta site/)
"""
import calendar
import html
import json
import re
import sys
import unicodedata
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import feedparser
import requests
import yaml

RAIZ = Path(__file__).resolve().parent
SAIDA = RAIZ / "site"
UA = "Mozilla/5.0 (compatible; MeuJornal/1.0; leitor RSS pessoal)"

NOMES_SITES = {
    "estadao.com.br": "Estadão", "oglobo.globo.com": "O Globo", "uol.com.br": "UOL",
    "valor.globo.com": "Valor Econômico", "g1.globo.com": "G1", "folha.uol.com.br": "Folha de S.Paulo",
    "cnnbrasil.com.br": "CNN Brasil",
}


def norm(txt):
    txt = unicodedata.normalize("NFD", str(txt).lower())
    txt = "".join(c for c in txt if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", txt)).strip()


def limpa_html(txt, limite=420):
    txt = re.sub(r"<[^>]+>", " ", html.unescape(str(txt or "")))
    txt = re.sub(r"\s+", " ", txt).strip()
    # tira sobras comuns dos feeds: "Leia mais (data)" e créditos de foto no começo
    txt = re.sub(r"\s*(Leia mais|Continue lendo|Saiba mais)\b.*$", "", txt, flags=re.I)
    m = re.match(r"^.{0,80}?\b(Reprodução|Divulgação|Arquivo pessoal)(/[\w .-]+?)?\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ])", txt)
    if m:
        txt = txt[m.end():]
    if len(txt) > limite:
        txt = txt[:limite].rsplit(" ", 1)[0] + "…"
    return txt


def imagem(e):
    for campo in ("media_content", "media_thumbnail"):
        for m in e.get(campo) or []:
            if str(m.get("url", "")).startswith("http"):
                return m["url"]
    for enc in e.get("enclosures") or []:
        if str(enc.get("type", "")).startswith("image") and enc.get("href"):
            return enc["href"]
    bruto = e.get("summary", "") + " ".join(c.get("value", "") for c in e.get("content", []) or [])
    m = re.search(r'<img[^>]+src="(https?://[^"]+)"', bruto)
    return m.group(1) if m else ""


def data_publicacao(e):
    for campo in ("published_parsed", "updated_parsed"):
        t = e.get(campo)
        if t:
            return datetime.fromtimestamp(calendar.timegm(t), tz=timezone.utc)
    return None


def baixa(url):
    r = requests.get(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/xml, text/xml, */*"}, timeout=25)
    r.raise_for_status()
    return feedparser.parse(r.content)


def le_feed(fonte):
    """Devolve (lista de notícias, erro)."""
    try:
        f = baixa(fonte["url"])
    except Exception as ex:  # noqa: BLE001
        return [], f"{type(ex).__name__}"
    itens = []
    for e in f.entries:
        titulo = limpa_html(e.get("title", ""), 300)
        link = e.get("link", "")
        if "redir.folha.com.br" in link and "/*" in link:  # tira o redirecionamento da Folha
            link = link.split("/*", 1)[1]
        if not titulo or not link.startswith("http"):
            continue
        resumo = limpa_html(e.get("summary") or (e.get("content") or [{}])[0].get("value", ""))
        if norm(resumo).startswith(norm(titulo)[:60]):
            resumo = resumo[len(titulo):].strip(" .-–|")
        itens.append({
            "titulo": titulo, "link": link, "resumo": resumo, "fonte": fonte["nome"],
            "tema_feed": fonte.get("tema"), "data": data_publicacao(e), "imagem": imagem(e),
            "origem": (e.get("source") or {}).get("href", ""),
        })
    if not itens and getattr(f, "bozo", False):
        return [], "feed inválido"
    return itens, None


def google_noticias(tema, sites, horas):
    filtro = " OR ".join(f"site:{s}" for s in sites)
    dias = max(1, round(horas / 24))
    q = f"({tema['busca']}) ({filtro}) when:{dias}d"
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": q, "hl": "pt-BR", "gl": "BR", "ceid": "BR:pt-419"})
    itens, erro = le_feed({"nome": "Google Notícias", "url": url, "tema": tema["nome"]})
    saida = []
    for it in itens:
        # título vem como "Manchete - Veículo"
        if " - " in it["titulo"]:
            t, veic = it["titulo"].rsplit(" - ", 1)
            it["titulo"], it["fonte"] = t.strip(), veic.strip()
        if PATROCINADO.search(it["fonte"] + " " + it["titulo"]):
            continue
        it["fonte"] = nome_portal(it.get("origem", ""), it["fonte"])
        it["resumo"] = ""
        saida.append(it)
    return saida, erro


PATROCINADO = re.compile(r"blue studio|patrocinad|publieditorial|conte[uú]do de marca|branded|informe publicit", re.I)


def nome_portal(origem, nome):
    """Usa um nome só por portal (ex.: 'UOL Economia' e 'UOL Notícias' viram 'UOL')."""
    host = urllib.parse.urlparse(origem).hostname or ""
    host = host.removeprefix("www.")
    for dominio in sorted(NOMES_SITES, key=len, reverse=True):
        if host == dominio or host.endswith("." + dominio):
            return NOMES_SITES[dominio]
    n = norm(nome)
    for prefixo, certo in (("folha", "Folha de S.Paulo"), ("uol", "UOL"), ("o globo", "O Globo"),
                           ("estadao", "Estadão"), ("valor", "Valor Econômico"), ("g1", "G1"),
                           ("cnn brasil", "CNN Brasil")):
        if n.startswith(prefixo):
            return certo
    return nome


def classifica(item, temas):
    texto = " " + norm(item["titulo"] + " " + item["resumo"]) + " "
    achados = []
    for t in temas:
        pontos = 3 if item.get("tema_feed") == t["nome"] else 0
        for p in t["palavras"]:
            if f" {norm(p)} " in texto:
                pontos += 1
        if pontos:
            achados.append((pontos, t["nome"]))
    achados.sort(reverse=True)
    return [n for _, n in achados[:2]]


def parecidas(a, b):
    sa, sb = set(norm(a).split()), set(norm(b).split())
    sa = {w for w in sa if len(w) > 3}
    sb = {w for w in sb if len(w) > 3}
    if not sa or not sb:
        return False
    return len(sa & sb) / len(sa | sb) >= 0.5


def agrupa(itens, prioridade):
    """Junta a mesma notícia publicada por vários portais."""
    def rank(it):
        try:
            return prioridade.index(it["fonte"])
        except ValueError:
            return len(prioridade)
    grupos = []
    for it in sorted(itens, key=lambda x: (rank(x), -(x["data"].timestamp() if x["data"] else 0))):
        for g in grupos:
            if g[0]["link"] == it["link"] or parecidas(g[0]["titulo"], it["titulo"]):
                g.append(it)
                break
        else:
            grupos.append([it])
    saida = []
    for g in grupos:
        principal = dict(g[0])
        if not principal["resumo"]:
            principal["resumo"] = next((x["resumo"] for x in g if x["resumo"]), "")
        if not principal["imagem"]:
            principal["imagem"] = next((x["imagem"] for x in g if x["imagem"]), "")
        principal["temas"] = sorted({t for x in g for t in x.get("temas", [])})
        outras, vistos = [], {principal["fonte"]}
        for x in g[1:]:
            if x["fonte"] not in vistos:
                vistos.add(x["fonte"])
                outras.append({"fonte": x["fonte"], "link": x["link"]})
        principal["tambem"] = outras
        principal["data"] = max((x["data"] for x in g if x["data"]), default=None)
        saida.append(principal)
    return saida


def main():
    cfg = yaml.safe_load((RAIZ / "config.yml").read_text(encoding="utf-8"))
    fuso = ZoneInfo(cfg.get("fuso", "America/Sao_Paulo"))
    agora = datetime.now(timezone.utc)
    limite = agora - timedelta(hours=cfg.get("janela_horas", 36))
    temas = cfg["temas"]
    prioridade = cfg.get("prioridade", [])

    tarefas = [("feed", f) for f in cfg["portais"]]
    gn = cfg.get("google_noticias") or {}
    if gn.get("ativo"):
        tarefas += [("gn", t) for t in temas if t.get("busca")]

    def executa(tarefa):
        tipo, x = tarefa
        if tipo == "feed":
            return x["nome"], x["url"], *le_feed(x)
        return f"Google Notícias ({x['nome']})", "", *google_noticias(x, gn["sites"], cfg.get("janela_horas", 36))

    with ThreadPoolExecutor(max_workers=8) as pool:
        resultados = list(pool.map(executa, tarefas))

    todas, status = [], []
    for nome, url, itens, erro in resultados:
        status.append({"fonte": nome, "url": url, "ok": erro is None, "itens": len(itens), "erro": erro})
        todas += itens

    # filtra pela janela de tempo (sem data = descarta, para não trazer coisa velha)
    recentes = [i for i in todas if i["data"] and limite <= i["data"] <= agora + timedelta(hours=2)]
    for i in recentes:
        i["temas"] = classifica(i, temas)

    noticias = agrupa(recentes, prioridade)
    noticias.sort(key=lambda x: -x["data"].timestamp())

    def serial(n):
        d = n["data"].astimezone(fuso)
        return {**{k: v for k, v in n.items() if k not in ("data", "tema_feed", "origem")},
                "data": d.isoformat(), "hora": d.strftime("%d/%m %H:%M")}

    por_tema = {}
    for t in temas:
        lista = [n for n in noticias if t["nome"] in n["temas"]]
        # mais cobertas e mais recentes primeiro
        lista.sort(key=lambda n: (-min(len(n["tambem"]), 3), -n["data"].timestamp()))
        por_tema[t["nome"]] = [serial(n) for n in lista[: cfg.get("por_tema", 12)]]

    destaques = sorted([n for n in noticias if n["tambem"]], key=lambda n: (-len(n["tambem"]), -n["data"].timestamp()))[:6]

    por_portal = {}
    for n in noticias:
        por_portal.setdefault(n["fonte"], [])
        if len(por_portal[n["fonte"]]) < 10:
            por_portal[n["fonte"]].append(serial(n))
    ordem = sorted(por_portal, key=lambda f: (prioridade.index(f) if f in prioridade else 99, f))

    dados = {
        "titulo": cfg.get("titulo", "Minhas notícias"),
        "gerado_em": agora.astimezone(fuso).isoformat(),
        "gerado_txt": agora.astimezone(fuso).strftime("%d/%m/%Y às %H:%M"),
        "destaques": [serial(n) for n in destaques],
        "temas": [{"nome": t["nome"], "noticias": por_tema[t["nome"]]} for t in temas],
        "portais": [{"nome": p, "noticias": por_portal[p]} for p in ordem],
        "todas": [serial(n) for n in noticias[:600]],
        "status": status,
    }

    SAIDA.mkdir(exist_ok=True)
    (SAIDA / "noticias.json").write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    modelo = (RAIZ / "modelo.html").read_text(encoding="utf-8")
    js = json.dumps(dados, ensure_ascii=False).replace("<", "\\u003c")
    (SAIDA / "index.html").write_text(
        modelo.replace("__TITULO__", html.escape(dados["titulo"])).replace("__DADOS__", js), encoding="utf-8")

    ok = sum(s["ok"] for s in status)
    print(f"{len(noticias)} notícias de {ok}/{len(status)} fontes.")
    for s in status:
        print(("  ok  " if s["ok"] else "  ERRO"), f"{s['itens']:4d}", s["fonte"], s["erro"] or "")
    if ok == 0:
        sys.exit("Nenhuma fonte respondeu.")


if __name__ == "__main__":
    main()
