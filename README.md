## Data Processing / Backend Notes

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
- Each facilitys node_id corresponds to its nearest road network node
- snap_distance represents the distance between a facility and its associated road node in meters

To match a users coordinates to the nearest road node:

```python
import osmnx as ox

start_node = ox.distance.nearest_nodes(
    graph, X=longitude, Y=latitude
)
```

Use the starting node and facility node IDs with Dijkstra's algorithm, using `length` as the edge weight.

Leave FORCE_REBUILD = False in process_data.py since we dont need to regenerate the dataset
