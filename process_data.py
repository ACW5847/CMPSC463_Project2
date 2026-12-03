"""
File: process_data.py
Author: Anthony Wert
Course: CMPSC 463
Project: Healthcare Facility Locator

Description:
Processes local OpenStreetMap road and healthcare data into a
weighted directed NetworkX graph and a cleaned facility dataset.
Stores the graph as compressed GeoParquet tables with partitioned
edges and provides a reusable loader for the application backend.
"""

import json
import math
import time
import tempfile
import shutil
import sys
from pathlib import Path

import geopandas as gpd
import networkx as nx
import osmnx as ox
import pandas as pd
import numpy as np

REGION = "Pennsylvania, USA"
SOURCE_FILE = "pennsylvania-261201.osm.pbf"
FORCE_REBUILD = False
DUPLICATE_THRESHOLD = 100
N_EDGE_PARTS = 3
MAX_FILE_SIZE = 80 * 1024 ** 2
APP_DIR = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "data" / REGION.lower().replace(",", "").replace(" ", "_")

HEALTHCARE_TAGS = {
    "amenity": ["hospital", "clinic", "doctors"],
    "healthcare": ["hospital", "clinic", "doctor"]
}
NODE_ATTRIBUTES = {"x", "y"}
EDGE_ATTRIBUTES = {"length", "geometry", "name", "highway", "oneway", "maxspeed", "osmid"}
TEXT_COLUMNS = ["name", "highway", "oneway", "maxspeed", "osmid"]
INVALID_NAMES = {"horse trailer parking (knox & kane trail)"}
FACILITY_COLUMNS = ["name", "amenity", "healthcare", "latitude", "longitude", "node_id", "snap_distance"]


def haversine(lat1, lon1, lat2, lon2):
    # Calculate the straight line distance between two geographic coordinates
    lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])
    a = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2)
    return 6371000 * 2 * math.asin(math.sqrt(min(1, a)))


def build_graph(osm):
    # Extract drivable roads while preserving permitted travel directions
    print("Extracting road network from local OSM file...")
    return osm.get_graph(network_type="driving", graph_type="networkx")


def optimize_graph(graph):
    # Remove unused metadata without changing graph connectivity or weights
    for _, data in graph.nodes(data=True):
        for attribute in list(data):
            if attribute not in NODE_ATTRIBUTES:
                del data[attribute]
    for _, _, data in graph.edges(data=True):
        for attribute in list(data):
            if attribute not in EDGE_ATTRIBUTES:
                del data[attribute]
    return graph


def extract_facilities(osm):
    # Retrieve healthcare features and discard unusable geometries
    facilities = osm.get_data_by_custom_criteria(
        custom_filter=HEALTHCARE_TAGS,
        osm_keys_to_keep=["amenity", "healthcare"],
        tags_as_columns=["name", "amenity", "healthcare"],
        filter_type="keep"
    )
    if facilities is None or facilities.empty:
        raise ValueError("No healthcare facilities found")
    facilities = facilities[facilities.geometry.notna() & ~facilities.geometry.is_empty & facilities.geometry.is_valid].copy()
    facilities = facilities.to_crs("EPSG:4326")
    # Use representative points for facilities mapped as polygons
    points = facilities.geometry.representative_point()
    facilities["latitude"] = points.y
    facilities["longitude"] = points.x
    for column in ["name", "amenity", "healthcare"]:
        if column not in facilities.columns:
            facilities[column] = ""
        facilities[column] = facilities[column].fillna("")
    facilities = facilities.drop_duplicates(subset=["name", "latitude", "longitude"])
    return facilities.reset_index(drop=True)


def clean_facilities(facilities):
    # Normalize names and classifications to identify repeated records
    facilities = facilities.copy()
    facilities["normalized_name"] = facilities["name"].str.strip().str.casefold()
    healthcare = facilities["healthcare"].str.strip()
    facilities["normalized_type"] = healthcare.where(healthcare != "", facilities["amenity"].str.strip()).str.casefold()
    invalid = facilities["normalized_name"].isin({"", "unknown"} | INVALID_NAMES)
    return facilities[~invalid].copy()


