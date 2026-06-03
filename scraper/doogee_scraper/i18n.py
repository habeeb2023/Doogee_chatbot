from __future__ import annotations

import re

SUPPORTED_LANGUAGES = frozenset({"en", "zh", "de", "fr"})
LOCALIZED_LANGUAGES = frozenset({"zh", "de", "fr"})

_CHINESE_RE = re.compile(r"[\u4e00-\u9fff]")
_GERMAN_CHARS_RE = re.compile(r"[äöüßÄÖÜ]")
_GERMAN_HINTS = (
    " welche ",
    " welcher ",
    " welches ",
    " wie ",
    " und ",
    " der ",
    " die ",
    " das ",
    " ich ",
    " kaufen ",
    " bestellen ",
    " akku ",
    " handy ",
    " telefon ",
    " garantie ",
    " versand ",
    " rückgabe ",
    " ruckgabe ",
    " retoure ",
    " bild ",
    " foto ",
    " preis ",
    " empfehl",
    " verfügbar",
    " verfugbar",
    " ausverkauft",
    " bitte ",
    " danke ",
    " hallo ",
    " guten ",
    " können ",
    " konnen ",
    " möchte ",
    " mochte ",
    " auf lager",
    " lieferung",
    " bestellung",
)

_FRENCH_CHARS_RE = re.compile(r"[àâäæéèêëíïîôùûüçÀÂÄÆÉÈÊËÍÏÎÔÙÛÜÇ]")
_FRENCH_HINTS = (
    " quel ",
    " quelle ",
    " quels ",
    " quelles ",
    " comment ",
    " bonjour ",
    " merci ",
    " acheter ",
    " commander ",
    " garantie ",
    " livraison ",
    " retour ",
    " remboursement ",
    " disponible ",
    " rupture ",
    " téléphone ",
    " telephone ",
    " portable ",
    " batterie ",
    " commande ",
    " recommand",
    " prix ",
    " image ",
    " photo ",
    " s'il ",
    " sil vous ",
    " je voudrais ",
    " je veux ",
    " voyag",
    " meilleur ",
)

