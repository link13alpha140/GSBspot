"""
Cluespot — Semantic warmth ("hot & cold") secret-word game (Cémantix / Contexto style).
40 rich secret words, each with weighted semantic rings (brûlant / très chaud / chaud / tiède / frais),
plus stem/category similarity fallback so ANY word guessed gets realistic warmth feedback!
"""
from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass

from data.borders import normalize_text


@dataclass(frozen=True)
class ClueWord:
    id: int
    secret: str
    category: str
    hints: list[str]
    # tier -> list of normalized French/English words
    ring_90: list[str]   # Brûlant (86..97°)
    ring_72: list[str]   # Très chaud (68..85°)
    ring_52: list[str]   # Chaud (48..67°)
    ring_32: list[str]   # Tiède (28..47°)


RAW_CLUE_WORLDS: list[tuple[str, str, list[str], list[str], list[str], list[str], list[str]]] = [
    (
        "VOLCAN", "Nature",
        ["C'est un relief géologique puissant.", "On le trouve souvent sur la ceinture de feu du Pacifique.", "Il entre parfois en éruption avec de la lave."],
        ["lave", "magma", "eruption", "cratere", "vesuve", "etna", "pompei", "basalte", "fumerolle"],
        ["montagne", "feu", "cendre", "roche", "tremblement", "seisme", "islande", "hawai", "chaleur", "fusion", "sommet", "fumee"],
        ["terre", "geologie", "ile", "pierre", "explosion", "brulant", "flamme", "rouge", "orange", "nature", "danger", "tectonique"],
        ["paysage", "colline", "falaise", "desert", "mer", "ocean", "ciel", "nuage", "vent", "hiver", "carte", "monde"],
    ),
    (
        "CINEMA", "Culture",
        ["Un art apparu à la fin du XIXe siècle.", "On s'y installe dans le noir face à un grand écran.", "Pop-corn, réalisateur et Oscars y sont liés."],
        ["film", "ecran", "salle", "realisateur", "acteur", "actrice", "oscar", "hollywood", "scenario", "camera", "projecteur"],
        ["popcorn", "ticket", "billet", "bande", "annonce", "theatre", "serie", "netflix", "cannes", "festival", "affiche", "casting", "tournage"],
        ["musique", "art", "spectacle", "image", "son", "histoire", "comedie", "drame", "action", "horreur", "fauteuil", "noir", "culture"],
        ["tele", "television", "livre", "roman", "photo", "video", "youtube", "loisir", "sortie", "ami", "soiree", "ville"],
    ),
    (
        "FOOTBALL", "Sport",
        ["Le sport collectif le plus pratiqué au monde.", "On y joue à onze contre onze sur une pelouse.", "But, gardien, penalty et Coupe du monde."],
        ["ballon", "but", "gardien", "penalty", "stade", "arbitre", "pelouse", "buteur", "coupe", "fifa", "ligue", "match", "corner"],
        ["equipe", "joueur", "entraineur", "maillot", "crampon", "carton", "rouge", "jaune", "passe", "tir", "dribble", "hors", "jeu", "foot", "psg", "real", "barca", "messi", "ronaldo", "mbappe"],
        ["sport", "terrain", "victoire", "defaite", "score", "champion", "supporter", "tribune", "finale", "rugby", "basket", "tennis", "courir"],
        ["balle", "filet", "herbe", "sifflet", "chrono", "minute", "pays", "france", "bresil", "argentine", "jeu", "loisir"],
    ),
    (
        "PIZZA", "Cuisine",
        ["Un plat mondialement célèbre originaire d'Italie.", "Elle est ronde, cuite au four et garnie.", "Tomate, mozzarella et basilic forment sa base classique."],
        ["mozzarella", "margherita", "pepperoni", "calzone", "pizzeria", "pate", "naples", "four", "part", "tranche"],
        ["fromage", "tomate", "italie", "italien", "basilic", "olive", "jambon", "champignon", "origan", "pates", "lasagne", "burger", "kebab"],
        ["cuisine", "repas", "manger", "restaurant", "livraison", "chaud", "croustillant", "sauce", "pain", "farine", "diner", "soiree", "tacos", "sushi"],
        ["nourriture", "faim", "boisson", "soda", "table", "assiette", "couteau", "recette", "chef", "sel", "huile", "gout"],
    ),
    (
        "ESPACE", "Science",
        ["Un milieu immense et presque totalement vide.", "Au-delà de l'atmosphère terrestre.", "Planètes, galaxies, fusées et astronautes."],
        ["univers", "galaxie", "planete", "etoile", "astronaute", "fusee", "nasa", "orbite", "cosmos", "nebuleuse", "gravite"],
        ["lune", "soleil", "mars", "terre", "saturne", "jupiter", "comete", "asteroide", "satellite", "station", "iss", "trou", "noir", "telescope"],
        ["ciel", "nuit", "infini", "vide", "science", "physique", "lumiere", "vitesse", "voyage", "vaisseau", "alien", "extraterrestre", "systeme", "solaire"],
        ["air", "atmosphere", "nuage", "bleu", "sombre", "loin", "distance", "temps", "futur", "avion", "vol", "decouverte"],
    ),
    (
        "MUSIQUE", "Culture",
        ["Un art qui s'apprécie avant tout avec les oreilles.", "Mélodie, rythme et harmonie la composent.", "Concerts, instruments, albums et playlists."],
        ["chanson", "melodie", "rythme", "concert", "album", "chanteur", "chanteuse", "instrument", "note", "partition", "orchestre"],
        ["guitare", "piano", "batterie", "violon", "micro", "voix", "rap", "rock", "pop", "jazz", "electro", "classique", "spotify", "casque", "ecouteur"],
        ["son", "audio", "radio", "danse", "scene", "festival", "artiste", "groupe", "studio", "disque", "vinyle", "clip", "tempo", "refrain"],
        ["art", "oreille", "bruit", "silence", "voiture", "soiree", "fete", "culture", "film", "cinema", "emotion", "plaisir"],
    ),
    (
        "PIRATE", "Histoire",
        ["Un personnage légendaire des mers et océans.", "Drapeau noir, sabre et chasse au trésor.", "Jack Sparrow en est la version cinéma la plus célèbre."],
        ["corsaire", "bateau", "navire", "tresor", "caraibes", "drapeau", "crane", "perroquet", "sabre", "galion", "boucanier"],
        ["mer", "ocean", "ile", "carte", "coffre", "or", "pieces", "capitaine", "equipage", "canon", "voile", "crochet", "bandeau", "jambe", "bois"],
        ["aventure", "voyage", "combat", "voleur", "bandit", "marin", "port", "plage", "sable", "vague", "tempete", "legende", "film", "manga", "luffy"],
        ["eau", "bleu", "boussole", "corde", "pistolet", "histoire", "ancien", "roi", "guerre", "danger", "secret", "jeu"],
    ),
    (
        "ORDINATEUR", "Tech",
        ["Un outil indispensable au travail, au lycée et pour jouer.", "Écran, clavier, souris et processeur.", "Portable ou fixe, il fait tourner des logiciels."],
        ["clavier", "souris", "ecran", "processeur", "pc", "portable", "windows", "mac", "linux", "logiciel", "disque", "ram", "carte", "graphique"],
        ["internet", "code", "programme", "fichier", "bureau", "gaming", "jeu", "wifi", "usb", "cable", "batterie", "memoire", "bug", "serveur", "web"],
        ["technologie", "electronique", "numerique", "telephone", "smartphone", "tablette", "console", "site", "application", "travail", "etude", "ia", "robot"],
        ["machine", "electricite", "puce", "reseau", "donnee", "clic", "touche", "image", "video", "son", "maison", "ecole"],
    ),
    (
        "CHOCOLAT", "Cuisine",
        ["Une gourmandise adorée dans le monde entier.", "Fabriqué à partir de fèves tropicales torréfiées.", "Noir, au lait ou blanc, en tablette ou en mousse."],
        ["cacao", "tablette", "praline", "truffe", "ganache", "noisette", "nutella", "fondant", "mousse", "carre"],
        ["sucre", "gateau", "dessert", "patisserie", "biscuit", "cookie", "crepe", "glace", "bonbon", "lait", "noir", "blanc", "chaud", "paques"],
        ["gourmand", "doux", "sucre", "cuisine", "manger", "gouter", "cafe", "vanille", "caramel", "fraise", "creme", "beurre", "boulangerie"],
        ["aliment", "boisson", "fete", "noel", "cadeau", "boite", "plaisir", "brun", "marron", "chaud", "froid", "recette"],
    ),
    (
        "DRAGON", "Imaginaire",
        ["Une créature mythique présente en Europe comme en Asie.", "Ailes géantes, écailles et souffle ardent.", "On le croise dans les contes, la fantasy et les mangas."],
        ["ecaille", "feu", "flamme", "aile", "cracher", "wyverne", "smaug", "chevalier", "antre", "mythique"],
        ["monstre", "creature", "legende", "mythe", "fantasy", "magie", "sorcier", "chateau", "princesse", "epee", "tresor", "reptile", "serpent", "lezard"],
        ["vol", "ciel", "griffe", "queue", "geante", "puissant", "danger", "chine", "japon", "manga", "anime", "film", "jeu", "dinosaure"],
        ["animal", "bete", "histoire", "conte", "livre", "heros", "combat", "or", "montagne", "grotte", "rouge", "vert"],
    ),
    (
        "OCEAN", "Nature",
        ["Il couvre plus de 70 % de la surface de la Terre.", "Eau salée, marées, courants et abysses.", "Pacifique, Atlantique et Indien en sont les plus grands."],
        ["mer", "atlantique", "pacifique", "indien", "vague", "maree", "abysse", "courant", "recif", "corail", "profondeur"],
        ["eau", "sel", "salee", "plage", "sable", "ile", "bateau", "navire", "baleine", "requin", "dauphin", "poisson", "pieuvre", "plongee", "surf"],
        ["bleu", "horizon", "cote", "port", "phare", "vent", "tempete", "nature", "planete", "terre", "continent", "climat", "glacier"],
        ["lac", "riviere", "fleuve", "pluie", "nuage", "ete", "vacances", "soleil", "nager", "voyage", "monde", "carte"],
    ),
    (
        "MANGA", "Culture",
        ["Une bande dessinée venue du Japon.", "Souvent publiée en noir et blanc, puis adaptée en anime.", "Shonen, seinen, One Piece, Naruto ou Dragon Ball."],
        ["anime", "japon", "shonen", "seinen", "shojo", "otaku", "mangaka", "tome", "chapitre", "scan", "naruto", "luffy", "goku"],
        ["bd", "bande", "dessinee", "dessin", "case", "bulle", "heros", "combat", "tokyo", "japonais", "episode", "saison", "studio", "ghibli", "cosplay"],
        ["livre", "lecture", "histoire", "aventure", "action", "fantasy", "ecran", "serie", "film", "cinema", "culture", "art", "encre", "noir", "blanc"],
        ["papier", "page", "librairie", "collection", "fan", "jeu", "video", "musique", "personnage", "dessiner", "crayon", "ecole"],
    ),
    (
        "VAMPIRE", "Imaginaire",
        ["Une créature de la nuit issue du folklore d'Europe de l'Est.", "Il craint l'ail, les pieux et la lumière du soleil.", "Dracula est son représentant le plus célèbre."],
        ["dracula", "sang", "croc", "morsure", "chauve", "souris", "ail", "pieu", "cercueil", "transylvanie", "immortel"],
        ["nuit", "lune", "chateau", "sombre", "horreur", "monstre", "fantome", "loup", "garou", "zombie", "halloween", "cape", "pale", "soleil"],
        ["peur", "effrayant", "film", "roman", "legende", "mythe", "mort", "vivant", "tombe", "cimetiere", "rouge", "noir", "ombre"],
        ["histoire", "conte", "magie", "sorciere", "malediction", "secret", "ancien", "europe", "roumanie", "danger", "nuit", "soiree"],
    ),
    (
        "CAFE", "Cuisine",
        ["Une boisson chaude qui réveille des millions de gens chaque matin.", "Expresso, cappuccino ou allongé.", "Venu de grains torréfiés riches en caféine."],
        ["expresso", "espresso", "cappuccino", "latte", "cafeine", "tasse", "barista", "grain", "torrefie", "arabica", "robusta", "filtre", "dosette"],
        ["boisson", "chaud", "matin", "reveil", "the", "chocolat", "lait", "sucre", "croissant", "bistrot", "terrasse", "machine", "cafetiere", "amer"],
        ["energie", "fatigue", "pause", "travail", "bureau", "restaurant", "bar", "serveur", "odeur", "arome", "noir", "brun", "bresil", "colombie"],
        ["eau", "verre", "table", "cuisine", "manger", "petit", "dejeuner", "jour", "ami", "discussion", "ville", "rue"],
    ),
    (
        "EGYPTE", "Histoire",
        ["Une terre antique traversée par un grand fleuve.", "Pharaons, momies et hiéroglyphes.", "Le Caire et les grandes pyramides."],
        ["pyramide", "pharaon", "sphinx", "nil", "caire", "momie", "hieroglyphe", "cleopatre", "toutankhamon", "gizeh", "sarcophage"],
        ["desert", "sable", "afrique", "antiquite", "temple", "tombeau", "statue", "or", "dromadaire", "chameau", "oasis", "papyrus", "scarabee"],
        ["histoire", "ancien", "voyage", "soleil", "chaud", "pays", "mediterranee", "mer", "rouge", "archeologie", "tresor", "statue", "musee"],
        ["monde", "carte", "capitale", "pierre", "roi", "reine", "legende", "dieu", "chaleur", "vacances", "avion", "tourisme"],
    ),
    (
        "MUSÉE", "Culture",
        ["Un lieu public dédié à la conservation et l'exposition.", "On y admire tableaux, sculptures et objets anciens.", "Le Louvre à Paris est le plus visité au monde."],
        ["louvre", "tableau", "sculpture", "peinture", "exposition", "galerie", "oeuvre", "statue", "joconde", "visite", "guide", "vitrine"],
        ["art", "artiste", "peintre", "histoire", "antiquite", "monument", "palais", "chateau", "paris", "culture", "ticket", "billet", "salle", "collection"],
        ["beaute", "dessin", "photo", "cadre", "pierre", "marbre", "ancien", "siecle", "patrimoine", "tourisme", "sortie", "ville", "silence"],
        ["batiment", "architecture", "livre", "ecole", "savoir", "voyage", "france", "europe", "dimanche", "public", "regarder", "lumiere"],
    ),
    (
        "NEIGE", "Nature",
        ["Elle tombe du ciel quand les températures descendent sous zéro.", "Blanche, froide et composée de cristaux uniques.", "Ski, bonhomme et batailles en hiver."],
        ["flocon", "hiver", "ski", "luge", "glace", "gel", "avalanche", "bonhomme", "igloo", "piste", "blizzard", "givre"],
        ["froid", "blanc", "montagne", "alpes", "station", "chalet", "sapin", "noel", "manteau", "gant", "bonnet", "echarpe", "snowboard", "verglas"],
        ["meteo", "pluie", "nuage", "ciel", "vent", "tempete", "saison", "decembre", "janvier", "fevrier", "glisser", "fondre", "eau"],
        ["nature", "paysage", "foret", "route", "vacances", "feu", "cheminee", "chaud", "chocolat", "temperature", "degre", "nord"],
    ),
    (
        "ROBOT", "Tech",
        ["Une machine programmable capable d'effectuer des tâches.", "Présent dans les usines, l'espace et la science-fiction.", "Capteurs, moteurs et intelligence artificielle."],
        ["androide", "cyborg", "automate", "drone", "ia", "intelligence", "artificielle", "capteur", "moteur", "algorithme", "humanoide"],
        ["machine", "technologie", "futur", "science", "fiction", "ordinateur", "code", "programme", "metal", "circuit", "puce", "batterie", "usine"],
        ["electronique", "numerique", "espace", "film", "star", "wars", "terminator", "jeu", "video", "invention", "ingenieur", "bras", "roue"],
        ["objet", "outil", "travail", "maison", "moderne", "vitesse", "calcul", "energie", "electricite", "acier", "humain", "cerveau"],
    ),
    (
        "DETECTIVE", "Culture",
        ["Un spécialiste des enquêtes et des mystères.", "Loupe, indices, alibis et suspects.", "Sherlock Holmes est son modèle le plus connu."],
        ["enquete", "indice", "suspect", "sherlock", "holmes", "loupe", "police", "commissaire", "inspecteur", "alibi", "mobile", "crime"],
        ["mystere", "secret", "preuve", "empreinte", "temoin", "interrogatoire", "coupable", "innocent", "vol", "meurtre", "policier", "thriller", "enigme"],
        ["justice", "tribunal", "avocat", "juge", "loi", "prison", "danger", "nuit", "chapeau", "impermeable", "carnet", "roman", "film", "serie"],
        ["ville", "rue", "bureau", "cherche", "trouver", "penser", "cerveau", "logique", "verite", "mensonge", "histoire", "personnage"],
    ),
    (
        "FORET", "Nature",
        ["Un vaste territoire peuplé d'arbres et de faune sauvage.", "Poumon vert de la planète, rempli de sentiers.", "Chênes, sapins, champignons, cerfs et écureuils."],
        ["arbre", "bois", "chene", "sapin", "branche", "feuille", "tronc", "racine", "clairiere", "sentier", "sous", "jungle", "amazonie"],
        ["nature", "vert", "champignon", "mousse", "fougère", "cerf", "sanglier", "loup", "renard", "ecureuil", "oiseau", "hibou", "cabane", "bucheron"],
        ["montagne", "riviere", "lac", "campagne", "parc", "jardin", "fleur", "herbe", "plante", "air", "oxygene", "promenade", "randonnee", "camping"],
        ["terre", "sol", "ombre", "soleil", "pluie", "automne", "printemps", "animal", "sauvage", "calme", "silence", "paysage"],
    ),
    (
        "AVION", "Transport",
        ["Le moyen de transport le plus rapide sur de longues distances.", "Ailes, réacteurs, pilote et piste de décollage.", "Airbus et Boeing construisent les plus grands."],
        ["aeroport", "pilote", "vol", "decollage", "atterrissage", "aile", "reacteur", "cockpit", "hotesse", "airbus", "boeing", "hublot", "piste"],
        ["ciel", "nuage", "voyage", "billet", "passeport", "valise", "bagage", "passager", "compagnie", "altitude", "turbulence", "parachute", "helicoptere"],
        ["transport", "vitesse", "vacances", "etranger", "pays", "monde", "train", "voiture", "bateau", "fusee", "moteur", "kerosene", "radar"],
        ["air", "vent", "bleu", "loin", "distance", "heure", "depart", "arrivee", "siege", "ceinture", "metal", "oiseau"],
    ),
    (
        "CHATEAU", "Histoire",
        ["Une grande demeure fortifiée ou royale.", "Tours, remparts, douves et pont-levis.", "Versailles et Chambord en France."],
        ["fort", "rempart", "donjon", "tourelle", "tour", "douve", "pont", "levis", "versailles", "chambord", "palais", "forteresse"],
        ["roi", "reine", "prince", "princesse", "chevalier", "moyen", "age", "couronne", "trone", "salle", "jardin", "pierre", "armure", "epee"],
        ["histoire", "ancien", "monument", "france", "loire", "europe", "guerre", "siege", "legende", "conte", "dragon", "fantome", "visite", "tourisme"],
        ["batiment", "maison", "mur", "porte", "fenetre", "escalier", "grand", "riche", "or", "village", "colline", "architecture"],
    ),
    (
        "GUITARE", "Musique",
        ["L'instrument à cordes le plus populaire du rock et de la pop.", "Acoustique, classique ou électrique.", "Manche, frettes, médiator et amplificateur."],
        ["corde", "manche", "mediator", "ampli", "electrique", "acoustique", "accord", "riff", "solo", "basse", "ukulele", "fender", "gibson"],
        ["musique", "rock", "metal", "blues", "folk", "pop", "chanson", "concert", "groupe", "musicien", "piano", "batterie", "violon", "note", "melodie"],
        ["son", "bois", "doigt", "main", "scene", "studio", "album", "chanteur", "rythme", "artiste", "instrument", "partition", "festival"],
        ["art", "loisir", "passion", "ecouter", "jouer", "bruit", "voix", "micro", "soiree", "feu", "camp", "plage"],
    ),
    (
        "TEMPS", "Science",
        ["Une dimension invisible qui avance sans jamais reculer.", "Secondes, minutes, heures, jours et siècles.", "Horloges, montres et calendriers le mesurent."],
        ["heure", "minute", "seconde", "horloge", "montre", "chrono", "calendrier", "sablier", "passe", "present", "futur", "duree", "siecle"],
        ["jour", "nuit", "semaine", "mois", "annee", "date", "matin", "soir", "midi", "minuit", "epoque", "histoire", "age", "vie", "retard", "avance"],
        ["vitesse", "rapide", "lent", "attente", "moment", "instant", "toujours", "jamais", "horaire", "reveil", "cloche", "rythme", "espace", "relativite"],
        ["meteo", "soleil", "pluie", "saison", "hiver", "ete", "chiffre", "nombre", "mesure", "science", "physique", "vie"],
    ),
]


