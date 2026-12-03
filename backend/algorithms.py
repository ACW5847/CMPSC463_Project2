"""
Algorithms

The primary function is find_nearest_facilities(), which implements Dijkstra's algorithm to find the nearest
facilities from a user's starting point.
"""

from __future__ import annotations

import ast
import heapq
import math
import re
from collections import Counter

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    import pandas as pd
    import networkx as nx

from .data_loader import get_nearest_node, facility_type, facility_category

DEFAULT_SPEEDS_MPH = {"motorway": 65, "trunk": 55, "primary": 45, "secondary": 40, "tertiary": 35,
                      "unclassified": 30, "residential": 25, "living_street": 15}
FALLBACK_SPEED_MPH = 25
METERS_PER_SECOND_PER_MPH = 0.44704
MERGE_UNNAMED_BELOW_METERS = 60
MERGE_STRAIGHT_BELOW_METERS = 150
COMPASS = ("north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest")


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

        points = get_edge_points(graph, u, v, get_shortest_edge(graph, u, v))

        # Avoid repeating the connecting point.
        if coordinates and coordinates[-1] == points[0]:
            points = points[1:]

        coordinates.extend(points)

    # Convert longitude/latitude to tuple of latitude/longitude.
    return [(lat, lon) for lon, lat in coordinates]


def get_edge_points(graph: nx.MultiDiGraph, u, v, edge: dict) -> list[tuple[float, float]]:
    geometry = edge.get("geometry")

    if geometry is not None and hasattr(geometry, "coords"):
        points = list(geometry.coords)

        # Ensure geometry follows the direction u -> v.
        ux, uy = graph.nodes[u]["x"], graph.nodes[u]["y"]

        first_distance = (points[0][0] - ux) ** 2 + (points[0][1] - uy) ** 2
        last_distance = (points[-1][0] - ux) ** 2 + (points[-1][1] - uy) ** 2

        if first_distance > last_distance:
            points.reverse()

        return points

    return [
        (graph.nodes[u]["x"], graph.nodes[u]["y"]),
        (graph.nodes[v]["x"], graph.nodes[v]["y"])
    ]


def parse_osm_values(value) -> list[str]:
    if isinstance(value, (list, tuple)):
        return [str(item) for item in value]

    text = "" if value is None else str(value).strip()

    if text in ("", "None", "nan", "<NA>"):
        return []

    if text.startswith("["):
        try:
            return [str(item) for item in ast.literal_eval(text)]
        except (ValueError, SyntaxError):
            pass

    return [text]


def get_edge_name(edge: dict) -> str | None:
    names = parse_osm_values(edge.get("name"))
    return Counter(names).most_common(1)[0][0] if names else None


def get_edge_speed(edge: dict) -> float:
    for value in parse_osm_values(edge.get("maxspeed")):
        match = re.match(r"\s*(\d+(?:\.\d+)?)\s*(mph)?", value)
        if match and float(match.group(1)) > 0:
            speed = float(match.group(1))
            mph = speed if match.group(2) else speed / 1.609344
            return mph * METERS_PER_SECOND_PER_MPH

    for highway in parse_osm_values(edge.get("highway")):
        base = highway.removesuffix("_link")
        if base in DEFAULT_SPEEDS_MPH:
            return DEFAULT_SPEEDS_MPH[base] * METERS_PER_SECOND_PER_MPH

    return FALLBACK_SPEED_MPH * METERS_PER_SECOND_PER_MPH


def estimate_duration(graph: nx.MultiDiGraph, path: list) -> float:
    total = 0.0

    for u, v in zip(path[:-1], path[1:]):
        edge = get_shortest_edge(graph, u, v)
        total += float(edge["length"]) / get_edge_speed(edge)

    return total


def get_bearing(start: tuple[float, float], end: tuple[float, float]) -> float:
    lon1, lat1, lon2, lat2 = map(math.radians, (start[0], start[1], end[0], end[1]))
    x = math.sin(lon2 - lon1) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(lon2 - lon1)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def classify_turn(angle: float) -> str:
    side = "right" if angle > 0 else "left"
    size = abs(angle)

    if size < 25:
        return "straight"
    if size < 60:
        return f"slight_{side}"
    if size < 150:
        return side
    return "uturn"


def describe_turn(maneuver: str, name: str | None) -> str:
    onto = f" onto {name}" if name else ""

    if maneuver == "straight":
        return f"Continue onto {name}" if name else "Continue straight"
    if maneuver == "uturn":
        return f"Make a U-turn{onto}"
    if maneuver.startswith("slight_"):
        return f"Slight {maneuver.removeprefix('slight_')}{onto}"
    return f"Turn {maneuver}{onto}"


def build_directions(graph: nx.MultiDiGraph, path: list) -> list[dict]:
    arrive = {"maneuver": "arrive", "instruction": "Arrive at destination", "distance": 0.0}

    if not path or len(path) < 2:
        return [arrive]

    segments = []

    for u, v in zip(path[:-1], path[1:]):
        edge = get_shortest_edge(graph, u, v)
        raw_points = get_edge_points(graph, u, v, edge)
        points = [point for i, point in enumerate(raw_points) if i == 0 or point != raw_points[i - 1]]
        if len(points) < 2:
            points = [(graph.nodes[u]["x"], graph.nodes[u]["y"]), (graph.nodes[v]["x"], graph.nodes[v]["y"])]

        segment = {
            "name": get_edge_name(edge),
            "distance": float(edge["length"]),
            "start_bearing": get_bearing(points[0], points[1]),
            "end_bearing": get_bearing(points[-2], points[-1])
        }

        previous = segments[-1] if segments else None
        if previous and (segment["name"] == previous["name"]
                         or (segment["name"] is None and segment["distance"] < MERGE_UNNAMED_BELOW_METERS)):
            previous["distance"] += segment["distance"]
            previous["end_bearing"] = segment["end_bearing"]
        else:
            segments.append(segment)

    first = segments[0]
    heading = COMPASS[round(first["start_bearing"] / 45) % 8]
    steps = [{
        "maneuver": "depart",
        "instruction": f"Head {heading} on {first['name']}" if first["name"] else f"Head {heading}",
        "distance": first["distance"]
    }]

    roads = [first["name"]]

    for previous, segment in zip(segments[:-1], segments[1:]):
        angle = (segment["start_bearing"] - previous["end_bearing"] + 540) % 360 - 180
        maneuver = classify_turn(angle)

        if maneuver == "straight" and (segment["name"] == roads[-1]
                                       or segment["distance"] < MERGE_STRAIGHT_BELOW_METERS):
            steps[-1]["distance"] += segment["distance"]
            continue

        roads.append(segment["name"])
        steps.append({
            "maneuver": maneuver,
            "instruction": describe_turn(maneuver, segment["name"]),
            "distance": segment["distance"]
        })

    steps.append(arrive)
    return steps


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
            "type": facility_type(facility["amenity"], facility["healthcare"]),
            "category": facility_category(facility["amenity"], facility["healthcare"]),
            "latitude": facility["latitude"],
            "longitude": facility["longitude"],
            "distance": total_distance,             # Total distance including snapping
            "network_distance": network_distance,   # Distance between starting node and facility node
            "route": route,                         # List of latitude/longitude to get from start to facility
            "path": path,                           # List of each node to get from start to facility
            "steps": build_directions(graph, path),
            "duration": estimate_duration(graph, path)
        })

    # Sort by total distance.
    results.sort(key=lambda x: x["distance"])

    return results[:limit]
