"""Official Metsäkeskus code lists for the forest tools, with labels.

Finnish and Swedish labels are copied from the Metsärekisteri code lists on
koodistot.suomi.fi (registry "metsarek"; schemes named in CODE_LIST_SOURCES). English labels
are fi-geo-mcp translations; the registry publishes none. Cutting methods 13 and 19 exist only
in the draft list hakkuun_toteuttamistapa v1.1 (old codes from paper declarations) but occur
in the live data. Regenerate with care: codes are matched as strings ("02", not 2).
"""

from __future__ import annotations

# (fi, sv, en); a missing label is None.
Labels = tuple[str | None, str | None, str | None]

CODE_LIST_SOURCES: dict[str, list[str]] = {
    "tree_species": ["paapuulaji-v_1_0"],
    "fertility_class": ["kasvupaikkaluokka-v_1_0"],
    "development_class": ["kehitysluokka-v_1_0"],
    "cutting_purpose": ["hakkuun_tarkoitus-v_1_0"],
    "cutting_method": ["hakkuun_toteuttamistapa-v_1_0", "hakkuun_toteuttamistapa-v_1_1"],
    "cutting_restriction": ["hakkuun_rajoitus-v_1_0"],
    "habitat_type": ["elinymparistokoodit-v_1_0"],
    "habitat_subtype": ["elinympariston_lisamaare-v_1_0"],
}

TREE_SPECIES: dict[str, Labels] = {
    "1": ("Mänty", "Tall", "Scots pine"),
    "2": ("Kuusi", "Gran", "Norway spruce"),
    "3": ("Rauduskoivu", "Vårtbjörk", "Silver birch"),
    "4": ("Hieskoivu", "Glasbjörk", "Downy birch"),
    "5": ("Haapa", "Asp", "Aspen"),
    "6": ("Harmaaleppä", "Gråal", "Grey alder"),
    "7": ("Tervaleppä", "Klibbal", "Black alder"),
    "8": ("Muu havupuu", "Annat barrträdslag", "Other conifer"),
    "9": ("Muu lehtipuu", "Annat lövträdslag", "Other broadleaf"),
    "10": ("Douglaskuusi", "Douglasgran", "Douglas fir"),
    "11": ("Kataja", "En", "Juniper"),
    "12": ("Kontortamänty", "Contortatall", "Lodgepole pine"),
    "13": ("Kynäjalava", "Vresalm", "European white elm"),
    "14": ("Lehtikuusi", "Lärkträd", "Larch"),
    "15": ("Metsälehmus", "Skogslind", "Small-leaved lime"),
    "16": ("Mustakuusi", "Svartgran", "Black spruce"),
    "17": ("Paju", "Vide", "Willow"),
    "18": ("Pihlaja", "Rönn", "Rowan"),
    "19": ("Pihta", "Pichtagran", "Fir"),
    "20": ("Raita", "Sälg", "Goat willow"),
    "21": ("Saarni", "Ask", "Ash"),
    "22": ("Sembramänty", "Cembratall", "Swiss stone pine"),
    "23": ("Serbiankuusi", "Omorikagran", "Serbian spruce"),
    "24": ("Tammi", "Ek", "Oak"),
    "25": ("Tuomi", "Hägg", "Bird cherry"),
    "26": ("Vaahtera", "Lönn", "Norway maple"),
    "27": ("Visakoivu", "Masurbjörk", "Curly birch"),
    "28": ("Vuorijalava", "Skogsalm", "Wych elm"),
    "29": ("Lehtipuu", "Lövträd", "Broadleaf (species not specified)"),
    "30": ("Havupuu", "Barrträd", "Conifer (species not specified)"),
}

