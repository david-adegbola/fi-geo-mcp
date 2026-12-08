"""Finnish and Swedish text for the generated landing pages and worked-examples gallery.

English stays the source; these pages link to the English reference pages for detail.
Translations were written without a native-speaker review: corrections are welcome.
"""

from __future__ import annotations

from typing import Any

LANGS = ("fi", "sv")

# Words that appear inside recorded answers (enumerations), by language.
TERMS: dict[str, dict[str, str]] = {
    "en": {},
    "fi": {
        "pine": "mänty",
        "spruce": "kuusi",
        "silver birch": "rauduskoivu",
        "downy birch": "hieskoivu",
        "sea": "meritulva",
        "river": "vesistötulva",
        "water": "vesi",
        "unmapped": "kartoittamaton",
        "till": "moreeni",
        "bedrock": "kallio",
        "coarse_grained": "karkearakeinen",
        "fine_grained": "hienorakeinen",
        "peat": "turve",
        "clay": "savi",
        "forestry_land": "metsätalousmaata",
        "mesic": "tuore kangas",
        "herb-rich": "lehto",
        "herb-rich heath": "lehtomainen kangas",
        "sub-xeric": "kuivahko kangas",
        "xeric": "kuiva kangas",
    },
    "sv": {
        "pine": "tall",
        "spruce": "gran",
        "silver birch": "vårtbjörk",
        "downy birch": "glasbjörk",
        "sea": "havsöversvämning",
        "river": "vattendragsöversvämning",
        "water": "vatten",
        "unmapped": "okarterad",
        "till": "morän",
        "bedrock": "berg",
        "coarse_grained": "grovkornig",
        "fine_grained": "finkornig",
        "peat": "torv",
        "clay": "lera",
        "forestry_land": "skogsbruksmark",
        "mesic": "frisk mo",
        "herb-rich": "lund",
        "herb-rich heath": "lundartad mo",
    },
}

