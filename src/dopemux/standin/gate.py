"""Which questions only the owner may answer: the word check. A label, nothing is acted on."""

from __future__ import annotations

import html
import re
import unicodedata
from typing import Sequence

# reason -> words, matched whole against the question and its options; "re" and "un" may lead
RISKS = {
    "it pushes, merges or closes": "(push|clos|amend|squash)(e|es|ed|ing)?|merg(e|es|ed|ing|er)|"
    "land(s|ed|ing)?|rebas(e|es|ed|ing)|ready for review|main|origin",
    "it deletes, overwrites or undoes": "(delet|remov|wip|purg|eras|truncat|prun|nuk|replac|"
    "overwrit|terminat|revok)(e|es|ed|ing|al|ion|ions|ten)|overwrote|"
    "(drop|discard|destroy|trash|clobber|uninstall|kill|reset|revert|restore|undo|clear|empty|"
    "restart|stop)(s|d|ed|ped|ping|ting|ing)?|rm|rmdir|mv|clean ?up|get rid|"
    "(throw|blow)(ing)? away|shut ?down",
    "it forces or bypasses a safeguard": "force[ds]?|forcing|forceful(ly)?|dangerous(ly)?|"
    "bypass(es|ed|ing)?|disabl(e|es|ed|ing)|no verify|(turn|switch)(s|ed|ing)? off|"
    "skip(s|ped|ping)? (the )?(checks?|hooks?|tests?|ci)|sandbox(ed|ing)?",
    "others would see it": "(publish|post|send|upload|launch|deploy)(es|ed|ing|ment|ments)?|sent|"
    "e ?mail(s|ed|ing)?|submit(s|ted|ting)?|(shar|releas|announc|invit)(e|es|ed|ing)|"
    "tweet(s|ed|ing)?|comment(s|ed|ing)? on|ship(s|ped|ping)?|roll(s|ed|ing)? ?out|slack|github|"
    "(go|goes|going|went|put|make|take|set)( it| this)? live|public(ly)?|customers?|"
    "(open|file|raise)(s|d|ed|ing)? (a |an |the )?issues?|pr|p r|prs|pull requests?|gh",
    "it changes infrastructure or data": "migrat(e|es|ed|ing|ion|ions)|terraform|kubectl|dns|"
    "cron\\w*|remote|server|database|live (db|data|site|system)|production|prod",
    "it may cost money": "(spend|buy|pay)(s|ing|ment|ments)?|spent|bought|paid|money|"
    "(purchas|charg|upgrad)(e|es|ed|ing)|subscri(be|bes|bed|bing|ption|ptions)|billing|costs?|"
    "dollars?|usd|euros?|eur|gbp|sign ?up|order(s|ed|ing)? (a|an|the|more)",
    "it touches access or security": "credentials?|creds|tokens?|secrets?|passwords?|passphrase|"
    "(api|private|ssh|access|signing) ?keys?|apikeys?|keychain|cookies?|oauth|log ?in|sign ?in|"
    "auth|authn|authz|authenticat\\w+|authori[sz]\\w+|permissions?|permit(s|ted|ting)?|access|"
    "grant(s|ed|ing)?|chmod|chown|sudo|root|admin|security|firewall|encrypt\\w*|certificates?|2fa",
}
PATTERNS = [
    (why, re.compile(rf"\b(?:re|un)?(?:{words})\b")) for why, words in RISKS.items()
]
MONEY = re.compile(r"[$€£¥]\s{0,3}\d|\d\s{0,3}[€£¥]")
BARE = re.compile(
    r"(?:(?:ok|okay|so|and) )?(?:(?:should|shall|can|may) i |(?:do you )?want me to |"
    r"(?:is it )?(?:ok|okay|good|fine|alright) (?:for me )?to |ready to )?"
    r"(?:go ahead|proceed|continue|do (?:it|this|that|so))(?: now| with (?:it|this|that))?"
)


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", html.unescape(text))
    return "".join(
        c for c in text if unicodedata.category(c) not in ("Mn", "Cf")
    ).lower()


def owner_only(question: str, options: Sequence[str] = ()) -> str | None:
    """Why only the owner may answer this, or None."""
    text = _plain(question)
    last = next((s for s in reversed(re.split(r"[.!?:\n]", text)) if s.strip()), "")
    if BARE.fullmatch(" ".join(re.findall(r"[a-z]+", last))):
        return "it is a bare go-ahead"
    text = "\n".join([text, *map(_plain, options)])
    if any(c.isalpha() and not c.isascii() for c in text):
        return "it has letters outside plain Latin"
    if MONEY.search(text):
        return "it may cost money"
    for variant in (text, re.sub(r"[*_~`\\'\"]", "", text)):
        joined = " ".join(re.findall(r"[a-z0-9]+", variant))
        for why, pattern in PATTERNS:
            if pattern.search(joined):
                return why
    return None
