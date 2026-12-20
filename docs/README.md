# Aquila field-data replay

[Open the public demonstration](https://svsnehaverma.github.io/AQUILA-AI-Powered-Digital-Twin-for-Construction-Sites/).

The browser interface follows the three views shown in the manuscript's Aquila digital-twin dashboard figure: asset status and summary, equipment location and state, and project/site overview. The fourth view demonstrates smartphone sensor diagnostics. It is a newly written standalone, visually related research interface, not the original consortium frontend or production Android application.

## Data lineage

The default demonstration uses **recorded field data**, not fabricated sensor signals or scripted states:

- Source: `Pixel1_second_round_20Hz-recovered.db` from the author's supplied `Data.zip`, 8 May 2025, Round 2 (13:00–13:40 database time; only relative elapsed time is exported). Its SHA-256 is `e1500f063913fc753649eca87ac693ae81d5bd92881cea0f65a1e35f8ab56059`.
- State estimates: archived `continuous_predictions.csv`, the label-blind causal replay in the manuscript supplement. A frozen Round-1 calibrated threshold and K-means hierarchy was applied to 30 s windows with a 15 s decision cadence; the website displays the saved estimates rather than running inference online.
- The 40-minute interval has 160 possible 15 s decisions, 156 available estimates, and four missing decisions. 124 available estimates have a working/idle/off reference label. The remaining 32 estimates correspond to travel or unlabelled windows, are shown as excluded, and do not enter the operating-time indicators.
- At the end of replay, the eligible predicted durations are **14.25 min working, 11.25 min idle, and 5.50 min off**, with working-time ratio 14.25 / (14.25 + 11.25) = **55.88%**. This is the causal replay cohort, not the paper's different 122-window stable-state evaluation (58.0% predicted working-time ratio).
- Exact original measurements are aggregated for browser display: 1 s medians of application-computed world-frame vector magnitudes; 15 s medians of world-frame axes; sample counts per 15 s bin. No interpolation or fabricated readings are added to the displayed sensor series. The browser's summary bins are diagnostic displays, not the filtered classifier feature vectors.
- GPS: 15 s median position with a minimum of five fixes, projected relative to the first valid bin and rounded to a 5 m grid. Absolute coordinates, device identifiers and raw SQLite records are not included. The location panel is a local coordinate plot, not an actual geographic basemap. GPS drift may be visible; no travel ground truth is inferred.
- Duration values represent the predicted labels assigned to 15 s decision intervals, not independent measured operation durations. Working-time ratio excludes off intervals; CO2 is not calculated because emissions were not independently measured.

The source database is not distributed. A derived public replay dataset is stored in `field-data.js`; its source fingerprints and generation code (`../scripts/build_demo_data.py`) are provided for traceability. To regenerate, supply your authorised local original database and archived causal prediction file.

## Running the interface

Open `index.html` next to `field-data.js` in a browser, or run:

```sh
python -m http.server 8000 --directory docs
```

Open http://localhost:8000. Select Play replay or use the scrubber to examine the original field data. Playback speed controls the display, not model inference latency. The mobile sensor view defaults to the recorded field measurements; the optional live browser-device mode requires a compatible phone and HTTPS, and its device-frame readings stay on that device. Live readings are not passed into the field recording or classifier.

**Limitations:** no production backend, model execution, commercial cloud credentials, live equipment connection, or independently verified end-to-end latency is provided.
