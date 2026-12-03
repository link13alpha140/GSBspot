"""
Download all sovereign country flags (PNG w640 from flagcdn.com) and build data/flags.json
with crisp French/English names, aliases, capitals, regions, and difficulty tiers.
"""
from __future__ import annotations

import asyncio
import json
import pathlib
import sys

import httpx

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from data.borders import BORDER_GRAPH

FLAGS_DIR = ROOT / "data" / "flags"
FLAGS_JSON = ROOT / "data" / "flags.json"

REGION_FR = {
    "Europe": "Europe",
    "Asia": "Asie",
    "Africa": "Afrique",
    "Americas": "Amériques",
    "Oceania": "Océanie",
    "Antarctic": "Antarctique",
}

# Iconic / super recognizable flags (Easy tier)
EASY_CODES = {
    "FR", "US", "GB", "DE", "ES", "IT", "PT", "BE", "NL", "CH", "SE", "NO", "DK", "FI", "IE",
    "PL", "GR", "TR", "RU", "UA", "AT", "CZ", "RO", "HR", "IS",
    "CA", "MX", "BR", "AR", "CO", "CL", "PE", "CU", "JM", "UY",
    "JP", "CN", "KR", "IN", "TH", "VN", "ID", "PH", "SA", "IL", "AE", "PK", "IR", "KP", "SG",
    "AU", "NZ",
    "MA", "DZ", "TN", "EG", "ZA", "NG", "SN", "CM", "CI", "KE", "GH", "ET", "CD", "ML",
}

# French common-name overrides where RestCountries uses overly formal/long names
FR_OVERRIDES = {
    "US": "États-Unis",
    "GB": "Royaume-Uni",
    "KR": "Corée du Sud",
    "KP": "Corée du Nord",
    "CD": "RD Congo",
    "CG": "Congo",
    "CI": "Côte d'Ivoire",
    "CZ": "Tchéquie",
    "NL": "Pays-Bas",
    "AE": "Émirats arabes unis",
    "ZA": "Afrique du Sud",
    "NZ": "Nouvelle-Zélande",
    "SA": "Arabie saoudite",
    "DO": "République dominicaine",
    "CF": "République centrafricaine",
    "BA": "Bosnie-Herzégovine",
    "MK": "Macédoine du Nord",
    "PS": "Palestine",
    "TW": "Taïwan",
    "XK": "Kosovo",
    "VA": "Vatican",
    "SZ": "Eswatini",
    "CV": "Cap-Vert",
    "TL": "Timor oriental",
    "GQ": "Guinée équatoriale",
    "GW": "Guinée-Bissau",
    "PG": "Papouasie-Nouvelle-Guinée",
    "SS": "Soudan du Sud",
    "ST": "Sao Tomé-et-Principe",
    "TT": "Trinité-et-Tobago",
    "AG": "Antigua-et-Barbuda",
    "KN": "Saint-Christophe-et-Niévès",
    "LC": "Sainte-Lucie",
    "VC": "Saint-Vincent-et-les-Grenadines",
    "SB": "Îles Salomon",
    "MH": "Îles Marshall",
    "FM": "Micronésie",
    "BN": "Brunei",
    "MM": "Birmanie",
    "LA": "Laos",
    "SY": "Syrie",
    "IR": "Iran",
    "RU": "Russie",
    "MD": "Moldavie",
    "TZ": "Tanzanie",
    "VN": "Viêt Nam",
    "BO": "Bolivie",
    "VE": "Venezuela",
}

