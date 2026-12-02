import os
import time
import requests
import xml.etree.ElementTree as ET
from bs4 import BeautifulSoup

SITEMAP_INDEX_URL = "https://jamildo.com/sitemap.xml"
STATE_FILE = "last_posted_article.txt"

BUFFER_ACCESS_TOKEN = os.environ.get("BUFFER_ACCESS_TOKEN")
BUFFER_PROFILE_IDS_RAW = os.environ.get("BUFFER_PROFILE_IDS", "")
PROFILE_IDS = [pid.strip() for pid in BUFFER_PROFILE_IDS_RAW.split(",") if pid.strip()]

BUFFER_GRAPHQL_URL = "https://api.buffer.com"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

def get_last_posted_url():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as file:
            return file.read().strip()
    return ""

def save_last_posted_url(article_url):
    with open(STATE_FILE, "w", encoding="utf-8") as file:
        file.write(article_url)

def get_latest_article_url():
    res_index = requests.get(SITEMAP_INDEX_URL, headers=HEADERS, timeout=15)
    res_index.raise_for_status()
    root_index = ET.fromstring(res_index.content)

    locs_index = [el.text.strip() for el in root_index.iter() if el.tag.endswith("loc") and el.text]
    sitemaps_artigos = [u for u in locs_index if "sitemap.artigos." in u and u.endswith(".xml")]

    if not sitemaps_artigos:
        return ""

    ultimo_sitemap = sitemaps_artigos[-1]

    res_artigos = requests.get(ultimo_sitemap, headers=HEADERS, timeout=15)
    res_artigos.raise_for_status()
    root_artigos = ET.fromstring(res_artigos.content)

    urls_artigos = [
        el.text.strip()
        for el in root_artigos.iter()
        if el.tag.endswith("loc") and el.text and not el.text.strip().endswith(".xml")
    ]

    if not urls_artigos:
        return ""

    return urls_artigos[-1]

def get_article_text(url):
    try:
        res = requests.get(url, headers=HEADERS, timeout=10)
        if res.status_code == 200:
            soup = BeautifulSoup(res.text, "html.parser")

            og_desc = soup.find("meta", property="og:description")
            if og_desc and og_desc.get("content") and og_desc["content"].strip():
                return og_desc["content"].strip()

            meta_desc = soup.find("meta", attrs={"name": "description"})
            if meta_desc and meta_desc.get("content") and meta_desc["content"].strip():
                return meta_desc["content"].strip()

            og_title = soup.find("meta", property="og:title")
            if og_title and og_title.get("content"):
                return og_title["content"].strip()
            if soup.title and soup.title.string:
                return soup.title.string.strip()
    except Exception as e:
        print(f"Erro ao capturar dados da página: {e}")
    return ""

def send_to_buffer(text):
    if not PROFILE_IDS:
        print("Erro: Nenhum ID de canal configurado na variável BUFFER_PROFILE_IDS.")
        return

    headers = {
        "Authorization": f"Bearer {BUFFER_ACCESS_TOKEN}",
        "Content-Type": "application/json"
    }

    mutation = """
    mutation CreateSinglePost($channelId: ChannelId!, $text: String!) {
      createPost(input: {
        channelId: $channelId
        text: $text
        schedulingType: automatic
        mode: shareNow
      }) {
        ... on PostActionSuccess {
          post {
            id
            status
          }
        }
        ... on MutationError {
          message
        }
      }
    }
    """

    for indice, channel_id in enumerate(PROFILE_IDS):
        payload = {
            "query": mutation,
            "variables": {
                "channelId": channel_id,
                "text": text
            }
        }
        response = requests.post(BUFFER_GRAPHQL_URL, json=payload, headers=headers, timeout=15)
        if response.status_code == 200:
            res_data = response.json()
            errors = res_data.get("errors")
            if errors:
                print(f"Erro GraphQL no canal {channel_id}: {errors}")
            else:
                data = res_data.get("data", {}).get("createPost", {})
                if "message" in data:
                    print(f"Erro retornado pelo Buffer no canal {channel_id}: {data['message']}")
                else:
                    print(f"Publicação enviada com sucesso ao canal {channel_id}.")
        else:
            print(f"Falha HTTP no canal {channel_id}: {response.status_code} - {response.text}")

        # Espaçamento entre canais diferentes do Buffer
        if indice < len(PROFILE_IDS) - 1:
            time.sleep(5)

def main():
    try:
        latest_url = get_latest_article_url()
        if not latest_url:
            print("Nenhuma URL encontrada no sitemap.")
            return

        last_posted = get_last_posted_url()

        if not last_posted:
            print("Primeira execução: gravando a última matéria como referência.")
            save_last_posted_url(latest_url)
            return

        if latest_url != last_posted:
            print(f"Nova matéria detectada: {latest_url}")
            lead_text = get_article_text(latest_url)

            if len(lead_text) > 200:
                lead_text = lead_text[:197] + "..."

            post_text = f"{lead_text}\n{latest_url}" if lead_text else latest_url

            send_to_buffer(post_text)
            save_last_posted_url(latest_url)
        else:
            print("Nenhuma matéria nova publicada desde a última checagem.")

    except Exception as e:
        print(f"Erro durante a execução: {e}")

if __name__ == "__main__":
    main()
