# Minhas notícias

Jornal pessoal que lê os feeds RSS dos maiores portais do Brasil (G1, Folha, BBC News Brasil,
CNN Brasil, Agência Brasil, Poder360, InfoMoney, Metrópoles, ge e outros) e o Google Notícias
(para Estadão, O Globo, UOL e Valor), separa as notícias pelos seus temas e publica uma página
no GitHub Pages. Atualiza sozinho a cada 2 horas, de graça, pelo GitHub Actions.

O alerta diário no WhatsApp (10h) está em `whatsapp.py`; veja a seção "Alerta no WhatsApp" abaixo.

Mesma técnica dos leitores RSS open source mais usados (como o FreshRSS), usando a biblioteca
[feedparser](https://github.com/kurtmckee/feedparser).

## Personalizar (dá para fazer pelo celular)
- **Temas e palavras-chave:** edite `config.yml`, na parte `temas`.
- **Portais:** edite `config.yml`, na parte `portais` (qualquer feed RSS serve).
- **Visual:** edite `modelo.html`.

Ao salvar, a página é refeita sozinha em alguns minutos.

## Atualizar na hora
Aba **Actions** > **Atualizar notícias** > **Run workflow**.

## Rodar no computador
```
pip install -r requirements.txt
python noticias.py     # gera site/index.html
```

## Alerta no WhatsApp
Todo dia às 10h (Brasília) as 10 notícias mais importantes chegam no seu WhatsApp, pelo
[CallMeBot](https://www.callmebot.com/blog/free-api-whatsapp-messages/) (grátis para uso pessoal).
1. Siga as instruções do CallMeBot para receber sua chave (apikey) no WhatsApp.
2. No GitHub: **Settings > Secrets and variables > Actions > New repository secret**. Crie:
   - `CALLMEBOT_PHONE` = seu número com +55 e DDD, ex.: `+5584999999999`
   - `CALLMEBOT_APIKEY` = a chave recebida
3. Para testar na hora: **Actions > Alerta no WhatsApp > Run workflow**.

Quantidade, portais e temas do alerta ficam em `config.yml`, na parte `whatsapp`.
Notícias já enviadas ficam em `whatsapp_enviadas.json` e não se repetem.