# Sentence templates for the "What the data says" lists. English must match docs_gen's output.
TEMPLATES: dict[str, dict[str, str]] = {
    "en": {
        "yes": "yes",
        "no": "no",
        "status": "Result status: `{status}`.",
        "heritage": "Heritage sites: {flag} — {names}{more}.",
        "heritage_more": " (more exist: raise `limit`)",
        "flood_zone_100": "1/100-year {flood_type} flood zone: yes, depth {depths}.",
        "none_in_area": "{label}: none in the area.",
        "label_protected_area": "Protected areas",
        "label_key_habitat": "Key habitats",
        "label_groundwater_area": "Groundwater areas",
        "label_watercourse": "Watercourses",
        "soil": "Soil map ({scale}): {count} polygons — {kinds}; peat: {peat}.",
        "stands": "{count} forest stands, {area} ha in total; main species: {mix}.",
        "species_code": "code {code}",
        "stands_volume": " Volume {low}–{high} m³/ha (median {median}).",
        "inventory_status": "MS-NFI 2023: {status} at this point.",
        "inventory": (
            "MS-NFI 2023 estimate ({window} m window): {volume} m³/ha, mostly {species}; "
            "age {age} years, height {height} m; site {site}."
        ),
        "inventory_caveat": "Satellite estimates carry large per-pixel errors; "
        "compare with the stand data.",
        "habitats": "Key habitats: {count} recorded ({area} ha).",
        "habitats_none": "Key habitats: none recorded.",
        "notices": "Forest use declarations: {count}{more} found, {live} of the listed in force.",
        "groundwater": "Groundwater areas: {count}.",
        "none": "none",
        "flood_mapped": "Flood mapping covering the area — {mapped}.",
        "flood_zone": "1/{years}-year {flood_type} flood: depth {depths}.",
        "flood_risk_area": "Significant flood risk area: {name}.",
        "weather": (
            "Nearest FMI station {km} km away: snow depth {snow} cm; daily mean "
            "{low}–{high} °C and {rain} mm precipitation over {days} days."
        ),
    },
    "fi": {
        "yes": "kyllä",
        "no": "ei",
        "status": "Tuloksen tila: `{status}`.",
        "heritage": "Kulttuuriperintökohteita: {flag} — {names}{more}.",
        "heritage_more": " (kohteita on enemmän: kasvata `limit`-arvoa)",
        "flood_zone_100": "Tulva-alue (kerran 100 vuodessa, {flood_type}): kyllä, syvyys {depths}.",
        "none_in_area": "{label}: ei alueella.",
        "label_protected_area": "Suojelualueet",
        "label_key_habitat": "Metsälain erityisen tärkeät elinympäristöt",
        "label_groundwater_area": "Pohjavesialueet",
        "label_watercourse": "Vesistöt",
        "soil": "Maaperäkartta ({scale}): {count} kuviota — {kinds}; turvetta: {peat}.",
        "stands": "{count} metsikkökuviota, yhteensä {area} ha; pääpuulajit: {mix}.",
        "species_code": "koodi {code}",
        "stands_volume": " Puuston tilavuus {low}–{high} m³/ha (mediaani {median}).",
        "inventory_status": "MS-NFI 2023: tässä pisteessä {status}.",
        "inventory": (
            "MS-NFI 2023 -arvio ({window} m:n ikkuna): {volume} m³/ha, pääpuulaji {species}; "
            "ikä {age} vuotta, pituus {height} m; kasvupaikka {site}."
        ),
        "inventory_caveat": "Satelliittiarvioissa on suuri pikselikohtainen virhe; "
        "vertaa metsikkökuvioiden tietoihin.",
        "habitats": "Metsälain erityisen tärkeitä elinympäristöjä: {count} ({area} ha).",
        "habitats_none": "Metsälain erityisen tärkeitä elinympäristöjä ei ole kirjattu.",
        "notices": (
            "Metsänkäyttöilmoituksia löytyi {count}{more}; listatuista {live} on voimassa."
        ),
        "groundwater": "Pohjavesialueita: {count}.",
        "none": "ei yhtään",
        "flood_mapped": "Aluetta kattava tulvakartoitus — {mapped}.",
        "flood_zone": "Tulva (kerran {years} vuodessa, {flood_type}): syvyys {depths}.",
        "flood_risk_area": "Merkittävä tulvariskialue: {name}.",
        "weather": (
            "Lähin Ilmatieteen laitoksen asema {km} km:n päässä: lumensyvyys {snow} cm; "
            "vuorokauden keskilämpötila {low}–{high} °C ja sadetta {rain} mm "
            "{days} päivän aikana."
        ),
    },
    "sv": {
        "yes": "ja",
        "no": "nej",
        "status": "Resultatets status: `{status}`.",
        "heritage": "Kulturarvsobjekt: {flag} — {names}{more}.",
        "heritage_more": " (det finns fler: höj `limit`)",
        "flood_zone_100": "Översvämningsområde (en gång på 100 år, {flood_type}): ja, djup "
        "{depths}.",
        "none_in_area": "{label}: inga i området.",
        "label_protected_area": "Skyddsområden",
        "label_key_habitat": "Särskilt viktiga livsmiljöer enligt skogslagen",
        "label_groundwater_area": "Grundvattenområden",
        "label_watercourse": "Vattendrag",
        "soil": "Jordartskarta ({scale}): {count} figurer — {kinds}; torv: {peat}.",
        "stands": "{count} skogsfigurer, sammanlagt {area} ha; huvudträdslag: {mix}.",
        "species_code": "kod {code}",
        "stands_volume": " Virkesvolym {low}–{high} m³/ha (median {median}).",
        "inventory_status": "MS-NFI 2023: {status} på den här punkten.",
        "inventory": (
            "MS-NFI 2023-uppskattning ({window} m fönster): {volume} m³/ha, huvudträdslag "
            "{species}; ålder {age} år, höjd {height} m; växtplats {site}."
        ),
        "inventory_caveat": "Satellituppskattningar har stora fel per pixel; jämför med figurdata.",
        "habitats": "Särskilt viktiga livsmiljöer: {count} registrerade ({area} ha).",
        "habitats_none": "Särskilt viktiga livsmiljöer: inga registrerade.",
        "notices": "Skogsbruksanmälningar: {count}{more} hittades, varav {live} av de listade "
        "gäller.",
        "groundwater": "Grundvattenområden: {count}.",
        "none": "inga",
        "flood_mapped": "Översvämningskartering som täcker området — {mapped}.",
        "flood_zone": "Översvämning (en gång på {years} år, {flood_type}): djup {depths}.",
        "flood_risk_area": "Område med betydande översvämningsrisk: {name}.",
        "weather": (
            "Närmaste FMI-station {km} km bort: snödjup {snow} cm; dygnsmedeltemperatur "
            "{low}–{high} °C och {rain} mm nederbörd under {days} dagar."
        ),
    },
}

