"""Reference facts for each upstream dataset: what it is, how fresh, how accurate, how to cite.

Facts come from the provider's own pages (linked in `docs`) or from the live service. Where
a provider does not state something, the entry says so instead of guessing. `how_to_cite`
has a `{date}` slot: use the month and year from a result's `provenance.retrieved_at`.
Merged into `fi-geo://sources` and rendered as site/datasets.html.
"""

from __future__ import annotations

from typing import Any

NOT_STATED = "Not stated by the provider."

_NLS_CITE = "Contains data from the National Land Survey of Finland, {dataset}, {date}. CC BY 4.0."
_NLS_LICENCE_DOC = "https://www.maanmittauslaitos.fi/en/opendata-licence-cc40"
_METSAKESKUS_DOC = (
    "https://www.metsakeskus.fi/fi/metsa-ja-luontotieto/tiedon-tuotanto-yllapito-ja-"
    "yhteentoimivuus/metsa-ja-luontotiedon-kayttajalle"
)
_SYKE_LICENCE_DOC = "https://www.syke.fi/fi/ymparistotieto/kayttolupa-ja-vastuut"
_SYKE_DOWNLOADS_DOC = "https://www.syke.fi/fi-FI/Avoin_tieto/Paikkatietoaineistot"

DATASET_REFERENCE: dict[str, dict[str, Any]] = {
    "nls_geocoding_v2": {
        "contents": (
            "Pelias geocoder over NLS address and geographic-name data; each result names "
            "its source (for example `addresses` or `geographic-names`)."
        ),
        "update_cadence": NOT_STATED,
        "vintage": "Live service.",
        "resolution": "Point locations (address points and place-name points).",
        "crs": "Returned as WGS84 lon/lat; the tool adds EPSG:3067.",
        "accuracy": NOT_STATED,
        "limitations": [
            "Results are ranked by text match: several places can share a name, and the tool "
            "flags same-name results so you can confirm the right one.",
        ],
        "how_to_cite": _NLS_CITE.format(dataset="Geocoding service", date="{date}"),
        "docs": [_NLS_LICENCE_DOC],
    },
    "nls_geographic_names_v1": {
        "contents": (
            "Geographic Names Register: about 800,000 named places with place type, location "
            "and spellings checked by the Institute for the Languages of Finland."
        ),
        "update_cadence": "OGC API Features service updated once a day.",
        "vintage": "Live register.",
        "resolution": "Point per named place.",
        "crs": "EPSG:3067 (ETRS89 / TM35FIN).",
        "accuracy": NOT_STATED,
        "limitations": [],
        "how_to_cite": _NLS_CITE.format(dataset="Geographic names", date="{date}"),
        "docs": [
            "https://www.maanmittauslaitos.fi/en/maps-and-spatial-data/datasets-and-interfaces/"
            "product-descriptions/geographic-names",
            _NLS_LICENCE_DOC,
        ],
    },
    "nls_cadastral_parcels_v3": {
        "contents": (
            "Cadastral index map (open data): parcel boundaries, boundary markers and property "
            "identifiers of real property units."
        ),
        "update_cadence": "Register changes reach the interface every night.",
        "vintage": "Live register.",
        "resolution": "Scale 1:5 000.",
        "crs": "EPSG:3067 (ETRS89 / TM35FIN).",
        "accuracy": (
            "Boundaries can be inaccurate where boundary markers have no exact coordinates."
        ),
        "limitations": [
            "Owner names and other personal data are not part of the open data; the tool "
            "returns none.",
            "Copyright is held by the National Land Survey and the municipalities.",
        ],
        "how_to_cite": _NLS_CITE.format(dataset="Cadastral index map", date="{date}"),
        "docs": [
            "https://www.maanmittauslaitos.fi/en/maps-and-spatial-data/datasets-and-interfaces/"
            "product-descriptions/cadastral-index-map-vector",
            _NLS_LICENCE_DOC,
        ],
    },
    "nls_elevation_model_2m_wcs": {
        "contents": "Ground-surface elevation above sea level from airborne laser scanning.",
        "update_cadence": (
            "Updated as needed from the previous season's laser scanning; about 40,000 km² "
            "are added each year."
        ),
        "vintage": "Varies by area (scanning year differs across Finland).",
        "resolution": "2 m × 2 m grid.",
        "crs": "EPSG:3067 (ETRS89 / TM35FIN).",
        "height_system": "N2000 (EPSG:3900).",
        "accuracy": (
            "Class I (spring scanning, manually checked): 0.3 m on average. Class II (summer "
            "scanning): 0.3–1 m depending on vegetation."
        ),
        "limitations": [
            "Not available in parts of the outer archipelago and along the eastern border.",
            "Some areas were updated with data less accurate than laser scanning.",
        ],
        "how_to_cite": _NLS_CITE.format(dataset="Elevation model 2 m", date="{date}"),
        "docs": [
            "https://www.maanmittauslaitos.fi/en/maps-and-spatial-data/datasets-and-interfaces/"
            "product-descriptions/elevation-model-2-m",
            _NLS_LICENCE_DOC,
        ],
    },
    "metsakeskus_forest_stands_wfs": {
        "contents": (
            "Forest stand data for Finland's private forests: area, main tree species, site "
            "fertility, development class, age, height and volume per stand."
        ),
        "update_cadence": "Timber data updated yearly at stand level.",
        "vintage": (
            "Varies by stand: each stand has its inventory date (measurement_date, sometimes "
            "decades old) and the date its tree values are grown forward to (tree_data_date)."
        ),
        "resolution": "Stand polygons.",
        "crs": "EPSG:3067 (ETRS89 / TM35FIN).",
        "accuracy": (
            "Produced mainly by remote sensing (laser scanning and aerial imagery) with field "
            "measurements; no accuracy figure is published for the open data."
        ),
        "limitations": [
            "Private forests only; state-owned forests are not included.",
            "Species, fertility and development class are Metsäkeskus codes; each comes with "
            "its official Finnish and Swedish label and an English translation.",
            "Since 17.9.2026 stand data and habitat stands are separate datasets; the provider "
            "is moving its REST delivery to GeoJSON and ends XML delivery by July 2027.",
        ],
        "how_to_cite": "Contains Finnish Forest Centre forest stand data {date}. CC BY 4.0.",
        "docs": [_METSAKESKUS_DOC],
    },
    "metsakeskus_forest_use_declarations_wfs": {
        "contents": (
            "Forest use declarations: notices of planned felling filed under the Forest Act."
        ),
        "update_cadence": NOT_STATED,
        "vintage": NOT_STATED,
        "resolution": "Declared area polygons.",
        "crs": "EPSG:3067 (ETRS89 / TM35FIN).",
        "accuracy": NOT_STATED,
        "limitations": [
            "A declaration shows a planned harvest, not that the felling took place.",
        ],
        "how_to_cite": (
            "Contains Finnish Forest Centre forest use declaration data {date}. CC BY 4.0."
        ),
        "docs": [
            "https://www.metsakeskus.fi/fi/metsa-ja-luontotieto/rajapinnat-ja-paikkatietoaineistot/"
            "paikkatietoaineistot",
        ],
    },
    "metsakeskus_habitats_wfs": {
        "contents": (
            "Especially important habitats under Forest Act section 10, as recorded by the "
            "Finnish Forest Centre."
        ),
        "update_cadence": NOT_STATED,
        "vintage": NOT_STATED,
        "resolution": "Habitat polygons.",
        "crs": "EPSG:3067 (ETRS89 / TM35FIN).",
        "accuracy": NOT_STATED,
        "limitations": [
            "Covers habitats the Forest Centre has recorded; an unrecorded habitat can still "
            "meet the legal criteria on the ground.",
        ],
        "how_to_cite": "Contains Finnish Forest Centre habitat data {date}. CC BY 4.0.",
        "docs": [
            "https://www.metsakeskus.fi/fi/metsan-kaytto-ja-omistus/metsien-suojelu-ja-"
            "elinymparistojen-hoito/metsalain-erityisen-tarkeat-elinymparistot",
        ],
    },
    "museovirasto_protected_sites_wfs": {
        "contents": (
            "Protected cultural heritage: ancient monuments, other heritage sites, nationally "
            "significant built environments (RKY), protected buildings and World Heritage "
            "sites, as points, lines and areas (11 layers)."
        ),
        "update_cadence": NOT_STATED,
        "vintage": "Live register.",
        "resolution": "Site points, lines and areas.",
        "crs": "EPSG:3067 (ETRS89 / TM35FIN).",
        "accuracy": NOT_STATED,
        "limitations": [
            "Only registered sites: absence from the register does not prove there is no "
            "heritage on the ground.",
            "The server's own area filter returns sites far outside the request; the tool "
            "keeps only features that intersect your area.",
            "A layer that fails is skipped and named in `warnings`.",
        ],
        "how_to_cite": (
            "Contains Finnish Heritage Agency cultural environment data {date}. CC BY 4.0."
        ),
        "docs": ["https://www.kyppi.fi/"],
    },
    "fmi_open_data_wfs": {
        "contents": (
            "Daily station observations (snow depth, mean/min/max temperature, precipitation) "
            "and the HARMONIE surface point forecast."
        ),
        "update_cadence": "Continuously updated service.",
        "vintage": "Observations: recent days. Forecast: about 50 hours ahead by default.",
        "resolution": "Nearest weather station (observations); model point (forecast).",
        "crs": "WGS84 lon/lat.",
        "accuracy": NOT_STATED,
        "limitations": [
            "The nearest station can be tens of kilometres away and may not report every "
            "parameter.",
        ],
        "how_to_cite": "Contains Finnish Meteorological Institute open data {date}. CC BY 4.0.",
        "docs": [
            "https://en.ilmatieteenlaitos.fi/open-data",
            "https://en.ilmatieteenlaitos.fi/open-data-licence",
        ],
    },
    "avoindata_ckan": {
        "contents": "Catalogue of Finnish open datasets (metadata only, not the data itself).",
        "update_cadence": "Live catalogue.",
        "vintage": "Live catalogue.",
        "resolution": "Not applicable.",
        "crs": "Not applicable.",
        "accuracy": "Not applicable.",
        "limitations": ["Each dataset has its own licence; check it before reuse."],
        "how_to_cite": "Dataset metadata from avoindata.suomi.fi, retrieved {date}. CC BY 4.0.",
        "docs": ["https://avoindata.suomi.fi/"],
    },
    "gtk_maapera_wfs": {
        "contents": (
            "Superficial deposits (soil) map: surface and base soil type per polygon, and "
            "landform at 1:20 000."
        ),
        "update_cadence": NOT_STATED,
        "vintage": NOT_STATED,
        "resolution": "Two scales: 1:200 000 (nationwide, layer 49) and 1:20 000 (layer 44).",
        "crs": "EPSG:3067 (ETRS89 / TM35FIN).",
        "accuracy": NOT_STATED,
        "limitations": [
            "Built-up land is often unmapped (code 195602, Kartoittamaton); the tool classes "
            "it `unmapped`.",
            "Map polygons generalise the ground; check site investigations before building.",
        ],
        "how_to_cite": "Contains Geological Survey of Finland superficial deposits data {date}.",
        "docs": ["https://www.gtk.fi/en/open-licence/"],
    },
    "luke_mvmi_2023_geotiff": {
        "contents": (
            "Multi-source National Forest Inventory 2023: 44 raster themes (land class, site "
            "fertility, age, height, diameter, basal area, canopy cover, volume and biomass by "
            "species) from NFI field plots and Sentinel-2 imagery."
        ),
        "update_cadence": "New products planned yearly or every two years.",
        "vintage": (
            "Field data updated to 31 July 2023; 51,051 NFI plots; Sentinel-2 imagery from "
            "2021–2023."
        ),
        "resolution": "16 m × 16 m pixels.",
        "crs": "EPSG:3067 (ETRS-TM35FIN).",
        "accuracy": (
            "Pixel-level errors are high and fall as the area grows. Example average pixel "
            "errors (MS-NFI 2019): total volume 87 m³/ha in southern and 50 m³/ha in northern "
            "Finland; land class about 94 % correct; site fertility class about 55 %."
        ),
        "limitations": [
            "Use for areas, not single trees or exact stand values.",
            "Nodata 32766 (could not be computed, e.g. clouds) and 32767 (not forest land).",
        ],
        "how_to_cite": (
            "©Natural Resources Institute Finland, 2023. The Multi-source National Forest "
            "Inventory Raster Maps of 2023. CC BY 4.0."
        ),
        "docs": ["https://www.nic.funet.fi/index/geodata/luke/vmi/2023/README-2023.txt"],
    },
    "copernicus_statistical_api": {
        "contents": (
            "Sentinel-2 L2A surface reflectance; the tool computes NDVI from bands B04 and B08."
        ),
        "update_cadence": "New scenes every 2–3 days at Finnish latitudes (5-day revisit).",
        "vintage": "The date range you request.",
        "resolution": "10 m (B04, B08).",
        "crs": "Request area in WGS84; statistics are per area.",
        "accuracy": (
            "Cloud, shadow and snow pixels are masked using the scene classification (SCL "
            "3, 8, 9, 10, 11); scenes above your cloud limit are skipped."
        ),
        "limitations": [
            "Needs your own Copernicus Data Space OAuth client.",
            "Snow and low sun leave few usable scenes in winter.",
        ],
        "how_to_cite": "Contains modified Copernicus Sentinel data {date}.",
        "docs": [
            "https://documentation.dataspace.copernicus.eu/Data/SentinelMissions/Sentinel2.html",
            "https://documentation.dataspace.copernicus.eu/Quotas.html",
        ],
    },
    "syke_protected_sites_wfs": {
        "contents": (
            "Nature conservation and wilderness areas (state-owned, private, wilderness) and "
            "Natura 2000 sites (SAC, SPA, proposed)."
        ),
        "update_cadence": (
            "Source register changes nightly; the INSPIRE service the tool reads is updated "
            "twice a year."
        ),
        "vintage": "Up to about six months behind the national register.",
        "resolution": "Scale 1:20 000.",
        "crs": "EPSG:3067 (ETRS89 / TM35FIN).",
        "accuracy": "Boundaries after 1997 digitised to match numeric cadastral maps.",
        "limitations": [
            "Åland is not included.",
            "Areas can overlap (for example a nature reserve inside a Natura 2000 site).",
            "Data originates from Metsähallitus.",
        ],
        "how_to_cite": "Luonnonsuojelu- ja erämaa-alueet / Source: Syke, Metsähallitus, {date}.",
        "docs": [
            "https://metatieto.ymparisto.fi/geonetwork/srv/api/records/"
            "%7BC8FC4A42-A2C3-40C4-92CD-2299C688514E%7D",
            _SYKE_LICENCE_DOC,
        ],
    },
    "syke_groundwater_flood_wfs": {
        "contents": (
            "Classified groundwater areas, flood hazard zones for river and sea floods "
            "(1/20, 1/100 and 1/1000-year), the extent of flood mapping, significant flood "
            "risk areas and the watercourse network."
        ),
        "update_cadence": (
            "Groundwater areas weekly and flood hazard zones on scheduled releases in the "
            "national downloads; the INSPIRE service's cadence is not stated."
        ),
        "vintage": NOT_STATED,
        "resolution": NOT_STATED,
        "crs": "EPSG:3067 (ETRS89 / TM35FIN).",
        "accuracy": NOT_STATED,
        "limitations": [
            "Flood zones exist only where flooding has been mapped; the tool reports whether "
            "your area lies inside mapped coverage, so 'no zone' outside it means unknown.",
        ],
        "how_to_cite": "Pohjavesialueet; Tulvavaaravyöhykkeet / Source: Syke, {date}.",
        "docs": [_SYKE_DOWNLOADS_DOC, _SYKE_LICENCE_DOC],
    },
}