_MESSAGES: dict[str, dict[str, str]] = {
    "picture_miss": {
        "en": (
            "I couldn't find official product images for that in our catalog. "
            "Tell me the exact DOOGEE model name — for example, V Max Plus — and I'll show its photos."
        ),
        "zh": (
            "我在产品目录中没有找到相关的官方产品图片。"
            "请告诉我具体的 DOOGEE 型号名称，例如 V Max Plus，我会为您展示产品照片。"
        ),
        "de": (
            "Ich konnte in unserem Katalog keine offiziellen Produktbilder dafür finden. "
            "Nennen Sie uns bitte den genauen DOOGEE-Modellnamen — zum Beispiel V Max Plus — "
            "dann zeige ich Ihnen die Fotos."
        ),
        "fr": (
            "Je n'ai pas trouvé d'images officielles de ce produit dans notre catalogue. "
            "Indiquez-moi le nom exact du modèle DOOGEE — par exemple V Max Plus — "
            "et je vous montrerai ses photos."
        ),
    },
    "rag_no_context": {
        "en": "I could not find enough Doogee website context to answer that.",
        "zh": "我在官网资料中没有找到足够的信息来回答这个问题。",
        "de": "Ich habe auf der Website nicht genug Informationen gefunden, um diese Frage zu beantworten.",
        "fr": "Je n'ai pas trouvé assez d'informations sur le site pour répondre à cette question.",
    },
    "product_link": {
        "en": "Here's the official DOOGEE store page for the {product}:\n{url}",
        "zh": "这是 {product} 的官方 DOOGEE 商城页面：\n{url}",
        "de": "Hier ist die offizielle DOOGEE-Shopseite für {product}:\n{url}",
        "fr": "Voici la page officielle DOOGEE pour {product} :\n{url}",
    },
    "picture_single": {
        "en": "Here's the {product}:",
        "zh": "这是 {product}：",
        "de": "Hier ist {product}:",
        "fr": "Voici {product} :",
    },
    "picture_single_no_image": {
        "en": (
            "I found the {product} on the official store, "
            "but no product image is available in my data right now."
        ),
        "zh": "我在官方商城找到了 {product}，但目前资料库中没有该产品的图片。",
        "de": (
            "Ich habe {product} im offiziellen Shop gefunden, "
            "aber derzeit liegen mir keine Produktbilder dafür vor."
        ),
        "fr": (
            "J'ai trouvé {product} sur la boutique officielle, "
            "mais je n'ai pas d'image produit disponible pour le moment."
        ),
    },
    "picture_multi": {
        "en": "Here are images of {products}:",
        "zh": "以下是 {products} 的产品图片：",
        "de": "Hier sind Bilder von {products}:",
        "fr": "Voici des images de {products} :",
    },
    "availability_in_stock": {
        "en": "Yes — the {product} is currently available to buy on the official DOOGEE store.",
        "zh": "是的，{product} 目前在官方 DOOGEE 商城有售。",
        "de": "Ja — {product} ist derzeit im offiziellen DOOGEE-Shop erhältlich.",
        "fr": "Oui — {product} est actuellement disponible sur la boutique officielle DOOGEE.",
    },
    "availability_sold_out": {
        "en": "The {product} appears to be sold out on the official store right now.",
        "zh": "{product} 目前在官方商城显示已售罄。",
        "de": "{product} ist im offiziellen Shop derzeit ausverkauft.",
        "fr": "{product} semble être en rupture de stock sur la boutique officielle pour le moment.",
    },
    "availability_other": {
        "en": "The {product} is listed on the official store with availability status: {status}.",
        "zh": "{product} 已在官方商城上架，库存状态为：{status}。",
        "de": "{product} ist im offiziellen Shop gelistet. Verfügbarkeitsstatus: {status}.",
        "fr": "{product} est répertorié sur la boutique officielle. Statut de disponibilité : {status}.",
    },
    "availability_price": {
        "en": " The listed price is {price}.",
        "zh": " 标价为 {price}。",
        "de": " Der Listenpreis beträgt {price}.",
        "fr": " Le prix affiché est {price}.",
    },
    "availability_disclaimer": {
        "en": " Prices and stock can change, so double-check on the product page before ordering.",
        "zh": " 价格和库存可能随时变动，下单前请在产品页面再次确认。",
        "de": " Preise und Lagerbestand können sich ändern — bitte prüfen Sie vor der Bestellung die Produktseite.",
        "fr": " Les prix et les stocks peuvent changer — vérifiez la page produit avant de commander.",
    },
    "product_intro": {
        "en": "I found {count} product(s) that match: {constraints}.",
        "zh": "我找到了 {count} 款符合以下条件的产品：{constraints}。",
        "de": "Ich habe {count} Produkt(e) gefunden, die folgenden Kriterien entsprechen: {constraints}.",
        "fr": "J'ai trouvé {count} produit(s) correspondant à : {constraints}.",
    },
    "product_no_match": {
        "en": "I could not find an official Doogee product that matches all of these filters: {constraints}.",
        "zh": "我没有找到同时满足以下所有条件的官方 Doogee 产品：{constraints}。",
        "de": (
            "Ich konnte kein offizielles Doogee-Produkt finden, "
            "das all diese Filter erfüllt: {constraints}."
        ),
        "fr": (
            "Je n'ai pas trouvé de produit Doogee officiel correspondant à tous ces critères : {constraints}."
        ),
    },
    "partial_match_note": {
        "en": (
            "\nImportant: none of these products match every requirement. "
            "Explain what each one is missing.\n"
        ),
        "zh": "\n重要：以下产品并非全部满足每个条件，请说明各产品的差距。\n",
        "de": (
            "\nWichtig: Keines dieser Produkte erfüllt alle Anforderungen. "
            "Erklären Sie, was bei jedem fehlt.\n"
        ),
        "fr": (
            "\nImportant : aucun de ces produits ne répond à toutes les exigences. "
            "Expliquez ce qui manque pour chacun.\n"
        ),
    },
    "request_fallback": {
        "en": "your request",
        "zh": "您的需求",
        "de": "Ihrer Anfrage",
        "fr": "votre demande",
    },
}


def contains_chinese(text: str) -> bool:
    return bool(_CHINESE_RE.search(str(text or "")))