SCENARIOS: dict[str, dict[str, dict[str, str]]] = {
    "fi": {
        "plot-screening-senaatintori": {
            "title": "Tontin esiselvitys Helsingin keskustassa",
            "question": (
                "Katselen tonttia Helsingin Senaatintorilla. Onko 300 metrin säteellä "
                "kulttuuriperintökohteita, suojelualueita, tulva-alueita tai pohjavesialueita, "
                "ja millainen maaperä on?"
            ),
        },
        "forest-check-koli": {
            "title": "Metsätarkastelu Kolilla",
            "question": (
                "Mitä avoimet metsätiedot kertovat metsästä 500 metrin säteellä tästä Kolin "
                "lähellä olevasta pisteestä (63,10 N, 29,98 E)? Onko alueella metsälain "
                "erityisen tärkeitä elinympäristöjä tai suunniteltuja hakkuita?"
            ),
        },
        "flood-soil-senaatintori": {
            "title": "Tulva- ja pohjavesitarkastelu Helsingin keskustassa",
            "question": (
                "Onko Helsingin Senaatintori kartoitetulla tulva-alueella tai "
                "pohjavesialueella, ja millainen sää ja lumitilanne lähistöllä on viime "
                "aikoina ollut?"
            ),
        },
    },
    "sv": {
        "plot-screening-senaatintori": {
            "title": "Förhandsgranskning av en tomt i centrala Helsingfors",
            "question": (
                "Jag tittar på en tomt vid Senatstorget i Helsingfors. Finns det "
                "kulturarvsobjekt, skyddsområden, översvämningsområden eller grundvattenområden "
                "inom 300 m, och hurdan är marken?"
            ),
        },
        "forest-check-koli": {
            "title": "Skogsgranskning vid Koli",
            "question": (
                "Vad säger öppna skogsdata om skogen inom 500 m från den här punkten nära Koli "
                "(63,10 N, 29,98 E)? Finns det särskilt viktiga livsmiljöer eller planerade "
                "avverkningar?"
            ),
        },
        "flood-soil-senaatintori": {
            "title": "Översvämnings- och grundvattenkontroll i centrala Helsingfors",
            "question": (
                "Ligger Senatstorget i Helsingfors inom ett karterat översvämningsområde eller "
                "ett grundvattenområde, och hurdant har vädret och snöläget varit i närheten "
                "på sistone?"
            ),
        },
    },
}

