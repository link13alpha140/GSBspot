"""
Rankspot — Blind-rank 5 contenders (1 to 5) revealed one by one before seeing what comes next!
Multiplayer twist: once everyone locks in their blind Top 5, reveal everyone's rankings side-by-side
and award consensus / alignment points based on how closely your ranking matches the room's average!
"""
from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass(frozen=True)
class RankCategory:
    id: int
    title: str
    items: list[str]


RAW_CATEGORIES: list[tuple[str, list[str]]] = [
    ("Meilleurs plats du monde", ["Pizza", "Sushi", "Burger", "Tacos", "Ramen", "Pâtes carbonara", "Couscous", "Kebab", "Raclette", "Crêpes", "Paella", "Lasagnes"]),
    ("Meilleurs super-pouvoirs", ["Téléportation", "Voler", "Invisibilité", "Arrêter le temps", "Lire dans les pensées", "Super-vitesse", "Régénération", "Télékinésie", "Métamorphose", "Parler aux animaux"]),
    ("Meilleurs jeux vidéo cultes", ["Minecraft", "GTA V", "Zelda Breath of the Wild", "Fortnite", "Red Dead Redemption 2", "Elden Ring", "Mario Kart", "Valorant", "League of Legends", "FIFA / EA FC", "Cyberpunk 2077", "Hollow Knight"]),
    ("Meilleurs animés / mangas", ["One Piece", "Naruto", "Dragon Ball", "L'Attaque des Titans", "Death Note", "Demon Slayer", "Jujutsu Kaisen", "Hunter x Hunter", "Fullmetal Alchemist", "Chainsaw Man", "Solo Leveling", "Bleach"]),
    ("Meilleures sagas cinéma", ["Star Wars", "Le Seigneur des Anneaux", "Harry Potter", "Marvel / Avengers", "Batman (Nolan)", "Spider-Man", "Fast & Furious", "Jurassic Park", "Pirates des Caraïbes", "Dune", "Matrix", "Toy Story"]),
    ("Meilleures boissons", ["Eau fraîche", "Coca-Cola", "Ice Tea", "Jus d'orange", "Chocolat chaud", "Café", "Limonade", "Oasis", "Milkshake", "Matcha", "Red Bull", "Smoothie mangue"]),
    ("Meilleurs desserts", ["Tiramisu", "Crème brûlée", "Fondant au chocolat", "Tarte aux fraises", "Glace", "Crêpe Nutella", "Cookie chaud", "Éclair au chocolat", "Mousse au chocolat", "Cheesecake", "Macarons", "Gaufre"]),
    ("Destinations de voyage de rêve", ["Japon", "Islande", "New York", "Italie", "Grèce", "Maldives", "Canada", "Australie", "Brésil", "Thaïlande", "Suisse", "Norvège"]),
    ("Meilleurs sports à regarder", ["Football", "Basketball (NBA)", "Formule 1", "Tennis", "MMA / UFC", "Boxe", "Rugby", "Athlétisme", "Natation", "Volley-ball", "E-sport", "Ski alpin"]),
    ("Pires trucs au lycée / en cours", ["Contrôle surprise", "Cours de 8h le lundi", "Exposé oral devant la classe", "Oublier sa calculatrice", "Panne de Wi-Fi", "Travail de groupe où tu fais tout", "Cantine ratée", "Devoir maison le dimanche soir", "Rendre copie avec 4/20", "Pluie en EPS"]),
    ("Meilleurs genres musicaux", ["Rap FR", "Rap US", "Pop", "Rock", "Électro / House", "R&B", "Métal", "Jazz", "Classique", "K-Pop", "Phonk", "OST / Bandes originales"]),
    ("Meilleurs animaux de compagnie", ["Chien", "Chat", "Lapin", "Furet", "Perroquet", "Tortue", "Hamster", "Cheval", "Hérisson", "Axolotl"]),
    ("Objets indispensables sur une île déserte", ["Couteau suisse", "Briquet", "Gourde filtrante", "Hamac", "Boussole", "Tente", "Panneau solaire", "Canne à pêche", "Trousse de secours", "Casserole"]),
    ("Meilleures séries TV", ["Breaking Bad", "Stranger Things", "Game of Thrones", "Arcane", "The Walking Dead", "Peaky Blinders", "La Casa de Papel", "Squid Game", "The Boys", "Prison Break", "The Last of Us", "Dark"]),
    ("Meilleurs snacks cinéma / soirée", ["Pop-corn sucré", "Pop-corn salé", "Nachos fromage", "Chips barbecue", "M&M's", "Haribo", "Pringles", "Maltesers", "Bretzels", "Cacahuètes"]),
    ("Meilleurs fruits", ["Fraise", "Mangue", "Cerise", "Pastèque", "Framboise", "Pêche", "Raisin", "Ananas", "Banane", "Pomme", "Kiwi", "Melon"]),
    ("Meilleures applications du quotidien", ["YouTube", "Discord", "Spotify", "Instagram", "TikTok", "WhatsApp", "Google Maps", "Netflix", "Twitch", "Snapchat"]),
    ("Meilleurs méchants de fiction", ["Dark Vador", "Le Joker", "Thanos", "Voldemort", "Sauron", "Madara", "Freezer", "Sukuna", "Homelander", "Bowser", "Sephiroth", "Magneto"]),
    ("Meilleures matières scolaires", ["Sport (EPS)", "Informatique / NSI", "Histoire", "Maths", "Physique-Chimie", "Anglais", "SVT", "Géographie", "Arts plastiques", "Philosophie"]),
    ("Meilleures périodes de l'année", ["Vacances d'été", "Noël", "Nouvel An", "Vacances au ski", "Halloween", "Printemps", "Pont de mai", "Rentrée (enfin les potes)", "Anniversaire", "Week-end de 3 jours"]),
]

RANK_CATEGORIES: list[RankCategory] = [
    RankCategory(id=i + 1, title=t, items=items)
    for i, (t, items) in enumerate(RAW_CATEGORIES)
]


def pick_rank_round(exclude_ids: set[int] | None = None) -> tuple[RankCategory, list[str]]:
    ex = exclude_ids or set()
    pool = [c for c in RANK_CATEGORIES if c.id not in ex] or RANK_CATEGORIES
    cat = random.choice(pool)
    contenders = random.sample(cat.items, 5)
    return cat, contenders


def score_rank_consensus(all_rankings: dict[str, list[str | None]]) -> dict[str, int]:
    """
    all_rankings: player_id -> list of 5 item names (index 0 = #1, index 4 = #5).
    Awards 500 base + up to 500 alignment points with the room's average rank (or 800 solo).
    """
    completed = {pid: r for pid, r in all_rankings.items() if len(r) == 5 and all(r)}
    if not completed:
        return {}
    if len(completed) == 1:
        only_pid = next(iter(completed))
        return {only_pid: 800}

    # Compute average slot (0..4) per item across all players
    item_slots: dict[str, list[int]] = {}
    for ranking in completed.values():
        for slot, item in enumerate(ranking):
            if item:
                item_slots.setdefault(item, []).append(slot)
    avg_slot = {it: sum(vals) / len(vals) for it, vals in item_slots.items()}

    scores: dict[str, int] = {}
    for pid, ranking in completed.items():
        total_err = 0.0
        for slot, item in enumerate(ranking):
            if item and item in avg_slot:
                total_err += abs(slot - avg_slot[item])
        # Max theoretical avg error across 5 slots is ~12; 0 error = perfect consensus!
        alignment = max(0.0, 1.0 - (total_err / 10.0))
        scores[pid] = int(round(500 + alignment * 500))
    return scores
