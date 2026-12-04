"""Fast offline guess of a chat line's language, before anything goes to the model.

Deliberately conservative: when unsure it returns None and the line is left alone.
The model double-checks the language of everything it is sent.
"""
from __future__ import annotations

import re

from .textclean import visible_text

LAUGH_ONLY = re.compile(
    r"(?:\s*(?:j[aeis]j[aeijs]*|jsjs+|k{3,}|x+d+|xd+|h[ae]h[ae]+|a?haha+|ahah+|mdr|ptdr|lol+|lmao|х{3,}|ㅋ{2,}|ㅎ{2,}|哈{2,}|w{3,}|rs(?:rs)+)[!.?]*)+\s*",
    re.IGNORECASE,
)

_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)
_BRACKETED = re.compile(r"\[[^\]]*\]")

WORDS: dict[str, set[str]] = {
    "en": set("""the and you are is it to of in for with on my me we be have this that what wtb wts lf lfm lfg lfw
        any anyone can will tip your guild looking need help new raid dungeon run selling buying please thanks
        thank from just got want who where when how why not but they he she was were im i'm dont don't its it's
        there here more info message mats matts enchanter port group join some all good one also very like
        know yes no welcome come our pst whisper boost price cheap""".split()),
    "es": set("""que de el la los las en y por para con una uno un es esta este eso esa hay pero como mas más muy
        bien ya si sí yo tu tú mi te se me lo le nos vamos voy vas vienes vengo quiero puedo tengo tienes hoy
        noche mañana ahorita tantito oye wey we güey nmms nmames alv ntp ps pues neta chido chale órale orale
        simón simon nel mames pedo cabron cabrón morro carnal compa jalo jalar rifa xq pq porq tqm alguien
        quien quién donde dónde cuando cuándo qué cuál gracias hola buenas buenos dias días vale bueno nada
        todo todos ahora aqui aquí allá alla vendo compro busco grupo mazmorra banda hermano amigo jaja
        esto estos estas barato barata caro cara oro plata cobre eres soy somos son tus mis su sus algo nadie
        equipo repara reparar ayuda ayudame ayúdame vamonos vámonos listo lista ahí ahi oigan pa
        al del no sí también tambien todavía todavia aún aun casi siempre nunca otra otro vez veces luego
        después despues antes mientras porque pero aunque entonces cuánto cuanto cuánta cuesta cuestan vale
        tiene tienen tengo tenemos hay había habia estoy estás estas está estamos están estan era fue fui
        hago hace hacer haz hagan hagas hice voy va van vamos ir vengo viene vienen ven vente trae traer traigo
        llego llegué llegue llegar llegó llego volando vuelo esperen espera esperar espérame esperame dame
        dime oye oigan mira miren puedes puede pueden quieres quiere sabes sabe sé creo dije dijo
        murió murio muere muero morí mori ayúdenme ayudenme gracias perdón perdon lo siento claro obvio
        izquierda derecha arriba abajo adentro afuera cerca lejos misión mision encantamiento poción pocion
        pociones arma armadura escudo jefe jefes nivel subir subo mundo ciudad casa noche día dia tarde
        mañana bueno buena mal malo mala mejor peor nuevo nueva viejo todos todas nadie alguien nomás nomas
        conecto conectar dormir comer jugar juego juegas juegan ahorita orita ándale andale órale orale
        oro cuánto qué cómo como cuál cual quién quien dónde donde cuándo""".split()),
    "pt": set("""que de o a os as em e por para com um uma é está esse essa isso mas como mais muito bem já sim
        eu você voce vc tu meu minha te se me nos vamos vou vem quero posso tenho hoje noite amanhã amanha
        vlw valeu blz beleza mano bora tmj kkk obrigado obrigada oi alguém alguem quem onde quando qual nada
        tudo agora aqui vendo compro procuro grupo masmorra fazer depois não nao""".split()),
    "de": set("""der die das und ist ich du er sie es wir ihr nicht ein eine einen mit für fur auf ist sind bin
        bist kann können konnen jemand mir mich dir dich bitte danke hallo hier heute neu suche verkaufe kaufe
        gruppe raid inst noch schon auch aber oder wie was wer wo wann warum kp gn8 bb ja nein helfen""".split()),
    "fr": set("""le la les un une des et est je tu il elle nous vous ils on pas ne que qui quoi pour avec dans
        sur mais ou où donc car bonjour salut merci stp svp quelqu quelqu'un donjon raid groupe cherche vends
        achète achete moi toi ce cette ça ca mdr ptdr jsp oui non faire aujourd hui ce soir""".split()),
    "it": set("""il lo la gli le un una e è che di da per con non sono sei siamo io tu lui lei noi voi ciao
        grazie qualcuno cerco vendo compro gruppo oggi stasera dove quando perché perche come anche""".split()),
    "pl": set("""i w z na do nie się sie jest to ten ta jak co kto ktoś ktos mam masz jestem cześć czesc dzięki
        dzieki szukam sprzedam kupię kupie grupa dzisiaj tak nie""".split()),
    "tr": set("""ve bir bu da de ne için icin ile ben sen o biz siz var yok mi mı mu mü merhaba selam teşekkür
        tesekkur arıyorum ariyorum satılık satilik grup bugün bugun""".split()),
}
def _add_glossary_terms() -> None:
    """Slang in the default glossary (wey, mp, vlw, mdr...) also counts as evidence for its language."""
    import json
    from pathlib import Path
    try:
        data = json.loads((Path(__file__).parent / "data" / "default_glossary.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    for lang, terms in data.items():
        if lang in WORDS:
            WORDS[lang] |= {t.lower() for t in terms if len(t) >= 2 and t.lower() not in WORDS["en"]}


_add_glossary_terms()

NEUTRAL = set("""boss pull tank tanque healer heal heals dps quest main alt invite inv focus raid dungeon loot buff
    mana pvp pve lol ok gg brb afk mob mobs add adds aggro wipe ress res rez lf lfg lfm wts wtb pst""".split())

LETTERS = {"es": "ñ¿¡áéíóú", "pt": "ãõ", "de": "ßäöü", "fr": "œêèàùû", "pl": "ąęłńśźż", "tr": "ğış"}


def _script(text: str) -> str | None:
    if re.search(r"[Ѐ-ӿ]", text):
        return "ru"
    if re.search(r"[가-힯ᄀ-ᇿ]", text):
        return "ko"
    if re.search(r"[一-鿿]", text):
        return "zh"
    return None


def guess(text: str) -> str | None:
    visible = _BRACKETED.sub(" ", visible_text(text))
    by_script = _script(visible)
    if by_script:
        return by_script
    words = [w.lower() for w in _WORD.findall(visible) if w.lower() not in NEUTRAL]
    if len(words) < 2:
        return None
    lowered = visible.lower()
    scores = {}
    for lang, vocab in WORDS.items():
        score = sum(1 for w in words if w in vocab)
        score += 2 * sum(lowered.count(ch) for ch in LETTERS.get(lang, ""))
        scores[lang] = score
    best = max(scores.values())
    if best < 2:
        return None
    leaders = [lang for lang, s in scores.items() if s == best]
    if len(leaders) == 1:
        return leaders[0]
    # a tie: letters only one language uses (ñ, ¿, accents...) break it; otherwise English wins or no call
    with_letters = [l for l in leaders if l != "en" and any(ch in lowered for ch in LETTERS.get(l, ""))]
    if len(with_letters) == 1:
        return with_letters[0]
    return "en" if "en" in leaders else None
