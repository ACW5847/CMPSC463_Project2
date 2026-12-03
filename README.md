# Implementation Notes

## Data Processing

Python version used: 3.13 (the pinned requirements need 3.12 or newer)

Install dependencies:

```bash
pip install -r requirements.txt
```

All processed datasets are included in the repository--no additional data downloads or preprocessing are required

To load the graph and facility data:

```python
import pandas as pd
from process_data import load_graph, DATA_DIR

graph = load_graph()
facilities = pd.read_csv(DATA_DIR / "facilities.csv")
```

- The graph is a weighted, directed NetworkX MultiDiGraph covering PA
- Contains 570,420 nodes, 1,469,215 edges, and 1,889 healthcare facilities
- Graph loading takes approximately 12 seconds. Only load it once during backend startup
- Edge weights are stored under length in meters
- Node coordinates are stored as x (longitude) and y (latitude)
- Each facility's node_id corresponds to its nearest road network node
- snap_distance represents the distance between a facility and its associated road node in meters

To match a users coordinates to the nearest road node:

```python
import osmnx as ox

start_node = ox.distance.nearest_nodes(
    graph, X=longitude, Y=latitude
)
```

Use the starting node and facility node IDs with Dijkstra's algorithm, using length as the edge weight.

Leave FORCE_REBUILD = False in process_data.py since we dont need to regenerate the dataset


## Backend

The backend exposes three functions: `load_data()`, `location_search()`, and `find_nearest_facilities()`.

Usage:
```python
from backend import *

graph, facilities = load_data()
address, (latitude, longitude) = location_search("penn state abington")[0]
results = find_nearest_facilities(graph, facilities, latitude, longitude)
```

`location_search()` returns the addresses and geographic locations from a search query.

`find_nearest_facilities()` returns a list of dictionaries containing all relevant information about the facilities that were found, sorted from closest to farthest:
- `name`: name of facility
- `type`: type of service the facility provides
- `latitude`/`longitude`: the geographic location of the facility
- `network_distance`: distance between starting node and facility node in network
- `distance`: total distance, including snapping distances between network and start/facility
- `route`: list of latitude/longitude points along the shortest path to facility
- `path`: list of nodes along shortest path to facility
- `category`: `hospital`, `clinic`, or `doctor`, used by the app's filter
- `steps`: turn-by-turn directions, each a dict with `maneuver`, `instruction`, and `distance` in meters
- `duration`: estimated drive time in seconds, based on `maxspeed` or a default speed for the road type

At most `limit` facilities are returned, even when several facilities share a road node.

`location_search()` only returns places inside Pennsylvania and returns an empty list when nothing matches.

`load_data()` adds a `category` column to the facilities DataFrame, so you can filter it before passing it to `find_nearest_facilities()`.


## Desktop App

The app is built with CustomTkinter and tkintermapview, so the whole project stays in Python.

Run it from source:

```bash
python app.py
```

Search for a place or address (or type `latitude, longitude`), pick a match if there are several, then filter by facility type and click a result to see its route and directions. Map tiles and address search need an internet connection.

Build the Windows executable:

```bash
python build.py
```

The app is written to `dist/PA Healthcare Finder/`, with the road network data copied into its `data` folder. Share the whole folder, not just the `.exe`. The build is roughly 560 MB.

For both functions, the number of locations or facilities to search for can be specified with the `limit` parameter.
