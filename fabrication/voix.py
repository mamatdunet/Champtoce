#!/usr/bin/env python3
"""Fabrique la voix off de la visite commentée avec ElevenLabs.

Lit les phrases de visite.js (champ v s'il existe, sinon s) et écrit, pour chaque
étape, audio/visite-01.mp3, audio/visite-02.mp3, etc., ainsi que audio/reperes.js :
la durée de chaque piste et l'instant où commence chaque phrase. La visionneuse
s'en sert pour les sous-titres, les zones mises en lumière et les fondus.

Voix par défaut : Claire Estelle (6vTyAgAT8PncODBcLjRf), modèle eleven_v3.

    export ELEVENLABS_API_KEY=...        # clé du compte ElevenLabs (inutile si un proxy l'ajoute aux requêtes)
    python3 fabrication/voix.py --voix   # liste les voix du compte
    python3 fabrication/voix.py          # fabrique toutes les étapes avec la voix par défaut
    python3 fabrication/voix.py ID 3 7   # refait seulement les étapes 3 et 7, avec la voix ID
    python3 fabrication/voix.py --chanson  # chante fabrication/chanson.txt dans audio/chanson.mp3

Aucune dépendance hors de la bibliothèque standard.
"""
import base64, json, os, sys, urllib.request

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = "https://api.elevenlabs.io/v1"
MODELE = "eleven_v3"
VOIX = "6vTyAgAT8PncODBcLjRf"  # Claire Estelle
# eleven_v3 n'accepte que trois valeurs de stabilité : 0 (créatif), 0,5 (naturel), 1 (stable)
REGLAGES = {"stability": 0.5, "similarity_boost": 0.75, "use_speaker_boost": True}
REPERES = os.path.join(RACINE, "audio", "reperes.js")


def etapes():
    """Pour chaque étape, la liste des phrases à dire."""
    js = open(os.path.join(RACINE, "visite.js"), encoding="utf-8").read()
    js = js[js.index("window.VISITE=") + len("window.VISITE="):js.rindex("];") + 1]
    return [[p.get("v") or p["s"] for p in e["seq"]] for e in json.loads(js)]


def appel(chemin, cle, corps=None):
    req = urllib.request.Request(API + chemin, headers={"xi-api-key": cle, "Content-Type": "application/json"},
                                 data=json.dumps(corps).encode() if corps else None)
    with urllib.request.urlopen(req, timeout=180) as r:
        return r.read()


def main():
    # sans clé dans l'environnement, une valeur factice : le proxy réseau de l'environnement y substitue la vraie
    cle = os.environ.get("ELEVENLABS_API_KEY") or "cle-fournie-par-le-proxy"
    args = sys.argv[1:]
    if args[:1] == ["--voix"]:
        for v in json.loads(appel("/voices", cle))["voices"]:
            print(v["voice_id"], v["name"], v.get("labels", {}))
        return
    if args[:1] == ["--chanson"]:
        return chanson(cle, args[1] if len(args) > 1 else VOIX)
    if args and not args[0].isdigit():
        voix, args = args[0], args[1:]
    else:
        voix = VOIX
    choix = [int(n) for n in args]
    tous = etapes()
    os.makedirs(os.path.join(RACINE, "audio"), exist_ok=True)
    reperes = [None] * len(tous)
    if os.path.exists(REPERES):
        anciens = json.loads(open(REPERES, encoding="utf-8").read().split("=", 1)[1].rstrip(";\n"))
        reperes = (anciens + reperes)[:len(tous)]
    for i, phrases in enumerate(tous, 1):
        if choix and i not in choix:
            continue
        texte = " ".join(phrases)
        corps = {"text": texte, "model_id": MODELE, "voice_settings": REGLAGES}
        rep = json.loads(appel("/text-to-speech/%s/with-timestamps?output_format=mp3_44100_128" % voix, cle, corps))
        mp3 = base64.b64decode(rep["audio_base64"])
        nom = os.path.join(RACINE, "audio", "visite-%02d.mp3" % i)
        open(nom, "wb").write(mp3)
        # début de chaque phrase : l'instant de son premier caractère dans l'alignement rendu par ElevenLabs
        al = rep["alignment"]
        debuts, fins = al["character_start_times_seconds"], al["character_end_times_seconds"]
        if len(debuts) != len(texte):
            sys.exit("étape %d : l'alignement ne correspond pas au texte (%d caractères contre %d)" % (i, len(debuts), len(texte)))
        t, pos = [], 0
        for p in phrases:
            t.append(round(debuts[pos], 2))
            pos += len(p) + 1
        t[0] = 0
        reperes[i - 1] = {"d": round(fins[-1], 2), "t": t}
        print("%s  %d caractères  %d ko  %.1f s  %d phrases" % (os.path.relpath(nom, RACINE), len(texte), len(mp3) // 1024, fins[-1], len(t)))
    open(REPERES, "w", encoding="utf-8").write("window.REPERES=" + json.dumps(reperes, separators=(",", ":")) + ";\n")


def chanson(cle, voix):
    """Une courte chanson : eleven_v3 chante les passages marqués [sings] dans fabrication/chanson.txt."""
    texte = open(os.path.join(RACINE, "fabrication", "chanson.txt"), encoding="utf-8").read()
    texte = "\n".join(l for l in texte.splitlines() if l.strip() and not l.startswith("#"))
    corps = {"text": texte, "model_id": MODELE, "voice_settings": dict(REGLAGES, stability=0.0)}
    mp3 = appel("/text-to-speech/%s?output_format=mp3_44100_128" % voix, cle, corps)
    nom = os.path.join(RACINE, "audio", "chanson.mp3")
    open(nom, "wb").write(mp3)
    print("%s  %d ko" % (os.path.relpath(nom, RACINE), len(mp3) // 1024))


if __name__ == "__main__":
    main()