def match_facilities(graph, facilities):
    # Associate each facility with a road node and record the snapping distance
    if facilities.empty:
        raise ValueError("No facilities remain after cleaning")
    facilities["node_id"], facilities["snap_distance"] = ox.distance.nearest_nodes(
        graph, X=facilities["longitude"].to_numpy(), Y=facilities["latitude"].to_numpy(), return_dist=True
    )
    facilities["snap_distance"] = facilities["snap_distance"].round(2)
    return facilities


def remove_duplicates(facilities):
    # Prefer the closest road node when matching nearby facility records
    removed = set()
    for _, group in facilities.groupby(["normalized_name", "normalized_type"]):
        records = list(group.sort_values("snap_distance", kind="stable").itertuples())
        for i, first in enumerate(records):
            if first.Index in removed:
                continue
            for second in records[i + 1:]:
                if second.Index in removed:
                    continue
                if haversine(first.latitude, first.longitude, second.latitude, second.longitude) <= DUPLICATE_THRESHOLD:
                    removed.add(second.Index)
    return facilities.drop(index=list(removed))[FACILITY_COLUMNS].reset_index(drop=True)


def validate_data(graph, facilities):
    # Check graph structure, required columns, coordinates and edge weights
    if (
        not graph.is_directed() or not graph.is_multigraph()
        or not graph.number_of_nodes() or not graph.number_of_edges()
    ):
        raise ValueError("Expected a nonempty directed multigraph")
    if not set(FACILITY_COLUMNS).issubset(facilities.columns) or facilities.empty:
        raise ValueError("Facility dataset is empty or incomplete")
    if facilities[["name", "latitude", "longitude", "node_id", "snap_distance"]].isna().any().any():
        raise ValueError("Missing required facility values")
    if (
        not facilities["latitude"].between(-90, 90).all()
        or not facilities["longitude"].between(-180, 180).all()
    ):
        raise ValueError("Invalid facility coordinates")
    if not np.isfinite(facilities["snap_distance"]).all() or (facilities["snap_distance"] < 0).any():
        raise ValueError("Invalid snapping distances")
    if not facilities["node_id"].isin(graph.nodes).all():
        raise ValueError("Invalid facility node IDs")
    if any(
        "length" not in data
        or not math.isfinite(float(data["length"]))
        or float(data["length"]) < 0
        for _, _, data in graph.edges(data=True)
    ):
        raise ValueError("Invalid edge weights")
    if not nx.is_strongly_connected(graph):
        raise ValueError("Road network is not strongly connected")


def save_graph(graph, data_dir=DATA_DIR):
    # Export graph tables separately and retain the edge identifiers
    data_dir = Path(data_dir)
    edge_dir = data_dir / "edges"
    edge_dir.mkdir(parents=True, exist_ok=True)
    if list(edge_dir.glob("*.parquet")):
        raise ValueError("Export requires an empty edge directory")
    metadata = {"crs": str(graph.graph["crs"]),
                "simplified": bool(graph.graph.get("simplified", False)),
                "directed": graph.is_directed(), "multigraph": graph.is_multigraph(),
                "node_count": graph.number_of_nodes(), "edge_count": graph.number_of_edges()}
    nodes = ox.graph_to_gdfs(graph, nodes=True, edges=False)
    nodes.to_parquet(data_dir / "nodes.parquet", compression="zstd", index=True)
    del nodes
    edges = ox.graph_to_gdfs(graph, nodes=False, edges=True, fill_edge_geometry=False)
    # Store mixed optional OSM attributes as text for Parquet compatibility
    for column in TEXT_COLUMNS:
        if column in edges.columns:
            edges[column] = edges[column].astype("string")
    edges["length"] = pd.to_numeric(edges["length"], errors="raise")
    # Divide edges into fixed partitions and enforce the file size limit
    chunk_size = max(1, math.ceil(len(edges) / N_EDGE_PARTS))
    for number, start in enumerate(range(0, len(edges), chunk_size), 1):
        path = edge_dir / f"part_{number:03d}.parquet"
        part = edges.iloc[start:start + chunk_size]
        part.to_parquet(path, compression="zstd", index=True)
        if path.stat().st_size > MAX_FILE_SIZE:
            raise ValueError("Edge partition exceeds 80 MiB; increase N_EDGE_PARTS")
    metadata["edge_parts"] = [p.name for p in sorted(edge_dir.glob("*.parquet"))]
    (data_dir / "graph_metadata.json").write_text(json.dumps(metadata, indent=4), encoding="utf-8")