UI: dict[str, dict[str, Any]] = {
    "fi": {
        "language_name": "Suomeksi",
        "skip": "Siirry sisältöön",
        "nav_label": "Päävalikko",
        "nav": [
            ("./", "Etusivu"),
            ("./examples.html", "Esimerkit"),
            ("../start.html", "Aloitusopas (en)"),
            ("../tools.html", "Työkalut (en)"),
            ("../datasets.html", "Aineistot (en)"),
            ("../", "In English"),
        ],
        "attribution": (
            "<strong>Aineistojen lähteet:</strong> Sisältää Maanmittauslaitoksen, "
            "Suomen metsäkeskuksen, Luonnonvarakeskuksen (Luke), Suomen ympäristökeskuksen "
            "(Syke), Museoviraston, Geologian tutkimuskeskuksen (GTK) ja Ilmatieteen laitoksen "
            'avoimia aineistoja, lisenssi <a href="https://creativecommons.org/licenses/by/4.0/'
            'deed.fi" rel="noopener">CC BY 4.0</a>, sekä muokattuja Copernicus Sentinel '
            "-aineistoja."
        ),
        "footer": (
            "Sivu on tuotettu automaattisesti (<code>python -m fi_geo_mcp.docs_gen</code>). "
            "Avointa lähdekoodia, MIT-lisenssi. Käännös on tarkistamatta: korjaukset ovat "
            'tervetulleita <a href="https://github.com/david-adegbola/fi-geo-mcp/issues" '
            'rel="noopener">GitHubissa</a>.'
        ),
        "ex_title": "Esimerkit",
        "ex_eyebrow": "Esimerkit · tallennettu oikealta palvelimelta",
        "ex_description": (
            "Tallennettuja kysymyksiä, työkalukutsuja ja vastauksia fi-geo-mcp-palvelimelta."
        ),
        "ex_intro": (
            "Oikeita kysymyksiä, tekoälyavustajan tekemät työkalukutsut ja aineistojen "
            "tarjoajien palauttamat vastaukset, tallennettu ilman API-avainta. Vastaukset "
            "muuttuvat, kun aineistoja päivitetään. Koko vastaukset JSON-muodossa löytyvät "
            '<a href="../examples.html" lang="en">englanninkieliseltä sivulta</a>.'
        ),
        "ex_you_ask": "Kysyt:",
        "ex_calls": "Avustaja kutsuu",
        "ex_findings": "Mitä aineistot kertovat",
        "ex_recorded": "Tallennettu {retrieved} fi-geo-mcp {version}:llä ilman API-avainta. "
        "Lähteet: {sources}.",
        "home_title": "Suomen avoimet paikkatiedot tekoälyavustajille",
        "home_description": (
            "fi-geo-mcp on avoimen lähdekoodin MCP-palvelin, jolla Claude, Cursor ja muut "
            "tekoälyavustajat käyttävät Suomen avoimia paikkatietoja."
        ),
    },
    "sv": {
        "language_name": "På svenska",
        "skip": "Hoppa till innehållet",
        "nav_label": "Huvudmeny",
        "nav": [
            ("./", "Start"),
            ("./examples.html", "Exempel"),
            ("../start.html", "Kom i gång (en)"),
            ("../tools.html", "Verktyg (en)"),
            ("../datasets.html", "Datamängder (en)"),
            ("../", "In English"),
        ],
        "attribution": (
            "<strong>Datakällor:</strong> Innehåller öppna data från Lantmäteriverket, "
            "Finlands skogscentral, Naturresursinstitutet (Luke), Finlands miljöcentral "
            "(Syke), Museiverket, Geologiska forskningscentralen (GTK) och Meteorologiska "
            'institutet, licens <a href="https://creativecommons.org/licenses/by/4.0/deed.sv" '
            'rel="noopener">CC BY 4.0</a>, samt bearbetade Copernicus Sentinel-data.'
        ),
        "footer": (
            "Sidan genereras automatiskt (<code>python -m fi_geo_mcp.docs_gen</code>). "
            "Öppen källkod, MIT-licens. Översättningen är inte granskad: rättelser tas gärna "
            'emot på <a href="https://github.com/david-adegbola/fi-geo-mcp/issues" '
            'rel="noopener">GitHub</a>.'
        ),
        "ex_title": "Exempel",
        "ex_eyebrow": "Exempel · inspelade från den riktiga servern",
        "ex_description": "Inspelade frågor, verktygsanrop och svar från fi-geo-mcp.",
        "ex_intro": (
            "Riktiga frågor, de verktygsanrop som AI-assistenten gör och de svar som "
            "dataleverantörerna gav, inspelade utan API-nyckel. Svaren ändras när data "
            "uppdateras. De fullständiga svaren i JSON-format finns på den "
            '<a href="../examples.html" lang="en">engelska sidan</a>.'
        ),
        "ex_you_ask": "Du frågar:",
        "ex_calls": "Assistenten anropar",
        "ex_findings": "Vad data säger",
        "ex_recorded": "Inspelat {retrieved} med fi-geo-mcp {version}, utan API-nyckel. "
        "Källor: {sources}.",
        "home_title": "Finlands öppna geodata för AI-assistenter",
        "home_description": (
            "fi-geo-mcp är en MCP-server med öppen källkod som låter Claude, Cursor och andra "
            "AI-assistenter använda Finlands öppna geodata."
        ),
    },
}

_CLAUDE_CODE = "claude mcp add fi-geo-mcp -e NLS_API_KEY=your-nls-key -- uvx fi-geo-mcp"
_JSON_CONFIG = """{
  "mcpServers": {
    "fi-geo-mcp": {
      "command": "uvx",
      "args": ["fi-geo-mcp"],
      "env": { "NLS_API_KEY": "your-nls-key" }
    }
  }
}"""
_MCPB = "https://github.com/david-adegbola/fi-geo-mcp/releases/latest/download/fi-geo-mcp.mcpb"

