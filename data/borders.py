"""
Borderspot — Complete land-border graph (~145 connected countries) with French & English names,
fuzzy alias matching, BFS shortest-path solver, and curated multiplayer round generator.
"""
from __future__ import annotations

import random
import unicodedata
from collections import deque
from dataclasses import dataclass


def normalize_text(value: str) -> str:
    nfkd = unicodedata.normalize("NFKD", value.strip().lower())
    no_accents = "".join(c for c in nfkd if not unicodedata.combining(c))
    cleaned = "".join(c if c.isalnum() or c.isspace() else " " for c in no_accents)
    return " ".join(cleaned.split())


@dataclass(frozen=True)
class Country:
    code: str          # ISO-3166-1 alpha-2 (uppercase)
    iso3: str          # ISO-3166-1 alpha-3 (matches Natural Earth / GeoJSON)
    name_fr: str
    name_en: str
    flag: str
    region: str
    aliases: tuple[str, ...] = ()


# Comprehensive world countries with real land borders (bidirectionalized automatically below)
RAW_COUNTRIES: list[tuple[str, str, str, str, str, str, tuple[str, ...], list[str]]] = [
    # --- EUROPE ---
    ("PT", "PRT", "Portugal", "Portugal", "🇵🇹", "Europe", (), ["ES"]),
    ("ES", "ESP", "Espagne", "Spain", "🇪🇸", "Europe", (), ["PT", "FR", "AD", "MA"]),
    ("AD", "AND", "Andorre", "Andorra", "🇦🇩", "Europe", (), ["ES", "FR"]),
    ("FR", "FRA", "France", "France", "🇫🇷", "Europe", (), ["ES", "AD", "BE", "LU", "DE", "CH", "IT", "MC"]),
    ("MC", "MCO", "Monaco", "Monaco", "🇲🇨", "Europe", (), ["FR"]),
    ("BE", "BEL", "Belgique", "Belgium", "🇧🇪", "Europe", (), ["FR", "LU", "DE", "NL"]),
    ("NL", "NLD", "Pays-Bas", "Netherlands", "🇳🇱", "Europe", ("Hollande", "Holland", "Pays Bas"), ["BE", "DE"]),
    ("LU", "LUX", "Luxembourg", "Luxembourg", "🇱🇺", "Europe", (), ["FR", "BE", "DE"]),
    ("DE", "DEU", "Allemagne", "Germany", "🇩🇪", "Europe", (), ["FR", "BE", "NL", "LU", "DK", "PL", "CZ", "AT", "CH"]),
    ("DK", "DNK", "Danemark", "Denmark", "🇩🇰", "Europe", (), ["DE"]),
    ("CH", "CHE", "Suisse", "Switzerland", "🇨🇭", "Europe", (), ["FR", "DE", "AT", "LI", "IT"]),
    ("LI", "LIE", "Liechtenstein", "Liechtenstein", "🇱🇮", "Europe", (), ["CH", "AT"]),
    ("IT", "ITA", "Italie", "Italy", "🇮🇹", "Europe", (), ["FR", "CH", "AT", "SI", "SM", "VA"]),
    ("SM", "SMR", "Saint-Marin", "San Marino", "🇸🇲", "Europe", ("Saint Marin",), ["IT"]),
    ("VA", "VAT", "Vatican", "Vatican City", "🇻🇦", "Europe", ("Saint-Siege",), ["IT"]),
    ("AT", "AUT", "Autriche", "Austria", "🇦🇹", "Europe", (), ["DE", "CZ", "SK", "HU", "SI", "IT", "CH", "LI"]),
    ("CZ", "CZE", "Tchéquie", "Czechia", "🇨🇿", "Europe", ("Republique Tcheque", "Czech Republic"), ["DE", "PL", "SK", "AT"]),
    ("PL", "POL", "Pologne", "Poland", "🇵🇱", "Europe", (), ["DE", "CZ", "SK", "UA", "BY", "LT", "RU"]),
    ("SK", "SVK", "Slovaquie", "Slovakia", "🇸🇰", "Europe", (), ["CZ", "PL", "UA", "HU", "AT"]),
    ("HU", "HUN", "Hongrie", "Hungary", "🇭🇺", "Europe", (), ["AT", "SK", "UA", "RO", "RS", "HR", "SI"]),
    ("SI", "SVN", "Slovénie", "Slovenia", "🇸🇮", "Europe", (), ["IT", "AT", "HU", "HR"]),
    ("HR", "HRV", "Croatie", "Croatia", "🇭🇷", "Europe", (), ["SI", "HU", "RS", "BA", "ME"]),
    ("BA", "BIH", "Bosnie-Herzégovine", "Bosnia and Herzegovina", "🇧🇦", "Europe", ("Bosnie", "Bosnia"), ["HR", "RS", "ME"]),
    ("RS", "SRB", "Serbie", "Serbia", "🇷🇸", "Europe", (), ["HU", "RO", "BG", "MK", "XK", "ME", "BA", "HR"]),
    ("ME", "MNE", "Monténégro", "Montenegro", "🇲🇪", "Europe", (), ["HR", "BA", "RS", "XK", "AL"]),
    ("XK", "XKX", "Kosovo", "Kosovo", "🇽🇰", "Europe", (), ["RS", "ME", "AL", "MK"]),
    ("AL", "ALB", "Albanie", "Albania", "🇦🇱", "Europe", (), ["ME", "XK", "MK", "GR"]),
    ("MK", "MKD", "Macédoine du Nord", "North Macedonia", "🇲🇰", "Europe", ("Macedoine", "Macedonia"), ["RS", "BG", "GR", "AL", "XK"]),
    ("GR", "GRC", "Grèce", "Greece", "🇬🇷", "Europe", (), ["AL", "MK", "BG", "TR"]),
    ("BG", "BGR", "Bulgarie", "Bulgaria", "🇧🇬", "Europe", (), ["RO", "RS", "MK", "GR", "TR"]),
    ("RO", "ROU", "Roumanie", "Romania", "🇷🇴", "Europe", (), ["UA", "MD", "BG", "RS", "HU"]),
    ("MD", "MDA", "Moldavie", "Moldova", "🇲🇩", "Europe", (), ["RO", "UA"]),
    ("UA", "UKR", "Ukraine", "Ukraine", "🇺🇦", "Europe", (), ["PL", "SK", "HU", "RO", "MD", "BY", "RU"]),
    ("BY", "BLR", "Biélorussie", "Belarus", "🇧🇾", "Europe", ("Belarus",), ["PL", "LT", "LV", "RU", "UA"]),
    ("LT", "LTU", "Lituanie", "Lithuania", "🇱🇹", "Europe", (), ["LV", "BY", "PL", "RU"]),
    ("LV", "LVA", "Lettonie", "Latvia", "🇱🇻", "Europe", (), ["EE", "RU", "BY", "LT"]),
    ("EE", "EST", "Estonie", "Estonia", "🇪🇪", "Europe", (), ["RU", "LV"]),
    ("FI", "FIN", "Finlande", "Finland", "🇫🇮", "Europe", (), ["SE", "NO", "RU"]),
    ("SE", "SWE", "Suède", "Sweden", "🇸🇪", "Europe", (), ["NO", "FI"]),
    ("NO", "NOR", "Norvège", "Norway", "🇳🇴", "Europe", (), ["SE", "FI", "RU"]),
    ("RU", "RUS", "Russie", "Russia", "🇷🇺", "Europe/Asie", (), ["NO", "FI", "EE", "LV", "LT", "PL", "BY", "UA", "GE", "AZ", "KZ", "CN", "MN", "KP"]),
    ("GB", "GBR", "Royaume-Uni", "United Kingdom", "🇬🇧", "Europe", ("UK", "Angleterre", "Grande-Bretagne"), ["IE"]),
    ("IE", "IRL", "Irlande", "Ireland", "🇮🇪", "Europe", (), ["GB"]),

    # --- CAUCASE / MOYEN-ORIENT / ASIE ---
    ("TR", "TUR", "Turquie", "Turkey", "🇹🇷", "Asie/Europe", ("Turkiye",), ["GR", "BG", "GE", "AM", "AZ", "IR", "IQ", "SY"]),
    ("GE", "GEO", "Géorgie", "Georgia", "🇬🇪", "Asie", (), ["RU", "AZ", "AM", "TR"]),
    ("AM", "ARM", "Arménie", "Armenia", "🇦🇲", "Asie", (), ["GE", "AZ", "IR", "TR"]),
    ("AZ", "AZE", "Azerbaïdjan", "Azerbaijan", "🇦🇿", "Asie", (), ["RU", "GE", "AM", "IR", "TR"]),
    ("SY", "SYR", "Syrie", "Syria", "🇸🇾", "Moyen-Orient", (), ["TR", "IQ", "JO", "IL", "LB"]),
    ("LB", "LBN", "Liban", "Lebanon", "🇱🇧", "Moyen-Orient", (), ["SY", "IL"]),
    ("IL", "ISR", "Israël", "Israel", "🇮🇱", "Moyen-Orient", (), ["LB", "SY", "JO", "PS", "EG"]),
    ("PS", "PSE", "Palestine", "Palestine", "🇵🇸", "Moyen-Orient", (), ["IL", "JO", "EG"]),
    ("JO", "JOR", "Jordanie", "Jordan", "🇯🇴", "Moyen-Orient", (), ["SY", "IQ", "SA", "IL", "PS"]),
    ("IQ", "IRQ", "Irak", "Iraq", "🇮🇶", "Moyen-Orient", ("Iraq",), ["TR", "IR", "KW", "SA", "JO", "SY"]),
    ("KW", "KWT", "Koweït", "Kuwait", "🇰🇼", "Moyen-Orient", (), ["IQ", "SA"]),
    ("SA", "SAU", "Arabie saoudite", "Saudi Arabia", "🇸🇦", "Moyen-Orient", ("Arabie",), ["JO", "IQ", "KW", "QA", "AE", "OM", "YE"]),
    ("QA", "QAT", "Qatar", "Qatar", "🇶🇦", "Moyen-Orient", (), ["SA"]),
    ("AE", "ARE", "Émirats arabes unis", "United Arab Emirates", "🇦🇪", "Moyen-Orient", ("EAU", "UAE", "Emirats"), ["SA", "OM"]),
    ("OM", "OMN", "Oman", "Oman", "🇴🇲", "Moyen-Orient", (), ["AE", "SA", "YE"]),
    ("YE", "YEM", "Yémen", "Yemen", "🇾🇪", "Moyen-Orient", (), ["SA", "OM"]),
    ("IR", "IRN", "Iran", "Iran", "🇮🇷", "Asie", (), ["TR", "AM", "AZ", "TM", "AF", "PK", "IQ"]),
    ("TM", "TKM", "Turkménistan", "Turkmenistan", "🇹🇲", "Asie", (), ["KZ", "UZ", "AF", "IR"]),
    ("KZ", "KAZ", "Kazakhstan", "Kazakhstan", "🇰🇿", "Asie", (), ["RU", "CN", "KG", "UZ", "TM"]),
    ("UZ", "UZB", "Ouzbékistan", "Uzbekistan", "🇺🇿", "Asie", (), ["KZ", "KG", "TJ", "AF", "TM"]),
    ("KG", "KGZ", "Kirghizistan", "Kyrgyzstan", "🇰🇬", "Asie", (), ["KZ", "CN", "TJ", "UZ"]),
    ("TJ", "TJK", "Tadjikistan", "Tajikistan", "🇹🇯", "Asie", (), ["KG", "CN", "AF", "UZ"]),
    ("AF", "AFG", "Afghanistan", "Afghanistan", "🇦🇫", "Asie", (), ["IR", "TM", "UZ", "TJ", "CN", "PK"]),
    ("PK", "PAK", "Pakistan", "Pakistan", "🇵🇰", "Asie", (), ["IR", "AF", "CN", "IN"]),
    ("IN", "IND", "Inde", "India", "🇮🇳", "Asie", (), ["PK", "CN", "NP", "BT", "BD", "MM"]),
    ("NP", "NPL", "Népal", "Nepal", "🇳🇵", "Asie", (), ["CN", "IN"]),
    ("BT", "BTN", "Bhoutan", "Bhutan", "🇧🇹", "Asie", (), ["CN", "IN"]),
    ("BD", "BGD", "Bangladesh", "Bangladesh", "🇧🇩", "Asie", (), ["IN", "MM"]),
    ("MM", "MMR", "Birmanie", "Myanmar", "🇲🇲", "Asie", ("Myanmar",), ["BD", "IN", "CN", "LA", "TH"]),
    ("CN", "CHN", "Chine", "China", "🇨🇳", "Asie", (), ["RU", "MN", "KP", "VN", "LA", "MM", "IN", "BT", "NP", "PK", "AF", "TJ", "KG", "KZ"]),
    ("MN", "MNG", "Mongolie", "Mongolia", "🇲🇳", "Asie", (), ["RU", "CN"]),
    ("KP", "PRK", "Corée du Nord", "North Korea", "🇰🇵", "Asie", (), ["CN", "RU", "KR"]),
    ("KR", "KOR", "Corée du Sud", "South Korea", "🇰🇷", "Asie", (), ["KP"]),
    ("VN", "VNM", "Viêt Nam", "Vietnam", "🇻🇳", "Asie", ("Viet Nam",), ["CN", "LA", "KH"]),
    ("LA", "LAO", "Laos", "Laos", "🇱🇦", "Asie", (), ["CN", "VN", "KH", "TH", "MM"]),
    ("KH", "KHM", "Cambodge", "Cambodia", "🇰🇭", "Asie", (), ["TH", "LA", "VN"]),
    ("TH", "THA", "Thaïlande", "Thailand", "🇹🇭", "Asie", (), ["MM", "LA", "KH", "MY"]),
    ("MY", "MYS", "Malaisie", "Malaysia", "🇲🇾", "Asie", (), ["TH", "ID", "BN"]),
    ("BN", "BRN", "Brunei", "Brunei", "🇧🇳", "Asie", (), ["MY"]),
    ("ID", "IDN", "Indonésie", "Indonesia", "🇮🇩", "Asie", (), ["MY", "PG", "TL"]),
    ("PG", "PNG", "Papouasie-Nouvelle-Guinée", "Papua New Guinea", "🇵🇬", "Océanie", ("Papouasie",), ["ID"]),
    ("TL", "TLS", "Timor oriental", "Timor-Leste", "🇹🇱", "Asie", ("East Timor",), ["ID"]),

    # --- AFRIQUE ---
    ("MA", "MAR", "Maroc", "Morocco", "🇲🇦", "Afrique", (), ["DZ", "EH", "ES"]),
    ("EH", "ESH", "Sahara occidental", "Western Sahara", "🇪🇭", "Afrique", ("West Sahara", "Sahara"), ["MA", "DZ", "MR"]),
    ("DZ", "DZA", "Algérie", "Algeria", "🇩🇿", "Afrique", (), ["MA", "EH", "TN", "LY", "NE", "ML", "MR"]),
    ("TN", "TUN", "Tunisie", "Tunisia", "🇹🇳", "Afrique", (), ["DZ", "LY"]),
    ("LY", "LBY", "Libye", "Libya", "🇱🇾", "Afrique", (), ["TN", "DZ", "NE", "TD", "SD", "EG"]),
    ("EG", "EGY", "Égypte", "Egypt", "🇪🇬", "Afrique", (), ["LY", "SD", "IL", "PS"]),
    ("MR", "MRT", "Mauritanie", "Mauritania", "🇲🇷", "Afrique", (), ["EH", "DZ", "ML", "SN"]),
    ("SN", "SEN", "Sénégal", "Senegal", "🇸🇳", "Afrique", (), ["MR", "ML", "GN", "GW", "GM"]),
    ("GM", "GMB", "Gambie", "Gambia", "🇬🇲", "Afrique", (), ["SN"]),
    ("GW", "GNB", "Guinée-Bissau", "Guinea-Bissau", "🇬🇼", "Afrique", (), ["SN", "GN"]),
    ("GN", "GIN", "Guinée", "Guinea", "🇬🇳", "Afrique", (), ["GW", "SN", "ML", "CI", "LR", "SL"]),
    ("SL", "SLE", "Sierra Leone", "Sierra Leone", "🇸🇱", "Afrique", (), ["GN", "LR"]),
    ("LR", "LBR", "Liberia", "Liberia", "🇱🇷", "Afrique", (), ["SL", "GN", "CI"]),
    ("CI", "CIV", "Côte d'Ivoire", "Ivory Coast", "🇨🇮", "Afrique", ("Cote d Ivoire", "Cote d'Ivoire"), ["LR", "GN", "ML", "BF", "GH"]),
    ("ML", "MLI", "Mali", "Mali", "🇲🇱", "Afrique", (), ["DZ", "NE", "BF", "CI", "GN", "SN", "MR"]),
    ("BF", "BFA", "Burkina Faso", "Burkina Faso", "🇧🇫", "Afrique", ("Burkina",), ["ML", "NE", "BJ", "TG", "GH", "CI"]),
    ("GH", "GHA", "Ghana", "Ghana", "🇬🇭", "Afrique", (), ["CI", "BF", "TG"]),
    ("TG", "TGO", "Togo", "Togo", "🇹🇬", "Afrique", (), ["GH", "BF", "BJ"]),
    ("BJ", "BEN", "Bénin", "Benin", "🇧🇯", "Afrique", (), ["TG", "BF", "NE", "NG"]),
    ("NE", "NER", "Niger", "Niger", "🇳🇪", "Afrique", (), ["DZ", "LY", "TD", "NG", "BJ", "BF", "ML"]),
    ("NG", "NGA", "Nigeria", "Nigeria", "🇳🇬", "Afrique", ("Nigéria",), ["BJ", "NE", "TD", "CM"]),
    ("TD", "TCD", "Tchad", "Chad", "🇹🇩", "Afrique", (), ["LY", "SD", "CF", "CM", "NG", "NE"]),
    ("CM", "CMR", "Cameroun", "Cameroon", "🇨🇲", "Afrique", (), ["NG", "TD", "CF", "CG", "GA", "GQ"]),
    ("GQ", "GNQ", "Guinée équatoriale", "Equatorial Guinea", "🇬🇶", "Afrique", (), ["CM", "GA"]),
    ("GA", "GAB", "Gabon", "Gabon", "🇬🇦", "Afrique", (), ["GQ", "CM", "CG"]),
    ("CG", "COG", "République du Congo", "Republic of the Congo", "🇨🇬", "Afrique", ("Congo", "Congo-Brazzaville"), ["GA", "CM", "CF", "CD", "AO"]),
    ("CF", "CAF", "République centrafricaine", "Central African Republic", "🇨🇫", "Afrique", ("Centrafrique",), ["TD", "SD", "SS", "CD", "CG", "CM"]),
    ("SD", "SDN", "Soudan", "Sudan", "🇸🇩", "Afrique", (), ["EG", "ER", "ET", "SS", "CF", "TD", "LY"]),
    ("SS", "SSD", "Soudan du Sud", "South Sudan", "🇸🇸", "Afrique", (), ["SD", "ET", "KE", "UG", "CD", "CF"]),
    ("ER", "ERI", "Érythrée", "Eritrea", "🇪🇷", "Afrique", (), ["SD", "ET", "DJ"]),
    ("DJ", "DJI", "Djibouti", "Djibouti", "🇩🇯", "Afrique", (), ["ER", "ET", "SO"]),
    ("ET", "ETH", "Éthiopie", "Ethiopia", "🇪🇹", "Afrique", (), ["ER", "DJ", "SO", "KE", "SS", "SD"]),
    ("SO", "SOM", "Somalie", "Somalia", "🇸🇴", "Afrique", (), ["DJ", "ET", "KE"]),
    ("KE", "KEN", "Kenya", "Kenya", "🇰🇪", "Afrique", (), ["ET", "SO", "TZ", "UG", "SS"]),
    ("UG", "UGA", "Ouganda", "Uganda", "🇺🇬", "Afrique", (), ["SS", "KE", "TZ", "RW", "CD"]),
    ("RW", "RWA", "Rwanda", "Rwanda", "🇷🇼", "Afrique", (), ["UG", "TZ", "BI", "CD"]),
    ("BI", "BDI", "Burundi", "Burundi", "🇧🇮", "Afrique", (), ["RW", "TZ", "CD"]),
    ("CD", "COD", "RD Congo", "Democratic Republic of the Congo", "🇨🇩", "Afrique", ("RDC", "Congo Kinshasa", "Congo-Kinshasa"), ["CG", "CF", "SS", "UG", "RW", "BI", "TZ", "ZM", "AO"]),
    ("TZ", "TZA", "Tanzanie", "Tanzania", "🇹🇿", "Afrique", (), ["KE", "UG", "RW", "BI", "CD", "ZM", "MW", "MZ"]),
    ("AO", "AGO", "Angola", "Angola", "🇦🇴", "Afrique", (), ["CG", "CD", "ZM", "NA"]),
    ("ZM", "ZMB", "Zambie", "Zambia", "🇿🇲", "Afrique", (), ["CD", "TZ", "MW", "MZ", "ZW", "BW", "NA", "AO"]),
    ("MW", "MWI", "Malawi", "Malawi", "🇲🇼", "Afrique", (), ["TZ", "MZ", "ZM"]),
    ("MZ", "MOZ", "Mozambique", "Mozambique", "🇲🇿", "Afrique", (), ["TZ", "MW", "ZM", "ZW", "ZA", "SZ"]),
    ("ZW", "ZWE", "Zimbabwe", "Zimbabwe", "🇿🇼", "Afrique", (), ["ZM", "MZ", "ZA", "BW"]),
    ("BW", "BWA", "Botswana", "Botswana", "🇧🇼", "Afrique", (), ["NA", "ZM", "ZW", "ZA"]),
    ("NA", "NAM", "Namibie", "Namibia", "🇳🇦", "Afrique", (), ["AO", "ZM", "BW", "ZA"]),
    ("ZA", "ZAF", "Afrique du Sud", "South Africa", "🇿🇦", "Afrique", (), ["NA", "BW", "ZW", "MZ", "SZ", "LS"]),
    ("SZ", "SWZ", "Eswatini", "Eswatini", "🇸🇿", "Afrique", ("Swaziland",), ["ZA", "MZ"]),
    ("LS", "LSO", "Lesotho", "Lesotho", "🇱🇸", "Afrique", (), ["ZA"]),

    # --- AMÉRIQUES ---
    ("CA", "CAN", "Canada", "Canada", "🇨🇦", "Amérique", (), ["US"]),
    ("US", "USA", "États-Unis", "United States", "🇺🇸", "Amérique", ("USA", "Etats Unis", "America", "Amerique"), ["CA", "MX"]),
    ("MX", "MEX", "Mexique", "Mexico", "🇲🇽", "Amérique", (), ["US", "GT", "BZ"]),
    ("BZ", "BLZ", "Belize", "Belize", "🇧🇿", "Amérique", (), ["MX", "GT"]),
    ("GT", "GTM", "Guatemala", "Guatemala", "🇬🇹", "Amérique", (), ["MX", "BZ", "HN", "SV"]),
    ("SV", "SLV", "Salvador", "El Salvador", "🇸🇻", "Amérique", ("El Salvador",), ["GT", "HN"]),
    ("HN", "HND", "Honduras", "Honduras", "🇭🇳", "Amérique", (), ["GT", "SV", "NI"]),
    ("NI", "NIC", "Nicaragua", "Nicaragua", "🇳🇮", "Amérique", (), ["HN", "CR"]),
    ("CR", "CRI", "Costa Rica", "Costa Rica", "🇨🇷", "Amérique", (), ["NI", "PA"]),
    ("PA", "PAN", "Panama", "Panama", "🇵🇦", "Amérique", (), ["CR", "CO"]),
    ("CO", "COL", "Colombie", "Colombia", "🇨🇴", "Amérique", (), ["PA", "VE", "BR", "PE", "EC"]),
    ("VE", "VEN", "Venezuela", "Venezuela", "🇻🇪", "Amérique", (), ["CO", "BR", "GY"]),
    ("GY", "GUY", "Guyana", "Guyana", "🇬🇾", "Amérique", (), ["VE", "BR", "SR"]),
    ("SR", "SUR", "Suriname", "Suriname", "🇸🇷", "Amérique", (), ["GY", "BR"]),
    ("EC", "ECU", "Équateur", "Ecuador", "🇪🇨", "Amérique", (), ["CO", "PE"]),
    ("PE", "PER", "Pérou", "Peru", "🇵🇪", "Amérique", (), ["EC", "CO", "BR", "BO", "CL"]),
    ("BR", "BRA", "Brésil", "Brazil", "🇧🇷", "Amérique", (), ["CO", "VE", "GY", "SR", "PE", "BO", "PY", "AR", "UY"]),
    ("BO", "BOL", "Bolivie", "Bolivia", "🇧🇴", "Amérique", (), ["PE", "BR", "PY", "AR", "CL"]),
    ("PY", "PRY", "Paraguay", "Paraguay", "🇵🇾", "Amérique", (), ["BO", "BR", "AR"]),
    ("CL", "CHL", "Chili", "Chile", "🇨🇱", "Amérique", (), ["PE", "BO", "AR"]),
    ("AR", "ARG", "Argentine", "Argentina", "🇦🇷", "Amérique", (), ["CL", "BO", "PY", "BR", "UY"]),
    ("UY", "URY", "Uruguay", "Uruguay", "🇺🇾", "Amérique", (), ["BR", "AR"]),
]


