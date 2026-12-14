
from pathlib import Path
import pandas as pd
import networkx as nx
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

print("RAILWAY NETWORK MODELLING")
print("=" * 60)


# 1. Locate research datasets

root = Path(__file__).resolve().parent

folder = root / "PROCESSED_DATASETS"
figures = root / "FIGURES"
results = root / "RESULTS"

figures.mkdir(exist_ok=True)
results.mkdir(exist_ok=True)

source = folder / "regional_planned_events.parquet"


# 2. Load scheduled railway records

columns = [
    "id",
    "eva",
    "station_name",
    "snapshot_timestamp",
    "arrival_planned_time",
    "departure_planned_time"
]

df = pd.read_parquet(
    source,
    columns=columns
)

print("\nTotal regional railway events:", len(df))


# 3. Establish historical network reference period

START = pd.Timestamp("2025-01-01")
CUTOFF = pd.Timestamp("2025-01-08")

for col in [
    "snapshot_timestamp",
    "arrival_planned_time",
    "departure_planned_time"
]:
    df[col] = pd.to_datetime(df[col])

df["start_time"] = (
    df["arrival_planned_time"]
    .combine_first(df["departure_planned_time"])
)

df["end_time"] = (
    df["departure_planned_time"]
    .combine_first(df["arrival_planned_time"])
)

history = df[
    (df["start_time"] >= START)
    & (df["end_time"] < CUTOFF)
    & (df["end_time"] >= df["start_time"])
    & (df["snapshot_timestamp"] < CUTOFF)
].copy()

history = history.dropna(
    subset=["id", "eva"]
)

history["eva"] = history["eva"].astype(str)

print("\nHISTORICAL NETWORK DATA")
print("Reference start:", START)
print("Exclusive cutoff:", CUTOFF)
print("Historical events:", len(history))


# 4. Extract train journey identifiers
# and station stop sequences

parts = history["id"].astype("string").str.extract(
    r"^(.*)-([0-9]+)$"
)

history["trip_id"] = parts[0]

history["stop_sequence"] = pd.to_numeric(
    parts[1],
    errors="coerce"
)

invalid_ids = history["stop_sequence"].isna().sum()

print("Unrecognised event identifiers:", invalid_ids)

history = history.dropna(
    subset=["trip_id", "stop_sequence"]
)

history["stop_sequence"] = (
    history["stop_sequence"].astype(int)
)


# 5. Remove ambiguous trip sequences

duplicate_sequence = history.duplicated(
    subset=["trip_id", "stop_sequence"],
    keep=False
)

ambiguous_trips = history.loc[
    duplicate_sequence,
    "trip_id"
].unique()

print(
    "Trips with ambiguous stop sequences:",
    len(ambiguous_trips)
)

history = history[
    ~history["trip_id"].isin(ambiguous_trips)
].copy()

history = history.sort_values(
    ["trip_id", "stop_sequence"]
)

print("Usable historical events:", len(history))
print("Unique train trips:", history["trip_id"].nunique())


# 6. Identify successive observed station stops

groups = history.groupby(
    "trip_id",
    sort=False
)

history["next_eva"] = groups["eva"].shift(-1)

history["next_start_time"] = (
    groups["start_time"].shift(-1)
)

history["next_sequence"] = (
    groups["stop_sequence"].shift(-1)
)

history["sequence_gap"] = (
    history["next_sequence"]
    - history["stop_sequence"]
)

history["scheduled_travel_minutes"] = (
    history["next_start_time"]
    - history["end_time"]
).dt.total_seconds() / 60

movements = history[
    history["next_eva"].notna()
    & (history["eva"] != history["next_eva"])
    & (history["sequence_gap"] > 0)
    & (history["scheduled_travel_minutes"] >= 0)
].copy()

print("\nSCHEDULED TRAIN MOVEMENTS")
print("Usable movements:", len(movements))