def contains_german(text: str) -> bool:
    value = str(text or "")
    if _GERMAN_CHARS_RE.search(value):
        return True
    padded = f" {value.lower()} "
    return any(hint in padded for hint in _GERMAN_HINTS)


def contains_french(text: str) -> bool:
    value = str(text or "")
    padded = f" {value.lower()} "
    if any(hint in padded for hint in _FRENCH_HINTS):
        return True
    if any(
        marker in padded
        for marker in (" le ", " la ", " les ", " une ", " un ", " des ", " du ", " est ", " pour ", " nous ", " votre ")
    ):
        return True
    # French-specific letters only — ü/ä overlap heavily with German (e.g. "verfügt").
    return bool(re.search(r"[àâæéèêëíïîôùûç]", value, re.IGNORECASE))


def detect_question_language(question: str) -> str | None:
    value = str(question or "").strip()
    if not value:
        return None
    if contains_chinese(value):
        return "zh"
    padded = f" {value.lower()} "
    french_score = sum(1 for hint in _FRENCH_HINTS if hint in padded)
    french_score += sum(
        1
        for marker in (" le ", " la ", " les ", " une ", " un ", " des ", " du ", " est ", " pour ", " nous ", " votre ")
        if marker in padded
    )
    if re.search(r"[àâæéèêëíïîôùûç]", value, re.IGNORECASE):
        french_score += 2
    german_score = sum(1 for hint in _GERMAN_HINTS if hint in padded)
    if _GERMAN_CHARS_RE.search(value):
        german_score += 2
    if french_score >= 2 and french_score >= german_score:
        return "fr"
    if german_score >= 2 and german_score > french_score:
        return "de"
    if french_score >= 1 and german_score == 0:
        return "fr"
    if german_score >= 1 and french_score == 0:
        return "de"
    return None


DEFAULT_CHAT_MODEL = "llama3.2"

LANGUAGE_CHAT_MODELS: dict[str, str] = {
    "zh": "deepseek-r1",
    "en": DEFAULT_CHAT_MODEL,
    "de": DEFAULT_CHAT_MODEL,
    "fr": DEFAULT_CHAT_MODEL,
}


def chat_model_for_language(lang: str) -> str:
    language = normalize_language(lang)
    return LANGUAGE_CHAT_MODELS.get(language, DEFAULT_CHAT_MODEL)


def normalize_language(value: str | None, question: str = "") -> str:
    detected = detect_question_language(question)
    if detected:
        return detected
    lang = str(value or "").strip().lower()
    if lang in SUPPORTED_LANGUAGES:
        return lang
    return "en"


def as_language_code(value: str | None) -> str:
    lang = str(value or "").strip().lower()
    if lang in SUPPORTED_LANGUAGES:
        return lang
    return "en"


def trim_history_for_language(
    history: list[dict[str, str]] | None,
    language: str,
    question: str = "",
) -> list[dict[str, str]]:
    """Drop prior turns when the customer switched language mid-conversation."""
    turns = [turn for turn in (history or []) if turn.get("role") in {"user", "assistant"}]
    if not turns:
        return []
    target = normalize_language(language, question)
    for turn in reversed(turns):
        if turn.get("role") != "user":
            continue
        prior = detect_question_language(str(turn.get("content") or ""))
        if prior and prior != target:
            return []
        break
    return turns


def t(key: str, lang: str = "en", **kwargs: str | int | float) -> str:
    language = normalize_language(lang)
    template = _MESSAGES.get(key, {}).get(language) or _MESSAGES.get(key, {}).get("en", key)
    if kwargs:
        return template.format(**kwargs)
    return template


def language_display_name(lang: str) -> str:
    names = {"en": "English", "zh": "简体中文", "de": "Deutsch", "fr": "Français"}
    return names.get(normalize_language(lang), names["en"])


