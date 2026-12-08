# Domain Taxonomy — Finnish Open Spatial Data (`fi-geo-mcp`)

This file is the authoritative reference for Finnish coordinate systems, NLS API enums, place-type codes, and multilingual terminology so agents never guess domain slugs or axis orders.

---

## 1. Finnish Coordinate Reference Systems (CRS)

| EPSG Code | Official Name | Units | Axis Order (in `fi-geo-mcp` / `always_xy=True`) | Finland Envelope (with buffer) | Primary Usage |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`EPSG:3067`** | ETRS89 / TM35FIN (E,N) | Meters (`m`) | `(easting, northing)` | `E: 50_000..760_000`, `N: 6_580_000..7_800_000` | National standard across NLS, Metsäkeskus, SYKE, and Finnish GIS. |
| **`EPSG:4326`** / `OGC:CRS84` | WGS 84 | Decimal degrees (`°`) | `(lon, lat)` | `lon: 19.0..32.0`, `lat: 59.0..70.5` | Global web maps, GeoJSON, LLM/agent default. |
| `EPSG:3873`–`3885` *(reference only)* | ETRS-GK19FIN .. ETRS-GK31FIN | Meters (`m`) | `(easting, northing)` | 1° wide Gauss-Krüger zones | Finnish municipal cadastral & engineering maps. |

**Axis-Swap Rule:** Finland spans ~`19°E–32°E` longitude and ~`59°N–70.5°N` latitude. Because `lat` (`59..70.5`) and `lon` (`19..32`) do not overlap, any WGS84 input with `x in [59, 71]` and `y in [19, 32]` is unambiguously a swapped `(lat, lon)` pair and triggers a targeted hint in `OUT_OF_FINLAND_BOUNDS`.

---

## 2. NLS Geocoding API v2 Sources (`sources` enum)

Exact slugs accepted by `GET /geocoding/v2/pelias/search` and `/reverse`:

| Slug | Finnish Name | Description |
| :--- | :--- | :--- |
| `geographic-names` | Nimistörekisteri | ~800,000 official Finnish, Swedish, and Saami place names. |
| `addresses` | Rakennusosoitteet | Official building/street addresses (Digital and Population Data Services / Ryhti). |
| `interpolated-road-addresses` | Maastotietokannan tieosoitteet | Interpolated road addresses from the NLS Topographic Database. |
| `cadastral-units` | Kiinteistötunnukset | Cadastral parcel identifiers (e.g., `167-401-1-23`). |
| `mapsheets-tm35` | TM35-karttalehdet | NLS TM35 map sheet index identifiers (e.g., `P5312`). |

---

## 3. NLS Geographic Names OGC API Features (`places` collection)

- **Endpoint:** `GET /geographic-names/features/v1/collections/places/items`
- **Key Query Parameters (exact casing):**
  - `name.spelling` — Exact place-name spelling filter
  - `placeType` — NLS place type code (camelCase)
  - `placeTypeGroup` — NLS place type group code (camelCase)
  - `placeTypeCategory` — NLS place type category code (camelCase)
  - `bbox` — `min_lon,min_lat,max_lon,max_lat` (WGS84 / CRS84)
  - `limit` — Max items per page (capped to `1..25` in `fi-geo-mcp`)
  - `f=json` — GeoJSON output

### Common NLS Language Codes (`names[].language`)

| Code | Language | Native Name |
| :--- | :--- | :--- |
| `fin` | Finnish | Suomi |
| `swe` | Swedish | Svenska |
| `sme` | Northern Saami | Davvisámegiella |
| `smn` | Inari Saami | Anarâškielâ |
| `sms` | Skolt Saami | Nuõrttsääʹmǩiõll |

### Common Finnish Spatial & Administrative Glossary

| Finnish | Swedish | English | Meaning in NLS Responses |
| :--- | :--- | :--- | :--- |
| `Kunta` | `Kommun` | Municipality | Local administrative unit (e.g., Helsinki, Joensuu, Rovaniemi). |
| `Maakunta` | `Landskap` | Region | Regional council area (e.g., Pohjois-Karjala, Uusimaa). |
| `Kiinteistötunnus` | `Fastighetsbeteckning` | Cadastral ID | 4-part property parcel code (`kunta-sijaintialue-ryhmä-yksikkö`). |
| `Nimistö` | `Ortnamn` | Geographic Names | Official place-name register maintained by NLS & Kotus. |
| `Metsäkuvio` | `Skogsfigur` | Forest Stand | Homogeneous forest compartment unit (Metsäkeskus). |

---

## 4. Forestry & Environmental Open WFS Providers (Active in v1)

- **Metsäkeskus (Finnish Forest Centre):** The implemented `query_forest_stands_fi` tool queries the `stand` layer for forest stand polygons and summaries. Other available layers such as `gridcell` and `specialfeature` are not currently exposed.
- **SYKE (Finnish Environment Institute):** The implemented `query_protected_areas_fi` tool queries Natura 2000 and protected nature-area layers from the INSPIRE Protected Sites WFS. Other environmental datasets, including catchments and surface-water monitoring, are not currently exposed.
