import logging
import os
import re
import time
import unicodedata
from pathlib import Path
from typing import Literal

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

APP_DIR = Path(__file__).resolve().parent
load_dotenv(APP_DIR.parent / ".env")

API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
BASE_URL = os.getenv("AI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
BACKUP_MODEL = os.getenv("GEMINI_BACKUP_MODEL", "gemini-3.8-flash")

app = FastAPI(title="Napoleone AI")
log = logging.getLogger("uvicorn.error")

# Lets the web page call this server from your own computer.
# "null" covers opening index.html by double-click. Before deploying,
# replace both settings with your real website address.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["null"],
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

# Checked in order: allergies first, then the most specific topics.
INTENTS = [
    (
        '\\b(allerg|ingredient|glutine|gluten|celiac|lattosio|lactose|latte\\b|uova|uovo|arachid|noci\\b|nuts?\\b|frutta secca|vegan|vegetarian|contien|contengon|contaminaz|senza )',
        'Per allergeni, ingredienti e possibili contaminazioni, verifica direttamente con il personale della pasticceria al 0746 203346 prima di consumare o ordinare. Non posso confermare che un prodotto sia sicuro per te. (English: please check allergens and ingredients directly with the shop before eating or ordering.)',
    ),
    (
        '\\b(orari|apert|apre\\b|aprite|chius|chiude|che ora|opening|hours|open|ferie|horaires|ouvert)',
        'Gli orari pubblicati online non risultano perfettamente coerenti tra le diverse pagine. Ti consigliamo di verificare con la pasticceria al 0746 203346.',
    ),
    (
        '\\b(panettone|pandoro|spedi|shipping)',
        'Il sito ufficiale presenta panettone e pandoro artigianali e informazioni sull’acquisto online. Per gusti, formati, disponibilità e spedizione aggiornati, consulta lo shop ufficiale o contatta il negozio.',
    ),
    (
        '\\b(tort[ae]|matrimoni|wedding|cakes?\\b|compleanno|personalizz|ordin|order|prenot)',
        'Per ordini, torte personalizzate ed eventi, parla direttamente con il team al 0746 203346 o su WhatsApp al +39 331 4201211.',
    ),
    (
        '\\b(dove|indirizzo|trovate|trovarvi|arrivare|location|where|address|adresse)',
        'La pasticceria si trova in Via Sant’Agnese 4B, 02100 Rieti. Telefono: 0746 203346.',
    ),
    (
        '\\b(telefon|contatt|whatsapp|e-?mail|numero|phone|contact)',
        'Puoi contattare la pasticceria al 0746 203346, su WhatsApp al +39 331 4201211 oppure via email a napoleonepasticceria@gmail.com.',
    ),
    (
        '\\b(prezz|cost[ao]|quanto|price)',
        'Non ho un listino prezzi aggiornato. Chiedi direttamente al negozio al 0746 203346 o su WhatsApp al +39 331 4201211.',
    ),
    (
        '\\b(specialit|prodott|dolc[ei]|pasticc|menu|dessert|pastr|sweet|bigne|baba|cannonc|profiterol|mimosa|cheesecake|cestin)',
        'Tra i prodotti citati sul sito trovi cestino alla frutta, bignè al pistacchio, cheesecake alla nocciola, profiterole, babà alla crema, cannoncino alla crema e mimosa. Per disponibilità e ingredienti, verifica con il negozio.',
    ),
    (
        '\\b(grazie|thanks|thank you|merci)',
        'Grazie a te! Posso aiutarti con altro?',
    ),
    (
        '\\b(ciao|buongiorno|buonasera|salve|hello|hi|hey|bonjour)\\b|مرحبا',
        'Buongiorno e benvenuto! Posso aiutarti con prodotti, contatti e informazioni sullo shop online. Cosa vorresti sapere?',
    ),
]

FALLBACK = 'Non ho questa informazione. Contatta direttamente la pasticceria al 0746 203346 oppure via email a napoleonepasticceria@gmail.com.'


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=2000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=500)
    history: list[Turn] = Field(default_factory=list, max_length=8)


INSTRUCTIONS = """You are the assistant of a private demo website for Pasticceria F.lli Napoleone.
Reply in the language the customer writes in or asks for. Be warm and brief.
Use only the facts below. Never invent prices, opening hours, ingredients, allergens or availability.
If a fact is missing, say so and give the phone number.

FACTS
Family pastry shop founded in 1975. Address: Via Sant'Agnese 4B, 02100 Rieti, Italy.
Phone: 0746 203346. WhatsApp: +39 331 4201211. Email: napoleonepasticceria@gmail.com.
Website: https://www.pasticcerianapoleone.com/
Products named on the website (not a full menu): cestino alla frutta, bigne al pistacchio,
cheesecake alla nocciola, profiterole, baba alla crema, cannoncino alla crema, mimosa,
panettone, pandoro. Also coffee, gelato and cakes for special occasions.
Published opening hours are inconsistent: ask the customer to phone."""


def system_prompt() -> str:
    path = APP_DIR / "knowledge" / "business.txt"
    extra = path.read_text(encoding="utf-8").strip() if path.exists() else ""
    return f"{INSTRUCTIONS}\n\n{extra}"


def ai_answer(request: ChatRequest) -> str:
    messages = [{"role": "system", "content": system_prompt()}]
    messages += [turn.model_dump() for turn in request.history]
    messages.append({"role": "user", "content": request.message})
    # Try the main model twice, then the backup. Stay under the page's 25 s limit.
    deadline = time.monotonic() + 22
    last_error = None
    for model in (MODEL, MODEL, BACKUP_MODEL):
        remaining = deadline - time.monotonic()
        if remaining < 2:
            break
        try:
            response = httpx.post(
                BASE_URL.rstrip("/") + "/chat/completions",
                headers={"Authorization": f"Bearer {API_KEY}"},
                json={"model": model, "messages": messages},
                timeout=min(10, remaining),
            )
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"].strip()
        except (httpx.HTTPError, KeyError, IndexError, ValueError, AttributeError) as error:
            last_error = error
            log.warning("Model %s failed: %s", model, error)
            time.sleep(1)
    raise last_error or httpx.TimeoutException("No time left")


def normalize(text: str) -> str:
    """Lowercase and strip accents, so "specialità" matches "specialita"."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    return re.sub("[\u0300-\u036f]", "", decomposed)


def answer(message: str) -> str:
    text = normalize(message)
    for pattern, reply in INTENTS:
        if re.search(pattern, text):
            return reply
    return FALLBACK


@app.get("/")
def home():
    return {"status": "online", "assistant": "Napoleone AI"}


@app.post("/chat")
def chat(request: ChatRequest):
    # Allergy questions always get the fixed safety answer, never an AI one.
    allergy_pattern, allergy_reply = INTENTS[0]
    if re.search(allergy_pattern, normalize(request.message)):
        return {"reply": allergy_reply, "source": "rules"}
    if API_KEY:
        try:
            return {"reply": ai_answer(request), "source": "ai"}
        except (httpx.HTTPError, KeyError, IndexError, ValueError, AttributeError) as error:
            log.warning("AI request failed: %s", error)
    else:
        log.warning("GEMINI_API_KEY is missing in backend/.env")
    return {"reply": answer(request.message), "source": "rules"}