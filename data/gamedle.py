"""
Gamedle — Video game "-dle" guessing mode (inspired by Mcdle / Loldle / Gamedle)
built on a reusable generic column-comparison engine ready for future universe declinations.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any

from data.borders import normalize_text


@dataclass(frozen=True)
class DleColumn:
    key: str
    label: str
    kind: str  # "exact" | "set" | "number"
    close_tolerance: int = 0


def compare_dle_entries(
    columns: list[DleColumn],
    target: dict[str, Any],
    guess: dict[str, Any],
) -> list[dict[str, Any]]:
    """Generic Mcdle/Loldle row comparator returning cell states & up/down arrows."""
    cells: list[dict[str, Any]] = []
    for col in columns:
        tv = target.get(col.key)
        gv = guess.get(col.key)
        arrow: str | None = None

        if col.kind == "number":
            ti, gi = int(tv), int(gv)
            if gi == ti:
                state = "exact"
            else:
                arrow = "up" if ti > gi else "down"
                state = "partial" if abs(ti - gi) <= col.close_tolerance else "miss"
            display = str(gi)
        elif col.kind == "set":
            t_set = {str(x).strip() for x in (tv or [])}
            g_list = [str(x).strip() for x in (gv or [])]
            g_set = set(g_list)
            if g_set == t_set:
                state = "exact"
            elif g_set & t_set:
                state = "partial"
            else:
                state = "miss"
            display = ", ".join(g_list)
        else:
            ts = str(tv or "").strip()
            gs = str(gv or "").strip()
            state = "exact" if normalize_text(gs) == normalize_text(ts) else "miss"
            display = gs

        cells.append({
            "key": col.key,
            "label": col.label,
            "display": display,
            "state": state,
            "arrow": arrow,
        })
    return cells


GAMEDLE_COLUMNS: list[DleColumn] = [
    DleColumn("year", "Année", "number", close_tolerance=2),
    DleColumn("genres", "Genres", "set"),
    DleColumn("studio", "Studio / Éditeur", "exact"),
    DleColumn("platforms", "Plateformes", "set"),
    DleColumn("mode", "Mode", "exact"),
    DleColumn("metacritic", "Note", "number", close_tolerance=3),
]

# Tuple format:
# (title, aliases, year, genres, studio, platforms, mode, metacritic, country, clue)
RAW_GAMES: list[tuple[str, list[str], int, list[str], str, list[str], str, int, str, str]] = [
    # --- SANDBOX / SURVIVAL / INDIE ---
    ("Minecraft", ["MC"], 2011, ["Sandbox", "Survie"], "Mojang", ["PC", "PlayStation", "Xbox", "Nintendo", "Mobile"], "Solo & Multi", 93, "Suède", "Des blocs, une pioche, des Creepers et une liberté totale."),
    ("Terraria", [], 2011, ["Sandbox", "Survie", "Action"], "Re-Logic", ["PC", "PlayStation", "Xbox", "Nintendo", "Mobile"], "Solo & Multi", 83, "États-Unis", "Exploration 2D en pixel art, boss géants et artisanat poussé."),
    ("Stardew Valley", [], 2016, ["Simulation", "RPG"], "ConcernedApe", ["PC", "PlayStation", "Xbox", "Nintendo", "Mobile"], "Solo & Multi", 89, "États-Unis", "Tu hérites de la ferme de ton grand-père dans un petit village."),
    ("Hollow Knight", [], 2017, ["Metroidvania", "Plateforme"], "Team Cherry", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo", 90, "Australie", "Un petit chevalier silencieux explore le royaume souterrain d'insectes d'Hallownest."),
    ("Undertale", [], 2015, ["RPG", "Aventure"], "Toby Fox", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo", 92, "États-Unis", "Un RPG où tu peux épargner tous les monstres et où Sans te juge."),
    ("Hades", [], 2020, ["Roguelike", "Action-RPG"], "Supergiant Games", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo", 93, "États-Unis", "Le prince des Enfers tente de s'échapper du royaume de son père."),
    ("Celeste", [], 2018, ["Plateforme"], "Maddy Makes Games", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo", 94, "Canada", "Escalade d'une montagne exigeante avec dash aérien et histoire touchante."),
    ("Cuphead", [], 2017, ["Plateforme", "Action"], "Studio MDHR", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo & Multi", 88, "Canada", "Boss rush impitoyable dessiné comme un dessin animé des années 1930."),
    ("Subnautica", [], 2018, ["Survie", "Aventure"], "Unknown Worlds", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo", 87, "États-Unis", "Échoué sur une planète océanique alien peuplée de Léviathans."),
    ("Outer Wilds", [], 2019, ["Aventure", "Exploration"], "Mobius Digital", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo", 85, "États-Unis", "Un système solaire miniature coincé dans une boucle temporelle de 22 minutes."),
    ("Among Us", [], 2018, ["Party", "Déduction"], "Innersloth", ["PC", "PlayStation", "Xbox", "Nintendo", "Mobile"], "Multi", 85, "États-Unis", "Des astronautes réparent leur vaisseau pendant que des imposteurs sabotent tout."),
    ("Lethal Company", [], 2023, ["Horreur", "Survie"], "Zeekerss", ["PC"], "Multi", 86, "États-Unis", "Récupérer de la ferraille sur des lunes industrielles hantées pour remplir son quota."),
    ("Balatro", [], 2024, ["Roguelike", "Cartes"], "LocalThunk", ["PC", "PlayStation", "Xbox", "Nintendo", "Mobile"], "Solo", 90, "Canada", "Un deckbuilder hypnotique mêlant poker et jokers complètement cassés."),
    ("Palworld", [], 2024, ["Survie", "Sandbox", "Action"], "Pocketpair", ["PC", "PlayStation", "Xbox"], "Solo & Multi", 76, "Japon", "Survie en monde ouvert avec des créatures mignonnes qui peuvent manier des armes."),
    ("Geometry Dash", ["GD"], 2013, ["Plateforme", "Rythme"], "RobTop", ["PC", "Mobile"], "Solo", 82, "Suède", "Un petit cube saute en rythme sur de la musique électro ultra exigeante."),
    ("Roblox", [], 2006, ["Sandbox", "Party"], "Roblox Corp", ["PC", "PlayStation", "Xbox", "Mobile"], "Multi", 75, "États-Unis", "Plateforme géante de millions de mini-jeux créés par la communauté."),
    ("Rust", [], 2018, ["Survie", "FPS"], "Facepunch", ["PC", "PlayStation", "Xbox"], "Multi", 69, "Royaume-Uni", "Tu te réveilles nu sur une île avec un caillou et tout le monde veut raider ta base."),
    ("ARK: Survival Evolved", ["Ark"], 2017, ["Survie", "Sandbox"], "Studio Wildcard", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo & Multi", 70, "États-Unis", "Survie préhistorique où l'on apprivoise et chevauche des dinosaures."),
    ("Dead Cells", [], 2018, ["Roguelike", "Metroidvania"], "Motion Twin", ["PC", "PlayStation", "Xbox", "Nintendo", "Mobile"], "Solo", 89, "France", "Action-plateforme rapide et nerveuse créée par un studio bordelais."),
    ("The Binding of Isaac", ["Isaac"], 2011, ["Roguelike", "Action"], "Edmund McMillen", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo", 84, "États-Unis", "Descente dans une cave générée aléatoirement pleine de synergies d'objets."),
    ("Factorio", [], 2020, ["Stratégie", "Simulation"], "Wube Software", ["PC", "Nintendo"], "Solo & Multi", 90, "Tchéquie", "Construire une usine automatisée gigantesque sur une planète alien."),
    ("Phasmophobia", [], 2020, ["Horreur", "Coop"], "Kinetic Games", ["PC", "PlayStation", "Xbox"], "Solo & Multi", 78, "Royaume-Uni", "Enquête paranormale en coop pour identifier le type de fantôme dans une maison."),
    ("It Takes Two", [], 2021, ["Aventure", "Plateforme", "Coop"], "Hazelight", ["PC", "PlayStation", "Xbox", "Nintendo"], "Multi", 88, "Suède", "Jeu 100 % coopératif où un couple transformé en poupées doit coopérer."),
    ("Valheim", [], 2021, ["Survie", "Action-RPG"], "Iron Gate", ["PC", "Xbox"], "Solo & Multi", 85, "Suède", "Survie viking dans un purgatoire nordique généré procéduralement."),

    # --- COMPETITIVE / SHOOTERS / MOBA / SPORTS ---
    ("Fortnite", [], 2017, ["Battle Royale", "TPS"], "Epic Games", ["PC", "PlayStation", "Xbox", "Nintendo", "Mobile"], "Multi", 81, "États-Unis", "Bus volant, 100 joueurs, constructions rapides et collaborations infinies."),
    ("League of Legends", ["LoL"], 2009, ["MOBA", "Stratégie"], "Riot Games", ["PC"], "Multi", 78, "États-Unis", "5v5 sur la Faille de l'invocateur avec plus de 160 champions."),
    ("Valorant", [], 2020, ["FPS", "Tactique"], "Riot Games", ["PC", "PlayStation", "Xbox"], "Multi", 80, "États-Unis", "FPS tactique 5v5 avec agents aux pouvoirs uniques et Spike à poser."),
    ("Counter-Strike 2", ["CS2", "CSGO", "Counter Strike"], 2023, ["FPS", "Tactique"], "Valve", ["PC"], "Multi", 82, "États-Unis", "Le roi du FPS tactique : Dust2, Mirage, AWP et désamorçage de bombe."),
    ("Overwatch", ["Overwatch 2"], 2016, ["FPS", "Hero Shooter"], "Blizzard", ["PC", "PlayStation", "Xbox", "Nintendo"], "Multi", 91, "États-Unis", "Hero shooter coloré avec Tracer, Genji et des ultimes décisifs."),
    ("Apex Legends", [], 2019, ["Battle Royale", "FPS"], "Respawn", ["PC", "PlayStation", "Xbox", "Nintendo"], "Multi", 89, "États-Unis", "Battle Royale nerveux en escouades de 3 dans l'univers de Titanfall."),
    ("Rocket League", ["RL"], 2015, ["Sport", "Course"], "Psyonix", ["PC", "PlayStation", "Xbox", "Nintendo"], "Multi", 86, "États-Unis", "Du football avec des voitures équipées de fusées capables de voler."),
    ("Rainbow Six Siege", ["R6", "R6S"], 2015, ["FPS", "Tactique"], "Ubisoft", ["PC", "PlayStation", "Xbox"], "Multi", 79, "Canada", "Assaut tactique 5v5 où les murs et sols sont destructibles."),
    ("Call of Duty: Black Ops II", ["BO2", "Black Ops 2"], 2012, ["FPS", "Action"], "Treyarch", ["PC", "PlayStation", "Xbox"], "Solo & Multi", 83, "États-Unis", "Nuketown 2025, mode Zombies mythique et campagne futuriste culte."),
    ("Call of Duty: Warzone", ["Warzone"], 2020, ["Battle Royale", "FPS"], "Infinity Ward", ["PC", "PlayStation", "Xbox"], "Multi", 80, "États-Unis", "Verdansk, le Goulag en 1v1 pour revenir en partie et les largages d'équipement."),
    ("Halo 3", ["Halo"], 2007, ["FPS", "Science-Fiction"], "Bungie", ["PC", "Xbox"], "Solo & Multi", 94, "États-Unis", "Le Master Chief achève le combat contre les Covenants et le Flood."),
    ("DOOM Eternal", ["Doom"], 2020, ["FPS", "Action"], "id Software", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo & Multi", 88, "États-Unis", "Le Slayer découpe des hordes de démons sur une bande-son métal furieuse."),
    ("Helldivers 2", [], 2024, ["TPS", "Coop", "Action"], "Arrowhead", ["PC", "PlayStation"], "Multi", 82, "Suède", "Répandre la démocratie contrôlée à coups de stratagèmes orbitaux."),
    ("Dead by Daylight", ["DBD"], 2016, ["Horreur", "Survie"], "Behaviour", ["PC", "PlayStation", "Xbox", "Nintendo"], "Multi", 71, "Canada", "4 survivants réparent des générateurs pour échapper à un tueur iconique."),
    ("Sea of Thieves", [], 2018, ["Aventure", "Action"], "Rare", ["PC", "PlayStation", "Xbox"], "Multi", 69, "Royaume-Uni", "Vie de pirates en équipage sur un navire à la recherche de trésors."),
    ("Clash Royale", [], 2016, ["Stratégie", "Cartes"], "Supercell", ["Mobile"], "Multi", 86, "Finlande", "Duels rapides en arène avec 8 cartes, élixir et trois tours à détruire."),
    ("Brawl Stars", [], 2018, ["Action", "MOBA"], "Supercell", ["Mobile"], "Multi", 78, "Finlande", "Arènes 3v3 rapides sur mobile avec des dizaines de Brawlers."),
    ("FIFA 23", ["EA FC", "FIFA"], 2022, ["Sport"], "EA Sports", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo & Multi", 76, "Canada", "Simulation de football incontournable avec mode Ultimate Team."),
    ("NBA 2K24", ["NBA 2K"], 2023, ["Sport"], "Visual Concepts", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo & Multi", 68, "États-Unis", "Simulation de basket-ball américain avec mode Ma Carrière et Parc."),
    ("World of Warcraft", ["WoW"], 2004, ["MMORPG", "RPG"], "Blizzard", ["PC"], "Multi", 93, "États-Unis", "Alliance contre Horde dans le monde légendaire d'Azeroth."),
    ("Dota 2", [], 2013, ["MOBA", "Stratégie"], "Valve", ["PC"], "Multi", 90, "États-Unis", "MOBA ultra technique connu pour les énormes tournois The International."),
    ("Team Fortress 2", ["TF2"], 2007, ["FPS", "Hero Shooter"], "Valve", ["PC", "PlayStation", "Xbox"], "Multi", 92, "États-Unis", "Neuf classes déjantées, humour cartoon et chapeaux à collectionner."),

    # --- OPEN WORLD / ACTION-ADVENTURE / RPG ---
    ("Grand Theft Auto V", ["GTA V", "GTA 5"], 2013, ["Action", "Monde ouvert"], "Rockstar Games", ["PC", "PlayStation", "Xbox"], "Solo & Multi", 97, "Royaume-Uni", "Michael, Franklin et Trevor enchaînent les braquages à Los Santos."),
    ("Grand Theft Auto: San Andreas", ["GTA San Andreas", "San Andreas"], 2004, ["Action", "Monde ouvert"], "Rockstar Games", ["PC", "PlayStation", "Xbox", "Nintendo", "Mobile"], "Solo", 95, "Royaume-Uni", "CJ revient à Grove Street dans l'un des mondes ouverts les plus cultes."),
    ("Red Dead Redemption 2", ["RDR2"], 2018, ["Action", "Monde ouvert", "Aventure"], "Rockstar Games", ["PC", "PlayStation", "Xbox"], "Solo & Multi", 97, "États-Unis", "Arthur Morgan et la bande de Dutch à la fin de l'époque du Far West."),
    ("The Witcher 3: Wild Hunt", ["Witcher 3", "The Witcher 3"], 2015, ["Action-RPG", "Monde ouvert"], "CD Projekt", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo", 93, "Pologne", "Geralt de Riv traque des monstres et cherche Ciri entre deux parties de Gwynt."),
    ("Cyberpunk 2077", ["Cyberpunk"], 2020, ["Action-RPG", "Monde ouvert", "FPS"], "CD Projekt", ["PC", "PlayStation", "Xbox"], "Solo", 86, "Pologne", "Night City, implants cybernétiques et Johnny Silverhand dans la tête."),
    ("The Elder Scrolls V: Skyrim", ["Skyrim"], 2011, ["Action-RPG", "Monde ouvert"], "Bethesda", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo", 96, "États-Unis", "Enfant de Dragon, cris Fus Ro Dah et dragons en Bordeciel."),
    ("Fallout: New Vegas", ["New Vegas"], 2010, ["Action-RPG", "Monde ouvert"], "Obsidian", ["PC", "PlayStation", "Xbox"], "Solo", 84, "États-Unis", "RPG post-apocalyptique culte dans le désert du Mojave."),
    ("Fallout 4", [], 2015, ["Action-RPG", "Monde ouvert"], "Bethesda", ["PC", "PlayStation", "Xbox"], "Solo", 87, "États-Unis", "Sorti de l'Abri 111 à Boston avec un Pip-Boy au poignet."),
    ("Elden Ring", [], 2022, ["Action-RPG", "Monde ouvert", "Souls-like"], "FromSoftware", ["PC", "PlayStation", "Xbox"], "Solo & Multi", 96, "Japon", "L'Entre-terre, le cheval Torrent et des boss mythiques comme Malenia."),
    ("Dark Souls", ["Dark Souls 1"], 2011, ["Action-RPG", "Souls-like"], "FromSoftware", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo & Multi", 89, "Japon", "Feux de camp, fioles d'Estus et écran YOU DIED légendaire."),
    ("Dark Souls III", ["Dark Souls 3"], 2016, ["Action-RPG", "Souls-like"], "FromSoftware", ["PC", "PlayStation", "Xbox"], "Solo & Multi", 89, "Japon", "Conclusion épique de la trilogie des âmes sombres."),
    ("Bloodborne", [], 2015, ["Action-RPG", "Souls-like", "Horreur"], "FromSoftware", ["PlayStation"], "Solo & Multi", 92, "Japon", "Chasse gothique et lovecraftienne dans les rues maudites de Yharnam."),
    ("Sekiro: Shadows Die Twice", ["Sekiro"], 2019, ["Action", "Aventure"], "FromSoftware", ["PC", "PlayStation", "Xbox"], "Solo", 90, "Japon", "Un shinobi manchot qui pare les coups au katana avec un timing millimétré."),
    ("Baldur's Gate 3", ["BG3"], 2023, ["RPG", "Stratégie"], "Larian Studios", ["PC", "PlayStation", "Xbox"], "Solo & Multi", 96, "Belgique", "RPG Donjons & Dragons au tour par tour avec jets de dés D20 et liberté folle."),
    ("Clair Obscur: Expedition 33", ["Expedition 33", "Clair Obscur"], 2025, ["RPG", "Tour par tour"], "Sandfall Interactive", ["PC", "PlayStation", "Xbox"], "Solo", 92, "France", "RPG français inspiré de la Belle Époque où la Peintresse efface un âge chaque année."),
    ("Black Myth: Wukong", ["Wukong"], 2024, ["Action-RPG"], "Game Science", ["PC", "PlayStation"], "Solo", 81, "Chine", "Le Roi Singe et son bâton magique dans la mythologie chinoise."),
    ("God of War", ["God of War 2018"], 2018, ["Action", "Aventure"], "Santa Monica", ["PC", "PlayStation"], "Solo", 94, "États-Unis", "Kratos et son fils Atreus parcourent les royaumes nordiques avec la hache Léviathan."),
    ("God of War Ragnarök", ["God of War Ragnarok"], 2022, ["Action", "Aventure"], "Santa Monica", ["PC", "PlayStation"], "Solo", 94, "États-Unis", "Kratos et Atreus affrontent Thor et Odin à l'approche du Ragnarök."),
    ("The Last of Us", ["TLOU"], 2013, ["Action", "Aventure", "Horreur"], "Naughty Dog", ["PC", "PlayStation"], "Solo & Multi", 95, "États-Unis", "Joel escorte Ellie à travers une Amérique ravagée par le Cordyceps."),
    ("Uncharted 4", ["Uncharted 4: A Thief's End"], 2016, ["Action", "Aventure"], "Naughty Dog", ["PC", "PlayStation"], "Solo & Multi", 93, "États-Unis", "Nathan Drake part une dernière fois sur la piste du trésor de Libertalia."),
    ("Marvel's Spider-Man", ["Spider-Man"], 2018, ["Action", "Monde ouvert"], "Insomniac Games", ["PC", "PlayStation"], "Solo", 87, "États-Unis", "Se balancer de toile en toile au-dessus de Manhattan."),
    ("Ghost of Tsushima", [], 2020, ["Action", "Monde ouvert"], "Sucker Punch", ["PC", "PlayStation"], "Solo & Multi", 83, "États-Unis", "Un samouraï défend son île japonaise contre l'invasion mongole, guidé par le vent."),
    ("Horizon Zero Dawn", [], 2017, ["Action-RPG", "Monde ouvert"], "Guerrilla Games", ["PC", "PlayStation"], "Solo", 89, "Pays-Bas", "Aloy chasse des dinosaures robotiques géants à l'arc."),
    ("Assassin's Creed II", ["AC2", "Assassin's Creed 2"], 2009, ["Action", "Aventure", "Infiltration"], "Ubisoft", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo", 90, "Canada", "Ezio Auditore saute de toit en toit dans l'Italie de la Renaissance."),
    ("Assassin's Creed IV: Black Flag", ["Black Flag", "AC4"], 2013, ["Action", "Monde ouvert"], "Ubisoft", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo & Multi", 88, "Canada", "Pirates des Caraïbes, batailles navales et chants de marins."),
    ("Far Cry 3", [], 2012, ["FPS", "Monde ouvert"], "Ubisoft", ["PC", "PlayStation", "Xbox"], "Solo & Multi", 88, "Canada", "Île tropicale dangereuse et discours culte de Vaas sur la folie."),
    ("Detroit: Become Human", ["Detroit"], 2018, ["Aventure", "Narratif"], "Quantic Dream", ["PC", "PlayStation"], "Solo", 78, "France", "Trois androïdes font des choix moraux qui changent totalement le scénario."),
    ("BioShock", [], 2007, ["FPS", "Horreur", "Aventure"], "Irrational Games", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo", 96, "États-Unis", "La cité sous-marine dystopique de Rapture et les Big Daddies."),
    ("Dishonored", [], 2012, ["Infiltration", "Action"], "Arkane Studios", ["PC", "PlayStation", "Xbox"], "Solo", 91, "France", "Assassinat furtif et pouvoirs surnaturels dans une ville steampunk ravagée par la peste."),
    ("Batman: Arkham City", ["Arkham City"], 2011, ["Action", "Aventure"], "Rocksteady", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo", 94, "Royaume-Uni", "Un quartier entier de Gotham transformé en prison géante pleine de super-vilains."),
    ("Portal 2", ["Portal"], 2011, ["Puzzle", "FPS"], "Valve", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo & Multi", 95, "États-Unis", "Un pistolet à portails bleu/orange et une IA sarcastique nommée GLaDOS."),
    ("Half-Life 2", ["HL2"], 2004, ["FPS", "Science-Fiction"], "Valve", ["PC", "PlayStation", "Xbox"], "Solo", 96, "États-Unis", "Gordon Freeman, son pied-de-biche et le pistolet antigravité à Cité 17."),
    ("Metal Gear Solid", ["MGS"], 1998, ["Infiltration", "Action"], "Konami", ["PC", "PlayStation", "Nintendo"], "Solo", 94, "Japon", "Solid Snake s'infiltre sur Shadow Moses en se cachant sous un carton."),
    ("Death Stranding", [], 2019, ["Aventure", "Action"], "Kojima Productions", ["PC", "PlayStation", "Xbox"], "Solo", 82, "Japon", "Livrer des colis à pied dans une Amérique fracturée avec un BB."),
    ("Genshin Impact", ["Genshin"], 2020, ["Action-RPG", "Monde ouvert"], "HoYoverse", ["PC", "PlayStation", "Xbox", "Mobile"], "Solo & Multi", 84, "Chine", "Monde ouvert anime gratuit, réactions élémentaires et système gacha."),
    ("Honkai: Star Rail", ["Star Rail"], 2023, ["RPG", "Tour par tour"], "HoYoverse", ["PC", "PlayStation", "Mobile"], "Solo", 80, "Chine", "Train spatial galactique et combats tactiques au tour par tour."),
    ("Monster Hunter: World", ["MHW", "Monster Hunter World"], 2018, ["Action-RPG"], "Capcom", ["PC", "PlayStation", "Xbox"], "Solo & Multi", 90, "Japon", "Traquer des dragons et monstres colossaux pour forger de meilleures armures."),
    ("Devil May Cry 5", ["DMC5", "DMC 5"], 2019, ["Action", "Beat'em all"], "Capcom", ["PC", "PlayStation", "Xbox"], "Solo", 88, "Japon", "Dante, Nero et V enchaînent des combos stylés jusqu'au rang SSS."),
    ("Resident Evil 4", ["RE4"], 2005, ["Horreur", "TPS", "Action"], "Capcom", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo", 96, "Japon", "Leon S. Kennedy part sauver la fille du président dans un village inquiétant."),
    ("Silent Hill 2", [], 2001, ["Horreur", "Aventure"], "Konami", ["PC", "PlayStation", "Xbox"], "Solo", 89, "Japon", "Brouillard oppressant, lettre mystérieuse et Pyramid Head."),
    ("Persona 5 Royal", ["Persona 5", "P5R"], 2019, ["RPG", "Tour par tour"], "Atlus", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo", 95, "Japon", "Lycéens à Tokyo le jour, Voleurs Fantômes de cœurs la nuit."),
    ("Final Fantasy VII", ["FF7", "FFVII"], 1997, ["RPG", "Tour par tour"], "Square Enix", ["PC", "PlayStation", "Xbox", "Nintendo", "Mobile"], "Solo", 92, "Japon", "Cloud, son épée géante, Midgar et l'antagoniste Sephiroth."),
    ("NieR: Automata", ["Nier Automata"], 2017, ["Action-RPG"], "PlatinumGames", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo", 88, "Japon", "L'androïde 2B combat des machines sur une Terre abandonnée et philosophique."),
    ("Kingdom Hearts II", ["Kingdom Hearts"], 2005, ["Action-RPG"], "Square Enix", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo", 87, "Japon", "Sora manie la Keyblade aux côtés de Donald et Dingo."),
    ("Mass Effect 2", ["Mass Effect"], 2010, ["Action-RPG", "TPS", "Science-Fiction"], "BioWare", ["PC", "PlayStation", "Xbox"], "Solo", 96, "Canada", "Le commandant Shepard monte une équipe pour une mission suicide galactique."),

    # --- NINTENDO / CLASSICS / FIGHTING / RACING ---
    ("The Legend of Zelda: Breath of the Wild", ["Zelda BOTW", "BOTW", "Breath of the Wild"], 2017, ["Aventure", "Monde ouvert"], "Nintendo", ["Nintendo"], "Solo", 97, "Japon", "Link se réveille après 100 ans et explore librement tout Hyrule."),
    ("The Legend of Zelda: Tears of the Kingdom", ["Zelda TOTK", "TOTK", "Tears of the Kingdom"], 2023, ["Aventure", "Monde ouvert"], "Nintendo", ["Nintendo"], "Solo", 96, "Japon", "Îles célestes, profondeurs et assemblage de véhicules délirants avec Emprise."),
    ("The Legend of Zelda: Ocarina of Time", ["Ocarina of Time", "OOT"], 1998, ["Aventure", "Action"], "Nintendo", ["Nintendo"], "Solo", 99, "Japon", "Le jeu le mieux noté de l'histoire sur Metacritic, entre enfance et âge adulte."),
    ("Super Mario Odyssey", ["Mario Odyssey"], 2017, ["Plateforme", "Aventure"], "Nintendo", ["Nintendo"], "Solo", 97, "Japon", "Mario lance sa casquette Cappy pour prendre le contrôle de ses ennemis."),
    ("Super Mario 64", ["Mario 64"], 1996, ["Plateforme"], "Nintendo", ["Nintendo"], "Solo", 94, "Japon", "Sauter dans les tableaux du château de Peach pour collecter 120 étoiles."),
    ("Super Mario Galaxy", ["Mario Galaxy"], 2007, ["Plateforme"], "Nintendo", ["Nintendo"], "Solo", 97, "Japon", "Plateforme 3D de planète en planète avec gravité sphérique."),
    ("Mario Kart 8 Deluxe", ["Mario Kart 8", "MK8"], 2017, ["Course", "Party"], "Nintendo", ["Nintendo"], "Solo & Multi", 92, "Japon", "Carapaces bleues briseuses d'amitiés et Route Arc-en-Ciel."),
    ("Super Smash Bros. Ultimate", ["Smash Bros", "Smash Ultimate"], 2018, ["Combat", "Party"], "Nintendo", ["Nintendo"], "Solo & Multi", 93, "Japon", "Plus de 80 combattants issus de toute l'histoire du jeu vidéo dans une arène."),
    ("Animal Crossing: New Horizons", ["Animal Crossing", "ACNH"], 2020, ["Simulation"], "Nintendo", ["Nintendo"], "Solo & Multi", 90, "Japon", "Aménager son île paradisiaque et rembourser son prêt auprès de Tom Nook."),
    ("Pokémon Rouge", ["Pokemon Rouge", "Pokemon Red", "Pokemon"], 1996, ["RPG", "Tour par tour"], "Game Freak", ["Nintendo"], "Solo & Multi", 90, "Japon", "Bulbizarre, Salamèche ou Carapuce : le tout premier voyage à Kanto."),
    ("Pokémon Émeraude", ["Pokemon Emeraude", "Pokemon Emerald"], 2004, ["RPG", "Tour par tour"], "Game Freak", ["Nintendo"], "Solo & Multi", 76, "Japon", "Région de Hoenn, Rayquaza et la mythique Zone de Combat."),
    ("Pokémon Diamant", ["Pokemon Diamant", "Pokemon Platine"], 2006, ["RPG", "Tour par tour"], "Game Freak", ["Nintendo"], "Solo & Multi", 85, "Japon", "Région de Sinnoh, Dialga et la redoutable Cynthia."),
    ("Splatoon 3", ["Splatoon"], 2022, ["TPS", "Action"], "Nintendo", ["Nintendo"], "Solo & Multi", 83, "Japon", "Guerres de territoire où l'on recouvre l'arène d'encre colorée."),
    ("Wii Sports", [], 2006, ["Sport", "Party"], "Nintendo", ["Nintendo"], "Solo & Multi", 76, "Japon", "Tennis, bowling et boxe au salon avec la Wiimote et les Mii."),
    ("Metroid Prime", [], 2002, ["Aventure", "FPS", "Metroidvania"], "Retro Studios", ["Nintendo"], "Solo", 97, "États-Unis", "Samus Aran explore la planète Tallon IV en vue à la première personne."),
    ("Street Fighter 6", ["Street Fighter"], 2023, ["Combat"], "Capcom", ["PC", "PlayStation", "Xbox"], "Solo & Multi", 92, "Japon", "Hadouken, Shoryuken et duels techniques en 2D."),
    ("Tekken 8", ["Tekken"], 2024, ["Combat"], "Bandai Namco", ["PC", "PlayStation", "Xbox"], "Solo & Multi", 90, "Japon", "Combats 3D explosifs au cœur de la rivalité entre Jin et Kazuya."),
    ("Mortal Kombat 11", ["Mortal Kombat"], 2019, ["Combat"], "NetherRealm", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo & Multi", 82, "États-Unis", "Scorpion, Sub-Zero et les célèbres Fatalities sanglantes."),
    ("Dragon Ball FighterZ", ["DBFZ"], 2018, ["Combat"], "Arc System Works", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo & Multi", 87, "Japon", "Combats 3v3 ultra fidèles à l'anime avec Kamehameha spectaculaires."),
    ("Forza Horizon 5", ["Forza Horizon"], 2021, ["Course", "Monde ouvert"], "Playground Games", ["PC", "Xbox"], "Solo & Multi", 92, "Royaume-Uni", "Festival automobile géant en monde ouvert à travers le Mexique."),
    ("Gran Turismo 7", ["Gran Turismo"], 2022, ["Course", "Simulation"], "Polyphony Digital", ["PlayStation"], "Solo & Multi", 87, "Japon", "La simulation automobile réaliste emblématique de PlayStation."),
    ("Need for Speed: Most Wanted", ["NFS Most Wanted"], 2005, ["Course", "Monde ouvert"], "EA", ["PC", "PlayStation", "Xbox"], "Solo & Multi", 82, "Canada", "Courses-poursuites policières et la mythique BMW M3 GTR."),
    ("Tetris", [], 1984, ["Puzzle"], "Alexey Pajitnov", ["PC", "PlayStation", "Xbox", "Nintendo", "Mobile"], "Solo & Multi", 90, "Russie", "Des tétriminos qui tombent et des lignes à compléter sur un thème mythique."),
    ("Pac-Man", ["Pacman"], 1980, ["Arcade"], "Bandai Namco", ["PC", "PlayStation", "Xbox", "Nintendo", "Mobile"], "Solo", 86, "Japon", "Un rond jaune qui avale des pac-gommes tout en fuyant quatre fantômes."),
    ("Sonic the Hedgehog", ["Sonic"], 1991, ["Plateforme"], "Sega", ["PC", "PlayStation", "Xbox", "Nintendo", "Mobile"], "Solo", 86, "Japon", "Hérisson bleu supersonique, anneaux dorés et Green Hill Zone."),
    ("Five Nights at Freddy's", ["FNAF"], 2014, ["Horreur"], "Scott Cawthon", ["PC", "PlayStation", "Xbox", "Nintendo", "Mobile"], "Solo", 78, "États-Unis", "Survivre cinq nuits dans une pizzeria en surveillant des animatroniques aux caméras."),
    ("Undisputed / Rayman Legends", ["Rayman Legends", "Rayman"], 2013, ["Plateforme"], "Ubisoft", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo & Multi", 92, "France", "Plateforme 2D somptueuse avec des niveaux musicaux mémorables."),
    ("Dofus", [], 2004, ["MMORPG", "Stratégie", "Tour par tour"], "Ankama", ["PC"], "Multi", 76, "France", "MMORPG tactique français culte à la recherche des six œufs de dragon."),
    ("Civilization VI", ["Civ 6", "Civilization"], 2016, ["Stratégie", "Tour par tour"], "Firaxis", ["PC", "PlayStation", "Xbox", "Nintendo", "Mobile"], "Solo & Multi", 88, "États-Unis", "Encore un dernier tour pour mener ta civilisation de l'Antiquité à l'espace."),
    ("The Sims 4", ["Les Sims 4", "Sims 4"], 2014, ["Simulation"], "Maxis", ["PC", "PlayStation", "Xbox"], "Solo", 70, "États-Unis", "Construire des maisons, gérer des vies virtuelles et retirer l'échelle de la piscine."),
    ("Super Mario Bros.", ["Super Mario Bros"], 1985, ["Plateforme"], "Nintendo", ["Nintendo"], "Solo & Multi", 94, "Japon", "Le plombier à moustache saute sur des Goombas pour sauver la princesse."),
    ("Crash Bandicoot", [], 1996, ["Plateforme"], "Naughty Dog", ["PlayStation"], "Solo", 80, "États-Unis", "Un marsupial orange qui tournoie pour casser des caisses TNT et manger des fruits Wumpa."),
    ("Fall Guys", [], 2020, ["Party", "Battle Royale"], "Mediatonic", ["PC", "PlayStation", "Xbox", "Nintendo"], "Multi", 81, "Royaume-Uni", "Des haricots colorés qui s'affrontent sur des parcours d'obstacles déjantés."),
    ("Escape from Tarkov", ["Tarkov"], 2017, ["FPS", "Survie", "Tactique"], "Battlestate Games", ["PC"], "Multi", 80, "Russie", "Extraction shooter ultra réaliste où mourir fait perdre tout ton équipement."),
    ("Left 4 Dead 2", ["L4D2"], 2009, ["FPS", "Coop", "Horreur"], "Valve", ["PC", "Xbox"], "Solo & Multi", 89, "États-Unis", "Quatre survivants traversent des hordes de zombies infectés spéciaux."),
    ("Garry's Mod", ["GMod"], 2006, ["Sandbox", "Party"], "Facepunch", ["PC"], "Solo & Multi", 82, "Royaume-Uni", "Bac à sable physique culte connu pour Prop Hunt, DarkRP et TTT."),
    ("Inscryption", [], 2021, ["Roguelike", "Cartes", "Horreur"], "Daniel Mullins", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo", 85, "Canada", "Un jeu de cartes inquiétant dans une cabane sombre plein de retournements méta."),
    ("Stray", [], 2022, ["Aventure"], "BlueTwelve Studio", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo", 83, "France", "Incarner un chat errant dans une cité cyberpunk peuplée de robots."),
    ("A Plague Tale: Innocence", ["Plague Tale"], 2019, ["Aventure", "Infiltration"], "Asobo Studio", ["PC", "PlayStation", "Xbox", "Nintendo"], "Solo", 81, "France", "Amicia et son petit frère Hugo fuient l'Inquisition et des marées de rats."),
    ("Hades II", ["Hades 2"], 2024, ["Roguelike", "Action-RPG"], "Supergiant Games", ["PC", "Nintendo"], "Solo", 94, "États-Unis", "Mélinoé, princesse des Enfers, affronte le Titan du Temps Chronos."),
    ("Split Fiction", [], 2025, ["Aventure", "Action", "Coop"], "Hazelight", ["PC", "PlayStation", "Xbox"], "Multi", 91, "Suède", "Deux autrices piégées entre leurs mondes de science-fiction et de fantasy en coop."),
]

# Fix title display for Rayman Legends cleanly
RAW_GAMES = [
    ("Rayman Legends", aliases, y, g, s, p, m, mc, c, clue) if t == "Undisputed / Rayman Legends"
    else (t, aliases, y, g, s, p, m, mc, c, clue)
    for (t, aliases, y, g, s, p, m, mc, c, clue) in RAW_GAMES
]


@dataclass(frozen=True)
class GameEntry:
    id: int
    title: str
    aliases: list[str]
    year: int
    genres: list[str]
    studio: str
    platforms: list[str]
    mode: str
    metacritic: int
    country: str
    clue: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "year": self.year,
            "genres": self.genres,
            "studio": self.studio,
            "platforms": self.platforms,
            "mode": self.mode,
            "metacritic": self.metacritic,
            "country": self.country,
            "clue": self.clue,
        }


class GamedleCatalog:
    def __init__(self) -> None:
        self.games: list[GameEntry] = []
        self.by_id: dict[int, GameEntry] = {}
        self._name_index: dict[str, int] = {}
        for idx, (t, aliases, y, g, s, p, m, mc, c, clue) in enumerate(RAW_GAMES, start=1):
            ge = GameEntry(
                id=idx,
                title=t,
                aliases=aliases,
                year=y,
                genres=g,
                studio=s,
                platforms=p,
                mode=m,
                metacritic=mc,
                country=c,
                clue=clue,
            )
            self.games.append(ge)
            self.by_id[idx] = ge
            for label in [t, *aliases]:
                k = normalize_text(label)
                if k:
                    self._name_index[k] = idx

    def pick_random(self, exclude_ids: set[int] | None = None) -> GameEntry:
        ex = exclude_ids or set()
        pool = [g for g in self.games if g.id not in ex] or self.games
        return random.choice(pool)

    def resolve(self, raw_guess: str) -> GameEntry | None:
        k = normalize_text(raw_guess)
        if not k:
            return None
        gid = self._name_index.get(k)
        if gid:
            return self.by_id.get(gid)
        # Try partial unique prefix/title match if exact failed
        for g in self.games:
            if normalize_text(g.title) == k:
                return g
        return None

    def compare(self, target: GameEntry, guess: GameEntry) -> dict[str, Any]:
        cells = compare_dle_entries(GAMEDLE_COLUMNS, target.as_dict(), guess.as_dict())
        return {
            "id": guess.id,
            "title": guess.title,
            "correct": guess.id == target.id,
            "cells": cells,
        }

    def serialize_autocomplete(self) -> list[dict[str, Any]]:
        return [
            {
                "id": g.id,
                "title": g.title,
                "aliases": g.aliases,
                "studio": g.studio,
                "year": g.year,
            }
            for g in sorted(self.games, key=lambda x: x.title.lower())
        ]


GAMEDLE_CATALOG = GamedleCatalog()
