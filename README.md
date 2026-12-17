# Minhas notícias

Jornal pessoal que lê os feeds RSS dos maiores portais do Brasil (G1, Folha, BBC News Brasil,
CNN Brasil, Agência Brasil, Poder360, InfoMoney, Metrópoles, ge e outros) e o Google Notícias
(para Estadão, O Globo, UOL e Valor), separa as notícias pelos seus temas e publica uma página
no GitHub Pages. Atualiza sozinho a cada 2 horas, de graça, pelo GitHub Actions.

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