MICROSTATE_PINS: dict[str, tuple[float, float]] = {
    # (lon, lat) for pin rendering on tiny countries not visible at 110m map scale
    "AD": (1.52, 42.55),
    "MC": (7.42, 43.73),
    "SM": (12.45, 43.94),
    "VA": (12.45, 41.90),
    "LI": (9.55, 47.16),
}

DIFFICULTY_ORDER: tuple[str, ...] = ("easy", "medium", "hard", "expert", "impossible")

DIFFICULTY_LABELS: dict[str, str] = {
    "easy": "Facile",
    "medium": "Moyen",
    "hard": "Difficile",
    "expert": "Expert",
    "impossible": "Impossible",
}

DIFFICULTY_RANGES: dict[str, tuple[int, int]] = {
    "easy": (1, 2),
    "medium": (3, 3),
    "hard": (4, 5),
    "expert": (6, 7),
    "impossible": (8, 16),
}


class BorderGraph:
    def __init__(self) -> None:
        self.countries: dict[str, Country] = {}
        self.adj: dict[str, set[str]] = {}
        self.alias_index: dict[str, str] = {}

        for code, iso3, name_fr, name_en, flag, region, aliases, _ in RAW_COUNTRIES:
            c = Country(code, iso3, name_fr, name_en, flag, region, aliases)
            self.countries[code] = c
            self.adj[code] = set()
            for alias in (name_fr, name_en, code, iso3, *aliases):
                self.alias_index[normalize_text(alias)] = code

        # Ensure strict symmetry on all borders
        for code, _, _, _, _, _, _, neighbors in RAW_COUNTRIES:
            for nb in neighbors:
                if nb in self.countries and nb != code:
                    self.adj[code].add(nb)
                    self.adj[nb].add(code)

        # Precompute ALL valid route pairs grouped by difficulty (6,200+ unique pairs!)
        self._pairs_by_difficulty: dict[str, list[tuple[str, str]]] = {d: [] for d in DIFFICULTY_ORDER}
        micro = {"AD", "MC", "SM", "VA", "LI", "BN", "SZ", "LS", "GM", "GW", "GQ", "DJ", "BZ", "TL", "EH"}
        pool = [c for c in self.countries if c not in micro and len(self.adj[c]) >= 2]
        for i, a in enumerate(pool):
            # Single BFS from `a` finds distances to all other countries in O(V+E)
            dist_map = self._bfs_distances(a)
            for b in pool[i + 1:]:
                d = dist_map.get(b)
                if d is None:
                    continue
                hops = d - 1  # number of intermediate countries between a and b
                for diff_key, (lo, hi) in DIFFICULTY_RANGES.items():
                    if lo <= hops <= hi:
                        self._pairs_by_difficulty[diff_key].append((a, b))
                        break

    def _bfs_distances(self, start_code: str) -> dict[str, int]:
        dist: dict[str, int] = {start_code: 0}
        q: deque[str] = deque([start_code])
        while q:
            cur = q.popleft()
            cd = dist[cur]
            for nb in self.adj[cur]:
                if nb not in dist:
                    dist[nb] = cd + 1
                    q.append(nb)
        return dist

    def resolve_country(self, query: str) -> Country | None:
        norm = normalize_text(query)
        if not norm:
            return None
        code = self.alias_index.get(norm)
        if code:
            return self.countries[code]
        return None

    def shortest_path(self, start_code: str, end_code: str) -> list[str] | None:
        if start_code not in self.adj or end_code not in self.adj:
            return None
        if start_code == end_code:
            return [start_code]
        q: deque[list[str]] = deque([[start_code]])
        seen = {start_code}
        while q:
            path = q.popleft()
            last = path[-1]
            for nb in self.adj[last]:
                if nb == end_code:
                    return path + [nb]
                if nb not in seen:
                    seen.add(nb)
                    q.append(path + [nb])
        return None

    def _zero_one_bfs(self, source: str, free_nodes: set[str]) -> dict[str, int]:
        """
        0-1 BFS returning the minimum number of UNGUESSED intermediate countries
        needed to reach every node strictly from `source` (excluding `source` and destination themselves).
        """
        dist: dict[str, int] = {source: 0}
        dq: deque[str] = deque([source])
        while dq:
            cur = dq.popleft()
            cur_d = dist[cur]
            for nb in self.adj.get(cur, ()):
                step_cost = 0 if nb in free_nodes else 1
                nd = cur_d + step_cost
                if nd < dist.get(nb, 999_999):
                    dist[nb] = nd
                    if step_cost == 0:
                        dq.appendleft(nb)
                    else:
                        dq.append(nb)
        return dist

    def evaluate_guess(self, start: str, end: str, already_guessed: set[str], candidate: str) -> str:
        """
        Authentic Borderspot classification:
        - 'tick'  (✓): candidate lies on a shortest remaining route between start and end
        - 'wave'  (~): candidate costs a short detour (+1 or +2 extra countries)
        - 'cross' (✕): candidate is off course (+3 or more extra countries, or disconnected)
        """
        free_nodes = already_guessed | {start, end}
        dist_from_start = self._zero_one_bfs(start, free_nodes)
        best_remaining = dist_from_start.get(end, 999_999)
        if best_remaining >= 999_999:
            return "cross"

        dist_from_end = self._zero_one_bfs(end, free_nodes)
        d_sc = dist_from_start.get(candidate, 999_999)
        d_ce = dist_from_end.get(candidate, 999_999)
        if d_sc >= 999_999 or d_ce >= 999_999:
            return "cross"

        # Note: candidate itself was counted with cost 1 in BOTH d_sc and d_ce (since candidate not in free_nodes),
        # so the total unguessed countries on the best start -> candidate -> end route is (d_sc + d_ce - 1).
        via_candidate = d_sc + d_ce - 1
        extra = via_candidate - best_remaining
        if extra <= 0:
            return "tick"
        if extra <= 2:
            return "wave"
        return "cross"

    def is_connected_to_target(self, visited: set[str], start: str, target: str) -> bool:
        """True if start reaches target through countries in (visited | {start, target})."""
        allowed = visited | {start, target}
        q: deque[str] = deque([start])
        seen = {start}
        while q:
            cur = q.popleft()
            for nb in self.adj[cur]:
                if nb == target:
                    return True
                if nb in allowed and nb not in seen:
                    seen.add(nb)
                    q.append(nb)
        return False

    @staticmethod
    def max_guesses_for_hops(optimal_hops: int) -> int:
        if optimal_hops <= 2:
            return optimal_hops + 4
        if optimal_hops <= 3:
            return optimal_hops + 4
        if optimal_hops <= 5:
            return optimal_hops + 5
        if optimal_hops <= 7:
            return optimal_hops + 5
        return optimal_hops + 6

    def pick_fun_round(
        self,
        difficulty: str = "easy",
        exclude_pairs: set[tuple[str, str]] | None = None,
    ) -> tuple[str, str, list[str]]:
        """Picks a fresh, varied start->end pair from the full 6,200+ precomputed pair pool."""
        exclude = exclude_pairs or set()
        candidates = self._pairs_by_difficulty.get(difficulty) or self._pairs_by_difficulty["easy"]
        fresh = [pair for pair in candidates if pair not in exclude and (pair[1], pair[0]) not in exclude]
        pool = fresh if fresh else candidates
        a, b = random.choice(pool)
        if random.random() < 0.5:
            a, b = b, a
        path = self.shortest_path(a, b) or ["FR", "DE", "PL"]
        return a, b, path

    def serialize_catalog(self) -> list[dict]:
        return [
            {
                "code": c.code,
                "iso3": c.iso3,
                "name_fr": c.name_fr,
                "name_en": c.name_en,
                "flag": c.flag,
                "region": c.region,
                "pin": list(MICROSTATE_PINS[c.code]) if c.code in MICROSTATE_PINS else None,
            }
            for c in sorted(self.countries.values(), key=lambda x: x.name_fr)
        ]


BORDER_GRAPH = BorderGraph()