FERTILITY_CLASS: dict[str, Labels] = {
    "1": (
        "Lehto, letto ja lehtomainen suo (ja ruohoturvekangas)",
        "Lund, motsvarande torvmark (och örttorvmo)",
        "Grove, rich fen or grove-like mire (and herb-rich peatland forest)",
    ),
    "2": (
        "Lehtomainen kangas, vastaava suo ja ruohoturvekangas",
        "Lundartad mo, motsvarande torvmark och örttorvmo",
        "Grove-like heath forest, corresponding mire or herb-rich peatland forest",
    ),
    "3": (
        "Tuore kangas, vastaava suo ja mustikkaturvekangas",
        "Frisk mo, motsvarande torvmark och blåbärstorvmo",
        "Fresh heath forest, corresponding mire or bilberry peatland forest",
    ),
    "4": (
        "Kuivahko kangas,vastaava suo ja puolukkaturvekangas",
        "Torr mo, motsvarande torvmark och lingontorvmo",
        "Rather dry heath forest, corresponding mire or lingonberry peatland forest",
    ),
    "5": (
        "Kuiva kangas, vastaava suo ja varputurvekangas",
        "Karg mo, motsvarande torvmark och ristorvmo",
        "Dry heath forest, corresponding mire or dwarf-shrub peatland forest",
    ),
    "6": (
        "Karukkokangas, vastaava suo (ja jäkäläturvekangas)",
        "Lavmo, motsvarande torvmark och lavtorvmo",
        "Barren heath forest, corresponding mire (or lichen peatland forest)",
    ),
    "7": ("Kalliomaa ja hietikko", "Bergbundna marker och sandfält", "Rocky or sandy ground"),
    "8": ("Lakimetsä ja tunturi", "Skog i höjdläge och fjäll", "Hilltop forest or fell"),
}

DEVELOPMENT_CLASS: dict[str, Labels] = {
    "02": ("Nuori kasvatusmetsikkö", "Klenare gallringsbestånd", "Young thinning stand"),
    "03": ("Varttunut kasvatusmetsikkö", "Grövre gallringsbestånd", "Advanced thinning stand"),
    "04": ("Uudistuskypsä metsikkö", "Förnyelsemogen skog", "Mature stand, ready for regeneration"),
    "05": ("Suojuspuumetsikkö", "Bestånd i skärmställning", "Shelterwood stand"),
    "A0": ("Aukea", "Kalmark", "Open area (cleared)"),
    "ER": ("Eri-ikäisrakenteinen metsikkö", "Olikåldrigt bestånd", "Uneven-aged stand"),
    "S0": ("Siemenpuumetsikkö", "Bestånd i fröträdsställning", "Seed-tree stand"),
    "T1": ("Taimikko alle 1,3 m", "Yngre plantbestånd", "Seedling stand under 1.3 m"),
    "T2": ("Taimikko yli 1,3 m", "Äldre plantbestånd", "Seedling stand over 1.3 m"),
    "Y1": (
        "Ylispuustoinen taimikko",
        "Plantbestånd med överståndare",
        "Seedling stand with overstorey trees",
    ),
}

CUTTING_PURPOSE: dict[str, Labels] = {
    "1": (
        "Kasvatushakkuu, tasaikäinen",
        "Beståndsvårdande avverkning, likåldrig skog",
        "Intermediate cutting, even-aged forest",
    ),
    "2": (
        "Kasvatushakkuu, eri-ikäinen",
        "Beståndsvårdande avverkning, olikåldrig skog",
        "Intermediate cutting, uneven-aged forest",
    ),
    "3": ("Uudistushakkuu", "Förnyelseavverkning", "Regeneration cutting"),
    "4": ("Erityishakkuu", "Specialavverkning", "Special cutting"),
    "5": ("Maankäytönmuodon muutos", "Ändring av markanvändningsslag", "Change of land use"),
    "6": ("Metsätuhoalue", "Skogsskadeområde", "Forest damage area"),
}