def load_graph(data_dir=DATA_DIR):
    # Reconstruct the NetworkX graph from the stored GeoParquet tables
    data_dir = Path(data_dir)
    metadata = json.loads((data_dir / "graph_metadata.json").read_text(encoding="utf-8"))
    parts = sorted((data_dir / "edges").glob("*.parquet"))
    if not parts:
        raise FileNotFoundError("No edge partitions found")
    if "edge_parts" in metadata and [p.name for p in parts] != metadata["edge_parts"]:
        raise ValueError("Edge partition files do not match graph metadata")
    nodes = gpd.read_parquet(data_dir / "nodes.parquet")
    edges = pd.concat([gpd.read_parquet(path) for path in parts])
    if not nodes.index.is_unique or not edges.index.is_unique:
        raise ValueError("Duplicate node IDs or edge keys")
    graph = ox.graph_from_gdfs(nodes, edges, graph_attrs=metadata)
    if (
        graph.number_of_nodes() != metadata.get("node_count", len(nodes))
        or graph.number_of_edges() != metadata.get("edge_count", len(edges))
    ):
        raise ValueError("Reconstructed graph counts do not match metadata")
    return graph


def rebuild():
    # Import the raw data reader only when rebuilding is requested
    from pyrosm import OSM
    source = DATA_DIR / SOURCE_FILE
    if not source.is_file():
        raise FileNotFoundError(source)
    osm = OSM(str(source))
    graph = optimize_graph(build_graph(osm))
    facilities = extract_facilities(osm)
    facilities = clean_facilities(facilities)
    facilities = match_facilities(graph, facilities)
    facilities = remove_duplicates(facilities)
    validate_data(graph, facilities)
    # Stage all new outputs before replacing existing processed files
    with tempfile.TemporaryDirectory(dir=DATA_DIR) as temp:
        stage = Path(temp)
        save_graph(graph, stage)
        facilities.to_csv(stage / "facilities.csv", index=False)
        # Back up the previous dataset before installing the new files
        backup = Path(tempfile.mkdtemp(prefix="dataset_backup_", dir=DATA_DIR.parent))
        names = ["nodes.parquet", "edges", "graph_metadata.json", "facilities.csv"]
        print("Previous dataset backup:", backup)
        for name in names:
            if (DATA_DIR / name).exists():
                shutil.move(str(DATA_DIR / name), str(backup / name))
        for name in names:
            shutil.move(str(stage / name), str(DATA_DIR / name))
    return graph, facilities


def main():
    start = time.perf_counter()
    if FORCE_REBUILD:
        graph, facilities = rebuild()
    else:
        print("Loading partitioned GeoParquet road network...")
        graph = load_graph()
        facilities = pd.read_csv(DATA_DIR / "facilities.csv")
        validate_data(graph, facilities)
    print("\nDataset ready - validation passed")
    print("Graph nodes:", graph.number_of_nodes())
    print("Graph edges:", graph.number_of_edges())
    print("Healthcare facilities:", len(facilities))
    print("Total execution time:", round(time.perf_counter() - start, 2), "seconds")


if __name__ == "__main__":
    main()
