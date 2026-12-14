"""Regenerate six presentation figures using frozen research outputs only.
Place this file in MASTER THESIS 2026 and run it with Python.
Original figures, datasets, fitted models, and result tables are never modified.
"""
from pathlib import Path
import shutil
import tempfile
import pandas as pd
import networkx as nx
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parent
results = root / 'RESULTS'
original = root / 'FIGURES'
output = root / 'FIGURES_REVISED'
if output.exists():
    raise SystemExit('FIGURES_REVISED already exists. Rename it before running again.')
files = list(original.glob('*.png'))
if len(files) != 27:
    raise SystemExit(f'Expected 27 original PNGs; found {len(files)}. No output changed.')

# Read the exact outputs written by phases 08, 10, 13 and 14.
counts = pd.read_csv(results / 'target_class_distribution.csv', index_col=0)['connections']
assert counts.tolist() == [230957, 13934], 'Unexpected class counts'
G = nx.read_graphml(root / 'PROCESSED_DATASETS' / 'railway_network.graphml')
pilot = pd.read_csv(results / 'pilot_station_network_features.csv', dtype={'eva':str})
pilot_nodes = pilot['eva'].tolist()
assert len(pilot_nodes) == 3 and all(n in G for n in pilot_nodes)
leaderboard = pd.read_csv(results / 'ml_test_results.csv')
comparisons = pd.read_csv(results / 'ml_network_feature_comparison.csv')
intervals = pd.read_csv(results / 'ml_paired_network_bootstrap.csv')
scenario = pd.read_csv(results / 'journey_delay_scenarios.csv').sort_values('arrival_delay_minutes')
impact = pd.read_csv(results / 'journey_downstream_impact_summary.csv').sort_values('simulated_arrival_delay')
assert len(leaderboard) == 12 and len(scenario) == 9
assert int(scenario.loc[scenario.arrival_delay_minutes.eq(5), 'simulated_missed_connections'].iloc[0]) == 1922
assert int(impact.loc[impact.simulated_arrival_delay.eq(5), 'alternatives_identified'].iloc[0]) == 1762
assert float(impact.loc[impact.simulated_arrival_delay.eq(5), 'median_extra_wait_minutes'].iloc[0]) == 60