print(
    "Movements with consecutive stop numbers:",
    int((movements["sequence_gap"] == 1).sum())
)

print(
    "Movements with intermediate stop gaps:",
    int((movements["sequence_gap"] > 1).sum())
)

if movements.empty:
    raise RuntimeError(
        "No valid station movements were identified."
    )


# 7. Aggregate directed railway network edges

edges = movements.groupby(
    ["eva", "next_eva"],
    as_index=False
).agg(
    service_frequency=("trip_id", "size"),

    mean_scheduled_travel_minutes=(
        "scheduled_travel_minutes",
        "mean"
    )
)

edges = edges.rename(
    columns={
        "eva": "source_eva",
        "next_eva": "target_eva"
    }
)

edges["mean_scheduled_travel_minutes"] = (
    edges["mean_scheduled_travel_minutes"].round(2)
)


# 8. Construct the railway network

G = nx.DiGraph()

station_names = (
    history.dropna(subset=["station_name"])
    .drop_duplicates("eva")
    .set_index("eva")["station_name"]
    .to_dict()
)

for eva in history["eva"].unique():

    G.add_node(
        eva,
        station_name=str(
            station_names.get(eva, eva)
        )
    )

for row in edges.itertuples(index=False):

    G.add_edge(
        str(row.source_eva),
        str(row.target_eva),

        weight=int(row.service_frequency),

        travel_minutes=float(
            row.mean_scheduled_travel_minutes
        )
    )

print("\nRAILWAY NETWORK SUMMARY")
print("Network stations:", G.number_of_nodes())
print("Directed network edges:", G.number_of_edges())

print(
    "Weakly connected components:",
    nx.number_weakly_connected_components(G)
)

print(
    "Network density:",
    round(nx.density(G), 6)
)

print(
    "Isolated stations:",
    len(list(nx.isolates(G)))
)


# 9. Calculate network centrality measures

print("\nCalculating network centrality measures...")

in_centrality = nx.in_degree_centrality(G)

out_centrality = nx.out_degree_centrality(G)

betweenness = nx.betweenness_centrality(
    G,
    normalized=True,
    weight=None
)

pagerank = nx.pagerank(
    G,
    weight="weight",
    max_iter=500
)

historical_counts = (
    history["eva"].value_counts().to_dict()
)


# 10. Generate station-level network features

station_records = []

for node in G.nodes():

    station_records.append({

        "eva": node,

        "station_name": G.nodes[node][
            "station_name"
        ],

        "in_degree": G.in_degree(node),

        "out_degree": G.out_degree(node),

        "in_degree_centrality":
            in_centrality[node],

        "out_degree_centrality":
            out_centrality[node],

        "betweenness_centrality":
            betweenness[node],

        "pagerank":
            pagerank[node],

        "incoming_service_frequency":
            G.in_degree(node, weight="weight"),

        "outgoing_service_frequency":
            G.out_degree(node, weight="weight"),

        "historical_station_events":
            historical_counts.get(node, 0)
    })

network_features = pd.DataFrame(
    station_records
)

network_features = network_features.sort_values(
    "betweenness_centrality",
    ascending=False
)


# 11. Report the structurally important stations

print("\nTOP 15 STATIONS BY BETWEENNESS CENTRALITY")

print(
    network_features[
        [
            "station_name",
            "in_degree",
            "out_degree",
            "betweenness_centrality",
            "pagerank"
        ]
    ].head(15).to_string(index=False)
)


# 12. Analyse the three pilot stations

names = network_features["station_name"]

pilot = network_features[
    names.isin([
        "Hannover Hbf",
        "Hildesheim Hbf"
    ])
    | names.str.fullmatch(
        r"G.*ttingen",
        case=False,
        na=False
    )
].copy()

print("\nPILOT STATION NETWORK FEATURES")

print(pilot.to_string(index=False))

print("\nPilot stations identified:", len(pilot))


# 13. Save network features and edges

