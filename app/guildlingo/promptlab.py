"""Prompt Lab: try several ways of asking the local model, on real-looking guild lines, side by side.

Run via "Prompt Lab.bat" (python -m guildlingo.promptlab [model]). Nothing in WoW is needed.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request

from .glossary import Glossary
from .ollama import OllamaClient

SAMPLES = [
    "nmms wey ya llegue alv",
    "jaja eres bien manca wey, ya repara tu equipo",
    "oye, ¿vienes a la banda hoy en la noche? arrancamos a las 9",
    "vendo ⟦1⟧ barato, mp",
    "ntp ahorita voy, nomás termino la misión",
    "alguien para dg? nos falta healer",
]

PLAIN = ("You translate casual Mexican Spanish World of Warcraft chat into natural, casual English, the way a "
         "gamer would say it. Keep placeholders like ⟦1⟧ exactly. Reply with only the English translation. "
         "If the line is a joke or teasing, end it with [joking] or [teasing].")


def _post(url: str, payload: dict, timeout: float = 60) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def plain_chat(base: str, model: str, system: str, user: str) -> str:
    out = _post(base + "/api/chat", {
        "model": model, "think": False, "stream": False, "keep_alive": "30m",
        "options": {"num_ctx": 4096, "temperature": 0.2},
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    })
    return out["message"]["content"].strip()


def main() -> None:
    model = sys.argv[1] if len(sys.argv) > 1 else "qwen3:8b"
    base = "http://127.0.0.1:11434"
    g = Glossary.load(None)
    client = OllamaClient(base, model, timeout=60)

    def a_current(text):  # exactly what the GuildLingo app sends now (style D, plain answer, cleaned up)
        t = client.translate_incoming(text, "es", g.hints(text, "es"), [], set(), explained=g.substitute(text, "es"))
        return t.english if t else "(no answer)"

    def b_plain_hints(text):  # like your first terminal test: plain text, slang listed
        hints = "; ".join(g.hints(text, "es"))
        return plain_chat(base, model, PLAIN, (f"Slang: {hints}\n" if hints else "") + f"Translate: {text}")

    def c_plain_replaced(text):  # plain text, slang replaced by meaning
        return plain_chat(base, model, PLAIN, f"Translate: {g.substitute(text, 'es')}")

    def d_plain_both(text):  # plain text, slang replaced AND listed
        hints = "; ".join(g.hints(text, "es"))
        return plain_chat(base, model, PLAIN, (f"Slang: {hints}\n" if hints else "")
                          + f"Original: {text}\nSame line with slang explained: {g.substitute(text, 'es')}\nTranslate the original.")

    variants = [("A GuildLingo app (now)", a_current), ("B plain+slang list", b_plain_hints),
                ("C plain+replaced", c_plain_replaced), ("D plain+both", d_plain_both)]
    print(f"Prompt Lab — model {model}. First answer may take a few seconds while the model loads.\n", flush=True)
    totals = {name: 0.0 for name, _ in variants}
    for text in SAMPLES:
        print(f"ES: {text}", flush=True)
        for name, fn in variants:
            t0 = time.monotonic()
            try:
                ans = fn(text)
            except Exception as e:  # keep going: we want the whole table
                ans = f"(error: {e})"
            dt = time.monotonic() - t0
            totals[name] += dt
            print(f"   {name:<26} {dt:4.1f}s  {ans}", flush=True)
        print(flush=True)
    print("Total time per variant: " + ", ".join(f"{n.split()[0]} {s:.1f}s" for n, s in totals.items()))


if __name__ == "__main__":
    main()