def system_prompt_language_rule(lang: str) -> str:
    language = normalize_language(lang)
    if language == "zh":
        return (
            "CRITICAL LANGUAGE RULE:\n"
            "- You MUST write your ENTIRE response in Simplified Chinese (简体中文).\n"
            "- Do NOT respond in English even if the source context below is in English.\n"
            "- Keep DOOGEE product names and model numbers in their original form when helpful.\n"
            "- Write naturally for Chinese-speaking customers.\n\n"
        )
    if language == "de":
        return (
            "CRITICAL LANGUAGE RULE:\n"
            "- You MUST write your ENTIRE response in German (Deutsch).\n"
            "- Do NOT respond in English even if the source context below is in English.\n"
            "- Use polite formal address (Sie) and speak as DOOGEE with wir/unser.\n"
            "- Keep DOOGEE product names and model numbers in their original form when helpful.\n\n"
        )
    if language == "fr":
        return (
            "CRITICAL LANGUAGE RULE:\n"
            "- You MUST write your ENTIRE response in French (Français).\n"
            "- Do NOT respond in English even if the source context below is in English.\n"
            "- Use polite formal address (vous) and speak as DOOGEE with nous/notre.\n"
            "- Keep DOOGEE product names and model numbers in their original form when helpful.\n\n"
        )
    return (
        "Language:\n"
        "- Respond in English by default.\n"
        "- If the customer writes in another language, reply in that same language.\n\n"
    )


def user_answer_directive(lang: str) -> str:
    language = normalize_language(lang)
    if language == "zh":
        return (
            "请用简体中文作答，作为 DOOGEE 官方客服（使用「我们/我们的」，不要用「他们/他们的」指 DOOGEE）。"
            "聚焦客户问题涉及的产品系列或主题。不要使用 [1] 这类引用标记。"
            "不要粘贴图片链接——如有图片会在聊天界面显示。"
            "仅在对比多款产品或客户明确要求列表时使用编号列表。"
        )
    if language == "de":
        return (
            "Antworten Sie auf Deutsch als offizieller DOOGEE-Kundenservice (wir/unser, niemals sie/ihr für DOOGEE). "
            "Konzentrieren Sie sich auf die Produktlinie oder das Thema der Kundenfrage. "
            "Keine Zitate wie [1]. Keine Bild-URLs einfügen — Fotos werden in der Chat-Oberfläche angezeigt. "
            "Nummerierte Listen nur beim Vergleich mehrerer Produkte oder wenn der Kunde ausdrücklich eine Liste wünscht."
        )
    if language == "fr":
        return (
            "Répondez ENTIÈREMENT en français — aucune phrase ou mot anglais. "
            "Agissez comme le service client officiel DOOGEE (nous/notre, jamais ils/leur pour DOOGEE). "
            "Concentrez-vous sur la gamme ou le sujet de la question du client. "
            "Pas de citations [1]. N'insérez pas d'URL d'images — les photos s'affichent dans l'interface de chat. "
            "Listes numérotées uniquement pour comparer plusieurs produits ou si le client demande explicitement une liste."
        )
    return (
        "Write a natural, conversational customer service answer as DOOGEE (use we/our, never they/their for DOOGEE). "
        "Focus on the product line or topic in the customer's question. Do not use [1] style citations. "
        "Do not paste image URLs — photos are shown in the chat UI when available. "
        "Use numbered lists only when comparing multiple products or the user explicitly asked for a list."
    )


def answer_needs_localization(answer: str, lang: str) -> bool:
    language = as_language_code(lang)
    if language not in LOCALIZED_LANGUAGES:
        return False
    text = str(answer or "").strip()
    if not text:
        return False
    if language == "zh":
        return not contains_chinese(text) or is_predominantly_english(text)
    if language == "de":
        if is_predominantly_french(text) or is_predominantly_english(text):
            return True
        if is_predominantly_german(text) or contains_german(text):
            return False
        return True
    if language == "fr":
        if is_predominantly_german(text) or is_predominantly_english(text):
            return True
        if is_predominantly_french(text):
            return False
        if contains_french(text) and not is_predominantly_german(text):
            return False
        return True
    return False


_LOCALIZE_TARGETS = {
    "zh": "Simplified Chinese",
    "de": "German",
    "fr": "French",
}

_ENGLISH_SERVICE_MARKERS = (
    " the ",
    " our ",
    " you ",
    " your ",
    " you're ",
    " we have ",
    " which ",
    " with ",
    " this ",
    " that ",
    " would you ",
    " looking for ",
    " perfect for ",
    " also features ",
    " recommend ",
    " if you're ",
    " if you are ",
    " next up ",
    " last but ",
    " one of the ",
    " making it ",
)


