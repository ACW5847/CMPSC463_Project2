"""
Algorithms

The primary function is find_nearest_facilities(), which implements Dijkstra's algorithm to find the nearest
facilities from a user's starting point.
"""

from __future__ import annotations

import heapq
import math

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    import pandas as pd
    import networkx as nx

from .data_loader import get_nearest_node


def get_shortest_edge(graph: nx.MultiDiGraph, u, v) -> dict:
    """
    Return the shortest edge connecting u to v.
    Handles multiple edges between the same nodes.
    """
    edges = graph.get_edge_data(u, v)

    return min(edges.values(), key=lambda edge: float(edge["length"]))


def dijkstra(graph: nx.MultiDiGraph, start, targets=None, stop_after=None) -> tuple[dict, dict, set]:
    """
    Calculate the shortest distances to targets using Dijkstra's algorithm.
    :param graph:       NetworkX MultiDiGraph
    :param start:       Starting node
    :param targets:     Destination nodes
    :param stop_after:  Number of destinations to find; if None, the whole graph will be examined.
    :return:            (shortest known distances to each node,
                         previous node in each shortest path,
                         nodes whose shortest distances are finalized)
    """
    # """
    # Calculate shortest distances using Dijkstra's algorithm.
    #
    # Args:
    #     graph: Directed NetworkX MultiDiGraph
    #     start: Starting road node
    #     targets: Optional set of destination nodes
    #     stop_after: Optional number of targets to reach
    #
    # Returns:
    #     distances: Shortest known distances
    #     previous: Previous node in each shortest path
    #     settled: Nodes whose shortest distances are finalized
    # """

    if targets is None:
        targets = set()

    distances = {start: 0}
    previous = {}                   # Path tracking: {current_node: previous_node}

    priority_queue = [(0.0, start)]
    settled = set()                 # Set of explored nodes => nodes whose shortest distances are finalized
    reached_targets = set()

    while priority_queue:
        distance, current = heapq.heappop(priority_queue)

        if current in settled:
            continue
        settled.add(current)

        # Stop after reaching enough target nodes.
        if current in targets:
            reached_targets.add(current)
            if stop_after is not None and len(reached_targets) >= stop_after:
                break

        for neighbor in graph.successors(current):

            edge = get_shortest_edge(graph, current, neighbor)
            weight = float(edge["length"])

            new_distance = distance + weight

            if new_distance < distances.get(neighbor, math.inf):

                distances[neighbor] = new_distance
                previous[neighbor] = current

                heapq.heappush(priority_queue, (new_distance, neighbor))

    return distances, previous, settled


def reconstruct_path(previous: dict, start, destination) -> list | None:
    """
    Reconstruct the shortest path from start to destination.
    :param previous:        Dictionary of previous nodes in route, returned from dijkstra()
    :param start:           Starting node
    :param destination:     Destination node
    :return:                List of nodes in path
    """
    if destination == start:
        return [start]

    if destination not in previous:
        return None

    path = [destination]
    current = destination

    # Traverse & add each node to path list.
    while current != start:
        current = previous.get(current)

        if current is None:
            return None

        path.append(current)

    path.reverse()  # path is traversed in reverse

    return path


def get_route_coordinates(graph: nx.MultiDiGraph, path: list) -> list[tuple[float, float]]:
    """
    Convert a graph path into a list of (latitude, longitude) points.
    Uses road geometry when available, otherwise connects consecutive graph nodes directly.
    :param graph:   NetworkX MultiDiGraph
    :param path:    Path returned from reconstruct_path()
    :return:        List of latitudes & longitudes
    """
    if not path:
        return []

    coordinates = []

    if len(path) == 1:
        node = graph.nodes[path[0]]
        return [(node["y"], node["x"])]

    for u, v in zip(path[:-1], path[1:]):

        edge = get_shortest_edge(graph, u, v)
        geometry = edge.get("geometry")

        if geometry is not None and hasattr(geometry, "coords"):
            points = list(geometry.coords)

            # Ensure geometry follows the direction u -> v.
            ux, uy = graph.nodes[u]["x"], graph.nodes[u]["y"]

            first_distance = (points[0][0] - ux) ** 2 + (points[0][1] - uy) ** 2
            last_distance = (points[-1][0] - ux) ** 2 + (points[-1][1] - uy) ** 2

            if first_distance > last_distance:
                points.reverse()

        else:
            points = [
                (graph.nodes[u]["x"], graph.nodes[u]["y"]),
                (graph.nodes[v]["x"], graph.nodes[v]["y"])
            ]

        # Avoid repeating the connecting point.
        if coordinates and coordinates[-1] == points[0]:
            points = points[1:]

        coordinates.extend(points)

    # Convert longitude/latitude to tuple of latitude/longitude.
    return [(lat, lon) for lon, lat in coordinates]


def find_nearest_facilities(graph: nx.MultiDiGraph, facilities: pd.DataFrame,
                            latitude: float, longitude: float, limit: int = 5) -> list[dict]:
    """
    Find the nearest healthcare facilities by road distance.
    :param graph:       Road network
    :param facilities:  Pandas DataFrame of healthcare facilities
    :param latitude:    User's location
    :param longitude:   User's location
    :param limit:       Maximum number of facilities to search for
    :return:            List of dictionaries containing all relevant info for each found facility
    """

    # Convert user location to road network node.
    start_node, start_snap = get_nearest_node(graph, latitude, longitude)

    # Identify all facility destination nodes.
    target_nodes = set(facilities["node_id"])

    # Find at most limit facilities using Dijkstra's algorithm.
    distances, previous, settled = dijkstra(graph, start_node, targets=target_nodes, stop_after=limit)

    results = []

    for _, facility in facilities.iterrows():

        node = facility["node_id"]

        # Skip unreachable or unsettled facilities.
        if node not in settled:
            continue

        path = reconstruct_path(previous, start_node, node)

        if path is None:
            continue

        network_distance = distances[node]
        facility_snap = float(facility["snap_distance"])

        # Include distances between actual coordinates and their nearest road network nodes.
        total_distance = start_snap + network_distance + facility_snap

        route = ([(latitude, longitude)]
                 + get_route_coordinates(graph, path)
                 + [(facility["latitude"], facility["longitude"])])

        results.append({
            "name": facility["name"],
            "type": facility["healthcare"] if facility["healthcare"] else facility["amenity"],
            "latitude": facility["latitude"],
            "longitude": facility["longitude"],
            "facility": facility,                   # Full facility column for obtaining remaining values
            "distance": total_distance,             # Total distance including snapping
            "network_distance": network_distance,   # Distance between starting node and facility node
            "route": route,                         # List of latitude/longitude to get from start to facility
            "path": path                            # List of each node to get from start to facility
        })

    # Sort by total distance.
    results.sort(key=lambda x: x["distance"])

    return results
