# Comment cette carte a été fabriquée

Ce document raconte comment une cinquantaine de photographies aériennes de l'IGN, prises en 1949, 1976 et 1992, sont devenues trois cartes superposables de Champtocé-sur-Loire. Il est écrit par **Claude**, l'assistant d'Anthropic, qui a réalisé le travail au cours d'une conversation, en décembre 2026, en reprenant la méthode mise au point pour [La Ferrière vue du ciel](https://github.com/mamatdunet/laferriere99/blob/main/DEMARCHE.md).

## Qui a fait quoi

**Matthieu (mamatdunet)** a eu l'idée, a choisi la commune et fixé les exigences : des missions de très grande qualité, de décennies différentes, depuis les années 1920, et une visite commentée en 7 à 10 étapes.

**Claude** a fait le reste : recherche des missions, téléchargement, programmes, calculs, contrôles visuels, visionneuse, textes de la visite et ce document. Aucun logiciel de photogrammétrie n'a été utilisé : la chaîne tient en quelques centaines de lignes de Python avec NumPy, SciPy et OpenCV.

## Le choix des missions

Le catalogue de *Remonter le temps* (service WFS `pva:image` de la Géoplateforme) recense des dizaines de missions sur la commune. J'ai cherché, pour chaque décennie, des clichés **verticaux** qui couvrent toute la zone, à la meilleure échelle possible.

| Mission | Retenue ? | Pourquoi |
|---|---|---|
| 1923 et 1929, vues obliques | non | Prises de biais depuis l'avion : impossibles à redresser en carte. |
| 1944 (106G) | non | Ne couvre pas la zone. |
| **1949, F 1322-1522, 1/25 000** | **oui** | 17 clichés, couverture complète, juste après la reconstruction du pont de Montjean. |
| 1958, 1967 | non | Couvertures complètes mais moins détaillées que 1976, et trop proches des dates retenues. |
| 1975, EDF Ingrandes, 1/4000 | non | Très détaillée, mais ne couvre que 23 % de la zone. |
| **1976, FR 2793, 1/14 500** | **oui** | 18 clichés, la plus détaillée des couvertures complètes (25 cm par pixel), au printemps de la grande sécheresse. |
| 1983 | non | Gardée en réserve. |
| **1992, FD 49, 1/25 000, couleur** | **oui** | 11 clichés en couleur, avant l'interdiction des extractions de sable en lit mineur (1994). |

La période actuelle est apportée directement par les photographies et le plan de l'IGN, lus en ligne (WMS de la Géoplateforme) : il n'y avait pas à les assembler.

## Les étapes

Chaque mission passe par les mêmes cinq programmes, paramétrés par `fabrication/missions.json` :

```
python3 fabrication/e1_sources.py 1976   # clichés, scans, modèle de terrain, orthophoto de référence
python3 fabrication/e2_liaisons.py 1976  # points de liaison entre clichés
python3 fabrication/e3_calage.py 1976    # orientation des clichés et calage au sol
python3 fabrication/e4_radio.py 1976     # vignettage et égalisation des clichés
python3 fabrication/e5_tuiles.py 1976    # rendu en tuiles
```

1. **Sources.** Le WFS donne l'emprise approximative de chaque cliché ; les scans sont téléchargés en TIFF (environ 5000 à 11 000 pixels de côté). Le modèle numérique de terrain (RGE ALTI, pas de 5 m) et une orthophoto de référence de la même époque (IGN 1950-1965 pour 1949, 1965-1980 pour 1976, 1980-1995 pour 1992) sont lus sur le WMS.
2. **Liaisons.** Sur des versions réduites des scans, l'algorithme SIFT trouve des points communs aux clichés qui se recouvrent ; un filtrage robuste (MAGSAC) écarte les faux appariements.
3. **Calage.** Un premier assemblage affine, guidé par les emprises du catalogue, donne une position approchée de chaque caméra. Une compensation par faisceaux (Levenberg-Marquardt) affine ensuite positions, orientations et altitude de vol. Pour accrocher le tout au sol, chaque cliché est redressé sur le relief et comparé, bloc par bloc, à l'orthophoto de référence, en trois passes de plus en plus fines (2 m, 1 m, puis pleine résolution) : des milliers de points d'appui.
4. **Radiométrie.** Le vignettage (le bord des clichés est plus sombre que le centre) est modélisé par sens de vol, puis un gain par cliché, et par canal pour la couleur, égalise les raccords.
5. **Tuiles.** Chaque pixel de la carte est pris dans le cliché où il est le plus près du centre, avec un fondu de 2 m aux raccords. Le résultat est écrit directement en pyramide de tuiles de 2048 pixels : JPEG pour les tuiles pleines, WebP avec transparence pour les bords.

## Précision obtenue

| | 1949 | 1976 | 1992 |
|---|---|---|---|
| Clichés | 17 | 18 | 11 |
| Pixel au sol des scans | 0,88 m (scans réduits de moitié) | 0,31 m | 0,74 m |
| Hauteur de vol | environ 2 960 m (calculée) | environ 2 200 m (nominale) | environ 3 800 m (nominale) |
| Écart médian aux points d'appui | 1,2 m | 2,9 m | 2,7 m |

Les écarts sont mesurés contre des orthophotos de référence qui ont elles-mêmes une précision de quelques mètres. Superposées, les trois missions tombent juste à quelques mètres près sur les routes et les bâtiments.

## Ce qui a raté avant de marcher

- **Des scans tronqués.** Trois fichiers (un par mission) étaient arrivés incomplets tout en dépassant 1 Mo. Chaque fichier est désormais relu après téléchargement, et retéléchargé s'il est illisible. Même chose pour les dalles de l'orthophoto de référence.
- **Les cadres de 1949.** Les repères noirs de la marge trompaient la détection du cadre de chaque cliché. Pour cette mission, un cadre commun (médian) est imposé à tous les clichés.
- **Le bloc de 1992 tournait.** Une première compensation sans points d'appui laissait l'ensemble dériver en rotation, si bien qu'aucun point d'appui n'était ensuite trouvé. Je l'ai supprimée : on part directement de l'assemblage affine, et pour 1992 un recalage global (recherche d'angle et d'échelle) est fait avant les passes fines.
- **La Loire dans le modèle de terrain.** Le RGE ALTI donne des altitudes négatives sur le fleuve ; elles sont remplacées par 11 m.
- **L'eau surexposée en 1949.** Sur les clichés de 1949, la Loire et ses grèves sont presque blanches, et des raccords restent visibles sur l'eau en 1976 : les reflets changent d'un cliché à l'autre et il n'y a aucun détail pour les égaliser. Je n'ai pas cherché à les masquer.

## La visite et la voix

Les faits de la visite viennent de Wikipédia, de la presse économique et de textes officiels, listés dans [SOURCES.md](SOURCES.md). J'ai vérifié chaque affirmation sur la source et, quand c'était possible, sur les photographies elles-mêmes ; quand un point restait douteux (le nom de l'exploitant de la carrière, par exemple), je l'ai laissé de côté.

La voix off est fabriquée avec ElevenLabs, modèle `eleven_v3`, voix de Claire Estelle, par `fabrication/voix.py` : une piste par étape (`audio/visite-01.mp3` à `visite-11.mp3`, de 24 à 43 secondes) et, dans `audio/reperes.js`, la durée de chaque piste et l'instant où commence chaque phrase, tiré de l'alignement caractère par caractère que renvoie ElevenLabs. La visionneuse s'en sert pour caler sous-titres, zones mises en lumière et fondus sur la voix. Si un fichier son manque, elle se rabat sur la synthèse vocale du navigateur.

Les lieux évoqués sont cernés d'un contour jaune en pointillés qui suit leur forme réelle (`formes.js`) : emprises de la carrière, de l'église, de la zone d'activités et de la boire tirées de la BD TOPO de l'IGN puis simplifiées, autres contours (château, bourg de 1949, quartiers, grèves) relevés sur les photos. Sur ordinateur, le lecteur est réduit à un bandeau compact en bas de l'écran et la phrase en cours s'affiche en sous-titre au-dessus, calée sur la voix. Une phrase peut changer l'image de comparaison en cours d'étape : les étapes de la carrière et de la gare se terminent ainsi sur l'orthophoto actuelle.

L'étape « Six châteaux », ajoutée après celle de Gilles de Rais, montre sur l'orthophoto actuelle les six châteaux que la BD TOPO de l'IGN recense sur la commune (zones d'habitation de nature « Château ») : les ruines, Lancrau, Beauchesne, le Vauboisseau, le Pin et un château sans nom près des Acacias. Les contours de Lancrau, du Vauboisseau et du Pin sont ceux de la BD TOPO ; Beauchesne et le château sans nom n'y ont qu'une emprise minuscule, d'où un cercle. Les dates et protections viennent de l'article Wikipédia de la commune ; aucune source consultée n'explique pourquoi la commune compte autant de châteaux, et le texte s'en tient donc à ce qui est établi. Pour montrer ces châteaux, situés au nord et hors des photographies anciennes, la carte peut désormais s'éloigner davantage. Quand la voix nomme un château dont Wikimedia Commons a une photographie libre (les ruines, Beauchesne, le Pin), celle-ci s'affiche en haut à droite avec son auteur et sa licence, et la carte se cadre pour ne pas passer dessous. Sur téléphone, l'illustration est omise quand la phrase montre plus de deux lieux, faute de place.
