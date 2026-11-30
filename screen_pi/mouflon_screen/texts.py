"""Every word the screen can show, in French (default) and English."""

TEXTS = {
    "fr": {
        "title": "Écran hors ligne",
        "unreachable": "Home Assistant ne répond pas.",
        "unauthorized": "Home Assistant refuse le jeton de cet écran.",
        "missing": "L'image de l'écran est introuvable dans Home Assistant.",
        "unavailable": "Les oiseaux n'ont pas encore publié d'image.",
        "bad_image": "L'image reçue est illisible.",
        "since": "Depuis {time} · nouvel essai automatique",
    },
    "en": {
        "title": "Screen offline",
        "unreachable": "Home Assistant is not answering.",
        "unauthorized": "Home Assistant refuses this screen's token.",
        "missing": "The screen image cannot be found in Home Assistant.",
        "unavailable": "The birds have not published an image yet.",
        "bad_image": "The image received cannot be read.",
        "since": "Since {time} · retrying automatically",
    },
}


def text(language: str, key: str, **values: str) -> str:
    table = TEXTS.get(language, TEXTS["en"])
    return table.get(key, TEXTS["en"][key]).format(**values)