CUTTING_METHOD: dict[str, Labels] = {
    "1": ("Ylispuiden poisto", "Avlägsnande av överståndare", "Removal of overstorey trees"),
    "2": ("Ensiharvennus", "Förstagallring", "First thinning"),
    "3": ("Harvennushakkuu", "Gallringsavverkning", "Thinning"),
    "4": ("Kaistalehakkuu", "Teghuggning", "Strip cutting"),
    "5": ("Avohakkuu", "Kalavverkning", "Clear cutting"),
    "6": ("Verhopuuhakkuu", "Avverkning i lågskärmställning", "Nurse-tree cutting"),
    "7": ("Suojuspuuhakkuu", "Avverkning i skärmställning", "Shelterwood cutting"),
    "8": ("Siemenpuuhakkuu", "Avverkning i fröträdsställning", "Seed-tree cutting"),
    "9": (
        "Erityishakkuu, maankäyttömuodon muutokseen johtava",
        "Specialavverkning som leder till ändring av  markanvändningsslag",
        "Special cutting leading to a change of land use",
    ),
    "11": (
        "Erityishakkuu, Metsälain 5b §:n mukainen",
        "Specialavverkning enligt 5b § i skogslagen",
        "Special cutting under section 5b of the Forest Act",
    ),
    "12": (
        "Poimintaluonteinen kasvatushakkuu",
        "Plockhuggning",
        "Selection-type intermediate cutting",
    ),
    "13": (
        "Kasvatushakkuu, paperi-ilmoitukset, vanha koodi",
        None,
        "Intermediate cutting (old code, paper declarations)",
    ),
    "14": (
        "Muu hakkuu tai toimenpide",
        "Övrig avverkning eller åtgärd",
        "Other cutting or measure",
    ),
    "17": ("Pienaukkohakkuu", "Luckhuggning", "Small-opening (gap) cutting"),
    "19": (
        "Uudistamishakkuu, paperi-ilmoitukset, vanha koodi",
        None,
        "Regeneration cutting (old code, paper declarations)",
    ),
    "20": (
        "Myrskytuhoalue, kasvatushakkuu",
        "Stormskadeområde, beståndsvårdande avvverkning",
        "Storm damage area, intermediate cutting",
    ),
    "21": (
        "Myrskytuhoalue, uudistamishakkuu",
        "Stormskadeområde, förnyelseavverkning",
        "Storm damage area, regeneration cutting",
    ),
    "22": (
        "Hyönteistuhoalue, uudistamishakkuu",
        "Insektsskadeområde, förnyelseavverkning",
        "Insect damage area, regeneration cutting",
    ),
    "23": (
        "Hyönteistuhoalue, kasvatushakkuu",
        "Insektsskadeområde, beståndsvårdande avverkning",
        "Insect damage area, intermediate cutting",
    ),
    "24": (
        "Muu metsätuhoalue, kasvatushakkuu",
        "Övrigt skogsskadeområde, beståndsvårdande avverkning",
        "Other forest damage area, intermediate cutting",
    ),
    "25": (
        "Muu metsätuhoalue, uudistamishakkuu",
        "Övrigt skogsskadeområde, förnyelseavverkning",
        "Other forest damage area, regeneration cutting",
    ),
}

CUTTING_RESTRICTION: dict[str, Labels] = {
    "0": ("Ei rajoituksia", "Inga begränsningar", "No restrictions"),
    "1": ("Ei ylispuidenpoistoa", "Ej överståndaravverkning", "No removal of overstorey trees"),
    "2": ("Ei ensiharvennuksia", "Ej förstagallring", "No first thinning"),
    "3": ("Ei harvennushakkuita", "Ej gallring", "No thinning"),
    "4": ("Ei kasvatushakkuita", "Ej beståndsvårdande avverkningar", "No intermediate cutting"),
    "5": ("Ei avohakkuuta", "Ej kalhygge", "No clear cutting"),
    "6": ("Ei suojuspuuhakkuuta", "Ej avverkning i skärmträdsställning", "No shelterwood cutting"),
    "7": ("Ei siemenpuuhakkuuta", "Ej avverkning i fröträdsställning", "No seed-tree cutting"),
    "8": ("Ei uudistushakkuuta", "Ej förnyelseavverkning", "No regeneration cutting"),
    "9": ("Ei hakkuita", "Ej avverkningar", "No cutting"),
}

