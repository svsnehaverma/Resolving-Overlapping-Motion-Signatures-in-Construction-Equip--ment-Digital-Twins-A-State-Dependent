<table align="center">
  <tr>
    <td align="center" width="10000">
      <img src="./Screenshot from 2025-06-22 16-59-03.png" width="800" height="400">
    </td>
  </tr>
</table>


# AI-Powered-Digital-Twin-for-Construction-Sites
This project aims to develop a plug-and-play device for monitoring the activity of construction equipment.


## Interactive Aquila research demonstration

Companion to *Resolving Overlapping Motion Signatures in Construction Equipment Digital Twins: A State-Dependent Hierarchical Inference Approach*.

- **[Open the Aquila field-data dashboard](https://svsnehaverma.github.io/AQUILA-AI-Powered-Digital-Twin-for-Construction-Sites/)** — the asset summary, equipment location, project overview and smartphone sensor views.
- [Data provenance, limitations and setup](docs/README.md) — the original Round-2 field-data replay, archived causal predictions, and exact definitions of operational indicators.
- [Replay frontend](docs/index.html) and [derived data](docs/field-data.js).

This newly constructed research interface follows the dashboard layout presented in the manuscript. The field replay uses measured sensor summaries and archived classifier estimates from Round 2 (8 May 2025), not a synthetic scenario. It is a **recorded-data replay**, not the original production React Native/Expo application, cloud frontend, live equipment connection, or online classifier. Relative GPS positions are rounded to protect precise location. Travel, unlabelled and missing decisions are excluded from the operating-time indicators. CO2 emissions were not measured. The optional smartphone-motion view reads local browser sensors without transmitting them and does not feed the classifier.

Existing scripts, model files, screenshots and generated states in this repository are historical Aquila development material, not the complete revised manuscript reproducibility package.
