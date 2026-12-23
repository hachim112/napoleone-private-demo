const chatPanel = document.getElementById("chatPanel");
const chatLauncher = document.getElementById("chatLauncher");
const chatClose = document.getElementById("chatClose");
const chatForm = document.getElementById("chatForm");
const chatInput = document.getElementById("chatInput");
const chatMessages = document.getElementById("chatMessages");
const menuToggle = document.getElementById("menuToggle");
const mainNav = document.getElementById("mainNav");

function closeMenu() {
  mainNav.classList.remove("open");
  menuToggle.setAttribute("aria-expanded", "false");
}
function openChat() {
  closeMenu();
  chatPanel.inert = false;
  chatPanel.classList.add("open");
  chatPanel.setAttribute("aria-hidden", "false");
  chatLauncher.setAttribute("aria-expanded", "true");
  chatInput.focus();
}
function closeChat() {
  chatPanel.classList.remove("open");
  chatPanel.setAttribute("aria-hidden", "true");
  chatPanel.inert = true;
  chatLauncher.setAttribute("aria-expanded", "false");
  chatLauncher.focus();
}
chatLauncher.addEventListener("click", () => chatPanel.classList.contains("open") ? closeChat() : openChat());
chatClose.addEventListener("click", closeChat);
document.addEventListener("keydown", e => {
  if (e.key === "Escape" && chatPanel.classList.contains("open")) closeChat();
});
document.querySelectorAll("[data-open-chat]").forEach(el => el.addEventListener("click", openChat));

menuToggle.addEventListener("click", () => {
  const isOpen = mainNav.classList.toggle("open");
  menuToggle.setAttribute("aria-expanded", String(isOpen));
});
mainNav.querySelectorAll("a").forEach(a => a.addEventListener("click", () => {
  closeMenu();
}));

function addMessage(text, type) {
  const div = document.createElement("div");
  div.className = `message ${type}-message`;
  div.textContent = text;
  chatMessages.appendChild(div);
  chatMessages.scrollTop = chatMessages.scrollHeight;
  return div;
}

const PHONE = "0746 203346";
const WHATSAPP = "+39 331 4201211";
const EMAIL = "napoleonepasticceria@gmail.com";
const API_URL = chatPanel.dataset.apiUrl;

// Allergy and diet questions are always answered here, never by the AI backend.
const ALLERGY = {
  pattern: /\b(allerg|ingredient|glutine|gluten|celiac|lattosio|lactose|latte\b|uova|uovo|arachid|noci\b|nuts?\b|frutta secca|vegan|vegetarian|contien|contengon|contaminaz|senza )/,
  reply: `Per allergeni, ingredienti e possibili contaminazioni, verifica direttamente con il personale della pasticceria al ${PHONE} prima di consumare o ordinare. Non posso confermare che un prodotto sia sicuro per te. (English: please check allergens and ingredients directly with the shop before eating or ordering.)`
};

// Order matters: the most specific topics come first.
const INTENTS = [
  { pattern: /\b(orari|apert|apre\b|aprite|chius|chiude|che ora|opening|hours|open|ferie|horaires|ouvert)/,
    reply: `Gli orari pubblicati online non risultano perfettamente coerenti tra le diverse pagine. Ti consigliamo di verificare con la pasticceria al ${PHONE}.` },
  { pattern: /\b(panettone|pandoro|spedi|shipping)/,
    reply: "Il sito ufficiale presenta panettone e pandoro artigianali e informazioni sull’acquisto online. Per gusti, formati, disponibilità e spedizione aggiornati, consulta lo shop ufficiale o contatta il negozio." },
  { pattern: /\b(tort[ae]|matrimoni|wedding|cakes?\b|compleanno|personalizz|ordin|order|prenot)/,
    reply: `Per ordini, torte personalizzate ed eventi, parla direttamente con il team al ${PHONE} o su WhatsApp al ${WHATSAPP}.` },
  { pattern: /\b(dove|indirizzo|trovate|trovarvi|arrivare|location|where|address|adresse)/,
    reply: `La pasticceria si trova in Via Sant’Agnese 4B, 02100 Rieti. Telefono: ${PHONE}.` },
  { pattern: /\b(telefon|contatt|whatsapp|e-?mail|numero|phone|contact)/,
    reply: `Puoi contattare la pasticceria al ${PHONE}, su WhatsApp al ${WHATSAPP} oppure via email a ${EMAIL}.` },
  { pattern: /\b(prezz|cost[ao]|quanto|price)/,
    reply: `Non ho un listino prezzi aggiornato. Chiedi direttamente al negozio al ${PHONE} o su WhatsApp al ${WHATSAPP}.` },
  { pattern: /\b(specialit|prodott|dolc[ei]|pasticc|menu|dessert|pastr|sweet|bigne|baba|cannonc|profiterol|mimosa|cheesecake|cestin)/,
    reply: "Tra i prodotti citati sul sito trovi cestino alla frutta, bignè al pistacchio, cheesecake alla nocciola, profiterole, babà alla crema, cannoncino alla crema e mimosa. Per disponibilità e ingredienti, verifica con il negozio." },
  { pattern: /\b(grazie|thanks|thank you|merci)/,
    reply: "Grazie a te! Posso aiutarti con altro?" },
  { pattern: /\b(ciao|buongiorno|buonasera|salve|hello|hi|hey|bonjour)\b|مرحبا/,
    reply: "Buongiorno e benvenuto! Posso aiutarti con prodotti, contatti e informazioni sullo shop online. Cosa vorresti sapere?" }
];

const FALLBACK = `Non ho questa informazione. Contatta direttamente la pasticceria al ${PHONE} oppure via email a ${EMAIL}.`;

// Lowercase and strip accents, so "specialità" and "specialita" both match.
const normalize = text => text.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");

function localReply(question) {
  const q = normalize(question);
  const intent = INTENTS.find(item => item.pattern.test(q));
  return intent ? intent.reply : FALLBACK;
}

const history = []; // recent turns, so follow-up questions make sense

// Expects POST {"message": "..."} and a JSON answer in "reply", "answer" or "response".
async function backendReply(question) {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), 25000);
  try {
    const res = await fetch(API_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: question, history }),
      signal: controller.signal
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    const reply = data.reply || data.answer || data.response;
    if (typeof reply !== "string" || !reply.trim()) throw new Error("Empty reply");
    history.push({ role: "user", content: question }, { role: "assistant", content: reply.trim().slice(0, 2000) });
    history.splice(0, history.length - 8);
    return reply.trim();
  } finally {
    window.clearTimeout(timer);
  }
}

async function replyFor(question) {
  if (ALLERGY.pattern.test(normalize(question))) return ALLERGY.reply;
  if (API_URL) {
    try {
      return await backendReply(question);
    } catch (error) {
      console.warn("Backend non disponibile, uso le risposte locali:", error.message);
    }
  }
  return localReply(question);
}

let busy = false;

async function sendQuestion(question) {
  const clean = question.trim();
  if (!clean || busy) return;
  busy = true;
  addMessage(clean, "user");
  chatInput.value = "";
  const pending = addMessage("Sto scrivendo…", "bot");
  pending.textContent = await replyFor(clean);
  chatMessages.scrollTop = chatMessages.scrollHeight;
  busy = false;
}

chatForm.addEventListener("submit", e => {
  e.preventDefault();
  sendQuestion(chatInput.value);
});
document.querySelectorAll("[data-question]").forEach(button => {
  button.addEventListener("click", () => sendQuestion(button.dataset.question));
});