# (badge, question, tools) per language: the same eight questions in both.
_ASK: dict[str, list[tuple[str, str, str]]] = {
    "fi": [
        (
            "open",
            "Selvitä rakentamisen rajoitukset 300 metrin säteellä pisteestä 61,4981 N, 23,7610 E.",
            "get_site_constraints_fi, query_soil_fi",
        ),
        (
            "open",
            "Onko maaperä pisteessä 60,2250 N, 25,0200 E turvetta vai savea?",
            "query_soil_fi",
        ),
        (
            "nls",
            "Mikä kiinteistö on osoitteessa Kirkkokatu 1, Helsinki, ja kuinka suuri se on?",
            "geocode_place_fi, lookup_property_fi",
        ),
        (
            "open",
            "Kuvaile metsää 500 metrin säteellä pisteestä 63,10 N, 29,98 E: puulajit, ikä "
            "ja tilavuus.",
            "query_forest_stands_fi, get_forest_inventory_fi",
        ),
        (
            "open",
            "Onko Kolin (63,10 N, 29,98 E) ympäristöön tehty metsänkäyttöilmoituksia?",
            "query_harvest_notices_fi",
        ),
        (
            "open",
            "Mitä muinaisjäännöksiä ja suojeltuja rakennuksia on Senaatintorin ympärillä?",
            "query_heritage_sites_fi",
        ),
        (
            "open",
            "Onko Helsingin Kauppatori (60,1675 N, 24,9530 E) kerran sadassa vuodessa "
            "toistuvan meritulvan alueella?",
            "query_groundwater_flood_fi",
        ),
        ("open", "Paljonko Rovaniemellä on nyt lunta?", "get_ground_conditions_fi"),
    ],
    "sv": [
        (
            "open",
            "Granska byggbegränsningar inom 300 m från punkten 61,4981 N, 23,7610 E.",
            "get_site_constraints_fi, query_soil_fi",
        ),
        ("open", "Är marken vid 60,2250 N, 25,0200 E torv eller lera?", "query_soil_fi"),
        (
            "nls",
            "Vilken fastighet ligger på Kyrkogatan 1 i Helsingfors, och hur stor är den?",
            "geocode_place_fi, lookup_property_fi",
        ),
        (
            "open",
            "Beskriv skogen inom 500 m från 63,10 N, 29,98 E: trädslag, ålder och volym.",
            "query_forest_stands_fi, get_forest_inventory_fi",
        ),
        (
            "open",
            "Har det gjorts skogsbruksanmälningar runt Koli (63,10 N, 29,98 E)?",
            "query_harvest_notices_fi",
        ),
        (
            "open",
            "Vilka fornlämningar och skyddade byggnader finns runt Senatstorget?",
            "query_heritage_sites_fi",
        ),
        (
            "open",
            "Ligger Salutorget i Helsingfors (60,1675 N, 24,9530 E) inom ett område som "
            "översvämmas av havet en gång på 100 år?",
            "query_groundwater_flood_fi",
        ),
        ("open", "Hur mycket snö finns det i Rovaniemi just nu?", "get_ground_conditions_fi"),
    ],
}

