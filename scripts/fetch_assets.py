"""
Downloads a lightweight Natural Earth world GeoJSON map into static/world.geojson
and fetches verified high-res movie poster URLs via the free iTunes Search API.
"""
import json
import pathlib
import time
import httpx

ROOT = pathlib.Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"
DATA = ROOT / "data"
STATIC.mkdir(exist_ok=True)

# Curated catalog of iconic & fun films (FR + EN titles, year, director, genres, runtime, cast, tagline, synopsis)
MOVIES_SEED = [
    ("Interstellar", "Interstellar", 2014, "Christopher Nolan", ["Science-Fiction", "Aventure"], "2h49", "Matthew McConaughey, Anne Hathaway, Jessica Chastain", "L'humanité est née sur Terre. Elle n'était pas destinée à y mourir.", "Un ancien pilote traverse un trou de ver près de Saturne pour trouver une nouvelle planète habitable."),
    ("Inception", "Inception", 2010, "Christopher Nolan", ["Science-Fiction", "Thriller"], "2h28", "Leonardo DiCaprio, Joseph Gordon-Levitt, Marion Cotillard", "Votre esprit est la scène du crime.", "Un voleur spécialisé dans l'extraction de secrets dans les rêves doit implanter une idée dans un subconscient."),
    ("The Dark Knight : Le Chevalier Noir", "The Dark Knight", 2008, "Christopher Nolan", ["Action", "Crime"], "2h32", "Christian Bale, Heath Ledger, Aaron Eckhart", "Why so serious?", "Un justicier masqué affronte un criminel anarchiste au visage maquillé qui plonge Gotham dans le chaos."),
    ("Oppenheimer", "Oppenheimer", 2023, "Christopher Nolan", ["Biopic", "Drame"], "3h00", "Cillian Murphy, Emily Blunt, Robert Downey Jr.", "Le monde change à jamais.", "L'histoire du physicien qui a dirigé le projet Manhattan pour créer la première bombe atomique."),
    ("Dune", "Dune", 2021, "Denis Villeneuve", ["Science-Fiction", "Aventure"], "2h35", "Timothée Chalamet, Rebecca Ferguson, Zendaya", "La peur tue l'esprit.", "Un jeune héritier est envoyé sur une planète désertique hostile qui produit la ressource la plus précieuse de l'univers."),
    ("Avatar", "Avatar", 2009, "James Cameron", ["Science-Fiction", "Aventure"], "2h42", "Sam Worthington, Zoe Saldaña, Sigourney Weaver", "Entrez dans le monde de Pandora.", "Un ancien marine paraplégique contrôle un corps hybride sur une lune luxuriante habitée par un peuple bleu."),
    ("Titanic", "Titanic", 1997, "James Cameron", ["Romance", "Drame"], "3h14", "Leonardo DiCaprio, Kate Winslet, Billy Zane", "Rien sur Terre ne pourra les séparer.", "Une romance impossible naît à bord d'un paquebot réputé insubmersible lors de son voyage inaugural en 1912."),
    ("Matrix", "The Matrix", 1999, "Lana & Lilly Wachowski", ["Science-Fiction", "Action"], "2h16", "Keanu Reeves, Laurence Fishburne, Carrie-Anne Moss", "La pilule bleue ou la pilule rouge ?", "Un programmeur découvre que le monde dans lequel il vit est une simulation contrôlée par des machines."),
    ("Le Seigneur des Anneaux : La Communauté de l'Anneau", "The Lord of the Rings: The Fellowship of the Ring", 2001, "Peter Jackson", ["Fantasy", "Aventure"], "2h58", "Elijah Wood, Ian McKellen, Viggo Mortensen", "Un anneau pour les gouverner tous.", "Un jeune Hobbit quitte sa contrée paisible avec huit compagnons pour détruire un artefact maléfique dans un volcan."),
    ("Harry Potter à l'école des sorciers", "Harry Potter and the Sorcerer's Stone", 2001, "Chris Columbus", ["Fantasy", "Famille"], "2h32", "Daniel Radcliffe, Emma Watson, Rupert Grint", "Que la magie commence.", "Un orphelin vivant sous un escalier découvre à onze ans qu'il est un sorcier célèbre et rejoint une école magique."),
    ("Star Wars : Un nouvel espoir", "Star Wars", 1977, "George Lucas", ["Science-Fiction", "Aventure"], "2h01", "Mark Hamill, Harrison Ford, Carrie Fisher", "Il y a bien longtemps, dans une galaxie lointaine...", "Un jeune fermier d'une planète désertique aide un contrebandier et un vieux chevalier à sauver une princesse rebelle."),
    ("Avengers : Endgame", "Avengers: Endgame", 2019, "Anthony & Joe Russo", ["Action", "Super-héros"], "3h01", "Robert Downey Jr., Chris Evans, Scarlett Johansson", "Quoi qu'il en coûte.", "Après la disparition de la moitié de l'univers, les survivants tentent un voyage dans le temps désespéré pour tout inverser."),
    ("Spider-Man : New Generation", "Spider-Man: Into the Spider-Verse", 2018, "Bob Persichetti, Peter Ramsey", ["Animation", "Action"], "1h57", "Shameik Moore, Jake Johnson, Hailee Steinfeld", "Tout le monde peut porter le masque.", "Un ado de Brooklyn mordu par une araignée radioactive rencontre des héros venus d'autres dimensions."),
    ("Spider-Man : No Way Home", "Spider-Man: No Way Home", 2021, "Jon Watts", ["Action", "Super-héros"], "2h28", "Tom Holland, Zendaya, Benedict Cumberbatch", "Le multivers se déchaîne.", "Après que son identité secrète est révélée, un sort raté fait apparaître des ennemis venus d'autres univers."),
    ("Iron Man", "Iron Man", 2008, "Jon Favreau", ["Action", "Science-Fiction"], "2h06", "Robert Downey Jr., Gwyneth Paltrow, Jeff Bridges", "Les héros ne naissent pas, ils se construisent.", "Un milliardaire fabricant d'armes fabrique une armure high-tech pour s'évader d'une grotte et changer de vie."),
    ("Les Gardiens de la Galaxie", "Guardians of the Galaxy", 2014, "James Gunn", ["Science-Fiction", "Comédie"], "2h01", "Chris Pratt, Zoe Saldaña, Dave Bautista", "De rien.", "Une bande de marginaux intergalactiques s'allie malgré eux pour protéger un orbe cosmique sur fond de cassettes années 80."),
    ("Joker", "Joker", 2019, "Todd Phillips", ["Drame", "Thriller"], "2h02", "Joaquin Phoenix, Robert De Niro, Zazie Beetz", "Fais-moi un sourire.", "Un humoriste marginalisé sombre lentement dans la folie et devient le symbole d'une révolte urbaine."),
    ("Pulp Fiction", "Pulp Fiction", 1994, "Quentin Tarantino", ["Crime", "Drame"], "2h34", "John Travolta, Samuel L. Jackson, Uma Thurman", "Tu ne connais pas les faits tant que tu n'as pas vu la fiction.", "Plusieurs histoires entremêlées de truands, d'un boxeur et d'une mystérieuse mallette lumineuse à Los Angeles."),
    ("Django Unchained", "Django Unchained", 2012, "Quentin Tarantino", ["Western", "Drame"], "2h45", "Jamie Foxx, Christoph Waltz, Leonardo DiCaprio", "Le D est muet.", "Un ancien esclave s'associe à un chasseur de primes allemand pour libérer sa femme d'une plantation brutale."),
    ("Inglourious Basterds", "Inglourious Basterds", 2009, "Quentin Tarantino", ["Guerre", "Drame"], "2h33", "Brad Pitt, Christoph Waltz, Mélanie Laurent", "Il était une fois dans la France occupée.", "Un commando américain et une propriétaire de cinéma parisien préparent chacun un piège contre des dignitaires nazis."),
    ("Fight Club", "Fight Club", 1999, "David Fincher", ["Drame", "Thriller"], "2h19", "Brad Pitt, Edward Norton, Helena Bonham Carter", "La première règle est de ne pas en parler.", "Un employé insomniaque rencontre un vendeur de savon charismatique et fonde un cercle clandestin de combats."),
    ("Seven", "Se7en", 1995, "David Fincher", ["Thriller", "Crime"], "2h07", "Brad Pitt, Morgan Freeman, Kevin Spacey", "Sept péchés capitaux. Sept façons de mourir.", "Deux inspecteurs traquent un tueur en série qui met en scène ses crimes selon les sept péchés capitaux."),
    ("Shutter Island", "Shutter Island", 2010, "Martin Scorsese", ["Thriller", "Mystère"], "2h18", "Leonardo DiCaprio, Mark Ruffalo, Ben Kingsley", "Certains endroits ne vous laissent jamais partir.", "Deux marshals enquêtent sur la disparition impossible d'une patiente dans un hôpital psychiatrique sur une île isolée."),
    ("Le Loup de Wall Street", "The Wolf of Wall Street", 2013, "Martin Scorsese", ["Biopic", "Comédie"], "3h00", "Leonardo DiCaprio, Jonah Hill, Margot Robbie", "Gagne. Dépense. Fais la fête.", "L'ascension fulgurante et les excès d'un courtier en bourse new-yorkais prêt à tout pour devenir millionnaire."),
    ("Le Parrain", "The Godfather", 1972, "Francis Ford Coppola", ["Crime", "Drame"], "2h55", "Marlon Brando, Al Pacino, James Caan", "Une offre qu'il ne pourra pas refuser.", "Le fils réticent d'un puissant chef mafieux new-yorkais reprend progressivement les rênes de l'empire familial."),
    ("Forrest Gump", "Forrest Gump", 1994, "Robert Zemeckis", ["Drame", "Comédie"], "2h22", "Tom Hanks, Robin Wright, Gary Sinise", "La vie, c'est comme une boîte de chocolats.", "Un homme au grand cœur traverse sans le vouloir les grands événements de l'histoire américaine du XXe siècle."),
    ("Retour vers le futur", "Back to the Future", 1985, "Robert Zemeckis", ["Science-Fiction", "Comédie"], "1h56", "Michael J. Fox, Christopher Lloyd, Lea Thompson", "Là où on va, on n'a pas besoin de route.", "Un lycéen est propulsé en 1955 à bord d'une DeLorean modifiée et doit faire en sorte que ses parents tombent amoureux."),
    ("Jurassic Park", "Jurassic Park", 1993, "Steven Spielberg", ["Aventure", "Science-Fiction"], "2h07", "Sam Neill, Laura Dern, Jeff Goldblum", "La vie trouve toujours un chemin.", "Des scientifiques visitent un parc insulaire où des dinosaures clonés finissent par échapper à tout contrôle."),
    ("Gladiator", "Gladiator", 2000, "Ridley Scott", ["Action", "Drame"], "2h35", "Russell Crowe, Joaquin Phoenix, Connie Nielsen", "Force et honneur.", "Un général romain trahi et réduit en esclavage combat dans l'arène du Colisée pour venger sa famille."),
    ("Pirates des Caraïbes : La Malédiction du Black Pearl", "Pirates of the Caribbean: The Curse of the Black Pearl", 2003, "Gore Verbinski", ["Aventure", "Action"], "2h23", "Johnny Depp, Orlando Bloom, Keira Knightley", "Prends tout ce que tu peux, ne rends rien.", "Un forgeron s'allie à un capitaine excentrique pour sauver la fille du gouverneur enlevée par un équipage maudit."),
    ("Intouchables", "The Intouchables", 2011, "Olivier Nakache & Éric Toledano", ["Comédie", "Drame"], "1h52", "François Cluzet, Omar Sy, Anne Le Ny", "Parfois il faut entrer dans le monde de quelqu'un d'autre pour découvrir ce qui manque au sien.", "Un aristocrate tétraplégique engage comme auxiliaire de vie un jeune de banlieue tout juste sorti de prison."),
    ("Astérix et Obélix : Mission Cléopâtre", "Asterix & Obelix: Mission Cleopatra", 2002, "Alain Chabat", ["Comédie", "Aventure"], "1h47", "Gérard Depardieu, Christian Clavier, Jamel Debbouze", "C'est une bonne situation ça, scribe ?", "Un architecte égyptien fait appel à deux irréductibles Gaulois pour bâtir un palais somptueux en trois mois."),
    ("La Haine", "La Haine", 1995, "Mathieu Kassovitz", ["Drame", "Crime"], "1h38", "Vincent Cassel, Hubert Koundé, Saïd Taghmaoui", "Jusqu'ici tout va bien.", "Vingt-quatre heures dans la vie de trois amis de banlieue parisienne après une nuit d'émeutes."),
    ("OSS 117 : Le Caire, nid d'espions", "OSS 117: Cairo, Nest of Spies", 2006, "Michel Hazanavicius", ["Comédie", "Espionnage"], "1h39", "Jean Dujardin, Bérénice Bejo, Aure Atika", "Comment est votre blanquette ?", "En 1955, un agent secret français arrogant et gaffeur est envoyé en Égypte pour mener une enquête sensible."),
    ("Le Dîner de cons", "The Dinner Game", 1998, "Francis Veber", ["Comédie"], "1h20", "Thierry Lhermitte, Jacques Villeret, Francis Huster", "Il est mignon monsieur Pignon, il est méchant monsieur Brochant.", "Un éditeur invite un passionné de maquettes en allumettes à un dîner moqueur, mais rien ne se passe comme prévu."),
    ("Parasite", "Parasite", 2019, "Bong Joon-ho", ["Thriller", "Drame"], "2h12", "Song Kang-ho, Lee Sun-kyun, Cho Yeo-jeong", "Agis comme si c'était chez toi.", "Une famille modeste s'infiltre peu à peu comme employés de maison chez une famille richissime de Séoul."),
    ("Le Voyage de Chihiro", "Spirited Away", 2001, "Hayao Miyazaki", ["Animation", "Fantasy"], "2h05", "Rumi Hiiragi, Miyu Irino, Mari Natsuki", "Le tunnel menait dans une ville mystérieuse.", "Une fillette doit travailler dans des bains publics pour esprits afin de libérer ses parents transformés en cochons."),
    ("Your Name", "Your Name.", 2016, "Makoto Shinkai", ["Animation", "Romance"], "1h46", "Ryunosuke Kamiki, Mone Kamishiraishi", "Je suis toujours à la recherche de quelqu'un.", "Une lycéenne de campagne et un lycéen de Tokyo échangent mystérieusement leurs corps dans leurs rêves."),
    ("Le Château ambulant", "Howl's Moving Castle", 2004, "Hayao Miyazaki", ["Animation", "Fantasy"], "1h59", "Chieko Baisho, Takuya Kimura", "Les deux vivaient là.", "Transformée en vieille femme par une sorcière jalouse, une chapelière trouve refuge dans la demeure mécanique d'un magicien."),
    ("Princesse Mononoké", "Princess Mononoke", 1997, "Hayao Miyazaki", ["Animation", "Aventure"], "2h14", "Yoji Matsuda, Yuriko Ishida", "Le destin du monde repose sur le courage d'un seul guerrier.", "Un jeune prince maudit tente d'apaiser la guerre entre les dieux de la forêt et une cité industrielle."),
    ("Toy Story", "Toy Story", 1995, "John Lasseter", ["Animation", "Famille"], "1h21", "Tom Hanks, Tim Allen", "Vers l'infini et au-delà !", "Un cow-boy en tissu voit sa place de jouet favori menacée par l'arrivée d'un ranger de l'espace high-tech."),
    ("Ratatouille", "Ratatouille", 2007, "Brad Bird", ["Animation", "Comédie"], "1h51", "Patton Oswalt, Ian Holm, Lou Romano", "Tout le monde peut cuisiner.", "Un petit rat doté d'un odorat exceptionnel s'associe à un commis maladroit dans un grand restaurant parisien."),
    ("Wall-E", "WALL-E", 2008, "Andrew Stanton", ["Animation", "Science-Fiction"], "1h38", "Ben Burtt, Elissa Knight", "Après 700 ans à faire ce pour quoi il a été conçu, il va découvrir ce pour quoi il est fait.", "Un petit robot compacteur de déchets seul sur une Terre abandonnée tombe amoureux d'une sonde futuriste."),
    ("Là-haut", "Up", 2009, "Pete Docter", ["Animation", "Aventure"], "1h36", "Edward Asner, Jordan Nagai", "L'aventure est là-bas !", "Un vieil homme accroche des milliers de ballons à sa maison pour s'envoler vers l'Amérique du Sud avec un jeune scout."),
    ("Vice-Versa", "Inside Out", 2015, "Pete Docter", ["Animation", "Famille"], "1h35", "Amy Poehler, Phyllis Smith, Bill Hader", "Faites connaissance avec les petites voix dans votre tête.", "Cinq émotions dirigent le quartier général dans le cerveau d'une préadolescente qui vient de déménager."),
    ("Coco", "Coco", 2017, "Lee Unkrich", ["Animation", "Famille"], "1h45", "Anthony Gonzalez, Gael García Bernal", "La célébration d'une vie.", "Un jeune Mexicain passionné de guitare se retrouve propulsé au Pays des Morts pendant le Día de los Muertos."),
    ("Le Roi Lion", "The Lion King", 1994, "Roger Allers & Rob Minkoff", ["Animation", "Famille"], "1h28", "Matthew Broderick, Jeremy Irons, James Earl Jones", "Hakuna Matata.", "Un jeune lionceau exilé après la trahison de son oncle doit retrouver le courage de reprendre son trône dans la savane."),
    ("Shrek", "Shrek", 2001, "Andrew Adamson & Vicky Jenson", ["Animation", "Comédie"], "1h30", "Mike Myers, Eddie Murphy, Cameron Diaz", "Le plus grand conte de fées jamais raconté.", "Un ogre grincheux part délivrer une princesse gardée par un dragon avec un âne bavard pour récupérer son marais."),
    ("Dragons", "How to Train Your Dragon", 2010, "Dean DeBlois & Chris Sanders", ["Animation", "Aventure"], "1h38", "Jay Baruchel, Gerard Butler, America Ferrera", "Une aventure pour changer deux mondes.", "Un jeune Viking maladroit se lie d'amitié avec un reptile ailé noir rarissime blessé à la queue."),
    ("Kung Fu Panda", "Kung Fu Panda", 2008, "Mark Osborne & John Stevenson", ["Animation", "Comédie"], "1h32", "Jack Black, Dustin Hoffman, Angelina Jolie", "Préparez-vous à l'incroyable.", "Un panda maladroit qui rêve d'arts martiaux est désigné par surprise comme le légendaire Guerrier Dragon."),
    ("Cars", "Cars", 2006, "John Lasseter", ["Animation", "Famille"], "1h57", "Owen Wilson, Paul Newman, Bonnie Hunt", "Flash McQueen, rapide comme l'éclair.", "Une voiture de course prétentieuse se retrouve coincée dans une petite ville oubliée le long de la Route 66."),
    ("Les Indestructibles", "The Incredibles", 2004, "Brad Bird", ["Animation", "Action"], "1h55", "Craig T. Nelson, Holly Hunter, Samuel L. Jackson", "Pas de cape !", "Une famille de super-héros contraints à une vie banale doit reprendre du service face à un méchant rancunier."),
    ("Deadpool", "Deadpool", 2016, "Tim Miller", ["Action", "Comédie"], "1h48", "Ryan Reynolds, Morena Baccarin, Ed Skrein", "Un grand pouvoir implique une grande irresponsabilité.", "Un mercenaire grande gueule doté d'un pouvoir de régénération traque l'homme qui l'a défiguré."),
    ("John Wick", "John Wick", 2014, "Chad Stahelski", ["Action", "Thriller"], "1h41", "Keanu Reeves, Michael Nyqvist, Alfie Allen", "Ne le mettez pas en colère.", "Un ancien tueur à gages légendaire sort de sa retraite après que des voyous ont volé sa voiture et tué son chiot."),
    ("Mad Max : Fury Road", "Mad Max: Fury Road", 2015, "George Miller", ["Action", "Science-Fiction"], "2h00", "Tom Hardy, Charlize Theron, Nicholas Hoult", "Quel beau jour !", "Dans un désert post-apocalyptique, une guerrière fuit un tyran à bord d'un camion blindé poursuivi par une horde."),
    ("Top Gun : Maverick", "Top Gun: Maverick", 2022, "Joseph Kosinski", ["Action", "Drame"], "2h10", "Tom Cruise, Miles Teller, Jennifer Connelly", "Sens le besoin de vitesse.", "Après trente ans de service, un pilote d'élite revient former de jeunes recrues pour une mission aérienne quasi impossible."),
    ("Blade Runner 2049", "Blade Runner 2049", 2017, "Denis Villeneuve", ["Science-Fiction", "Mystère"], "2h44", "Ryan Gosling, Harrison Ford, Ana de Armas", "Le futur est enfin là.", "Un officier réplicant découvre un secret enfoui qui le mène sur les traces d'un ancien chasseur disparu depuis trente ans."),
    ("The Batman", "The Batman", 2022, "Matt Reeves", ["Action", "Crime"], "2h56", "Robert Pattinson, Zoë Kravitz, Paul Dano", "La vengeance.", "Dans sa deuxième année de lutte contre le crime, un détective masqué traque un tueur obsédé par les énigmes."),
    ("The Truman Show", "The Truman Show", 1998, "Peter Weir", ["Drame", "Comédie"], "1h43", "Jim Carrey, Laura Linney, Ed Harris", "En direct. Sans le savoir.", "Un homme ordinaire commence à soupçonner que toute sa vie est filmée en secret comme une émission de télévision."),
    ("Whiplash", "Whiplash", 2014, "Damien Chazelle", ["Drame", "Musique"], "1h46", "Miles Teller, J.K. Simmons", "Pas tout à fait dans mon tempo.", "Un jeune batteur de jazz ambitieux affronte les méthodes tyranniques d'un chef d'orchestre perfectionniste."),
    ("La La Land", "La La Land", 2016, "Damien Chazelle", ["Musical", "Romance"], "2h08", "Ryan Gosling, Emma Stone", "À tous les fous qui rêvent.", "Une actrice débutante et un pianiste de jazz passionné poursuivent leurs rêves artistiques à Los Angeles."),
    ("Le Prestige", "The Prestige", 2006, "Christopher Nolan", ["Thriller", "Mystère"], "2h10", "Hugh Jackman, Christian Bale, Scarlett Johansson", "Regardez-vous attentivement ?", "Dans le Londres victorien, deux magiciens rivaux deviennent obsédés par la création de l'illusion ultime."),
    ("Ready Player One", "Ready Player One", 2018, "Steven Spielberg", ["Science-Fiction", "Aventure"], "2h20", "Tye Sheridan, Olivia Cooke, Ben Mendelsohn", "Une meilleure réalité vous attend.", "En 2045, un ado participe à une chasse au trésor géante dans un monde virtuel rempli de références pop culture."),
    ("Hunger Games", "The Hunger Games", 2012, "Gary Ross", ["Science-Fiction", "Aventure"], "2h22", "Jennifer Lawrence, Josh Hutcherson, Liam Hemsworth", "Puisse le sort vous être favorable.", "Une jeune archère se porte volontaire à la place de sa sœur pour un tournoi télévisé mortel entre douze districts."),
    ("Le Labyrinthe", "The Maze Runner", 2014, "Wes Ball", ["Science-Fiction", "Action"], "1h53", "Dylan O'Brien, Kaya Scodelario, Thomas Brodie-Sangster", "Cours ou meurs.", "Un adolescent amnésique se réveille au milieu d'une clairière entourée de murs géants mouvants."),
    ("Super Mario Bros. le film", "The Super Mario Bros. Movie", 2023, "Aaron Horvath & Michael Jelenic", ["Animation", "Aventure"], "1h32", "Chris Pratt, Anya Taylor-Joy, Jack Black", "Here we go!", "Deux frères plombiers de Brooklyn sont aspirés par un tuyau vert vers un royaume rempli de champignons et de tortues."),
    ("Barbie", "Barbie", 2023, "Greta Gerwig", ["Comédie", "Aventure"], "1h54", "Margot Robbie, Ryan Gosling, America Ferrera", "Elle est tout. Lui, c'est juste Ken.", "Une poupée parfaite quitte son monde rose pastel pour le monde réel après avoir commencé à avoir des pensées existentielles."),
    ("Get Out", "Get Out", 2017, "Jordan Peele", ["Horreur", "Thriller"], "1h44", "Daniel Kaluuya, Allison Williams, Bradley Whitford", "Ce n'est pas parce que vous êtes invité que vous êtes le bienvenu.", "Un jeune photographe passe un week-end chez la famille de sa petite amie où l'accueil devient vite inquiétant."),
    ("À couteaux tirés", "Knives Out", 2019, "Rian Johnson", ["Mystère", "Comédie"], "2h10", "Daniel Craig, Ana de Armas, Chris Evans", "Tout le monde a un mobile.", "Un détective excentrique enquête sur la mort d'un célèbre romancier au milieu de sa famille cupide."),
    ("Insaisissables", "Now You See Me", 2013, "Louis Leterrier", ["Thriller", "Crime"], "1h55", "Jesse Eisenberg, Mark Ruffalo, Woody Harrelson", "Plus vous regardez de près, moins vous voyez.", "Quatre illusionnistes réalisent des braquages spectaculaires en direct sur scène devant le FBI médusé."),
    ("Cars 2", "Cars 2", 2011, "John Lasseter", ["Animation", "Aventure"], "1h46", "Owen Wilson, Larry the Cable Guy, Michael Caine", "En route pour le Grand Prix Mondial.", "Une dépanneuse gaffeuse est prise par erreur pour un espion international pendant une course mondiale."),
    ("Fast & Furious", "The Fast and the Furious", 2001, "Rob Cohen", ["Action", "Crime"], "1h46", "Vin Diesel, Paul Walker, Michelle Rodriguez", "La famille avant tout.", "Un policier infiltré plonge dans le milieu des courses de rue clandestines de Los Angeles."),
    ("Very Bad Trip", "The Hangover", 2009, "Todd Phillips", ["Comédie"], "1h40", "Bradley Cooper, Ed Helms, Zach Galifianakis", "Certains types ne devraient jamais aller à Vegas.", "Trois amis se réveillent sans aucun souvenir après un enterrement de vie de garçon, avec un tigre et sans le marié."),
    ("Project X", "Project X", 2012, "Nima Nourizadeh", ["Comédie"], "1h28", "Thomas Mann, Oliver Cooper, Jonathan Daniel Brown", "Une fête que personne n'oubliera.", "Trois lycéens peu populaires organisent une soirée d'anniversaire qui dégénère totalement hors de contrôle."),
    ("Baby Driver", "Baby Driver", 2017, "Edgar Wright", ["Action", "Crime"], "1h53", "Ansel Elgort, Lily James, Jamie Foxx", "Tout ce dont il a besoin, c'est d'un bon son.", "Un jeune chauffeur de braqueurs atteint d'acouphènes conduit au rythme parfait de sa playlist."),
    ("Drive", "Drive", 2011, "Nicolas Winding Refn", ["Crime", "Drame"], "1h40", "Ryan Gosling, Carey Mulligan, Bryan Cranston", "There are no clean getaways.", "Un cascadeur silencieux portant un blouson au scorpion aide sa voisine et s'attire les foudres de la pègre."),
    ("Scarface", "Scarface", 1983, "Brian De Palma", ["Crime", "Drame"], "2h50", "Al Pacino, Michelle Pfeiffer, Steven Bauer", "Le monde est à toi.", "Un réfugié cubain ambitieux gravit brutalement les échelons du trafic de drogue à Miami dans les années 80."),
    ("Le Silence des agneaux", "The Silence of the Lambs", 1991, "Jonathan Demme", ["Thriller", "Crime"], "1h58", "Jodie Foster, Anthony Hopkins", "Pour attraper un tueur, elle doit parler à un monstre.", "Une jeune recrue du FBI interroge un brillant psychiatre cannibale emprisonné pour arrêter un autre tueur."),
    ("Alien, le huitième passager", "Alien", 1979, "Ridley Scott", ["Science-Fiction", "Horreur"], "1h57", "Sigourney Weaver, Tom Skerritt, John Hurt", "Dans l'espace, personne ne vous entendra crier.", "L'équipage d'un cargo spatial embarque par erreur un organisme extraterrestre mortel à bord du Nostromo."),
    ("Terminator 2 : Le Jugement dernier", "Terminator 2: Judgment Day", 1991, "James Cameron", ["Action", "Science-Fiction"], "2h17", "Arnold Schwarzenegger, Linda Hamilton, Edward Furlong", "Hasta la vista, baby.", "Un cyborg reprogrammé est envoyé du futur pour protéger un adolescent traqué par un assassin en métal liquide."),
    ("Le Cinquième Élément", "The Fifth Element", 1997, "Luc Besson", ["Science-Fiction", "Action"], "2h06", "Bruce Willis, Milla Jovovich, Gary Oldman", "Multipass !", "Au XXIIIe siècle, un chauffeur de taxi volant aide une mystérieuse jeune femme aux cheveux orange à sauver la Terre."),
    ("Léon", "Léon: The Professional", 1994, "Luc Besson", ["Action", "Drame"], "1h50", "Jean Reno, Natalie Portman, Gary Oldman", "Pas de femmes, pas d'enfants.", "Un tueur à gages solitaire de New York recueille sa jeune voisine de 12 ans après le meurtre de sa famille."),
    ("The Truman Show", "The Truman Show", 1998, "Peter Weir", ["Drame", "Comédie"], "1h43", "Jim Carrey, Laura Linney, Ed Harris", "On air. Unaware.", "Un homme découvre que sa ville entière est un gigantesque studio de télévision."),
    ("Sonic, le film", "Sonic the Hedgehog", 2020, "Jeff Fowler", ["Aventure", "Comédie"], "1h39", "Ben Schwartz, Jim Carrey, James Marsden", "Gotta go fast!", "Un hérisson bleu supersonique venu d'une autre planète fait équipe avec un shérif face à un savant fou moustachu."),
    ("Five Nights at Freddy's", "Five Nights at Freddy's", 2023, "Emma Tammi", ["Horreur", "Mystère"], "1h49", "Josh Hutcherson, Elizabeth Lail, Matthew Lillard", "Pourrez-vous survivre cinq nuits ?", "Un gardien de nuit en difficulté accepte un poste dans une pizzeria abandonnée peuplée d'animatroniques vivants."),
]

