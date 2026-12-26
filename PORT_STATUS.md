# Driver San Francisco browser port

## Scope and gate state

Stage 0 was accepted by the user. The earlier measurements labelled high draw counts as driving. A new pilot showed the Shift selector over the street at those counts. The old figures are historical only. Use the HUD-verified windows below. Keep game data, profiles, generated code and traces local under the ignored `.bench/`. Keep the WAT translator and JS runtime unchanged.

The target is entirely client-side driving for five minutes at 960×540, p95 frame time ≤33.3 ms in three fresh runs. The next gate is Stage 1. Replay at least 300 consecutive driving frames with buffer and texture uploads in a browser worker. Compare the image and require CPU p95 ≤15 ms and GPU p95 ≤25 ms. If over budget try WebGPU with sm3.mjs, report both, then wait. Stage 2 is on hold. Its replacement gate uses measured real main-thread work in ms multiplied by Wasm time divided by original machine-code time on identical inputs, with a limit of 25 ms.

## 0b.1 | Fresh driving runs

The build uses the checked-in native source in a separate directory, with serial translation units, a new session and a memory limit. The copied launcher uses a private offline profile. The runs skip movies, mute audio, hide the window, select the Alfa with Left Shift and hold Up. See each run.log for the complete input script. Frame times are taken before swap. Each perf line covers a whole block. The summary uses elapsed ticks over the specified range, with the start excluded, and nearest-rank p95. Screenshot readbacks inside the window count toward elapsed time.

```sh
mkdir -p .bench
setsid --fork --wait prlimit --as=3221225472 bash measure/build.sh >.bench/build.log 2>&1
ulimit -c 0
for name in drive1 drive2 drive3; do python3 measure/run.py "$name" || exit; done
grep -hE '^\[(gl|perf)\]' .bench/drive{1,2,3}/run.log >.bench/driving-perf.log
python3 measure/report.py drive1 drive2 drive3
```

Raw summary follows. Full logs (including startup, menus and loading) are in [.bench/driving-perf.log](.bench/driving-perf.log) in run order. Each directory contains run.log and frames.tsv. The three [first](.bench/drive1/drive.png), [second](.bench/drive2/drive.png) and [third](.bench/drive3/drive.png) screenshots are lossless conversions of shot-2750.ppm. The surrounding shot-2650 through shot-2800 sequence shows the car accelerating and moving relative to the crosswalk, with the speed HUD present. The subsequent tutorial camera move is excluded. The strict 10% repeatability expectation was missed. Keep all runs. This short window does not establish sustained performance.

```text
[gl] Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2)
drive1 (2650,2800] frames=150 fps=63.310 ms/frame=15.795 p95=21.682 draws/frame=1390.41
drive2 (2650,2800] frames=150 fps=57.997 ms/frame=17.242 p95=22.051 draws/frame=1426.92
drive3 (2650,2800] frames=150 fps=54.118 ms/frame=18.478 p95=24.223 draws/frame=1412.37
FPS spread (max/min - 1) = 16.984%
```