_HOME: dict[str, dict[str, str]] = {
    "fi": {
        "eyebrow": "Avoimen lähdekoodin MCP-palvelin · Python · Docker",
        "lead": (
            "23 vain lukevaa työkalua, joilla Claude, Cursor tai mikä tahansa MCP-asiakas "
            "voi hakea suomalaisia osoitteita ja paikannimiä, kiinteistöjä ja maastoa, "
            "metsikkökuvioita, metsänkäyttöilmoituksia, suojelualueita, "
            "kulttuuriperintökohteita, maaperää, pohjavesi- ja tulva-alueita, piirtää karttoja "
            "ja muuntaa koordinaatteja <code>EPSG:4326</code>- ja <code>EPSG:3067</code> "
            "-järjestelmien välillä."
        ),
        "lead2": (
            "Väärin päin annetut leveys- ja pituusasteet huomataan ennen kuin yhtään pyyntöä "
            "lähetetään. Jokainen vastaus sisältää molemmat koordinaattijärjestelmät ja "
            "aineiston lähteen."
        ),
        "cta_start": "Aloitusopas (englanniksi)",
        "cta_examples": "Katso esimerkit",
        "note": (
            "17 työkalua toimii ilman API-avainta. Viisi Maanmittauslaitoksen työkalua "
            "tarvitsee maksuttoman henkilökohtaisen avaimen "
            '<a href="https://omatili.maanmittauslaitos.fi/" rel="noopener">OmaTilistä</a>; '
            "kasvillisuusindeksi (NDVI) käyttää omaa Copernicus-tiliäsi."
        ),
        "ask_title": "Mitä voit kysyä",
        "ask_intro": (
            "Liitä mikä tahansa näistä kysymyksistä yhdistettyyn tekoälyavustajaan. "
            "Ilman avainta anna koordinaatit tai tunnettu paikka."
        ),
        "badge_open": "Ei avainta",
        "badge_nls": "MML-avain",
        "connect_title": "Yhdistä MCP-asiakas",
        "connect_intro": (
            "Palvelin ajetaan omalla koneella. Tarvitset "
            '<a href="https://docs.astral.sh/uv/" rel="noopener">uv</a>-työkalun '
            "(<code>uvx</code>). Korvaa <code>your-nls-key</code> omalla avaimellasi tai "
            "jätä se pois."
        ),
        "claude_desktop": "Claude Desktop yhdellä klikkauksella: "
        f'<a href="{_MCPB}">laajennus (.mcpb)</a>.',
        "json_label": "Cursor, Windsurf, Claude Desktop",
        "more_title": "Lisätietoa (englanniksi)",
        "more": (
            '<li><a href="../start.html">Aloitusopas</a> askel askeleelta</li>\n'
            '          <li><a href="../tools.html">Työkalut</a>: parametrit, rajat ja '
            "palautetut kentät</li>\n"
            '          <li><a href="../datasets.html">Aineistot</a>: ajantasaisuus, tarkkuus ja '
            "viittaaminen</li>\n"
            '          <li><a href="../guides.html">Oppaat</a>: QGIS, geopandas ja palvelin '
            "tiimille</li>\n"
            '          <li><a href="../limits.html">Rajat ja tietosuoja</a>: mitä '
            "lokitetaan ja mihin tietoja lähetetään</li>"
        ),
        "stamp_foot": "Työkalun <code>transform_coordinates</code> tulos, laskettu paikallisesti",
    },
    "sv": {
        "eyebrow": "MCP-server med öppen källkod · Python · Docker",
        "lead": (
            "23 verktyg som bara läser data och låter Claude, Cursor eller vilken MCP-klient "
            "som helst söka finländska adresser och ortnamn, fastigheter och terräng, "
            "skogsfigurer, skogsbruksanmälningar, skyddsområden, kulturarvsobjekt, jordarter, "
            "grundvatten- och översvämningsområden, rita kartor och omvandla koordinater "
            "mellan <code>EPSG:4326</code> och <code>EPSG:3067</code>."
        ),
        "lead2": (
            "Omkastad latitud och longitud upptäcks innan någon begäran skickas. Varje svar "
            "innehåller båda koordinatsystemen och datakällan."
        ),
        "cta_start": "Kom i gång (på engelska)",
        "cta_examples": "Se exemplen",
        "note": (
            "17 verktyg fungerar utan API-nyckel. De fem verktygen från Lantmäteriverket "
            "behöver en avgiftsfri personlig nyckel från "
            '<a href="https://omatili.maanmittauslaitos.fi/" rel="noopener">OmaTili</a>; '
            "vegetationsindexet (NDVI) använder ditt eget Copernicus-konto."
        ),
        "ask_title": "Vad du kan fråga",
        "ask_intro": (
            "Klistra in någon av de här frågorna i en ansluten AI-assistent. Utan nyckel, "
            "ange koordinater eller en känd plats."
        ),
        "badge_open": "Ingen nyckel",
        "badge_nls": "LMV-nyckel",
        "connect_title": "Anslut en MCP-klient",
        "connect_intro": (
            'Servern körs på din egen dator. Du behöver <a href="https://docs.astral.sh/uv/" '
            'rel="noopener">uv</a> (<code>uvx</code>). Ersätt <code>your-nls-key</code> med '
            "din egen nyckel eller lämna bort den."
        ),
        "claude_desktop": f'Claude Desktop med ett klick: <a href="{_MCPB}">tillägg (.mcpb)</a>.',
        "json_label": "Cursor, Windsurf, Claude Desktop",
        "more_title": "Mer information (på engelska)",
        "more": (
            '<li><a href="../start.html">Kom i gång</a> steg för steg</li>\n'
            '          <li><a href="../tools.html">Verktyg</a>: parametrar, gränser och '
            "returnerade fält</li>\n"
            '          <li><a href="../datasets.html">Datamängder</a>: aktualitet, noggrannhet '
            "och hänvisning</li>\n"
            '          <li><a href="../guides.html">Guider</a>: QGIS, geopandas och en server '
            "för ett team</li>\n"
            '          <li><a href="../limits.html">Gränser och dataskydd</a>: vad som loggas '
            "och vart data skickas</li>"
        ),
        "stamp_foot": "Resultat av <code>transform_coordinates</code>, beräknat lokalt",
    },
}


