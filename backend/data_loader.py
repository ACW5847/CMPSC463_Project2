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

    dbprint(f"Loaded {graph.number_of_nodes()} road nodes")
    dbprint(f"Loaded {len(facilities)} healthcare facilities")

    return graph, facilities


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

    geolocator = Nominatim(user_agent="python_app")
    locations = geolocator.geocode(query, exactly_one=False, limit=limit)
    return [(location.address, (location.latitude, location.longitude)) for location in locations]
