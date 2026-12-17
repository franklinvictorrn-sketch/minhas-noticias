"""Alerta diário no WhatsApp: escolhe as 10 notícias mais importantes da edição
(site/noticias.json, gerado por noticias.py) e envia pelo CallMeBot.

Precisa de dois segredos no GitHub (Settings > Secrets and variables > Actions):
  CALLMEBOT_PHONE   seu número com DDI e DDD, ex.: +5584999999999
  CALLMEBOT_APIKEY  a chave que o CallMeBot mandou para você no WhatsApp
Sem os segredos, o script só mostra a mensagem no registro (modo teste).
"""
import json
import os
import sys
import time
import urllib.parse
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
import yaml

RAIZ = Path(__file__).resolve().parent
ENVIADAS = RAIZ / "whatsapp_enviadas.json"
LIMITE_MSG = 1500  # caracteres por mensagem (o CallMeBot recebe o texto pela URL)


def carrega_enviadas():
    try:
        return json.loads(ENVIADAS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def escolhe(dados, cfg):
    wa = cfg.get("whatsapp") or {}
    qtd = int(wa.get("quantidade", 10))
    portais = set(wa.get("portais") or [])          # vazio = todos
    temas = set(wa.get("temas") or [])              # vazio = todos
    max_tema = int(wa.get("max_por_tema", 3))
    prioridade = cfg.get("prioridade", [])
    fuso = ZoneInfo(cfg.get("fuso", "America/Sao_Paulo"))
    agora = datetime.now(fuso)
    ja = set(carrega_enviadas())

    def ok(n):
        if n["link"] in ja or any(t["link"] in ja for t in n.get("tambem", [])):
            return False
        if portais and n["fonte"] not in portais and not any(t["fonte"] in portais for t in n.get("tambem", [])):
            return False
        if temas and not (set(n.get("temas", [])) & temas):
            return False
        return bool(n.get("temas"))  # só notícias que caem em algum tema seu

    def nota(n):
        horas = (agora - datetime.fromisoformat(n["data"])).total_seconds() / 3600
        cobertura = len(n.get("tambem", []))          # em quantos outros portais saiu
        peso_portal = (len(prioridade) - prioridade.index(n["fonte"])) / max(len(prioridade), 1) if n["fonte"] in prioridade else 0
        return cobertura * 3 + peso_portal * 1.5 + (1 if n.get("resumo") else 0) - horas / 8

    for janela in (24, 48, 72):
        candidatas = [n for n in dados["todas"] if ok(n)
                      and (agora - datetime.fromisoformat(n["data"])) <= timedelta(hours=janela)]
        if len(candidatas) >= qtd:
            break
    candidatas.sort(key=nota, reverse=True)

    def link_direto(n):
        """Prefere o link do próprio portal ao link longo do Google Notícias."""
        if "news.google.com" in n["link"]:
            for t in n.get("tambem", []):
                if "news.google.com" not in t["link"]:
                    outros = [x for x in n["tambem"] if x is not t] + [{"fonte": n["fonte"], "link": n["link"]}]
                    return {**n, "fonte": t["fonte"], "link": t["link"], "tambem": outros}
        return n

    candidatas = [link_direto(n) for n in candidatas]
    escolhidas, por_tema = [], {}
    for n in candidatas:
        tema = n["temas"][0]
        if por_tema.get(tema, 0) >= max_tema:
            continue
        por_tema[tema] = por_tema.get(tema, 0) + 1
        escolhidas.append(n)
        if len(escolhidas) == qtd:
            break
    return escolhidas


def monta_mensagens(escolhidas, cfg):
    wa = cfg.get("whatsapp") or {}
    fuso = ZoneInfo(cfg.get("fuso", "America/Sao_Paulo"))
    hoje = datetime.now(fuso)
    dias = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
    cab = f"📰 *{cfg.get('titulo', 'Minhas Notícias')}* · {dias[hoje.weekday()]}, {hoje:%d/%m}\nAs {len(escolhidas)} notícias mais importantes de hoje:\n"
    blocos = []
    for i, n in enumerate(escolhidas, 1):
        cob = f" · em {len(n['tambem']) + 1} portais" if n.get("tambem") else ""
        link = n["link"].split("?oc=")[0]
        blocos.append(f"*{i}. {n['titulo']}*\n_{n['fonte']} · {n['temas'][0]}{cob}_\n{link}\n")
    rodape = f"\nJornal completo: {wa['link_pagina']}" if wa.get("link_pagina") else ""

    msgs, atual = [], cab
    for b in blocos:
        if len(atual) + len(b) > LIMITE_MSG:
            msgs.append(atual.rstrip())
            atual = ""
        atual += "\n" + b
    atual += rodape
    msgs.append(atual.rstrip())
    return msgs


def envia(msgs):
    phone = os.environ.get("CALLMEBOT_PHONE", "").strip()
    key = os.environ.get("CALLMEBOT_APIKEY", "").strip()
    if not phone or not key:
        print("::warning::Segredos CALLMEBOT_PHONE e CALLMEBOT_APIKEY não configurados: mensagem NÃO enviada (modo teste).")
        return False
    for i, m in enumerate(msgs):
        url = "https://api.callmebot.com/whatsapp.php?" + urllib.parse.urlencode(
            {"phone": phone, "text": m, "apikey": key})
        for tentativa in range(3):
            r = requests.get(url, timeout=60)
            if r.ok and "error" not in r.text.lower()[:300]:
                break
            print(f"Tentativa {tentativa + 1} falhou ({r.status_code}): {r.text[:200]}")
            time.sleep(15)
        else:
            sys.exit(f"Não consegui enviar a parte {i + 1} da mensagem.")
        if i < len(msgs) - 1:
            time.sleep(10)  # o CallMeBot pede um intervalo entre mensagens
    return True


def main():
    cfg = yaml.safe_load((RAIZ / "config.yml").read_text(encoding="utf-8"))
    dados = json.loads((RAIZ / "site" / "noticias.json").read_text(encoding="utf-8"))
    escolhidas = escolhe(dados, cfg)
    if not escolhidas:
        print("Nenhuma notícia nova para enviar.")
        return
    msgs = monta_mensagens(escolhidas, cfg)
    print(f"--- {len(msgs)} mensagem(ns) ---")
    for m in msgs:
        print(m, "\n---")
    if envia(msgs):
        enviadas = carrega_enviadas() + [n["link"] for n in escolhidas]
        ENVIADAS.write_text(json.dumps(enviadas[-500:], ensure_ascii=False, indent=0), encoding="utf-8")
        print("Enviado com sucesso.")


if __name__ == "__main__":
    main()
