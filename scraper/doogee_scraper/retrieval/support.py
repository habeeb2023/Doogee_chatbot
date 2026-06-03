from __future__ import annotations

import re


SUPPORT_TERMS = (
    "refund",
    "return",
    "warranty",
    "shipping",
    "ship",
    "shipped",
    "delivery",
    "delivered",
    "order",
    "contact",
    "support",
    "repair",
    "replacement",
    "replace",
    "broken",
    "defective",
    "damaged",
    "display",
    "screen",
    "didn't ship",
    "didnt ship",
    "not ship",
    "never arrived",
    "never received",
    "cancel",
    "cancellation",
    "money back",
    "sale@doogee.com",
    "退款",
    "退货",
    "保修",
    "发货",
    "物流",
    "配送",
    "订单",
    "客服",
    "维修",
    "换货",
    "损坏",
    "屏幕",
    "没收到",
    "未收到",
    "取消",
    "rückerstattung",
    "rueckerstattung",
    "retoure",
    "garantie",
    "versand",
    "lieferung",
    "bestellung",
    "kundendienst",
    "kundenservice",
    "reparatur",
    "defekt",
    "kaputt",
    "bildschirm",
    "nicht erhalten",
    "stornieren",
    "stornierung",
    "remboursement",
    "retour",
    "garantie",
    "livraison",
    "expédition",
    "expedition",
    "commande",
    "service client",
    "réparation",
    "reparation",
    "défectueux",
    "defectueux",
    "cassé",
    "casse",
    "écran",
    "ecran",
    "pas reçu",
    "pas recu",
    "annuler",
    "annulation",
)

CLARIFICATION_TERMS = (
    "unfortunately",
    "actually",
    "correction",
    "clarify",
    "to clarify",
    "what i mean",
    "what i meant",
    "i did receive",
    "i didn't receive",
    "i did not receive",
    "ignore my previous",
    "never mind",
    "nevermind",
)

STOP_WORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "can",
        "could",
        "did",
        "do",
        "for",
        "had",
        "has",
        "have",
        "how",
        "i",
        "if",
        "in",
        "is",
        "it",
        "me",
        "my",
        "of",
        "on",
        "or",
        "so",
        "that",
        "the",
        "their",
        "them",
        "there",
        "they",
        "this",
        "to",
        "u",
        "was",
        "we",
        "what",
        "when",
        "who",
        "will",
        "with",
        "would",
        "you",
        "your",
    }
)

SUPPORT_QUERY_BOOST = (
    "refund return warranty shipping order contact customer support sale@doogee.com "
    "return policy refund policy"
)


def is_support_question(question: str) -> bool:
    value = question.lower().strip()
    if not value:
        return False
    if any(term in value for term in SUPPORT_TERMS):
        return True
    if any(term in value for term in CLARIFICATION_TERMS) and looks_like_support_clarification(value):
        return True
    return False


def looks_like_support_clarification(value: str) -> bool:
    return bool(
        re.search(
            r"\b(receive[ds]?|ship(ped|ping)?|refund|order|broken|display|replacement)\b",
            value,
        )
    )


def is_support_clarification(question: str) -> bool:
    value = question.lower().strip()
    return any(term in value for term in CLARIFICATION_TERMS)


def search_terms(query: str) -> list[str]:
    terms: list[str] = []
    seen: set[str] = set()
    for raw in re.findall(r"[a-z0-9@.]+", query.lower()):
        term = raw.strip(".")
        if len(term) < 2 or term in STOP_WORDS or term in seen:
            continue
        seen.add(term)
        terms.append(term)
    return terms


def recent_support_user_messages(history: list[dict[str, str]] | None, limit: int = 2) -> list[str]:
    messages: list[str] = []
    for turn in reversed(history or []):
        if turn.get("role") != "user":
            continue
        content = str(turn.get("content") or "").strip()
        if not content:
            continue
        if is_support_question(content) or any(term in content.lower() for term in CLARIFICATION_TERMS):
            messages.append(content)
        if len(messages) >= limit:
            break
    return list(reversed(messages))


def compose_support_query(question: str, history: list[dict[str, str]] | None = None) -> str:
    parts: list[str] = []
    if is_support_clarification(question):
        parts.extend(recent_support_user_messages(history, limit=2))
    parts.append(question.strip())
    return " ".join(parts) + " " + SUPPORT_QUERY_BOOST


def support_focus_instruction(question: str, history: list[dict[str, str]] | None = None) -> str:
    prior = recent_support_user_messages(history, limit=1)
    if is_support_clarification(question) and prior:
        return (
            "Support clarification mode:\n"
            f"- Prior support question: {prior[-1]}\n"
            f"- Customer clarification now: {question}\n"
            "- Answer the clarification directly in the context of the prior support question.\n"
            "- Do not switch back to product recommendations or unrelated earlier shopping topics.\n"
            "- If they received the phone, explain how that affects refund/return options using the official policy.\n"
        )
    return (
        "Support question mode:\n"
        f"- Answer this support question directly: {question}\n"
        "- Ignore unrelated product-shopping threads unless the customer clearly ties them to this issue.\n"
        "- Do not assume details from earlier messages unless they are part of this support issue.\n"
        "- For refunds, returns, warranty, or shipping help, give sale@doogee.com when contact is needed.\n"
    )
