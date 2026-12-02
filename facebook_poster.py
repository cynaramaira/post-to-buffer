import os
import time
import requests
import xml.etree.ElementTree as ET
from bs4 import BeautifulSoup

PAGE_ID = os.getenv("FACEBOOK_PAGE_ID")
ACCESS_TOKEN = os.getenv("FACEBOOK_PAGE_ACCESS_TOKEN")
SITEMAP_INDEX_URL = "https://jamildo.com/sitemap.xml"
ARQUIVO_HISTORICO = "postados_facebook.txt"
LIMITE_HISTORICO = 30

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
}

def carregar_historico():
    if not os.path.exists(ARQUIVO_HISTORICO):
        return []
    with open(ARQUIVO_HISTORICO, "r", encoding="utf-8") as f:
        return [linha.strip() for linha in f if linha.strip()]

def salvar_historico(lista_links):
    links_recentes = lista_links[-LIMITE_HISTORICO:]
    with open(ARQUIVO_HISTORICO, "w", encoding="utf-8") as f:
        for link in links_recentes:
            f.write(f"{link}\n")

def ler_locs(url):
    response = requests.get(url, headers=HEADERS, timeout=15)
    response.raise_for_status()
    root = ET.fromstring(response.content)
    return [elem.text.strip() for elem in root.iter() if elem.tag.endswith("loc") and elem.text]

def buscar_ultimas_materias():
    locs_index = ler_locs(SITEMAP_INDEX_URL)
    sitemaps_artigos = [u for u in locs_index if "sitemap.artigos." in u and u.endswith(".xml")]

    if not sitemaps_artigos:
        return []

    ultimo_sitemap = sitemaps_artigos[-1]
    urls_artigos = [u for u in ler_locs(ultimo_sitemap) if not u.endswith(".xml")]

    return urls_artigos[-5:]

def extrair_titulo(url):
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        soup = BeautifulSoup(resp.content, "html.parser")

        og_title = soup.find("meta", property="og:title")
        if og_title and og_title.get("content"):
            return og_title["content"].strip()

        if soup.title and soup.title.string:
            return soup.title.string.split(" - Jamildo")[0].strip()
    except Exception as e:
        print(f"Aviso ao extrair título de {url}: {e}")
    return ""

def postar_no_facebook():
    historico = carregar_historico()
    ultimas_urls = buscar_ultimas_materias()

    if not ultimas_urls:
        print("Nenhuma URL encontrada no sitemap.")
        return

    urls_pendentes = [link for link in ultimas_urls if link not in historico]

    if not urls_pendentes:
        print("Nenhuma matéria nova para o Facebook.")
        return

    for indice, link in enumerate(urls_pendentes):
        titulo = extrair_titulo(link)
        mensagem = f"{titulo}\n\nLeia mais: {link}" if titulo else link

        api_url = f"https://graph.facebook.com/v21.0/{PAGE_ID}/feed"
        payload = {
            "message": mensagem,
            "link": link,
            "access_token": ACCESS_TOKEN
        }

        response = requests.post(api_url, data=payload, timeout=15)

        if response.status_code == 200:
            print(f"Publicado com sucesso: {titulo or link}")
            historico.append(link)
            salvar_historico(historico)

            # Espaçamento de 20 segundos entre publicações na página do Facebook
            if indice < len(urls_pendentes) - 1:
                time.sleep(20)
        else:
            print(f"Erro ao publicar '{link}': {response.json()}")
            print("Interrompendo envios nesta rodada para evitar bloqueio por rajada.")
            break

if __name__ == "__main__":
    postar_no_facebook()
