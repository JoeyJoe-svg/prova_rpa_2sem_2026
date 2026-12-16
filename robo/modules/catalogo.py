import csv
import logging
import os
import time
import urllib.robotparser

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

BASE_URL = "http://localhost:8000"
CATALOGO_URL = f"{BASE_URL}/catalogo/"


def verificar_robots(url: str, user_agent: str) -> tuple:
    """Lê robots.txt e retorna (pode_acessar, crawl_delay)."""
    rp = urllib.robotparser.RobotFileParser()
    rp.set_url(f"{BASE_URL}/robots.txt")
    rp.read()
    pode = rp.can_fetch(user_agent, url)
    delay = rp.crawl_delay(user_agent) or 0
    return pode, delay


def extrair_produtos(html: str) -> list:
    """Extrai lista de produtos de uma página do catálogo."""
    soup = BeautifulSoup(html, "html.parser")
    produtos = []

    for card in soup.select("article.produto-card"):
        # SKU
        sku_el = card.select_one("span.sku")
        sku = sku_el.text.strip() if sku_el else ""

        # Nome
        nome_el = card.select_one("h3.produto-nome")
        nome = " ".join(nome_el.text.split()) if nome_el else ""

        # Fornecedor
        forn_el = card.select_one("span.fornecedor")
        fornecedor = forn_el.text.strip() if forn_el else ""

        # Preços
        preco_promo_el = card.select_one("span.preco--promocional")
        preco_regular_el = card.select_one("span.preco--riscado") or card.select_one("span.preco--regular")

        em_promocao = "nao"
        if preco_promo_el:
            preco_txt = preco_promo_el.text.strip()
            em_promocao = "sim"
        elif preco_regular_el:
            preco_txt = preco_regular_el.text.strip()
        else:
            preco_txt = ""

        # Limpa o valor: remove R$ e converte
        preco_txt = preco_txt.replace("R$", "").strip()
        if "," in preco_txt:
            preco_txt = preco_txt.replace(".", "").replace(",", ".")
        try:
            preco = float(preco_txt)
        except ValueError:
            preco = 0.0

        produtos.append({
            "sku": sku,
            "nome": nome,
            "fornecedor": fornecedor,
            "preco": f"{preco:.2f}",
            "em_promocao": em_promocao,
        })

    return produtos


def proxima_pagina(html: str) -> str:
    """Retorna a URL da próxima página ou None se não houver."""
    soup = BeautifulSoup(html, "html.parser")
    link = soup.find("a", string=lambda t: t and "próxima" in t.lower())
    if not link:
        link = soup.find("a", string=lambda t: t and "proxima" in t.lower())
    if link and link.get("href"):
        href = link["href"]
        if href.startswith("http"):
            return href
        if not href.startswith("/"):
            href = "/catalogo/" + href
        return f"{BASE_URL}{href}"
    return None


def cmd_catalogo(cfg: dict) -> None:
    """Raspa o catálogo de preços respeitando robots.txt."""
    ra = cfg.get("BOT_RA", "000000")
    user_agent = f"ContaFacilBot/1.0 (RA {ra})"
    timeout = cfg.get("TIMEOUT_SEGUNDOS", 10.0)

    pode, delay = verificar_robots(CATALOGO_URL, user_agent)
    if not pode:
        logger.error("robots.txt proíbe acesso ao catálogo.")
        print("Acesso ao catálogo proibido pelo robots.txt.")
        return

    logger.info(f"robots.txt: acesso permitido, crawl-delay={delay}s")

    todos_produtos = []
    url_atual = CATALOGO_URL
    pagina = 1

    while url_atual:
        logger.info(f"Raspando página {pagina}: {url_atual}")
        try:
            resp = requests.get(url_atual, headers={"User-Agent": user_agent}, timeout=timeout)
            resp.raise_for_status()
        except Exception as e:
            logger.error(f"Erro ao acessar {url_atual}: {e}")
            break

        produtos = extrair_produtos(resp.text)
        todos_produtos.extend(produtos)
        logger.info(f"Página {pagina}: {len(produtos)} produtos encontrados")

        url_atual = proxima_pagina(resp.text)
        pagina += 1

        if delay:
            time.sleep(delay)

    # Ordena por SKU
    todos_produtos.sort(key=lambda x: x["sku"])

    # Salva CSV
    caminho = os.path.join(os.path.dirname(__file__), "..", "saida", "catalogo.csv")
    os.makedirs(os.path.dirname(caminho), exist_ok=True)

    with open(caminho, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["sku", "nome", "fornecedor", "preco", "em_promocao"])
        writer.writeheader()
        writer.writerows(todos_produtos)

    print(f"\nCatálogo raspado! {len(todos_produtos)} produtos salvos em saida/catalogo.csv")