network_features.to_parquet(
    folder / "station_network_features.parquet",
    index=False
)

network_features.to_csv(
    results / "station_network_features.csv",
    index=False,
    encoding="utf-8-sig"
)

edges.to_csv(
    results / "railway_network_edges.csv",
    index=False,
    encoding="utf-8-sig"
)

pilot.to_csv(
    results / "pilot_station_network_features.csv",
    index=False,
    encoding="utf-8-sig"
)

nx.write_graphml(
    G,
    folder / "railway_network.graphml"
)


# 14. Select a manageable network visualisation

pilot_nodes = pilot["eva"].tolist()

plot_nodes = set(pilot_nodes)

for node in pilot_nodes:

    neighbours = (
        set(G.predecessors(node))
        | set(G.successors(node))
    )

    def service_weight(other):

        incoming = G.get_edge_data(
            other, node, default={}
        ).get("weight", 0)

        outgoing = G.get_edge_data(
            node, other, default={}
        ).get("weight", 0)

        return incoming + outgoing

    ranked = sorted(
        neighbours,
        key=lambda n: (
            -service_weight(n), str(n)
        )
    )

    plot_nodes.update(ranked[:5])

if not plot_nodes:

    print(
        "WARNING: No pilot stations found. "
        "Plotting the ten highest-centrality stations."
    )

    plot_nodes = set(
        network_features["eva"].head(10)
    )

H = G.subgraph(
    sorted(plot_nodes)
).copy()


# 15. Generate railway network research figure

fig, ax = plt.subplots(figsize=(16, 11))

pos = nx.spring_layout(
    H,
    seed=42,
    k=1.5,
    weight=None
)

node_sizes = [
    1500 if node in pilot_nodes else 650
    for node in H.nodes()
]

node_colours = [
    "#D97706" if node in pilot_nodes
    else "#4472C4"
    for node in H.nodes()
]

nx.draw_networkx_nodes(
    H,
    pos,
    node_size=node_sizes,
    node_color=node_colours,
    alpha=0.9,
    ax=ax
)

nx.draw_networkx_edges(
    H,
    pos,
    arrows=True,
    arrowsize=15,
    alpha=0.45,
    connectionstyle="arc3,rad=0.08",
    ax=ax
)

labels = {
    node: G.nodes[node]["station_name"]
    for node in H.nodes()
}

nx.draw_networkx_labels(
    H,
    pos,
    labels=labels,
    font_size=8,
    ax=ax
)

ax.set_title(
    "Historical Regional Railway Service Network",
    fontsize=17,
    fontweight="bold"
)

ax.text(
    0.5,
    0.02,
    "Reference period: 1-7 January 2025 | "
    "Orange: pilot stations | "
    "Schematic service connectivity",
    transform=ax.transAxes,
    ha="center",
    fontsize=10
)

ax.axis("off")

plt.tight_layout()

plt.savefig(
    figures / "figure_10_railway_network.png",
    dpi=300,
    bbox_inches="tight"
)

plt.close(fig)


# 16. Generate centrality comparison figure

top = network_features.head(15).sort_values(
    "betweenness_centrality"
)

fig, ax = plt.subplots(figsize=(11, 8))

ax.barh(
    top["station_name"],
    top["betweenness_centrality"]
)

ax.set_title(
    "Top 15 Stations by Betweenness Centrality"
)

ax.set_xlabel("Normalised betweenness centrality")

ax.grid(axis="x", alpha=0.25)

plt.tight_layout()

plt.savefig(
    figures / "figure_11_station_centrality.png",
    dpi=300,
    bbox_inches="tight"
)

plt.close(fig)


print("\n" + "=" * 60)
print("RAILWAY NETWORK SAVED")
print("NETWORK FEATURES GENERATED")
print("2 NETWORK RESEARCH FIGURES GENERATED")
print("RAILWAY NETWORK MODELLING COMPLETED")