def _build_worlds() -> list[ClueWord]:
    out = []
    for idx, (secret, cat, hints, r90, r72, r52, r32) in enumerate(RAW_CLUE_WORLDS, start=1):
        out.append(
            ClueWord(
                id=idx,
                secret=secret,
                category=cat,
                hints=hints,
                ring_90=[normalize_text(w) for w in r90],
                ring_72=[normalize_text(w) for w in r72],
                ring_52=[normalize_text(w) for w in r52],
                ring_32=[normalize_text(w) for w in r32],
            )
        )
    return out


CLUE_WORLDS: list[ClueWord] = _build_worlds()
CLUE_BY_ID: dict[int, ClueWord] = {c.id: c for c in CLUE_WORLDS}


def pick_clue_world(exclude_ids: set[int] | None = None) -> ClueWord:
    ex = exclude_ids or set()
    pool = [c for c in CLUE_WORLDS if c.id not in ex] or CLUE_WORLDS
    return random.choice(pool)


def _stem_match(a: str, b: str) -> bool:
    if a == b:
        return True
    if len(a) >= 4 and len(b) >= 4:
        if a.startswith(b[:4]) and abs(len(a) - len(b)) <= 3:
            return True
        if a in b or b in a:
            return True
    return False


def evaluate_clue_guess(world: ClueWord, raw_guess: str) -> tuple[bool, float, str]:
    """
    Returns (is_exact_match, warmth 0.0..100.0, temp_label).
    """
    g = normalize_text(raw_guess)
    s = normalize_text(world.secret)
    if not g:
        return False, 0.0, "Glacé"

    # Strip leading FR article if user typed "le volcan"
    for art in ("le ", "la ", "les ", "l ", "un ", "une ", "des "):
        if g.startswith(art) and len(g) - len(art) >= 3:
            g = g[len(art):].strip()
            break

    if g == s or (g.rstrip("s") == s.rstrip("s") and abs(len(g) - len(s)) <= 1):
        return True, 100.0, "Trouvé"

    # Deterministic small offset per (secret, guess) so identical guesses always yield same temperature
    h = int(hashlib.md5(f"{s}:{g}".encode()).hexdigest()[:6], 16)
    jitter = (h % 100) / 100.0  # 0.00 .. 0.99

    for w in world.ring_90:
        if _stem_match(g, w):
            temp = round(87.0 + jitter * 10.0, 1)
            return False, temp, "Brûlant"

    for w in world.ring_72:
        if _stem_match(g, w):
            temp = round(68.0 + jitter * 16.0, 1)
            return False, temp, "Très chaud"

    for w in world.ring_52:
        if _stem_match(g, w):
            temp = round(47.0 + jitter * 18.0, 1)
            return False, temp, "Chaud"

    for w in world.ring_32:
        if _stem_match(g, w):
            temp = round(26.0 + jitter * 18.0, 1)
            return False, temp, "Tiède"

    # Check if guess matches category name
    if _stem_match(g, normalize_text(world.category)):
        return False, round(54.0 + jitter * 8.0, 1), "Chaud"

    # Otherwise cold/freezing deterministic background score (2..23°)
    cold = round(2.0 + (h % 210) / 10.0, 1)
    label = "Froid" if cold >= 11.0 else "Glacé"
    return False, cold, label