def is_predominantly_english(text: str) -> bool:
    padded = f" {str(text or '').lower()} "
    marker_hits = sum(1 for marker in _ENGLISH_SERVICE_MARKERS if marker in padded)
    if marker_hits >= 3:
        return True
    words = re.findall(r"[a-z']+", padded)
    if len(words) < 6:
        return marker_hits >= 2
    english_stop = {
        "the",
        "our",
        "you",
        "your",
        "we",
        "with",
        "this",
        "that",
        "for",
        "and",
        "is",
        "are",
        "have",
        "has",
        "which",
        "would",
        "looking",
    }
    english_count = sum(1 for word in words if word in english_stop)
    return english_count >= max(4, int(len(words) * 0.07))


_GERMAN_SERVICE_MARKERS = (
    " der ",
    " die ",
    " das ",
    " und ",
    " ist ",
    " sind ",
    " für ",
    " fur ",
    " ein ",
    " eine ",
    " nicht ",
    " auch ",
    " wenn ",
    " wir ",
    " sie ",
    " unser ",
    " unsere ",
    " empfehl",
    " verfüg",
    " verfug",
    " haben ",
    " macht ",
)

_FRENCH_SERVICE_MARKERS = (
    " le ",
    " la ",
    " les ",
    " une ",
    " un ",
    " des ",
    " du ",
    " est ",
    " sont ",
    " pour ",
    " nous ",
    " votre ",
    " vous ",
    " recommand",
    " téléphone",
    " telephone ",
    " idéal ",
    " ideal ",
    " également ",
    " egalement ",
    " voici ",
    " bonjour ",
)


def is_predominantly_german(text: str) -> bool:
    padded = f" {str(text or '').lower()} "
    hits = sum(1 for marker in _GERMAN_SERVICE_MARKERS if marker in padded)
    if hits >= 3:
        return True
    if _GERMAN_CHARS_RE.search(text) and hits >= 2:
        return True
    return hits >= 2


def is_predominantly_french(text: str) -> bool:
    padded = f" {str(text or '').lower()} "
    hits = sum(1 for marker in _FRENCH_SERVICE_MARKERS if marker in padded)
    hits += sum(1 for hint in _FRENCH_HINTS if hint in padded)
    if hits >= 3:
        return True
    if re.search(r"[àâæéèêëíïîôùûç]", str(text or ""), re.IGNORECASE) and hits >= 2:
        return True
    return hits >= 2


def localize_system_prompt(lang: str) -> str:
    language = normalize_language(lang)
    if language == "de":
        return """You rewrite DOOGEE customer service replies into German (Deutsch).

Rules:
- Translate the full answer into natural German.
- Use polite Sie and wir/unser for DOOGEE.
- Keep DOOGEE product names and model numbers unchanged.
- Do not add new facts. Do not remove important caveats.
- Do not paste image URLs or citation markers like [1].
"""
    if language == "fr":
        return """You rewrite DOOGEE customer service replies into French (Français).

Rules:
- Translate the ENTIRE answer into natural French. Leave no English sentences or phrases.
- Use polite vous and nous/notre for DOOGEE.
- Keep DOOGEE product names and model numbers unchanged.
- Do not add new facts. Do not remove important caveats.
- Do not paste image URLs or citation markers like [1].
"""
    return """You rewrite DOOGEE customer service replies into Simplified Chinese (简体中文).

Rules:
- Translate the full answer into natural Simplified Chinese.
- Keep DOOGEE product names and model numbers unchanged.
- Speak as DOOGEE official customer service — use 我们/我们的, never 他们/他们的 for DOOGEE.
- Do not add new facts. Do not remove important caveats.
- Do not paste image URLs or citation markers like [1].
"""


def localize_user_prompt(question: str, answer: str, lang: str) -> str:
    language = normalize_language(lang)
    target = _LOCALIZE_TARGETS.get(language, "Simplified Chinese")
    return (
        f"Customer question:\n{question}\n\n"
        f"Rewrite this DOOGEE support answer in {target}:\n\n{answer}"
    )