EXTRA_ALIASES = {
    "US": ["USA", "Etats Unis", "America", "United States of America"],
    "GB": ["UK", "Grande-Bretagne", "Great Britain", "United Kingdom"],
    "NL": ["Hollande", "Holland"],
    "CZ": ["République tchèque", "Czech Republic"],
    "CD": ["RDC", "République démocratique du Congo", "DRC", "Congo-Kinshasa"],
    "CG": ["Congo-Brazzaville", "Republic of the Congo"],
    "CI": ["Ivory Coast"],
    "KR": ["South Korea", "Corée"],
    "KP": ["North Korea"],
    "MM": ["Myanmar", "Burma"],
    "VA": ["Cité du Vatican", "Vatican City", "Saint-Siège"],
    "TR": ["Turquie", "Türkiye", "Turkey"],
    "AE": ["EAU", "UAE", "Dubaï"],
    "CH": ["Suisse", "Switzerland"],
    "VN": ["Vietnam"],
    "SZ": ["Swaziland"],
    "MK": ["Macédoine", "Macedonia"],
    "RU": ["Russian Federation"],
    "TW": ["Taiwan"],
    "PS": ["State of Palestine"],
}


async def download_flag(client: httpx.AsyncClient, sem: asyncio.Semaphore, code: str) -> bool:
    out_path = FLAGS_DIR / f"{code.lower()}.png"
    if out_path.exists() and out_path.stat().st_size > 200:
        return True
    async with sem:
        url = f"https://flagcdn.com/w640/{code.lower()}.png"
        try:
            r = await client.get(url, timeout=15)
            if r.status_code == 200 and len(r.content) > 200:
                out_path.write_bytes(r.content)
                return True
        except Exception:
            pass
    return False


async def main() -> None:
    FLAGS_DIR.mkdir(parents=True, exist_ok=True)
    async with httpx.AsyncClient(follow_redirects=True, timeout=20) as client:
        r = await client.get(
            "https://raw.githubusercontent.com/mledoze/countries/master/countries.json"
        )
        r.raise_for_status()
        raw_countries = r.json()

        selected = []
        for item in raw_countries:
            code = str(item.get("cca2") or "").upper()
            if len(code) != 2:
                continue
            indep = item.get("independent")
            if not indep and code not in ("PS", "TW", "XK"):
                continue

            name_en = str((item.get("name") or {}).get("common") or code).strip()
            fr_raw = str(((item.get("translations") or {}).get("fra") or {}).get("common") or name_en).strip()
            border_c = BORDER_GRAPH.countries.get(code)
            name_fr = FR_OVERRIDES.get(code) or (border_c.name_fr if border_c else fr_raw)

            capitals = item.get("capital") or []
            capital = str(capitals[0]) if capitals else ""
            region = REGION_FR.get(str(item.get("region") or ""), str(item.get("region") or ""))
            area = float(item.get("area") or 0)

            aliases = list(EXTRA_ALIASES.get(code, []))
            if fr_raw and fr_raw.lower() != name_fr.lower() and fr_raw not in aliases:
                aliases.append(fr_raw)
            if border_c and border_c.name_en.lower() != name_en.lower() and border_c.name_en not in aliases:
                aliases.append(border_c.name_en)

            if code in EASY_CODES:
                diff = "easy"
            elif area >= 150_000 or region == "Europe":
                diff = "medium"
            else:
                diff = "hard"

            selected.append({
                "code": code,
                "name_fr": name_fr,
                "name_en": name_en,
                "aliases": aliases,
                "region": region,
                "capital": capital,
                "difficulty": diff,
            })

        sem = asyncio.Semaphore(16)
        tasks = [download_flag(client, sem, c["code"]) for c in selected]
        results = await asyncio.gather(*tasks)

        final_list = [c for c, ok in zip(selected, results) if ok]
        final_list.sort(key=lambda x: x["name_fr"].lower())
        FLAGS_JSON.write_text(json.dumps(final_list, ensure_ascii=False, indent=2), encoding="utf-8")

        counts: dict[str, int] = {}
        for c in final_list:
            counts[c["difficulty"]] = counts.get(c["difficulty"], 0) + 1
        total_bytes = sum((FLAGS_DIR / f"{c['code'].lower()}.png").stat().st_size for c in final_list)
        print(f"Downloaded {len(final_list)} flags ({total_bytes / 1024 / 1024:.2f} MB) | {counts}")


if __name__ == "__main__":
    asyncio.run(main())
