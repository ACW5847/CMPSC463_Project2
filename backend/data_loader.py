"""
Data Loader

Load the data, created in process_data.py, for use by the frontend.
"""

from __future__ import annotations

import pandas as pd
import osmnx as ox
from geopy.geocoders import Nominatim

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    import networkx as nx

from process_data import DATA_DIR, load_graph

FACILITY_CATEGORIES = ("hospital", "clinic", "doctor")
PA_VIEWBOX = [(42.27, -80.52), (39.72, -74.69)]
NOMINATIM_USER_AGENT = "pa-healthcare-finder"


def load_data(debug=True) -> tuple[nx.MultiDiGraph, pd.DataFrame]:
    """
    Load the preprocessed road network and healthcare facilities.
    :param debug:   If True, prints current status while loading
    :return:        (road network, facilities data)
    """
    def dbprint(msg):
        """Debug print"""
        if debug:
            print(msg)

    dbprint("Loading road network...")
    graph = load_graph(DATA_DIR)

    dbprint("Loading healthcare facilities...")
    facilities = pd.read_csv(DATA_DIR / "facilities.csv")
    facilities["name"] = facilities["name"].str.replace(r"^name=", "", regex=True).str.strip()
    facilities["category"] = [facility_category(a, h) for a, h in zip(facilities["amenity"], facilities["healthcare"])]

    dbprint(f"Loaded {graph.number_of_nodes()} road nodes")
    dbprint(f"Loaded {len(facilities)} healthcare facilities")

    return graph, facilities


def facility_type(amenity, healthcare) -> str:
    for value in (healthcare, amenity):
        if isinstance(value, str) and value.strip() and value.strip().casefold() != "yes":
            return value.strip()
    return "unknown"


def facility_category(amenity, healthcare) -> str:
    for value in (healthcare, amenity):
        if isinstance(value, str):
            for part in value.split(";"):
                part = part.strip().casefold()
                part = "doctor" if part == "doctors" else part
                if part in FACILITY_CATEGORIES:
                    return part
    return "other"


def get_nearest_node(graph: nx.MultiDiGraph, latitude: float, longitude: float):
    """Find the closest road network node to a geographic coordinate."""
    node_id, distance = ox.distance.nearest_nodes(
        graph,
        X=longitude,
        Y=latitude,
        return_dist=True
    )

    return node_id, float(distance)


def location_search(query: str, limit: int = 5) -> list[tuple[str, tuple[float, float]]]:
    """
    Search for a location.
    :param query:   Search text. Can be address, zip code, etc.
    :param limit:   Number of results to return
    :return:        List of found addresses as (address name, (latitude, longitude))
    """

    geolocator = Nominatim(user_agent=NOMINATIM_USER_AGENT, timeout=10)
    locations = geolocator.geocode(query, exactly_one=False, limit=limit,
                                   viewbox=PA_VIEWBOX, bounded=True, country_codes="us")
    if not locations:
        return []
    return [(location.address, (location.latitude, location.longitude)) for location in locations]