def render_home_body(lang: str) -> str:
    h, ui = _HOME[lang], UI[lang]
    asks = "\n".join(
        f'              <li><span class="badge{" badge-open" if badge == "open" else ""}">'
        f"{h['badge_open'] if badge == 'open' else h['badge_nls']}</span>"
        f'<p class="ask-q">“{question}”</p><p class="ask-tools">{tools}</p></li>'
        for badge, question, tools in _ASK[lang]
    )
    return f"""    <section class="hero" aria-labelledby="hero-title">
      <div class="container hero-grid">
        <div class="hero-copy">
          <p class="eyebrow">{h["eyebrow"]}</p>
          <h1 id="hero-title">{ui["home_title"]}</h1>
          <p class="lead">
            {h["lead"]}
          </p>
          <p class="lead">
            {h["lead2"]}
          </p>
          <div class="hero-actions">
            <a class="btn btn-primary" href="../start.html">{h["cta_start"]}</a>
            <a class="btn btn-secondary" href="./examples.html">{h["cta_examples"]}</a>
          </div>
          <p class="hero-note">{h["note"]}</p>
        </div>

        <figure class="stamp" aria-labelledby="stamp-caption">
          <figcaption id="stamp-caption" class="stamp-title">Senaatintori, Helsinki</figcaption>
          <dl class="stamp-rows">
            <div>
              <dt>WGS84 · EPSG:4326</dt>
              <dd>60.169520° N, 24.952548° E</dd>
            </div>
            <div>
              <dt>ETRS-TM35FIN · EPSG:3067</dt>
              <dd>N 6 672 051.648, E 386 394.843</dd>
            </div>
          </dl>
          <p class="stamp-foot">{h["stamp_foot"]}</p>
        </figure>
      </div>
    </section>

    <section id="ask" class="section section-sheet" aria-labelledby="ask-title">
      <div class="container">
        <h2 id="ask-title">{h["ask_title"]}</h2>
        <p class="section-intro">{h["ask_intro"]}</p>
        <div class="ask-grid">
          <div class="ask-group">
            <ul class="ask-list" aria-labelledby="ask-title">
{asks}
            </ul>
          </div>
        </div>
      </div>
    </section>

    <section id="connect" class="section" aria-labelledby="connect-title">
      <div class="container">
        <h2 id="connect-title">{h["connect_title"]}</h2>
        <p class="section-intro">{h["connect_intro"]}</p>
        <div class="code-panel">
          <div class="code-head"><span class="code-label" id="cc-label">Claude Code</span></div>
          <pre class="code-block" aria-labelledby="cc-label"><code>{_CLAUDE_CODE}</code></pre>
        </div>
        <div class="code-panel">
          <div class="code-head">
            <span class="code-label" id="json-label">{h["json_label"]}</span>
          </div>
          <pre class="code-block" aria-labelledby="json-label"><code>{_JSON_CONFIG}</code></pre>
        </div>
        <p>{h["claude_desktop"]}</p>
      </div>
    </section>

    <section id="more" class="section section-sheet" aria-labelledby="more-title">
      <div class="container">
        <h2 id="more-title">{h["more_title"]}</h2>
        <ul class="next-list">
          {h["more"]}
        </ul>
      </div>
    </section>"""
