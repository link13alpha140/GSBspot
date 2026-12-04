"""
Factspot — Fast multiplayer "Fact or Cap" (Vrai ou Faux) trivia game.
5 statements per round; speed + accuracy scoring + short explanation reveal!
"""
from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass(frozen=True)
class FactItem:
    id: int
    statement: str
    is_fact: bool  # True = FACT (Vrai), False = CAP (Faux)
    explanation: str
    category: str


RAW_FACTS: list[tuple[str, bool, str, str]] = [
    ("Les pieuvres possèdent trois cœurs et du sang bleu.", True, "Deux cœurs pompent vers les branchies, un vers le corps, et le sang contient du cuivre.", "Nature"),
    ("La Grande Muraille de Chine est visible à l'œil nu depuis la Lune.", False, "Elle est trop étroite : même depuis l'orbite basse terrestre elle est presque indiscernable sans zoom.", "Espace"),
    ("Un jour sur Vénus dure plus longtemps qu'une année sur Vénus.", True, "Vénus tourne sur elle-même en 243 jours terrestres, contre 225 jours pour faire le tour du Soleil.", "Espace"),
    ("Napoléon Bonaparte mesurait moins d'1m55.", False, "Il mesurait environ 1m69, ce qui était légèrement au-dessus de la moyenne française de son époque.", "Histoire"),
    ("Le miel naturel ne périme pratiquement jamais s'il est bien fermé.", True, "Des pots de miel vieux de plus de 3 000 ans trouvés en Égypte étaient encore comestibles.", "Science"),
    ("Les requins existaient avant les arbres sur Terre.", True, "Les premiers requins datent d'environ 450 millions d'années, les premiers arbres d'environ 350 millions.", "Nature"),
    ("Les humains n'utilisent que 10 % de leur cerveau.", False, "L'imagerie cérébrale montre que toutes les zones du cerveau sont actives selon les tâches.", "Science"),
    ("Les bananes sont botaniquement des baies, contrairement aux fraises.", True, "La banane vient d'un seul ovaire à graines internes ; la fraise est un faux-fruit.", "Nature"),
    ("La Tour Eiffel grandit d'environ 15 cm en été à cause de la chaleur.", True, "La dilatation thermique du fer fait gagner jusqu'à 15 cm par forte chaleur.", "Science"),
    ("Cléopâtre a vécu plus proche de l'invention de l'iPhone que de la construction des pyramides de Gizeh.", True, "Les pyramides datent d'environ -2560, Cléopâtre de -30 et l'iPhone de 2007.", "Histoire"),
    ("Les taureaux deviennent furieux spécifiquement à cause de la couleur rouge.", False, "Les bovins sont dichromates : ils réagissent au mouvement de la cape, pas au rouge.", "Nature"),
    ("L'Australie est plus large que le diamètre de la Lune.", True, "L'Australie fait environ 4 000 km d'est en ouest, contre 3 474 km de diamètre pour la Lune.", "Géo"),
    ("Albert Einstein a échoué en mathématiques à l'école.", False, "C'est une légende : il excellait en maths et en physique dès l'adolescence.", "Histoire"),
    ("Les flamants roses naissent gris ou blancs, pas roses.", True, "Leur couleur vient des pigments caroténoïdes présents dans les crevettes et algues qu'ils mangent.", "Nature"),
    ("L'Université d'Oxford est plus ancienne que l'Empire aztèque.", True, "L'enseignement à Oxford commence vers 1096, tandis que Tenochtitlan est fondée en 1325.", "Histoire"),
    ("Un poisson rouge n'a que 3 secondes de mémoire.", False, "Des études montrent qu'ils peuvent retenir des repères et routines pendant plusieurs mois.", "Nature"),
    ("Le Vatican possède la plus grande densité de lignes ferroviaires au monde par km².", True, "Il n'a qu'environ 300 m de voie sur 0,44 km², ce qui explose le ratio au km².", "Géo"),
    ("L'eau chaude gèle parfois plus vite que l'eau froide.", True, "C'est l'effet Mpemba, observé dans certaines conditions précises d'évaporation et convection.", "Science"),
    ("Les Vikings portaient des casques à cornes au combat.", False, "Aucun casque viking authentique à cornes n'a été trouvé ; c'est une invention d'opéra du XIXe siècle.", "Histoire"),
    ("La Russie a une superficie plus grande que celle de Pluton.", True, "La Russie couvre ~17,1 millions de km², contre ~16,7 millions de km² pour Pluton.", "Espace"),
    ("Le bruit des vagues qu'on entend dans un coquillage est en fait le son de l'océan mémorisé.", False, "C'est simplement la résonance du bruit ambiant à l'intérieur de la cavité du coquillage.", "Science"),
    ("La France partage sa plus longue frontière terrestre avec le Brésil.", True, "La frontière entre la Guyane française et le Brésil mesure 730 km, devant celle avec l'Espagne.", "Géo"),
    ("Les empreintes digitales des koalas sont presque identiques à celles des humains.", True, "Même au microscope, leurs crêtes papillaires sont étonnamment proches des nôtres.", "Nature"),
    ("Le café est fait à partir de vrais haricots.", False, "Ce sont les graines (noyaux) d'un fruit appelé la cerise de café, pas des légumineuses.", "Nature"),
    ("Il pleut probablement des diamants sur Neptune et Uranus.", True, "Les pressions extrêmes y compressent le carbone du méthane en cristaux de diamant.", "Espace"),
    ("Le Mont Everest est le sommet le plus éloigné du centre de la Terre.", False, "C'est le Chimborazo en Équateur, grâce au renflement équatorial de la Terre.", "Géo"),
    ("Les loutres de mer se tiennent la patte en dormant pour ne pas dériver.", True, "Elles s'accrochent aussi parfois aux algues géantes pour rester groupées.", "Nature"),
    ("Nintendo a été fondée au XIXe siècle, avant l'invention de la télévision.", True, "Nintendo est née en 1889 à Kyoto en fabriquant des cartes à jouer Hanafuda.", "Culture"),
    ("Les chauves-souris sont complètement aveugles.", False, "Elles voient très bien ; l'écholocalisation complète simplement leur vision la nuit.", "Nature"),
    ("Le Japon compte plus de distributeurs automatiques que d'habitants.", False, "Il en compte environ 4 millions pour ~124 millions d'habitants — énorme, mais loin de 1 par personne.", "Culture"),
    ("Un nuage cumulus moyen pèse plusieurs centaines de tonnes.", True, "Malgré son apparence légère, un gros cumulus contient environ 500 tonnes d'eau en gouttelettes.", "Science"),
    ("Le téléphone portable existait avant l'invention du code-barres.", False, "Le code-barres a été breveté en 1952 ; le premier appel mobile date de 1973.", "Tech"),
    ("La Corée du Nord et la Finlande ne sont séparées que par un seul pays.", True, "Seule la Russie se trouve entre la Finlande et la Corée du Nord.", "Géo"),
    ("Les humains partagent environ 50 à 60 % de leur ADN avec la banane.", True, "Une grande partie de nos gènes de base régulent des fonctions cellulaires communes au vivant.", "Science"),
    ("Le chocolat blanc ne contient absolument rien issu du cacao.", False, "Il est fabriqué à partir de beurre de cacao (la matière grasse de la fève), sans pâte de cacao.", "Cuisine"),
    ("La mer Morte est tellement salée qu'on y flotte sans effort.", True, "Sa salinité avoisine 30 %, presque 9 fois celle de l'océan moyen.", "Géo"),
    ("Walt Disney a été cryogénisé à sa mort.", False, "Il a été incinéré en décembre 1966 et ses cendres reposent à Glendale en Californie.", "Culture"),
    ("Les crocodiles peuvent galoper comme des chevaux sur de courtes distances.", True, "Certaines espèces comme le crocodile de Cuba atteignent plus de 15 km/h en bondissant.", "Nature"),
    ("L'Islande n'a pratiquement aucun moustique.", True, "Les cycles rapides gel/dégel empêchent les larves de compléter leur développement.", "Géo"),
    ("Le premier film de l'histoire à dépasser le milliard de dollars au box-office est Avatar.", False, "C'est Titanic (1997) qui a franchi le milliard en premier.", "Cinéma"),
    ("Les abeilles peuvent reconnaître des visages humains.", True, "Des expériences ont montré qu'elles associent des visages à une récompense sucrée.", "Nature"),
    ("L'or pur est si mou qu'on peut le rayer avec un ongle ou le modeler à la main.", True, "L'or 24 carats est très malléable, d'où les alliages (18k, 14k) pour les bijoux.", "Science"),
    ("La langue humaine possède des zones strictes séparées pour le sucré, le salé et l'amer.", False, "Tous les bourgeons gustatifs détectent toutes les saveurs de base.", "Science"),
    ("Le Sahara n'a jamais connu de neige au XXIe siècle.", False, "Il a neigé plusieurs fois à Aïn Sefra en Algérie (2016, 2018, 2021, 2022).", "Géo"),
    ("YouTube a été créé à l'origine comme un site de rencontres vidéo.", True, "Les fondateurs avaient d'abord lancé l'idée « Tune In Hook Up » en 2005.", "Tech"),
    ("Les chats ne peuvent pas détecter le goût sucré.", True, "Ils possèdent une mutation génétique qui désactive leur récepteur du sucre.", "Nature"),
    ("Le cœur d'une baleine bleue est gros comme une voiture citadine.", False, "C'est un mythe : il pèse environ 180 kg, plutôt la taille d'un gros kart ou d'une grosse valise.", "Nature"),
    ("L'avion a été inventé avant la fermeture éclair moderne.", True, "Le vol des frères Wright date de 1903 ; la fermeture éclair moderne à dents métalliques de 1913.", "Histoire"),
    ("Les diamants sont la substance naturelle la plus dure connue sur Terre.", True, "Ils atteignent le niveau 10 sur l'échelle de Mohs.", "Science"),
    ("Boire de l'eau glacée brûle plus de 200 calories par verre.", False, "Réchauffer un verre d'eau froide dans le corps ne consomme qu'environ 8 calories.", "Science"),
    ("Le Canada possède plus de lacs que tout le reste du monde réuni.", True, "On y recense plus de 60 % des lacs naturels de la planète.", "Géo"),
    ("La Statue de la Liberté était à l'origine de couleur brun-cuivre, pas verte.", True, "Son revêtement en cuivre s'est oxydé en vert-de-gris en une vingtaine d'années.", "Histoire"),
    ("Les autruches enfouissent vraiment leur tête dans le sable quand elles ont peur.", False, "Elles se couchent parfois à plat au sol pour se camoufler, ce qui donne cette illusion de loin.", "Nature"),
    ("Le premier nom de Google était « BackRub ».", True, "Larry Page et Sergey Brin l'ont appelé ainsi en 1996 en référence aux backlinks.", "Tech"),
    ("Une seule cuillère à café de matière d'étoile à neutrons pèserait des milliards de tonnes.", True, "Sa densité est si extrême qu'un cm³ pèse environ 400 millions à 1 milliard de tonnes.", "Espace"),
    ("Les araignées sont des insectes.", False, "Ce sont des arachnides (8 pattes, pas d'antennes), pas des insectes (6 pattes).", "Nature"),
    ("Le jeu Minecraft s'appelait « Cave Game » dans sa toute première version.", True, "Notch a lancé le prototype sous le nom Cave Game en mai 2009.", "Gaming"),
    ("En Suisse, il est illégal de posséder un seul cochon d'Inde.", True, "La loi sur le bien-être animal impose qu'ils vivent au moins par deux car ils sont très sociaux.", "Culture"),
    ("La foudre ne frappe jamais deux fois au même endroit.", False, "L'Empire State Building est frappé par la foudre environ 20 à 25 fois par an.", "Science"),
    ("Le mot « robot » vient d'une pièce de théâtre tchèque de 1920.", True, "Karel Čapek a popularisé le terme dérivé de « robota » (corvée / travail forcé).", "Culture"),
    ("Les tournesols adultes suivent le soleil toute la journée toute leur vie.", False, "Seuls les jeunes tournesols en croissance suivent le soleil ; adultes, ils restent tournés vers l'est.", "Nature"),
    ("Il y a plus d'arbres sur Terre que d'étoiles dans la Voie lactée.", True, "On estime ~3 000 milliards d'arbres sur Terre contre 100 à 400 milliards d'étoiles dans notre galaxie.", "Science"),
    ("Les carottes améliorent vraiment la vision nocturne au-delà de la normale.", False, "Cette rumeur a été amplifiée par la propagande britannique de la Seconde Guerre mondiale pour cacher le radar.", "Histoire"),
    ("Le plus long vol d'une poule enregistré n'a duré que 13 secondes.", True, "Les poules domestiques ne peuvent faire que de courts vols planés.", "Nature"),
    ("Le drapeau du Népal est le seul drapeau national non rectangulaire.", True, "Il est formé de deux triangles superposés.", "Géo"),
    ("L'Antarctique est techniquement le plus grand désert du monde.", True, "Un désert se définit par la faiblesse des précipitations, pas par la chaleur.", "Géo"),
    ("Les caméléons changent de couleur uniquement pour se camoufler.", False, "Ils changent surtout de couleur pour communiquer, réguler leur température et exprimer leur humeur.", "Nature"),
    ("Le premier ordinateur ENIAC pesait plus de 25 tonnes.", True, "Construit en 1945, il pesait environ 27 à 30 tonnes et occupait une salle entière.", "Tech"),
    ("On peut entendre un son exploser dans le vide spatial.", False, "Le son a besoin d'un milieu matériel (air, eau, solide) pour se propager ; l'espace est silencieux.", "Espace"),
    ("Le Monopoly a été inventé au départ pour dénoncer les abus des monopoles immobiliers.", True, "Elizabeth Magie a créé « The Landlord's Game » en 1903 dans un but anti-monopole.", "Culture"),
    ("Les dauphins se donnent des sifflements uniques qui fonctionnent comme des prénoms.", True, "Chaque grand dauphin développe son propre « sifflement signature » reconnu par les autres.", "Nature"),
    ("La capitale de l'Australie est Sydney.", False, "C'est Canberra, choisie en 1908 comme compromis entre Sydney et Melbourne.", "Géo"),
    ("Le papier plié 42 fois sur lui-même atteindrait théoriquement la Lune.", True, "À chaque pliage l'épaisseur double : 0,1 mm × 2^42 dépasse 439 000 km.", "Science"),
    ("Les moustiques préfèrent réellement piquer certaines personnes plutôt que d'autres.", True, "Le CO2 expiré, la température corporelle et certaines odeurs de peau les attirent davantage.", "Nature"),
    ("Le premier tweet de l'histoire était « Hello World ».", False, "Jack Dorsey a tweeté « just setting up my twttr » le 21 mars 2006.", "Tech"),
    ("Une année-lumière mesure une durée de temps.", False, "C'est une distance : celle que parcourt la lumière en un an (~9 460 milliards de km).", "Espace"),
    ("Les manchots vivent aussi dans l'hémisphère Nord à l'état sauvage.", True, "Le manchot des Galápagos vit juste au nord de l'équateur.", "Nature"),
    ("Le football américain et le rugby ont un ancêtre commun.", True, "Le football américain a évolué à partir du rugby au XIXe siècle aux États-Unis.", "Sport"),
    ("Un escargot peut dormir jusqu'à 3 ans d'affilée.", True, "En cas de sécheresse extrême, certains escargots entrent en estivation prolongée.", "Nature"),
    ("La tomate était autrefois crainte en Europe car on la croyait toxique.", True, "Les assiettes en étain riches en plomb réagissaient à l'acidité de la tomate, causant des intoxications.", "Histoire"),
]

FACTS: list[FactItem] = [
    FactItem(id=i + 1, statement=s, is_fact=f, explanation=e, category=c)
    for i, (s, f, e, c) in enumerate(RAW_FACTS)
]


def pick_fact_batch(count: int = 5, exclude_ids: set[int] | None = None) -> list[FactItem]:
    exclude = exclude_ids or set()
    pool = [f for f in FACTS if f.id not in exclude]
    if len(pool) < count:
        pool = list(FACTS)
    return random.sample(pool, min(count, len(pool)))