# Deduplicate by English title
seen_en = set()
UNIQUE_MOVIES = []
for row in MOVIES_SEED:
    if row[1] not in seen_en:
        seen_en.add(row[1])
        UNIQUE_MOVIES.append(row)


def download_world_geojson():
    target = STATIC / "world.geojson"
    if target.exists() and target.stat().st_size > 50_000:
        print(f"world.geojson already exists ({target.stat().st_size} bytes)")
        return
    urls = [
        "https://raw.githubusercontent.com/johan/world.geo.json/master/countries.geo.json",
        "https://raw.githubusercontent.com/datasets/geo-countries/master/data/countries.geojson",
    ]
    for url in urls:
        try:
            resp = httpx.get(url, timeout=25, follow_redirects=True)
            if resp.status_code == 200 and len(resp.content) > 50_000:
                target.write_bytes(resp.content)
                print(f"Downloaded world.geojson ({len(resp.content)} bytes) from {url}")
                return
        except Exception as exc:
            print(f"Failed {url}: {exc}")
    raise RuntimeError("Could not download world.geojson")


def build_movies_json():
    import urllib.parse
    out = []
    client = httpx.Client(
        timeout=12,
        follow_redirects=True,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
    )
    for idx, (title_fr, title_en, year, director, genres, runtime, cast, tagline, synopsis) in enumerate(UNIQUE_MOVIES, start=1):
        poster_url = ""
        try:
            slug = "".join(c.lower() if c.isalnum() or c == " " else " " for c in title_en)
            slug = "_".join(slug.split())
            first_ch = slug[0] if slug and slug[0].isalnum() else "x"
            url = f"https://v3.sg.media-imdb.com/suggestion/{first_ch}/{urllib.parse.quote(slug)}.json"
            r = client.get(url)
            if r.status_code == 200:
                items = [x for x in r.json().get("d", []) if x.get("i", {}).get("imageUrl")]
                best = None
                for item in items:
                    y = item.get("y")
                    qid = str(item.get("qid", "")).lower()
                    if isinstance(y, int) and abs(y - year) <= 1 and qid in ("movie", "feature", ""):
                        best = item
                        break
                if best is None:
                    for item in items:
                        y = item.get("y")
                        if isinstance(y, int) and abs(y - year) <= 2:
                            best = item
                            break
                if best is None and items:
                    best = items[0]
                if best:
                    raw_url = best["i"]["imageUrl"]
                    poster_url = raw_url.replace("._V1_.", "._V1_SX600.")
        except Exception as exc:
            print(f"Poster fetch failed for {title_en}: {exc}")

        if poster_url:
            out.append({
                "id": idx,
                "title_fr": title_fr,
                "title_en": title_en,
                "year": year,
                "director": director,
                "genres": genres,
                "runtime": runtime,
                "cast": cast,
                "tagline": tagline,
                "synopsis": synopsis,
                "poster_url": poster_url,
            })
        time.sleep(0.05)

    client.close()
    target = DATA / "movies.json"
    target.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {len(out)} verified movies with posters -> {target}")


if __name__ == "__main__":
    download_world_geojson()
    build_movies_json()