HABITAT_TYPE: dict[str, Labels] = {
    "400": ("Hakamaa", "Hagmark", None),
    "420": ("Keto", "Torr äng", None),
    "450": ("Niitty/Lehdesniitty", "Äng/Löväng", None),
    "500": ("Vanha havu- tai sekametsä", "Gammal barr- eller blandskog", None),
    "502": ("Jalopuumetsä", "Ädellövskog", None),
    "504": ("Vanha lehtimetsä/Kaskimetsä", "Gammal lövskog/Efter svedjebruk uppkommen skog", None),
    "509": (
        "Luonnonsuojelullisesti arvokas vanha metsä",
        "Ur naturskyddssynpunkt värdefull gammal skog",
        None,
    ),
    "510": ("Ennallistettava suo", "Torvmark som skall återställas", None),
    "511": ("Ennallistettu suo", "Torvmark som har återställts", None),
    "521": ("Suppa", "Dödisgrop", None),
    "522": ("Paisterinne", "Solexponerad åssluttning", None),
    "530": ("Jyrkänne", "Stup", None),
    "531": ("Raviini", "Ravin", None),
    "532": ("Rotko/Kuru", "Klyfta", None),
    "540": ("Kallio", "Berg i dagen", None),
    "541": ("Ravinteisten kivilajien kallio", "Berg av näringsrika bergarter", None),
    "542": ("Kallioalueita", "Bergsområden", None),
    "543": ("Kalliojyrkänne", "Bergsbrant", None),
    "544": ("Lohkare/lohkareita", "Block", None),
    "545": ("Louhikko/kivikko", "Blockfält", None),
    "547": ("Muinaisranta", "Fornstrand", None),
    "548": ("Pieniä kallioalueita", "Små bergsområden", None),
    "549": ("Pirunpelto", "Stenåker", None),
    "551": ("Hietikko", "Sandfält", None),
    "560": ("Kivinen suo", "Stenigt kärr", None),
    "570": ("Kuiva lehto", "Torr lund", None),
    "571": ("Tuore lehto", "Frisk lund", None),
    "572": ("Kostea lehto", "Fuktig lund", None),
    "573": ("Pähkinäpensaslehto", "Hassellund", None),
    "574": ("Korpi", "Kärr", None),
    "575": ("Räme", "Myr", None),
    "576": ("Neva", "Mosse", None),
    "577": ("Letto", "Brunmosse", None),
    "578": ("Rehevä korpi", "Bördigt kärr", None),
    "579": ("Ruohoinen suo", "Örtrik torvmark", None),
    "580": ("Maankohoamisrannikko", "Landhöjningskust", None),
    "592": ("Kulorefugio", "Brandrefugium", None),
    "600": ("Metsäsaareke", "Skogsholme", None),
    "601": ("Pienialainen suo", "Liten torvmark", None),
    "602": ("Vähäpuustoinen suo", "Trädfattig torvmark", None),
    "610": ("Pienvesi", "Mindre vattendrag", None),
    "613": ("Lampi", "Skogstjärn", None),
    "614": ("Lähde", "Källa", None),
    "615": ("Lähteikkö", "Källområde", None),
    "617": ("Kosteikko", "Våtmark", None),
    "618": ("Puro", "Bäck", None),
    "619": ("Salapuro", "Underjordiskt vattenflöde", None),
    "620": ("Tulvaniitty/luhta", "Svämäng", None),
    "621": ("Umpeen kasvanut pienvesi", "Tillandat litet vattendrag", None),
    "622": ("Vesijättöalue", "Torrlagt område", None),
    "623": ("Noro", "Rännil", None),
    "624": ("Tihkupinta", "Källpåverkat område", None),
    "625": ("Tulvametsä, metsäluhta", "Svämskog, lövsumpskog", None),
    "629": ("Merenranta-alue", "Havsstrandområde", None),
    "630": ("Vaihettumisvyöhyke", "Kantzon", None),
    "633": ("Avosuohon rajoittuva metsä", "Skog som gränsar till öppen torvmark", None),
    "700": ("Hiirenporras-isoalvejuurityyppi", "Majbräken-nordbräkentyp", None),
    "701": ("Hiirenporras-käenkaalityyppi", "Majbräken-harsyratyp", None),
    "702": ("Imikkä-lehto-orvokkityyppi", "Lungört-violtyp", None),
    "703": ("Kotkansiipityyppi", "Strutbräkentyp", None),
    "704": ("Metsäkurjenpolvi-metsäimarretyyppi", "Skogsnäva-ekbräkentyp", None),
    "705": ("Metsäkurjenpolvi-käenkaali-oravanmarjatyyppi", "Skogsnäva-harsyra-ekorrbärstyp", None),
    "706": ("Käenkaali-lillukkatyyppi", "Harsyra-stenhallontyp", None),
    "707": ("Käenkaali-mesiangervotyyppi", "Harsyra-älggrästyp", None),
    "708": ("Käenkaali-oravanmarjatyyppi", "Harsyra-ekorrbärstyp", None),
    "709": ("Metsäkurjenpolvi-käenkaali-lillukkatyyppi", "Skogsnäva-harsyra-stenhallontyp", None),
    "710": ("Metsäkurjenpolvi-käenkaali-mesiangervotyyppi", "Skogsnäva-harsyra-älggrästyp", None),
    "711": ("Metsäkurjenpolvi-mesiangervotyyppi", "Skogsnäva-älggrästyp", None),
    "712": ("Metsäkurjenpolvityyppi", "Skogsnävatyp", None),
    "713": ("Nuokkuhelmikkä-linnunhernetyyppi", "Bergsslok-vårärtstyp", None),
    "714": ("Pohjansinivalvattityyppi", "Tortatyp", None),
    "715": ("Puna-ailakkityyppi", "Skogslysttyp", None),
    "716": ("Puolukka-lillukkatyyppi", "Lingon-stenhallontyp", None),
    "717": ("Sinivuokko-käenkaalityyppi", "Blåsippa-harsyratyp", None),
    "718": ("Ukonhattutyyppi", "Stormhattstyp", None),
    "741": ("Myyränporrastyyppi", "Ryssbräkentyp", None),
    "742": ("Kiurunkannus-vuohenputkityyppi", "Nunneört-kirskåltyp", None),
    "743": ("Vuohenputkityyppi", "Kirskåltyp", None),
    "744": ("Hammasjuuri-linnunhernetyyppi", "Tandrot-vårärttyp", None),
    "748": ("Metsäkurjenpolvi-puolukkatyyppi", "Skogsnäva-lingontyp", None),
    "750": ("Kangaskorpi", "Mokärr", None),
    "751": ("Koivulettokorpi", "Björkbrunmosskärr", None),
    "752": ("Lehtokorpi", "Lundkärr", None),
    "753": ("Mustikkakorpi", "Blåbärskärr", None),
    "754": ("Pallosarakorpi", "Klotstarrkärr", None),
    "755": ("Puolukkakorpi", "Lingonkärr", None),
    "756": ("Ruohoinen sarakorpi", "Örtrikt starrkärr", None),
    "757": ("Ruohokorpi", "Ört- och gräskärr", None),
    "758": ("Varsinainen lettokorpi", "Egentligt brunmosskärr", None),
    "759": ("Varsinainen sarakorpi", "Egentligt starrkärr", None),
    "760": ("Isovarpuräme", "Rismyr", None),
    "761": ("Kangasräme", "Momyr", None),
    "762": ("Keidasräme", "Strängmyr", None),
    "763": ("Korpiräme", "Kärrmyr", None),
    "764": ("Lyhytkorsiräme", "Lågstarrmyr", None),
    "765": ("Pallosararäme", "Klotstarrmyr", None),
    "766": ("Rahkaräme", "Fuscummyr", None),
    "767": ("Ruohoinen sararäme", "Örtrik starrmyr", None),
    "768": ("Tupasvillaräme", "Tuvdunmyr", None),
    "769": ("Tupasvillasararäme", "Tuvdunstarrmyr", None),
    "770": ("Varsinainen lettoräme", "Egentlig brunmossmyr", None),
    "771": ("Varsinainen sararäme", "Egentlig starrmyr", None),
    "780": ("Lyhytkorsikalvakkaneva", "Lågstarrhöljemosse", None),
    "781": ("Lyhytkorsineva", "Lågstarrmosse", None),
    "782": ("Rahkaneva", "Fuscummosse", None),
    "783": ("Rimpiletto", "Flarkbrunmosse", None),
    "784": ("Ruohoinen rimpineva", "Örtrik flarkmosse", None),
    "785": ("Ruohoinen saraneva", "Örtrik starrmosse", None),
    "786": ("Varsinainen letto", "Egentlig brunmosse", None),
    "787": ("Varsinainen rimpineva", "Egentlig flarkmosse", None),
    "788": ("Varsinainen saraneva", "Egentlig starrmosse", None),
    "797": ("Metsäkortekorpi", "Skogsfräkenkärr", None),
    "798": ("Muurainkorpi", "Hjortronkärr", None),
    "799": ("Tervaleppäkorpi", "Klibbalskärr", None),
    "1031": ("Huomattava havupuu", "Betydande barrträd", None),
    "1032": ("Huomattava lehtipuu", "Betydande lövträd", None),
}

HABITAT_SUBTYPE: dict[str, Labels] = {
    "40": ("Muu arvokas elinympäristö", "Övrig värdefull livsmiljö", None),
    "43": ("Metsälain 10§ tärkeä elinympäristö", "Viktig livsmiljö enligt SL 10§", None),
    "44": ("Luonnosuojelulain 29§ luontotyyppi", "Naturtyp enligt NVL 29§", None),
}


def lookup(table: dict[str, Labels], code: str | None) -> Labels | None:
    """Labels for a code; None when the code is missing or not in the official list."""
    if code is None:
        return None
    return table.get(code.strip())
