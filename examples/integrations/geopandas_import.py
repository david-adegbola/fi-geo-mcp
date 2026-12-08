"""Load export_fi output into geopandas (tested with geopandas 1.x; see site/guides.html)."""

import geopandas as gpd
import pandas as pd

# 1. GeoJSON from export_fi (default output_crs EPSG:4326)
stands = gpd.read_file("stands.geojson")
print(stands.crs, len(stands))

# Reproject to metres (EPSG:3067) before measuring areas, distances or buffers
stands_tm = stands.to_crs(3067)
print(stands_tm.geometry.iloc[0])

# 2. GeoJSON exported with output_crs="EPSG:3067": the file carries no CRS tag,
#    so tell geopandas what the coordinates are
stands_3067 = gpd.read_file("stands_3067.geojson").set_crs(3067, allow_override=True)

# 3. CSV from export_fi: geometry is WKT in the geometry_wkt column
df = pd.read_csv("stands.csv")
stands_csv = gpd.GeoDataFrame(df, geometry=gpd.GeoSeries.from_wkt(df.pop("geometry_wkt")), crs=4326)
print(stands_csv[["stand_id", "volume_m3_per_ha"]].head(2))
