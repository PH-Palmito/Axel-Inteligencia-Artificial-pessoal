import urllib.parse

from tools.internal_browser_bridge import open_url_in_axel
from tools.system_tools import open_url


def google_search(query: str):
    encoded = urllib.parse.quote_plus(query)
    open_url_in_axel(f"https://www.google.com/search?q={encoded}")
    return f"Pesquisando por {query} no Google dentro do navegador do Axel."


def open_chatgpt():
    return open_url("https://chat.openai.com/")
