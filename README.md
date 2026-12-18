# Champtocé-sur-Loire vue du ciel, 1949, 1976 et 1992

Trois orthomosaïques navigables de Champtocé-sur-Loire (Maine-et-Loire, code postal 49123), assemblées à partir de photographies aériennes verticales de l'IGN : le 13 juin 1949, le 14 mai 1976 et l'été 1992 (couleur). On passe de l'une à l'autre, on les compare entre elles ou avec les photographies et le plan actuels de l'IGN, et une visite commentée en 10 étapes raconte ce qui a changé.

**Voir la carte : https://champtoce.vercel.app**

Le projet reprend les bases techniques de [La Ferrière vue du ciel](https://github.com/mamatdunet/laferriere99) (même chaîne de fabrication, même visionneuse). L'idée vient de Matthieu (mamatdunet) ; la réalisation (programmes, calculs, visionneuse, textes) est l'œuvre de Claude, l'assistant d'Anthropic. La démarche est racontée dans **[DEMARCHE.md](DEMARCHE.md)**.

![Les trois assemblages](docs/trois-dates.jpg)

| Date | Mission IGN | Échelle | Clichés | Résolution en ligne |
|---|---|---|---|---|
| 13 juin 1949 | F 1322-1522 (1322-0011) | 1/25 000 | 17 | 50 cm |
| 14 mai 1976 | FR 2793 (1521-0041) | 1/14 500 | 18 | 25 cm |
| 19 mai et 30 juillet 1992 | FD 49, couleur (92SAA1542) | 1/25 000 | 11 | 50 cm |

Zone couverte : 4 × 4 km autour du bourg, de X 406 600 à 410 600 et de Y 6 705 800 à 6 709 800 en Lambert-93 (EPSG:2154), de la carrière de l'ouest à l'usine de l'est, et du nord du bourg à Montjean-sur-Loire.

## Contenu

- `index.html` : la visionneuse (Leaflet en Lambert-93), site statique. Trois boutons choisissent la mission ; un menu la compare à une autre mission, aux photographies actuelles ou au plan IGN, en rideau gauche/droite ou haut/bas, en transparence ou côte à côte. 12 lieux numérotés ont chacun leur notice (lien direct `#lieu-4`). La visite commentée (lien direct `#visite`) se déroule comme un documentaire : la carte se déplace seule, le lieu dont on parle est mis en lumière et l'image ancienne se fond dans la suivante.
- `lieux.js` : les lieux et leurs notices.
- `visite.js` : la visite, une phrase par ligne (`s` texte affiché, `v` texte dit, `im` image montrée, `bat` battements avant/après, `zone` lieux mis en lumière, `vue` cadrage, `lien` pour en savoir plus).
- `audio/` : la voix off. `fabrication/voix.py` la fabrique avec ElevenLabs (modèle `eleven_v3`, voix de Claire Estelle, `6vTyAgAT8PncODBcLjRf`) et écrit `audio/visite-01.mp3`… ainsi que `audio/reperes.js`. `python3 fabrication/voix.py --chanson` chante `fabrication/chanson.txt` dans `audio/chanson.mp3`. Tant que ces fichiers n'existent pas, la visionneuse utilise la synthèse vocale du navigateur.
- `tiles/{année}/{z}/{x}/{y}` : pyramides de tuiles de 2048 px (JPEG, WebP avec transparence au bord). Niveau 0 à 2 m par pixel ; niveau 2 (50 cm) pour 1949 et 1992, niveau 3 (25 cm) pour 1976. `tiles.js` en est l'index.
- `demarche.html`, `sources.html` : fabriquées à partir de `DEMARCHE.md` et `SOURCES.md` par `fabrication/pages.py`.
- `fabrication/` : la chaîne complète, paramétrée par `fabrication/missions.json`.

Aucune étape de construction : le dépôt se déploie tel quel comme site statique.

Photographies : © IGN, [Remonter le temps](https://remonterletemps.ign.fr/), licence ouverte Etalab.