with tempfile.TemporaryDirectory(prefix='figure_review_', dir=root) as temp:
    stage = Path(temp)
    for path in files:
        shutil.copy2(path, stage / path.name)
    revised = []
    def save(fig, name):
        assert (stage / name).is_file(), f'Original missing: {name}'
        fig.tight_layout()
        fig.savefig(stage / name, dpi=300, bbox_inches='tight')
        plt.close(fig)
        revised.append(name)
        print('Revised:', name, flush=True)

    # 08: population scope; same two counts as the original chart.
    fig, ax = plt.subplots(figsize=(8,6))
    bars = ax.bar(['Feasible connection', 'Potentially missed connection'], counts.values)
    ax.bar_label(bars, labels=[f'{v:,}' for v in counts], padding=4)
    ax.set(title='Class Distribution of Eligible Connection Outcomes', ylabel='Number of labelled connections')
    ax.margins(y=.15)
    save(fig, 'figure_08_target_distribution.png')

    # 10: use the frozen historical graph and the original neighbour-selection rule.
    nodes = set(pilot_nodes)
    for node in pilot_nodes:
        neighbours = set(G.predecessors(node)) | set(G.successors(node))
        def service_weight(other):
            return G.get_edge_data(other,node,default={}).get('weight',0) + G.get_edge_data(node,other,default={}).get('weight',0)
        nodes.update(sorted(neighbours, key=lambda n:(-service_weight(n),str(n)))[:5])
    H = G.subgraph(sorted(nodes)).copy()
    fig, ax = plt.subplots(figsize=(18,12))
    pos = nx.spring_layout(H, seed=42, k=1.5, weight=None)
    nx.draw_networkx_nodes(H,pos,node_size=[1500 if n in pilot_nodes else 650 for n in H],node_color=['#D97706' if n in pilot_nodes else '#4472C4' for n in H],alpha=.9,ax=ax)
    nx.draw_networkx_edges(H,pos,arrows=True,arrowsize=15,alpha=.45,connectionstyle='arc3,rad=0.08',ax=ax)
    nx.draw_networkx_labels(H,pos,labels={n:G.nodes[n]['station_name'] for n in H},font_size=10,ax=ax,bbox=dict(facecolor='white',edgecolor='none',alpha=.8,pad=.5))
    ax.set_title('Historical Regional Railway Service Subnetwork',fontsize=17,fontweight='bold')
    ax.text(.5,.015,'1–7 January 2025 | Orange: pilot stations | Schematic, not a geographical map',transform=ax.transAxes,ha='center',fontsize=11)
    ax.margins(.18)
    ax.axis('off')
    save(fig,'figure_10_railway_network.png')

    # 13_06: show point estimates and paired exploratory percentile intervals.
    comp = comparisons.loc[comparisons.reference_experiment.eq('A_baseline')].merge(intervals,on=['enhanced_model','reference_model'],validate='one_to_one')
    assert len(comp)==9
    assert comp[['delta_average_precision','lower_95_percentile','upper_95_percentile']].notna().all().all()
    fig, ax = plt.subplots(figsize=(11,7))
    labels = {'B_station_network':'B – Station network','C_upstream_schedule':'C – Upstream schedule','D_network_aware':'D – Full network-aware'}
    for offset, alg, marker in [(-.22,'Logistic_Regression','o'),(0,'Random_Forest','s'),(.22,'XGBoost','^')]:
        rows = comp.loc[comp.algorithm.eq(alg)].set_index('enhanced_experiment').loc[list(labels)]
        ys = [i+offset for i in range(3)]
        points = ax.scatter(rows.delta_average_precision,ys,marker=marker,label=alg.replace('_',' '),zorder=3)
        ax.hlines(ys,rows.lower_95_percentile,rows.upper_95_percentile,color=points.get_facecolor()[0],lw=2)
    ax.axvline(0,color='black',lw=1,linestyle='--')
    ax.set_yticks(range(3),list(labels.values()))
    ax.invert_yaxis()
    ax.set_xlabel('Difference in test Average Precision relative to baseline')
    ax.set_title('Network Feature Contribution\nExploratory paired 95% percentile intervals (five test dates)')
    ax.grid(axis='x',alpha=.2)
    ax.legend(loc='best')
    save(fig,'13_06_network_feature_contribution.png')

    # 13_09: same performance values; remove the generic y-axis label.
    fig, ax = plt.subplots(figsize=(12,8))
    plot = leaderboard.copy()
    plot['label'] = plot.experiment.str[0]+' - '+plot.algorithm.str.replace('_',' ',regex=False)
    plot.set_index('label')[['validation_average_precision','average_precision']].rename(columns={'validation_average_precision':'Validation','average_precision':'Test'}).plot(kind='barh',ax=ax)
    ax.set(xlabel='Average Precision',ylabel='',title='Validation and Chronological Test Performance')
    save(fig,'13_09_validation_vs_test.png')

    # 14_04: make the counterfactual assumptions explicit.
    fig, ax = plt.subplots(figsize=(10,6))
    ax.plot(scenario.arrival_delay_minutes,scenario.simulated_missed_percentage,marker='o')
    ax.axvspan(1,5,alpha=.15,label='Small-delay interval')
    ax.set(xlabel='Simulated arrival delay (minutes)',ylabel='Simulated infeasible connections (%)',title='Connection Vulnerability under Arrival Delays\n5-minute minimum transfer; on-time outgoing trains (n = 10,468)')
    ax.legend(); ax.grid(alpha=.2)
    save(fig,'14_04_small_delay_impact.png')

    # 14_07: conditional additional scheduled departure gap, not actual waiting.
    available = impact.loc[impact.alternatives_identified.gt(0)]
    fig, (ax, coverage) = plt.subplots(2,1,figsize=(11,8),sharex=True,gridspec_kw={'height_ratios':[2,1]})
    ax.plot(available.simulated_arrival_delay,available.median_extra_wait_minutes,marker='o',label='Median')
    ax.plot(available.simulated_arrival_delay,available.mean_extra_wait_minutes,marker='s',label='Mean')
    ax.set(ylabel='Additional scheduled\ndeparture gap (minutes)',title='Conditional Recovery Gaps under Simulated Delays\nComparable departures within a 180-minute search horizon')
    ax.legend(); ax.grid(alpha=.2)
    coverage.plot(impact.simulated_arrival_delay,impact.alternative_coverage_percentage,marker='o')
    coverage.set(xlabel='Simulated arrival delay (minutes)',ylabel='Alternative coverage (%)',ylim=(0,105))
    coverage.grid(alpha=.2)
    save(fig,'14_07_downstream_waiting_time.png')
    assert len(revised)==6 and len(list(stage.glob('*.png')))==27
    (stage/'REVISION_NOTES.txt').write_text('Six figures regenerated from frozen research results.\n21 original PNGs copied unchanged.\nOriginal data, models and result tables not modified.\nManual review of revised labels and layout required.\n\n'+'\n'.join(revised),encoding='utf-8')
    shutil.copytree(stage,output)
print('27 FIGURES SAVED IN FIGURES_REVISED')
print('6 FIGURES REGENERATED; 21 COPIED UNCHANGED')
print('NO MODEL RETRAINING OR ORIGINAL FILE MODIFICATION')
print('FIGURE CORRECTIONS COMPLETED')
