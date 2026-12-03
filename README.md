# Implementation Notes

## Data Processing

Python version used: 3.13.14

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

For both functions, the number of locations or facilities to search for can be specified with the `limit` parameter.
