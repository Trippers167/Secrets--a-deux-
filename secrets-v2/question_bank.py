"""Question selection for Secrets à Deux: stable, language-independent IDs."""
import json, secrets
from pathlib import Path
from collections import Counter

CATALOG = json.loads((Path(__file__).with_name("questions.json")).read_text(encoding="utf-8"))
KNOWN_IDS = {c["id"] for c in CATALOG}
MODES = {"couple": "gratuit", "friends": "amisGratuit"}
PREMIUM_BANKS = {"mixed": "amisPremium", "men": "amisHommesPremium", "women": "amisFemmesPremium"}
LANGS = ("fr", "en", "es")

def valid_lang(value):
    return value if isinstance(value, str) and value in LANGS else "fr"

def clean_history(value):
    if not isinstance(value, list):
        return []
    seen = set()
    result = []
    for qid in value[-700:][::-1]:
        if isinstance(qid, str) and qid in KNOWN_IDS and qid not in seen:
            result.append(qid)
            seen.add(qid)
    return result[::-1]

def pool(mode, premium=False, variant="mixed"):
    """Select a single entitlement tier. Premium cards never appear in free decks."""
    banks = ({"piquant", "confessions"} if mode == "couple" else {PREMIUM_BANKS[variant]}) if premium else {MODES[mode]}
    unique = {}
    for card in CATALOG:
        if card["bank"] in banks:
            unique.setdefault(card["id"], card)
    return list(unique.values())

def build_deck(mode, histories, size=8, rng=None, *, premium=False, variant="mixed"):
    """No duplicates inside a game. Unseen by all players are preferred.
    If the union of their histories exhausts the pool, prefer cards seen by
    fewer players and least recently seen across histories.
    """
    rng = rng or secrets.SystemRandom()
    histories = [clean_history(h) for h in histories]
    exposures = Counter(q for h in histories for q in h)
    recency = {}
    for history in histories:
        for rank, qid in enumerate(history):
            recency[qid] = max(recency.get(qid, 0), (rank + 1) / len(history))
    cards = pool(mode, premium=premium, variant=variant)
    rng.shuffle(cards)
    # Prefer unseen cards above everything else. Within unseen cards, distribute
    # themes to avoid eight variations of the same conversational topic.
    # Once all cards have been seen, prefer the least-exposed, oldest cards.
    chosen = []
    topics = Counter()
    def topic(card):
        return card.get("category", "intimacy" if card.get("heat", 1) > 1 else "classic")
    for _ in range(max(0, min(size, len(cards)))):
        best = min(range(len(cards)), key=lambda i: (
            exposures[cards[i]["id"]],
            recency.get(cards[i]["id"], 0),
            topics[topic(cards[i])],
        ))
        card = cards.pop(best)
        chosen.append(card)
        topics[topic(card)] += 1
    return chosen

def replacement(mode, deck, current_index, histories, seen_in_room=(), rng=None, *, premium=False, variant="mixed"):
    """Change question without repeating any allocated or previously viewed card."""
    used = {c["id"] for c in deck} | set(seen_in_room)
    active = set(q for h in histories for q in clean_history(h))
    candidates = [c for c in pool(mode, premium=premium, variant=variant) if c["id"] not in used and c["id"] not in active]
    if not candidates:
        candidates = [c for c in pool(mode, premium=premium, variant=variant) if c["id"] not in used]
    return (rng or secrets.SystemRandom()).choice(candidates) if candidates else None

def localize(card, lang):
    return card["languages"].get(valid_lang(lang), card["languages"]["fr"])
