# Driver San Francisco — Browser Native Port Status

## Goal
Entirely client-side in the browser, 30 FPS (p95 frame time <= 33.3 ms,
5 minutes of driving, 960x540). No native host process — everything runs
inside the browser tab: x86 game execution, renderer, audio, input, saves.

## January 1, 2027 · Three specialized guest functions

**66 ms gate missed.** All three candidates failed, with **0/3,000** measured guest intervals at or below 66 ms. The fastest single interval was 98.770 ms. The median of run p95s went from 276.160 ms to 303.325 ms (+9.84%). The previous hybrid module is active again. The replacements are retained as an opt-in experiment.

### Stable-power driving results

[Six runs](.bench/bn/leaf-summary.log), 1,000 fixed-clock driving intervals each. A is the previous hybrid. B changes three guest functions. Same `/?audit&phase1&breakdown&full`, `worker/full-worker.mjs`, MX450, 960×540, default detail and active game audio with desktop output silenced. Times are median / nearest-rank p95 in ms. Page counts are in millions.

| Order | Guest CPU | Wall interval | FPS | Page entries p95 |
| --- | ---: | ---: | ---: | ---: |
| 1 A | 133.947 / 269.410 | 192.828 / 335.255 | 4.747 | 6.709 |
| 1 B | 135.475 / 314.985 | 197.105 / 383.715 | 4.543 | 7.435 |
| 2 B | 129.687 / 295.625 | 186.013 / 362.645 | 4.770 | 7.523 |
| 2 A | 129.727 / 276.160 | 187.898 / 338.915 | 4.802 | 7.001 |
| 3 A | 139.495 / 294.765 | 202.530 / 368.155 | 4.409 | 7.162 |
| 3 B | 136.295 / 303.325 | 197.650 / 378.500 | 4.533 | 7.440 |

**No demonstrated driving gain.** Guest p95 rose by 16.92%, 7.05% and 2.90% in the three pairs. Both groups failed the 5% repeatability check, with guest p95 range/median of 9.18% for A and 6.38% for B. Page entries at p95 rose by 10.82%, 7.45% and 3.89%. These are different workload samples. The slower observed p95 cannot be attributed solely to the replacements. All three functions ran faster in isolation.

All 2,310 mains samples reported online with performance policy and maximum frequency 4,200,000 kHz. The largest gap was 1.023 seconds. The first pedal event was at 1,711 with 180 warmup Presents. All six runs passed 17/17 HUD checks and the expected ten pedal events. The same-index road mask was nearest at 17/17 samples in each pair. Median overlaps were 0.908, 0.952 and 0.814. This does not establish bit-identical driving. Two rejected warmups (2B at 1,721 and 2A at 1,491) provided zero intervals. The first A used unbuffered event logging. Splitting 433 adjacent JSON objects preserved all non-newline bytes and the raw file. Other captures used buffered logging.

### Correctness and coverage

The comparison is against the previous hybrid build (`e841711`), including its exact square root and division kernels. The candidate is `0a12eb5`. It specializes the highest-ranked unambiguous sampled owner (0x40b110), the high-frequency mask leaf it shares the translation unit with (0x4085d0), and the reciprocal-root leaf (0x40b1c0). Larger multi-page routines such as 0x91ab20 remain translated. The code is opt-in, pins the executable hash and retains the fused fallback and alternate entries.

| Original address | Replacement | Original calls matched | Used specialization | Median ns/call A → B |
| --- | --- | ---: | ---: | ---: |
| 0x40b110 | Local extended-precision polynomial | 798,254 | 797,162 | 907.24 → 726.98 |
| 0x4085d0 | Wasm SIMD bit selection | 32,789,605 | 32,789,605 | 66.42 → 58.90 |
| 0x40b1c0 | Four ordered reciprocal roots | 1,289,280 | 1,289,280 | 830.28 → 680.05 |

[Stage 4c](.bench/bn/leaf-verify02.log) matched 49,961,476/49,961,476 observed calls through Present 2,910 across 19 functions. The first 18 plan entries were identical to the previous build. Batch 4 also checks the polynomial's overwritten argument, x87 tags and all 80 bits of ST(0). The [linked Wasm tests](.bench/bn/leaf-micro02.log) compared context, scratch and data on 8,192 inputs per function, 24,576 matches total. Timings above are isolated Node/V8 measurements including reset and call overhead, 12 alternating timed rounds of 131,072 calls after four warmups. Counters run only in native validation. The browser build uses no native execution service.

The initial version (`c63bab8`, timing harness `8816b98`) passed [49,457,012 comparisons](.bench/bn/leaf-verify01.log), but only 42,417/1,357,384 root calls took the replacement. The revised version handles signed zeros directly, uses exact x87 handling for exceptional lanes and preserves load/store order for overlapping buffers. Both passed the linked context and audio checks. No x87 precision reduction.

### Reproduction

Use the local Stage 4 inputs and the same CPU profile. Only table.c and code0001.c changed in the existing cmp01 directory. For a fresh build, run gen.sh, then specialize.py before compile.py. The commands below use the incremental objects and previously recorded compiler flags. Use fresh capture names on reruns.

```bash
# e841711 full.wasm SHA-256 ab536ee95d5325bb8e84b233b805585f3cfa52ceb9b57c77b8a4a439398abf0f
mkdir driver-wasm-port/build/leaf-before
cp driver-wasm-port/build/x86/full.{json,wasm} driver-wasm-port/build/leaf-before/
export DSF_FULL_BUILD=cmp01
export __NV_PRIME_RENDER_OFFLOAD=1 __GLX_VENDOR_LIBRARY_NAME=nvidia DSF_LOW_DETAIL=0 DSF_MUTE=0
# First A captured separately with the c63bab8 monitor. Avoid unbuffered server output.
python3 -B driver-wasm-port/tests/stable-ac.py .bench/bn/leaf1a.jsonl python3 -B driver-wasm-port/x86/serve.py --full --test phase1 --port 0 --timeout 900 --out .bench/bn/leaf1a >.bench/bn/leaf1a.log 2>&1
# 0a12eb5. Run specialize.py once per fresh fused source tree.
python3 -B measure/full/specialize.py cmp01
python3 -B - <<'PY'
import subprocess,shlex
from pathlib import Path
d=Path('.bench/4b/cmp01')
for unit in ('table','code0001'):
    for arch in ('native','wasm'):
        log=d/arch/(unit+'.log')
        cmd=shlex.split(log.read_text().splitlines()[0])
        assert cmd[-4:]==['-c',str(d/(unit+'.c')),'-o',str(log.with_suffix('.o'))]
        subprocess.run(cmd,check=True)
PY
driver-wasm-port/.venv/bin/python -B measure/full/audit.py cmp01
python3 -B measure/diff/build.py
python3 -B measure/diff/audit.py
head -19 .bench/d-cmp01/plan.tsv | cmp - .bench/d-leaf-before/plan.tsv
python3 -B measure/full/browser.py cmp01
node measure/full/test_browser.mjs cmp01
node measure/full/test_leaves.mjs driver-wasm-port/build/leaf-before --time
# First version used leaf01d and order 4 2 3 1. Final version used leaf02d.
for batch in 3 4 2 1; do
  python3 -B -u measure/diff/run.py "leaf02d$batch" "$batch" || break
done
python3 -B measure/diff/totals.py --verify leaf02d1 leaf02d2 leaf02d3 leaf02d4
# 0a12eb5 full.wasm SHA-256 3eef237901347b79b7a80b1718378130f9bd708bb93e701a5d996b497d72b623
python3 -B -u driver-wasm-port/tests/full-pairs.py driver-wasm-port/build/leaf-before .bench/bn/leaf --ac
for v in a b; do python3 -B driver-wasm-port/tests/phase1.py --full .bench/bn/leaf{1,2,3}"$v".log; done
for n in 1 2 3; do python3 -B driver-wasm-port/tests/route-check.py .bench/bn/leaf"$n"{a,b} .bench/bn/leaf"$((n%3+1))"b; done
python3 -B - <<'PY'
from pathlib import Path
import csv,statistics
for f in sorted(Path('.bench/bn').glob('leaf[123][ab]/phase1.tsv')):
 rows=list(csv.DictReader(f.open(),delimiter='\t'))
 t=sum(float(r['guestMs']) for r in rows)
 p=sum(int(r['pageEntries']) for r in rows)
 g=sorted(float(r['guestMs']) for r in rows)
 w=sorted(float(r['wallMs']) for r in rows)
 print(f.parent.name, *[round(x,3) for x in (statistics.median(g),g[949],statistics.median(w),w[949],1e6/sum(w),t/1e3,p/1e6,1e6*t/p,min(g))],sum(ms<=66 for ms in g))
PY
# After archiving B in build/leaf-candidate and restoring A, 6b68d58
node measure/full/test_browser.mjs cmp01
python3 -B driver-wasm-port/tests/full-pairs.py driver-wasm-port/build/leaf-before .bench/bn/leaf --ac --candidate driver-wasm-port/build/leaf-candidate --report
grep -m1 '"event": "pedal"' .bench/bn/leaf*-rejected-*/*.log
python3 -B - <<'PY'
from pathlib import Path
p=Path('.bench/bn/leaf1a.raw')
assert p.read_bytes().replace(b'\n',b'')==p.with_suffix('.log').read_bytes().replace(b'\n',b'')
print(p.read_bytes().count(b'}{'))
PY
```

## January 1, 2027 · First hybrid math experiment

The user reopened optimization after the feasibility decision below. This experiment replaces the inner loops for extended-precision square root and division in the full recompile. No change to the 66 ms decision threshold, 33.3 ms target, or game settings. The browser runs the entire game. Native programs below are offline comparison tools.

**Driving results.** Guest p95 fell in all four comparisons. The first three pairs' median of run p95s fell from 330.300 to 286.575 ms (13.24%). Wall p95 went from 394.205 to 354.205 ms (10.15%). **The existing 5% repeatability check failed for both builds.** Guest p95 range divided by median was 16.39% for A and 23.48% for B. Treat the size of the driving gain as provisional. No hybrid interval out of 4,000 reached 66 ms. The best hybrid p95 was 243.135 ms, still 3.68× the cutoff. No 30 FPS claim.

Each row is 1,000 fixed-clock intervals after 180 warmup Presents. A is the full baseline, B adds the two hybrid math paths. Times in ms are median / nearest-rank p95. The [comparison](.bench/bn/hyb01-pairs.log) retains the original three pairs plus an extra reversed pair to check power effects.

| Pair in run order | Power at throttle → finish | Guest | Wall | FPS | p95 million page entries |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 A | battery | 158.675 / 380.945 | 231.725 / 459.380 | 3.779 | 7.375 |
| 1 B | battery | 134.905 / 286.575 | 195.415 / 354.205 | 4.555 | 7.273 |
| 2 B | battery | 139.020 / 310.410 | 200.287 / 384.600 | 4.453 | 7.073 |
| 2 A | battery → charging | 146.828 / 326.815 | 211.373 / 390.995 | 4.210 | 6.762 |
| 3 A | charging | 134.387 / 330.300 | 191.890 / 394.205 | 4.552 | 7.283 |
| 3 B | charging | 133.812 / 243.135 | 193.043 / 299.425 | 4.835 | 6.412 |
| 4 B | charging | 135.562 / 259.205 | 196.143 / 314.355 | 4.758 | 6.548 |
| 4 A | charging | 135.127 / 292.135 | 194.390 / 351.110 | 4.617 | 6.865 |

**Limits.** Pairs 1, 3 and 4 had matching recorded power states. The median of their paired guest p95 changes was −24.77%. Wall medians worsened by 0.60% and 0.90% in the two charging pairs. Page entry p95 dropped by 11.96% and 4.61% in those pairs, so the workloads differ. In pair 4, aggregate guest cost per page entry changed only from 59.891 to 59.233 ns. A page may contain different amounts of work. The route check found the corresponding minimap frame nearest in 17/17 samples per pair, with median road-mask overlap 0.970, 0.877, 0.948 and 0.918. All eight drives passed HUD, motion, clock, audio and ten pedal-event checks. These checks do not establish identical physics, audio quality or a repeatable end-to-end speedup.

**Excluded starts.** Required pedal anchor 1,711. `hyb02b-1481` completed 1,000 intervals at 141.122 / 344.080 ms guest, 205.085 / 419.440 ms wall and 4.281 FPS, but started at 1,481. `hyb02b-1701` and `hyb03b-1491` were stopped during warmup, with zero measured intervals. All three are retained locally. No interval was trimmed from an accepted run.

**Scope.** The earlier profile at `51e5c9b` found 3,536 / 3,745 self samples in arithmetic87 and 1,464 / 1,561 in quotient87 on threads 2 / 3. Root extraction was inside arithmetic87. The original 0x40b1c0 has 4 FSQRT instructions and 4 divisions in 53 bytes. The first replacement targets the shared math used by these routines. No whole physics or game subsystem has been replaced.

**Implementation and checks.** `95de2dc` uses Wasm f64 sqrt and division to estimate a significand. An exact 128-bit residual corrects low bits. The result is accepted only after checking the floor inequalities with integers. Otherwise the old integer loop runs. The final precision control, rounding, flags and exponent handling stay shared. The [validation log](.bench/bn/hyb01-check.log) at `8d48de4` includes the following results.

| Check | Result |
| --- | --- |
| Wasm kernel comparison, 12 control modes | 786,432/786,432 records identical for each operation including status and extra significand bits |
| Isolated Wasm, median ns/record, 12 timed rounds alternating order | root 319.03 → 100.05 (3.19×), division 180.61 → 96.48 (1.87×) |
| Hardware x87 vs native and Wasm | Each matched 106,778 extended checkpoints and 12 × 25,315 mode records |
| Full image audit | 61,644/61,644 entries, 2,893,806 instructions, 59 explicit traps, 553 objects per target, zero warnings |
| Stage 4c vs original at Present 2,910 | 49,150,343/49,150,343 matched on 18 functions, batches 2,732,086 + 45,015,657 + 1,402,600. Last batch is 0x40b1c0 |
| Linked browser module | Interrupted call, 2 contexts, 3 audio comparisons, 1 expected trap passed |

**Reproduction.** Run from the game directory with the existing Stage 4 inputs. Baseline `b941207` used the retained rem01 full.wasm SHA-256 `7651472641bdcaec3fb37c3987c42dcd40687075c0cb9753728be306ed8f99e7`. The first A ran separately and was revalidated by the pair runner. B at `8d48de4` is 109,174,079 bytes, SHA-256 `ab536ee95d5325bb8e84b233b805585f3cfa52ceb9b57c77b8a4a439398abf0f`. Both use `/?audit&phase1&breakdown&full`, `worker/full-worker.mjs`, 960×540, default detail, active game audio and a silent desktop sink.

```bash
# b941207, before relinking. Use unused capture names for fresh measurements.
export __NV_PRIME_RENDER_OFFLOAD=1 __GLX_VENDOR_LIBRARY_NAME=nvidia DSF_LOW_DETAIL=0 DSF_MUTE=0
mkdir driver-wasm-port/build/hyb01-before
cp driver-wasm-port/build/x86/full.{json,wasm} driver-wasm-port/build/hyb01-before/
python3 -B driver-wasm-port/x86/serve.py --full --test phase1 --port 0 --timeout 900 --out .bench/bn/hyb01a >.bench/bn/hyb01a.log 2>&1
objdump -d -Mintel --start-address=0x40b1c0 --stop-address=0x40b1f5 Driver.exe
# 8d48de4
python3 -B measure/x87/hybrid.py
for type in --extra --modes; do
  for mode in hardware after; do driver-wasm-port/.venv/bin/python -B measure/x87/build.py "$mode" "$type"; done
done
python3 -B measure/x87/extra.py
python3 -B measure/x87/modes.py oracle native wasm
# Incremental rem01 build in cmp01. Only table.c includes the changed implementation.
export DSF_FULL_BUILD=cmp01
python3 -B - <<'PY'
from pathlib import Path
import shlex,subprocess
d=Path('.bench/4b/cmp01')
assert [f.name for f in d.glob('*.c') if b'#define X87_IMPLEMENTATION' in f.read_bytes()]==['table.c']
for arch in ('native','wasm'):
    log=d/arch/'table.log'
    cmd=shlex.split(log.read_text().splitlines()[0])
    assert cmd[-4:]==['-c',str(d/'table.c'),'-o',str(log.with_suffix('.o'))]
    subprocess.run(cmd,check=True)
PY
driver-wasm-port/.venv/bin/python -B measure/full/audit.py cmp01
python3 -B measure/diff/build.py
python3 -B measure/diff/audit.py
cmp .bench/d-jan01/plan.tsv .bench/d-cmp01/plan.tsv
for batch in 1 2 3; do python3 -B -u measure/diff/run.py "hyb01d$batch" "$batch" || break; done
python3 -B measure/diff/totals.py --verify hyb01d1 hyb01d2 hyb01d3
python3 -B measure/full/browser.py cmp01
node measure/full/test_browser.mjs cmp01
python3 -B -u driver-wasm-port/tests/full-pairs.py driver-wasm-port/build/hyb01-before .bench/bn/hyb0
```

The final three captures (3B, 4B, 4A) used the same modules with the updated runner at `b59ca07`. The runner rechecks earlier logs before continuing. Rejected captures were moved aside with the first pedal frame as suffix. The commands below include the two expected repeatability failures.

```bash
python3 -B -u driver-wasm-port/tests/full-pairs.py driver-wasm-port/build/hyb01-before .bench/bn/hyb0 --pairs 4
python3 -B driver-wasm-port/tests/full-pairs.py driver-wasm-port/build/hyb01-before .bench/bn/hyb0 --report
python3 -B driver-wasm-port/tests/phase1.py --full .bench/bn/hyb0{1,2,3}a.log
python3 -B driver-wasm-port/tests/phase1.py --full .bench/bn/hyb0{1,2,3}b.log
for n in 1 2 3 4; do
  python3 -B driver-wasm-port/tests/route-check.py .bench/bn/hyb0"${n}"{a,b} .bench/bn/hyb0"$((n%4+1))"b
done
grep -m1 '"event": "pedal"' .bench/bn/hyb0?b-*.log
python3 -B driver-wasm-port/tests/phase1.py --full .bench/bn/hyb02b-1481.log
python3 -B - <<'PY'
from pathlib import Path
import csv,statistics
for f in sorted(Path('.bench/bn').glob('hyb0[1234][ab]/phase1.tsv')):
 rows=list(csv.DictReader(f.open(),delimiter='\t'))
 t=sum(float(r['guestMs']) for r in rows)
 p=sum(int(r['pageEntries']) for r in rows)
 g=sorted(float(r['guestMs']) for r in rows)
 w=sorted(float(r['wallMs']) for r in rows)
 print(f.parent.name, *[round(x,3) for x in (statistics.median(g),g[949],statistics.median(w),w[949],1e6/sum(w),t/1e3,p/1e6,1e6*t/p,min(g))],sum(ms<=66 for ms in g))
PY
```

## January 15, 2027 decision

### January 8 checkpoint · evaluated January 1, 2027

**Stop.** The browser-only full recompile has no supported path to guest p95 ≤66 ms under the current plan. The 295.075 ms baseline requires 4.47× speedup (77.63% removed). Even the most aggressive scenario below needs a further 1.81×. The January 15 three-run gate was conditional on this checkpoint and was not run. The five-minute 33.3 ms target remains unmet. No settings or precision changes.

**Evidence.** Baseline `4b85677` and [profile](.bench/bn/fullslow02/budget.txt) `51e5c9b` each passed 1,000 fixed-clock intervals, 17/17 HUD checks, all 10 pedal changes starting at 1,711, and nonzero audio. Same full.wasm (`76514726…`), seed, fixture, MX450, 960×540 and default detail. Guest median/p95 was 123.443/295.075 ms on the baseline and 159.745/368.560 ms with profiling. The laptop was charging for the baseline and discharging for the profile. Only 9/50 slowest guest frames shared indices. This is a diagnostic, with no paired speedup claim. The earlier `fullslow01` capture stopped at 1,716 before measurement and contributed zero intervals.

**Slowest 50 by guest time.** The per-thread timers reconcile across all 1,000 intervals. Of 299,971 labeled self samples, 43,376 fell in these 50 and 43,368 agreed with the scheduler. Timers continued through 6.445 seconds of gaps across 31 recordings. Guest function counts use the nearest translated caller of each helper. Multiple possible owners stay grouped.

| Thread | Mean ms other 950 / slow 50 | Leading self samples | Guest addresses and samples |
| ---: | ---: | --- | --- |
| 1 | 108.173 / 118.234 | round87 733, invoke 679 | 0052e200 374, 0040b110 365 |
| 2 | 6.127 / 190.140 | arithmetic87 3,536, quotient87 1,464 | 0091ab20 1,429, 0040b110 1,216 |
| 3 | 5.712 / 197.112 | arithmetic87 3,745, quotient87 1,561 | 0040b110 1,304, 00918960 839 |
| 4 | 29.347 / 33.051 | page31842 282 | 00bc6fa0 or 00bc72d0 300 |
| 9 | 20.247 / 18.974 | round87 124 | 00cb28c0 226 |
| 11 | 3.102 / 7.143 | arithmetic87 119 | 00425af0 or 00425b70 230 |

Threads 2 and 3 start at 0x922c90. Their largest shared group (0040f5d0, 0040f650, 0040f6c0) accounts for 3,061 and 3,203 samples respectively. Both ran ≥1 ms in 46/50 intervals. Perfect pair overlap could hide 152.587 ms on average there. **We could verify 0 ms of safe new overlap.** One Wasm context, shared memory, cooperative locks and waits preclude assuming independence. Overlap could shorten elapsed time while leaving total CPU work unchanged.

**Breakdown of the 564.656 ms slow-frame mean.** Self samples apportion each thread's measured time within each interval. Direct calls could target 36.117 ms (6.40%) of visible call and return handling, including required checks. Necessary semantics run in x87 helpers (215.404 ms), instruction helpers (24.994 ms) and translated bodies/entries (22.533 ms). Their implementation costs may be reducible. Page code (247.133 ms) and fallback paths (16.887 ms) mix game work with dispatch, register and memory overhead. Another 1.588 ms was unclassified or unsampled. These data cannot isolate an irreducible floor or justify a specific SIMD or register saving. No measured saving is credited.

**Sensitivity only.** Each row ranks all 1,000 modeled intervals again. The last column multiplies 295.075 by modeled p95 / 368.560. Zero costs and perfect overlap are deliberately optimistic assumptions. The ten functions use only unambiguous owners, excluding call handling. No x87 change was made.

| Hypothetical change | Profile p95 ms | Baseline-scaled ms |
| --- | ---: | ---: |
| Free call and return handling | 337.056 | 269.852 |
| Also free x87 helpers | 250.902 | 200.876 |
| Free call handling and ten hottest functions | 256.343 | 205.233 |
| Perfect overlap of threads 2 and 3 alone | 313.090 | 250.665 |
| Perfect overlap of all threads alone | 185.540 | 148.546 |
| Free call handling, ten free functions and perfect overlap of all threads | 148.996 | 119.288 |

The existing Stage 4c snapshots from `18c0f66` still verify 46,983,469/46,983,469 observed calls across 18 functions through Present 2,910. Commands below use local captures. The baseline command follows in the next section.

```bash
# 51e5c9b, use a fresh output name for a new capture. First attempt used fullslow01.
systemd-run --user --unit=dsf-fullslow02 --working-directory="$PWD" \
  --setenv=__NV_PRIME_RENDER_OFFLOAD=1 --setenv=__GLX_VENDOR_LIBRARY_NAME=nvidia \
  --setenv=DSF_LOW_DETAIL=0 --setenv=DSF_MUTE=0 --property=RuntimeMaxSec=1070s \
  --property=LimitCORE=0 --property="StandardOutput=file:$PWD/.bench/bn/fullslow02.log" \
  --property=StandardError=inherit /usr/bin/python3 -B driver-wasm-port/tests/thread-profile.py .bench/bn/fullslow02 --full
# 6efd3fc, after capture
python3 -B driver-wasm-port/tests/full-budget.py .bench/bn/fullbase2.log .bench/bn/fullslow02.log >.bench/bn/fullslow02/budget.txt
DSF_FULL_BUILD=cmp01 python3 -B measure/diff/totals.py --verify rem02d1 rem02d2 rem02d3
git show 51e5c9b:measure/full/browser.c
git show 51e5c9b:driver-wasm-port/runtime/whole.mjs
git show 51e5c9b:driver-wasm-port/runtime/threads.mjs
```

### January 1 · Full browser build missed the 66 ms threshold

**Guest CPU p95 was 295.075 ms. All 1,000 measured guest intervals exceeded 66 ms.** The fastest was 93.510 ms. Wall p95 was 351.840 ms and the measured average was 4.995 FPS. No measured wall interval met 33.3 ms. Guest p95 alone would need a 4.47× speedup to reach the decision threshold and 8.86× to fit in the entire frame budget. The present build does not support a credible 30 FPS claim. The subsequent January 8 checkpoint above supersedes the initial baseline decision.

This is one instrumented full-recompile baseline, before new hot-function optimization experiments. It does not show a theoretical lower bound or a three-run performance comparison. No five-minute acceptance pass has been made. No gain is claimed against the old engine. Its dispatch counters are not comparable and this run did not sample the full module's function-level hotspots.

| Metric | Median | p95 |
| --- | ---: | ---: |
| Wall interval, ms | 178.048 | 351.840 |
| Guest execution, ms | 123.443 | 295.075 |
| Windows services, ms | 21.458 | 27.340 |
| Serialization, ms | 7.283 | 8.610 |
| Queue wait, ms | 0.000 | 0.005 |
| Renderer CPU, ms | 10.058 | 14.665 |
| GPU, ms | 16.555 | 19.414 |
| Draw calls | 1,861 | 2,157 |
| Host calls | 39,459 | 50,485 |
| Page entries | 2,177,559.5 | 7,252,385 |

[Run log](.bench/bn/fullbase2.log) at `4b856770ef980d564dba136ad7cc675120f55fe6` used `/?audit&phase1&breakdown&full`, `worker/full-worker.mjs`, `build/x86/full.wasm` from `645f848` (SHA-256 `7651472641bdcaec3fb37c3987c42dcd40687075c0cb9753728be306ed8f99e7`), the existing shared renderer and MX450. The test used 960×540, default detail, audio enabled, desktop output silenced, fixture `17fb9c72…` and seed `8a496137…`. The audio worklet reported nonzero 48 kHz output and repeated samples. The fixed guest clock advanced 33.3 ms per Present with no extra idle time in the measured window. Nonzero sound does not demonstrate glitch-free playback.

The capture reached 1,200 driving Presents, including 180 for warmup after the first pedal event at 1,711. The [1,000 measured intervals](.bench/bn/fullbase2/phase1.tsv) between Presents 1,891 and 2,891 span 200.21414 seconds of wall time. All ten pedal changes, 1,001 Present, cost and GPU records per stream, and 17/17 HUD checks passed, with zero consecutive low-motion samples. [Early screenshot](.bench/bn/fullbase2/1920.png) and [late screenshot](.bench/bn/fullbase2/2880.png). Guest execution is elapsed host time inside Wasm. Concurrent stages and separately ranked percentiles do not add up to wall p95.

```bash
# 4b85677, previously verified rem01 translation
export __NV_PRIME_RENDER_OFFLOAD=1 __GLX_VENDOR_LIBRARY_NAME=nvidia DSF_LOW_DETAIL=0 DSF_MUTE=0
python3 -B driver-wasm-port/x86/serve.py --full --test phase1 --port 0 --timeout 900 \
  --out .bench/bn/fullbase2 >.bench/bn/fullbase2.log 2>&1
python3 -B driver-wasm-port/tests/phase1.py --full .bench/bn/fullbase2.log
sha256sum .bench/bn/fullbase2/{phase1.tsv,phase1.json}
python3 -B - <<'PY'
import csv
rows=list(csv.DictReader(open('.bench/bn/fullbase2/phase1.tsv'),delimiter='\t'))
for key,limit in [('guestMs',66),('wallMs',33.3)]:
    ms=[float(r[key]) for r in rows]
    print(key,len(ms),sum(t>limit for t in ms),min(ms),sorted(ms)[949]/limit)
print(sum(float(r['wallMs']) for r in rows))
PY
```

### January 1 · Fixed-clock driving with the full build

[`45bf4b9` first attempt](.bench/bn/fullbase1.log) used the whole-image worker, 960×540, default detail, Web Audio and a silent desktop sink. The selection transitioned to driving at Present 1,710 and the first pedal event was at 1,711. After 180 warmup Presents the capture reached 1,996, leaving **105 of 1,000 intervals**. Thread 9 stopped in the routine at 0xc28f34, FPREM at 0xc28f3f, slot 6. The last frame had 1,932 draws. No percentile from this incomplete run is accepted.

`645f848` computes FPREM and FPREM1 with the full significand, including partial reduction and the quotient flags. The extended test on hardware, native and Wasm added 160 operand/instruction cases with a reset for each. Native and Wasm each matched **106,778/106,778** checkpoints. The [rebuild](.bench/bn/rem01-wasm.log) replaced three generated files and recompiled the helper in table.c. All 551 guest units linked into 109,173,230 bytes, SHA-256 `7651472641bdcaec3fb37c3987c42dcd40687075c0cb9753728be306ed8f99e7`. The linked resume, two thread contexts, three audio comparisons and negative control passed. The [audit](.bench/4b/cmp01/audit.log) still counted 61,644/61,644 entries, 59 explicit traps and zero warnings across 553 objects per target.

```bash
# Use full_probe, rebuild_full and check_trace below.
# 45bf4b9
full_probe fullbase1 phase1 900
objdump -d -Mintel --start-address=0xc28f34 --stop-address=0xc28fbe Driver.exe
# 645f848, incremental build directory cmp01, clean equivalent below
rebuild_full rem01
check_trace rem01
# 18c0f66, same translation, new differential loader and unchanged plan
python3 -B measure/diff/build.py
python3 -B measure/diff/audit.py
check_trace rem02
```

**Stage 4c completeness.** The [first verification](.bench/bn/rem01-trace.log) at `645f848` failed. At frame 2,910, 17/18 functions had matching totals. In [batch 2](.bench/d-cmp01/rem01d2.log), 0x4085d0 recorded 35,956,780 calls started, 35,956,778 confirmed equal, no mismatch record. Aggregate equal counts were 2,847,435, 49,160,892 and 1,289,944. The total was 53,298,271 equal of 53,298,273 started. The loader SHA-256 was `5773e1300e1e1606b714e63a30da79ac0f2b8a60367ebbf0718e672d999082d6`. The counters were sampled separately while guest threads could be inside comparisons. The two outstanding calls cannot be verified retroactively.

`18c0f66` pauses new hook entries at the final snapshot until all active comparisons finish. The same checks still reject any mismatch or incomplete count. The [fresh set](.bench/bn/rem02-trace.log) covered 18/18 functions at frame 2,910. All **46,983,469** calls matched, split across batches as 2,591,956, 43,128,457 and 1,263,056. The previously incomplete function had 31,183,863 starts and confirmations. Loader SHA-256 was `72a203d1297d729d4ef872e578e091c424be3e9f1741672fac2aefd6d791a8d1`. This loader change is confined to native validation. Browser Wasm remained unchanged.

### January 1 · Full recompile in Chrome

The opt-in path uses `html/index-native.html?full` (served at `/?full`), `worker/full-worker.mjs`, `build/x86/full.json` and `build/x86/full.wasm`. It verifies the guest module and PE hashes and uses the existing renderer, Windows services, input, saves and audio. No block engine, cold modules or shader helper modules are loaded for guest execution. The full image counts **page entries**, including entries within nested calls. This is a different work unit from the old block counter. Wall time and guest milliseconds keep the same host clock.

| Commit | Test and raw log | Page entries | API calls | Outcome |
| --- | --- | ---: | ---: | --- |
| `38fca05` | [entry only](.bench/bn/fullentry1.log) | 98,835 | 1,166 | Entry 0xc2fbd0, first target 0xc47f52, return 0xc2fbd5, startup budget ended at 0xd2d980 |
| `38fca05` | [menu 1](.bench/bn/fullmenu1.log) | 3,150,072 | 193,476 | Failed after 11 Presents on thread 7, PC 0xc9f2c0, reason 2, operand 6 |
| `2d5aeef` | [menu 2](.bench/bn/fullmenu2.log) | 2,794,461 | 128,855 | Same failure after 11 Presents. Capturing CPUID leaf 6 did not help. Reverted in `fd7ead6` |

Both menu tests used 960×540 on the MX450 with default detail, Web Audio connected and desktop output silenced. Entry only never starts audio. First module SHA-256 `31a8ab7607beaa352cd170d3eb230d4133031bb3f9efac79f1d6cdd8e6566bff`, 109,123,125 bytes. The second was `e66f28c2dea64f989a4207bbc1223272e6b6c8de5a46be7c8b8d438ef139d9fe`, 109,123,158 bytes. Both linked 551 guest units from `jan01`.

The reported PC was the fused function entry. Its comparison at 0xc9f31c read x87 slot 6 through a binary64-only accessor after a non-popping float store. The new FCOMI family lowering compares extended significands and exponents before setting flags. Hardware, native and Wasm tests on `fd7ead6` included the audio compare pattern, adjacent 64-bit integers and quiet NaNs. **954 checkpoints each, 0 mismatches** on each translation. The first sandboxed hardware launch stopped with SIGSYS, then the 32-bit executable ran outside the sandbox. The integrated test at `1aae9c8` first used the JMP fixture in place of the CALL fixture. After correcting the test, it reproduced fault 2 in the old second module on the first audio case.

```bash
# From the repository root. Local browser runs use fresh profiles and saves.
export __NV_PRIME_RENDER_OFFLOAD=1 __GLX_VENDOR_LIBRARY_NAME=nvidia DSF_LOW_DETAIL=0 DSF_MUTE=0
full_probe() {
  python3 -B driver-wasm-port/x86/serve.py --full --test "$2" --port 0 --timeout "$3" \
    --out ".bench/bn/$1" >".bench/bn/$1.log" 2>&1
}
# 38fca05
python3 -B measure/full/browser.py jan01
full_probe fullentry1 entry 60
full_probe fullmenu1 menu 180
# 2d5aeef
d=.bench/4b/jan01
cc -O2 measure/sites/profile.c -o "$d/profile-new"
taskset -c 3 "$d/profile-new" >"$d/new.h"
sed '/^{6u,/d' "$d/new.h" | cmp "$d/cpu_profile.h" -
cp "$d/new.h" "$d/cpu_profile.h"
python3 -B measure/full/browser.py jan01
full_probe fullmenu2 menu 180
objdump -d -Mintel --start-address=0xc9f2c0 --stop-address=0xc9f342 Driver.exe
# fd7ead6
taskset -c 3 "$d/profile" >"$d/cpu_profile.h"
for mode in hardware after; do
  driver-wasm-port/.venv/bin/python -B measure/x87/build.py "$mode" --extra
done
python3 -B measure/x87/extra.py
# 1aae9c8 with the retained 2d5aeef module, expected failure
node measure/full/test_browser.mjs jan01
```

**Integrated checks.** The two sign changes below affect distinct x87 instructions. Each preserves the extended significand and exponent. Tests use fresh browser profiles with the same detail and audio configuration. The short Free Drive test is only a startup and visual check. No timing from it counts toward the 1,000-interval measurement or five-minute gate.

| Commit | Test | Outcome |
| --- | --- | --- |
| `1aae9c8` | [menu 3](.bench/bn/fullmenu3.log) | [Visible menu](.bench/bn/fullmenu3/1740.png), 2 navigation events, 1,764 Presents, DirectSound peak 8,144 |
| `1aae9c8` | [Free Drive 1](.bench/bn/fullfree1.log) | Failed at Present 2,435 on thread 9 after 213,971,581 page entries and 6,567,921 API calls. PC 0xc8cac1, FCHS at 0xc8cac9, x87 slot 7 |
| `8b29849` | [Free Drive 2](.bench/bn/fullfree2.log) | Failed at Present 2,574 on thread 2 after 304,370,050 page entries and 7,951,061 API calls. PC 0x447970, FABS at 0x447982, x87 slot 7 |
| `e26862d` | [Free Drive 3](.bench/bn/fullfree3.log) | Failed at Present 2,590 on thread 9 after 335,238,589 page entries and 7,776,972 API calls. PC 0xc8d2b0, FPTAN at 0xc8d2e0, x87 slot 7 |
| `1d031ae` | [Free Drive 4](.bench/bn/fullfree4.log) | Failed at Present 2,786 on thread 9 after 467,385,267 page entries and 14,993,775 API calls. PC 0xcc89c0, FYL2X at 0xcc89da, x87 slot 4 |
| `23a9976` | [Free Drive 5](.bench/bn/fullfree5.log) | Failed at Present 2,597 on thread 9 after 452,084,894 page entries and 14,692,152 API calls. PC 0xcc8730, FCOS at 0xcc8842, x87 slot 3 |
| `63b350c` | [Free Drive 6](.bench/bn/fullfree6.log) | Shift at 2,980, accelerator at 3,010, [81 mph at 3,060](.bench/bn/fullfree6/3060.png). Failed on thread 9 at 3,100 after 91 driving Presents, 1,480,517,294 page entries and 25,034,664 API calls. PC 0xc3927e, FXAM at 0xc39294, x87 slot 6. Native verification overlapped part of this visual check. |

| Revision | Browser module bytes | Wasm SHA-256 | Native and Wasm x87 mismatches, each |
| --- | ---: | --- | ---: |
| `1aae9c8` | 109,189,183 | `4f84d17ea9d98a752f3baee50c21970e5b54b7d68fb699fa58ccf1662b2a9747` | 0 / 954 |
| `8b29849` | 109,187,241 | `f9388a4f28e2f79a19987fc0b7da49e69981f8380be2d4c51ca0ea466b557b74` | 0 / 1,024 |
| `e26862d` | 109,180,004 | `ca99ff48456d69a85445c039cb4659ac6d1a191bc1301c84a9e6b41e568dbed1` | 0 / 1,094 |
| `1d031ae` | 109,181,999 | `581a413a8edc076ad19240fcf1400b7e75aa35d9e347767561aa8801c23c79a4` | 0 / 49,096 |
| `23a9976` | 109,174,181 | `84fa00c349f7dc0c0f6bfb383df440edcb8c3d8e05a0515b24d5e904cdc257d6` | 0 / 58,396 |
| `63b350c` | 109,174,736 | `ce96923ddaec883fdbbcf36558d8070b27d2821f54adc3b1b1adcdbaaf3be783` | 0 / 106,398 |
| `45bf4b9` | 109,174,666 | `2188e48317e05cfcb6563c0bd84323212043eaca3f3e8359c8d9db89123046d2` | 0 / 106,458 |

The audio filter at 0xc8d2b0 uses the binary32 approximation of π and a 48,000 Hz sample rate. The new tangent code keeps extended inputs for magnitudes below two radians. The differential checks compare the final float after the reciprocal and store at 0xc8d2e8 and the x87 status for all 24,001 integer cutoff frequencies from 0 through 24 kHz. They do not prove identical intermediate rounding on all CPUs. Larger ordinary arguments still use libm. Unsupported extended inputs still stop execution.

The following audio routine uses FYL2X, FRNDINT, F2XM1 and FSCALE in the same calculation. The new helper group preserves extended inputs and the logarithm constants. The hardware comparison covers both float outputs and final x87 status for 4,650 input pairs at 48 kHz. Unsupported inputs, including nonpositive logarithm arguments, still trap. These are correctness checks, with no claim of a speed improvement.

At `63b350c`, sine and cosine use the same fixed-point series below four radians. The test checks the float cosine coefficient, sine and status for the same 24,001 cutoffs. It preserves the guard for larger extended angles.

Each module passed the interrupted indirect call, two-context resume, three audio deadline comparisons and one expected trap. The first full build used `cmp01`. The incremental builds regenerated all units in `sign01` and `abs01` and used the same compiler directory `cmp01`. The only header addition in each was the corresponding new macro. Unchanged sources without that macro reused their existing objects after byte comparisons. The updates replaced 40 and 78 generated files respectively. The tangent update then replaced seven sources from `tan01` and recompiled `table.c` for the new helper in `soft87.h`. The audio curve update replaced 18 sources from `exp01` and recompiled `table.c`. The sine and cosine update replaced eight sources from `trig01` plus `table.c`. The FXAM update replaced one source from `exam01` plus `table.c`. The first object set remains in `.bench/4b/cmp01-before-sign`. Use the following commands at the listed revisions with a fresh build directory for independent reproduction.

```bash
rebuild_full() {
  export DSF_FULL_BUILD="$1"
  for mode in hardware after; do
    driver-wasm-port/.venv/bin/python -B measure/x87/build.py "$mode" --extra || return
  done
  python3 -B measure/x87/extra.py &&
  bash measure/full/gen.sh "$1" &&
  python3 -B measure/full/compile.py "$1" wasm-only &&
  python3 -B measure/full/browser.py "$1" &&
  node measure/full/test_browser.mjs "$1" &&
  python3 -B measure/full/compile.py "$1" &&
  driver-wasm-port/.venv/bin/python -B measure/full/audit.py "$1" &&
  python3 -B measure/diff/build.py &&
  python3 -B measure/diff/audit.py
}
# 1aae9c8
rebuild_full cmp01
full_probe fullmenu3 menu 180
full_probe fullfree1 free 360
objdump -d -Mintel --start-address=0xc8cac1 --stop-address=0xc8cb15 Driver.exe
# 8b29849
rebuild_full sign01
full_probe fullfree2 free 360
objdump -d -Mintel --start-address=0x447970 --stop-address=0x447a18 Driver.exe
# e26862d
rebuild_full abs01
full_probe fullfree3 free 360
objdump -d -Mintel --start-address=0xc8d2b0 --stop-address=0xc8d35a Driver.exe
# 1d031ae
rebuild_full tan01
full_probe fullfree4 free 360
objdump -d -Mintel --start-address=0xcc89c0 --stop-address=0xcc8abb Driver.exe
# 23a9976
rebuild_full exp01
full_probe fullfree5 free 360
objdump -d -Mintel --start-address=0xcc8730 --stop-address=0xcc88e0 Driver.exe
# 63b350c
rebuild_full trig01
full_probe fullfree6 free 360
objdump -d -Mintel --start-address=0xc3927e --stop-address=0xc392ef Driver.exe
# 45bf4b9
rebuild_full exam01
```

**Reverification.** The `45bf4b9` [audit](.bench/4b/cmp01/audit.log) still covers 61,644/61,644 entries and 2,893,806 instructions with 59 explicit traps, 553 objects per target and zero compiler warnings. All 551 generated units in the incremental directory matched the new translation byte for byte. The [separate probe](.bench/4b/cmp01/test.log) returned 1, unwind 321 and the four expected trap reasons 1, 1, 2, 3 on native and Chrome. Probe SHA-256 `aef176ed93080487dbe0a7d791263bfd77f2d7f4b3a419b9b1b158b42268a8c5` differs from the browser game module.

| Commit and Stage 4c totals | Batch 1 | Batch 2 | Batch 3 | Equal calls | Mismatches |
| --- | ---: | ---: | ---: | ---: | ---: |
| [`63b350c`](.bench/bn/trig01-trace.log) | 2,720,469 | 45,752,269 | 1,373,664 | 49,846,402 | 0 |
| [`45bf4b9`](.bench/bn/exam01-trace.log) | 2,633,144 | 44,618,226 | 1,317,768 | 48,569,138 | 0 |

The two checks use independent native runs through frame 2,910. Each covers all 18 functions in the original plan. The plan and each loaded binary were verified before accepting the results. The `trig01` loader SHA-256 was `efc0d26307c3b46c2d77889ac0ade9daa0ed0b7007979dbe9c7470bfe2eb6b8d`. The `exam01` loader was `fac9a7da3ad5f6260bc279d6cf32b659f491d0bfeade298e8e8ad3796cf2f637`.

```bash
# After the corresponding rebuild_full command above. Both incremental runs
# used DSF_FULL_BUILD=cmp01. Use the selected fresh directory for a clean run.
check_trace() {
  cmp .bench/d-jan01/plan.tsv ".bench/d-$DSF_FULL_BUILD/plan.tsv" || return
  for batch in 1 2 3; do
    python3 -B -u measure/diff/run.py "$1d$batch" "$batch" >".bench/d-$DSF_FULL_BUILD/$1d$batch.log" 2>&1 || return
    magick ".bench/$1d$batch/shot-2800.ppm" -resize 400x ".bench/$1d$batch/check.png"
    python3 -B measure/diff/totals.py "$1d$batch"
  done
  python3 -B measure/diff/totals.py --verify "$1d1" "$1d2" "$1d3"
}
# 63b350c
check_trace trig01
# 45bf4b9
check_trace exam01
python3 -B measure/full/run.py "$DSF_FULL_BUILD"
sha256sum ".bench/4b/$DSF_FULL_BUILD/probe.wasm"
diff -q .bench/4b/{cmp01,exam01}/table.c
for unit in .bench/4b/exam01/*.c; do cmp "$unit" ".bench/4b/cmp01/${unit##*/}" || break; done
```

### January 1 checkpoint · Stage 4c

**All 47,637,574 calls in the defined three-batch differential trace matched.** The historical run failed at frame 2378 in 0x40b1c0 with original x87 status 0x0025 versus 0x0020. The fresh build using the existing x87 fixes passed through frame 2910 in every batch. No additional change to x87 arithmetic was necessary. The comparison covers the 18 planned guest functions in the native build. It cannot establish correctness of all 61,644 entries or the browser's performance.

| Batch and local log | Functions executed / planned | Equal / started calls | Snapshot | Frame 2800 |
| --- | ---: | ---: | ---: | --- |
| [1](.bench/d-jan01/jan01d1.log) | 13 / 13 | 2,642,639 / 2,642,639 | 2910 | [52 mph](.bench/jan01d1/check.png) |
| [2](.bench/d-jan01/jan01d2.log) | 4 / 4 | 43,742,687 / 43,742,687 | 2910 | [55 mph](.bench/jan01d2/check.png) |
| [3 · 0x40b1c0](.bench/d-jan01/jan01d3.log) | 1 / 1 | 1,252,248 / 1,252,248 | 2910 | [51 mph](.bench/jan01d3/check.png) |

The original plan and regenerated plan are byte-identical. Each batch observes a separate native drive with the same controls. Speeds vary slightly across these real-time runs. Every launch used the same loader SHA-256 `5a1b5116efee1f3361238ed410682e2b6016d0c313bc421a3843e83d6545cf34`. Wwise reported 48 kHz stereo, peak 3397 on first signal in all three. The old runner's literal path replacement no longer matched `measure/run.py`. Revision `403a77e` selects the private build explicitly, checks the copied loader hash and verifies complete snapshots, unique entries and counts. As a negative control it rejected the [historical batch 3](docs/HISTORY.md) at frame 2378 with reason 10.

**Full image build.** Generation at `97c3f78` covered 2,893,806 instructions. The [audit](.bench/4b/jan01/audit.log) found 61,644/61,644 entry points, 18,719 indirect call sites, 1,560 indirect jumps and **59 explicit traps**. Native and Wasm each compiled 553 objects without warnings. The [first link](.bench/bn/jan01-build.log) failed for missing libc-mt and libclang_rt.builtins-mt. Building the two local SDK libraries took 8.55 s. The [relink](.bench/bn/jan01-relink.log) produced a 153,615,848-byte native probe and 107,528,919-byte Wasm probe. A shell wrapper tried to assign the read-only zsh variable `status` after relinking. The output files and the following execution checks confirmed the link succeeded.

The [Chrome smoke test](.bench/4b/jan01/test.log) on `403a77e` confirmed isolation, 134,217,728 bytes shared memory, probe 1, unwind 321 and all four expected traps on both platforms. Wasm SHA-256 was `45378d0ba1fc6fbf6f7144a7a7a22d0b7114ba78e0f61d83a01da950f40b4d61`. The smoke test took 281.965 ms to start. It exercises selected guest paths only. **No full-recompile browser driving p95 is available yet.** Next, connect this build to browser execution, Windows imports, thread scheduling and rendering, then validate real driving before measuring optimizations.

```bash
# 97c3f78, fresh output directory and existing Stage 4a inventory
bash measure/full/all.sh jan01 > .bench/bn/jan01-build.log 2>&1
# 403a77e, recovery with the installed SDK and the same translation objects
sdk="$PWD/driver-sf-web/boxedwine/runtime/emsdk"
EM_CONFIG="$sdk/.emscripten" EMCC_CORES=4 "$sdk/upstream/emscripten/embuilder" build libc-mt libclang_rt.builtins-mt
bash measure/full/build.sh jan01
driver-wasm-port/.venv/bin/python -B measure/full/audit.py jan01
python3 -B measure/full/run.py jan01
export DSF_FULL_BUILD=jan01 __NV_PRIME_RENDER_OFFLOAD=1 __GLX_VENDOR_LIBRARY_NAME=nvidia
python3 -B measure/diff/build.py
python3 -B measure/diff/audit.py
cmp .bench/d/plan.tsv .bench/d-jan01/plan.tsv
python3 -B measure/diff/totals.py --verify d1 d2 d3  # historical negative control
for batch in 1 2 3; do
  python3 -B -u measure/diff/run.py "jan01d$batch" "$batch" > ".bench/d-jan01/jan01d$batch.log" 2>&1 || break
  magick ".bench/jan01d$batch/shot-2800.ppm" -resize 400x ".bench/jan01d$batch/check.png"
done
python3 -B measure/diff/totals.py --verify jan01d1 jan01d2 jan01d3
sha256sum .bench/4b/jan01/probe.wasm .bench/{d-jan01,jan01d1,jan01d2,jan01d3}/native-port/peloader
```

### Route and slow-frame attribution

With the fixed clock, three fresh on runs below had the same pedal anchor (1611). The closest road mask on the minimap was at the same Present for all 51 pairwise comparisons (17 screenshots × 3 pairs). The median intersection over union of white pixels was 1.000 in each pair, with minimum 0.957. Median block counts ranged from 4.891 to 4.901 million and p95 from 13.408 to 13.867 million. This checks visual alignment at sampled positions. Exact world coordinates were unavailable.

The [first separate diagnostic](.bench/bn/threadhot.log), `98f73d8`, recorded all 1,000 intervals but lost the function profile at Profiler.stop. Combined guest execution time on threads 2 and 3 averaged 212.164 ms for the slowest 50 wall intervals and 9.056 ms for the other 950. Its wall median / p95 was 183.143 / 369.545 ms.

The [second diagnostic](.bench/bn/threadparts/report.txt) at `de5ad76` saved 25 profiles with 2.616 s total gaps between recordings. Guest time came from per-thread worker timers across all 1,000 driving intervals, including the gaps. These [per-frame counters](.bench/bn/threadparts/threads.tsv) reconcile to the guest totals. Named JS callers identify threads in each Chrome CPU sample. After aligning timestamps on non-tail frames, the scheduler agreed with those labels for 100% of slow-frame samples on threads 2 and 3 to two decimal places. Profiling adds overhead, so this drive is for attribution only. Median / p95 was 177.575 / 388.515 ms wall and 131.215 / 338.270 ms guest.

| Thread | Mean guest ms, other 950 | Mean guest ms, slowest 50 | Mean million blocks, other / slow | Leading sampled guest functions on slow frames |
| ---: | ---: | ---: | ---: | --- |
| 1 | 78.694 | 105.187 | 2.803 / 2.947 | 0x85d820 (167), 0xba0cb0 (156) |
| 2 | 6.360 | 106.936 | 0.282 / 4.030 | 0x91ab20 (1482), 0x8b3340 (699), 0x4085d0 (317) |
| 3 | 6.116 | 107.875 | 0.266 / 4.343 | 0x91ab20 (909), 0x918960 (859), 0x8b3340 (738) |
| 4 | 24.913 | 37.020 | 1.320 / 1.356 | 0xbc6ec0 (167), 0xbc72d0 (147) |
| 9 | 24.901 | 25.883 | 0.604 / 0.631 | 0xcb28c0 (114), 0xc98c00 (89) |

Threads 2 and 3 share start address 0x922c90. They spend most of the additional time executing guest work. Of 9,040 and 9,361 thread-labeled slow-frame samples, 1,048 and 1,111 landed in the dispatcher itself. [Sample counts](.bench/bn/threadparts/hot.tsv) are self samples, grouped by the static owner of the Wasm entry block. They do not measure inclusive call costs. [Original instruction counts](.bench/bn/threadparts/code.txt) show scalar floating-point arithmetic, comparisons and repeated calls to 0x4085d0. In particular, 0x91ab20 has 52 MULSS, 42 ADDSS and 16 direct calls to 0x4085d0. Function 0x8b3340 has 192 MULSS and 91 ADDSS as well as x87 work. These counts describe static code, not invocation counts.

```bash
# 377ecd4, no extra integer overlay in the active build
python3 -B driver-wasm-port/tests/route-check.py .bench/bn/regionsab/{1,2,3}-on
(cd driver-wasm-port && node tests/shader.mjs && DSF_LINKED=1 node tests/diff.mjs)
# 98f73d8 used threadhot. de5ad76 used threadparts.
__NV_PRIME_RENDER_OFFLOAD=1 __GLX_VENDOR_LIBRARY_NAME=nvidia DSF_LOW_DETAIL=0 DSF_MUTE=0 python3 -B driver-wasm-port/tests/thread-profile.py .bench/bn/threadparts > .bench/bn/threadparts.log 2>&1
# 97c3f78
python3 -B driver-wasm-port/tests/thread-report.py .bench/bn/threadparts.log > .bench/bn/threadparts/report.txt
driver-wasm-port/.venv/bin/python -B driver-wasm-port/tests/thread-code.py > .bench/bn/threadparts/code.txt
```

## Phase 2 · Integer replacement comparison

No repeatable driving gain was established for the extra integer block translations. At `a5475a8` and `a061684`, the generator selected 1,200 entries and copied registers for each replacement. The module also contained three separate helpers used during driving. The off variant kept those in `shader.wasm` with `shader-link.wasm`. Both variants used the same `tuned.wasm`, dispatch table, fixture, seed, graphics settings, pedal offsets and shared WebGL renderer. Sound processing stayed active. The 1,001 consecutive Presents from 1791 to 2791 in every run produced 1,000 measured intervals per row after 180 warmup Presents.

| Order | Blocks | Frame median / p95 ms | Guest median / p95 ms | Calls to replacements |
| ---: | --- | ---: | ---: | ---: |
| 1 | [On](.bench/bn/regionsab/1-on.log) | 167.535 / 338.810 | 126.087 / 296.970 | 923381 |
| 2 | [Off](.bench/bn/regionsab/1-off.log) | 166.198 / 349.390 | 124.145 / 305.015 | 0 |
| 3 | [Off](.bench/bn/regionsab/2-off.log) | 177.028 / 368.585 | 132.077 / 317.770 | 0 |
| 4 | [On](.bench/bn/regionsab/2-on.log) | 173.875 / 367.120 | 128.755 / 321.355 | 921979 |
| 5 | [On](.bench/bn/regionsab/3-on.log) | 175.582 / 459.965 | 131.067 / 394.735 | 919564 |
| 6 | [Off](.bench/bn/regionsab/3-off.log) | 165.302 / 369.910 | 123.538 / 321.780 | 0 |

The median of wall p95s was 367.120 ms on and 368.585 ms off. Removing the replacements changed p95 by +3.12%, +0.40% and −19.58%. The range divided by median p95 was 33.00% on and 5.57% off, both above 5%. The replacements covered 0.01567–0.01572% of guest blocks in these samples. This comparison supports dropping the extra layer for lack of demonstrated benefit. It does not establish a speedup. [Local hash and timing report](.bench/bn/regionsab/comparison.json).

`377ecd4` removed the generator, adapters and runtime dependency on the integer overlay. The old generated files are outside the active build in `.bench/bn/retired-a061684`. Shader tests passed 440 lookup, 270 upload, 28 upload prologue and 220 vector cases. All 257 linked differential cases passed. The subsequent diagnostic reached the expected 0xc47f52 after one entry block and completed 1,200 driving Presents.

```bash
# a9b8147 with the original build artifacts from a061684 available
(cd driver-wasm-port && .venv/bin/python -B x86/shader-link.py && ../driver-sf-web/boxedwine/runtime/emsdk/upstream/bin/wasm-ld --no-entry --import-memory --shared-memory -z stack-size=65536 --global-base=1124597760 --initial-memory=1125122048 --max-memory=1125122048 build/x86/shader.o -o build/x86/shader.wasm)
python3 -B driver-wasm-port/tests/phase2.py .bench/bn/regionsab
# 98f73d8
python3 -B driver-wasm-port/tests/phase2-report.py .bench/bn/regionsab
```

## Phase 1 · Driving measurements

**Measurement passed. Performance remains below target.** Three browser profiles and three shader-warmed native processes each met the 5% repeatability check. Median browser p95 was **434.41 ms** and guest execution alone was **385.18 ms p95**. The measured native game-process CPU p95 gives a provisional slowdown budget of **33.3 / 29.059488 ≈ 1.146×**. The five-minute gate remains 33.3 ms p95 per run.

### Clock and sampling

`5e0cff2` advances the benchmark guest by 33,300 integer microseconds per device or swap-chain Present. When all guest threads are parked the scheduler advances to the earliest finite wakeup. Infinite waits alone still report a deadlock. Only `?audit&benchmark` and `?audit&phase1` enable this clock. Normal play and the original `?audit&free` stall probes use real time. Profiling uses host clocks throughout.

[Attempt A](.bench/bn/phase1a.log) stopped before the first Present. At 88,954,205 blocks the clock still read zero. One thread was polling an unsignaled handle with zero timeout at 0x84e353 and reading QPC at 0x835fe1. With `8354aac`, 64 consecutive unsuccessful benchmark polls of the same handle at the same tick yield a 1 ms wait if every other guest thread is blocked. The timeout result is preserved. The clock test covered 1,000 mixed Presents (33,300 ms), 12,007 ms of timed waits, the idle poll and normal real time.

`5ce52f6` records elapsed time around guest dispatch and Windows calls on the game worker. API time includes asynchronous waits and excludes nested draw serialization. Slot acquisition is split out of serialization. Renderer CPU is elapsed time in the other worker across all chunks of a Present, through GL flush. GPU time uses WebGL2 disjoint timer queries. These stages overlap. Wall time measures consecutive renderer timestamps and includes scheduling and instrumentation overhead. Only the separate native reference measures OS process CPU consumption.

Browser runs used the Phase 0 tuned page and workers at 960×540 on the MX450 with default detail and connected Web Audio. Each new Chrome profile loaded the Free Drive fixture `17fb9c72…` and save `8a496137…`. After selecting the vehicle, the process applied throttle at guest Present offsets 0, 300, 540, 780 and 1020 and released at 120, 360, 600, 840 and 1080. We discarded 180 driving Presents for shader and runtime warmup and used the next 1,001 consecutive Presents for 1,000 intervals, leaving extra frames for GPU queries. Every interval, including stalls, contributes to nearest-rank p95. These profiling runs are separate from the five-minute acceptance test.

### Browser results

The browser sample passed the three-run 5% repeatability test. The range divided by the median of the three measurements was at most 3.34%. All three runs missed the performance target. The median of their p95s was 434.41 ms, 13.05 times the 33.3 ms budget. Phase 0 used real guest time, a different warmup and lighter instrumentation, so the two phases do not measure a speed change.

Each cell gives median / p95. Time columns are in milliseconds. Links point to local per-frame tables.

| Measure | [B](.bench/bn/phase1b/phase1.tsv) | [C](.bench/bn/phase1c/phase1.tsv) | [D](.bench/bn/phase1d/phase1.tsv) | Spread % |
| --- | ---: | ---: | ---: | ---: |
| Frame wall | 196.433 / 432.220 | 197.577 / 434.410 | 196.752 / 437.485 | 0.58 / 1.21 |
| Guest code | 146.743 / 374.960 | 147.095 / 386.465 | 146.748 / 385.175 | 0.24 / 2.99 |
| Windows API | 16.308 / 20.095 | 16.315 / 20.375 | 16.570 / 20.395 | 1.61 / 1.47 |
| Draw serialization | 9.095 / 11.385 | 9.240 / 11.035 | 9.280 / 11.165 | 2.00 / 3.13 |
| Slot acquisition | 0 / 0.005 | 0 / 0.005 | 0 / 0.005 | 0 / 0 |
| Renderer CPU | 13.433 / 19.750 | 13.713 / 19.920 | 13.518 / 19.260 | 2.07 / 3.34 |
| GPU | 18.746 / 23.830 | 18.896 / 23.951 | 18.793 / 23.385 | 0.79 / 2.37 |
| Draws | 1864.5 / 2165 | 1868.5 / 2154 | 1872.5 / 2152 | 0.43 / 0.60 |
| Host calls | 26571.5 / 31691 | 26507.5 / 31987 | 26652.5 / 32335 | 0.55 / 2.01 |

Run B used Presents 1781–2781 at 4.515 FPS. Runs C and D used 1791–2791 at 4.438 and 4.459 FPS. All 51 sampled images passed the HUD check, with no consecutive low-motion samples. The [B](.bench/bn/phase1b/2760.png), [C](.bench/bn/phase1c/2760.png) and [D](.bench/bn/phase1d/2760.png) captures show the same GMC Sierra and highway, with small traffic and position differences. Each clock accumulated 17 ms of idle time before driving and zero during the measured intervals. All 150 slowest intervals across the three sets of 50 executed over 10 million guest blocks each. The typical interval executed about 4.88 million.

### Native CPU reference

`bc59daa` runs the local original `Driver.exe` x86 code with the project's Linux PE loader, Win32/D3D shims and a separate SDL renderer. This measures the available native reference. A Windows retail installation was not tested. The same checkpoint, Free Drive spawn, pedal offsets and 180-Present warmup apply. The native game runs on real time, so its 1,000 intervals cover less simulated road time than the fixed-clock browser. The native renderer kept its original 1280×720, quality 2 and AA 1. The MX450 and Wwise output were confirmed in the logs.

Each FLIP samples the game process CPU clock across its threads, the separate renderer process CPU clock and monotonic wall time. Game CPU includes shim work and excludes the renderer and separate playback process. Aggregate CPU can exceed wall time. The temporary profile has VSync and PreciseVSync off, the test renderer disables the swap-interval reset after menu navigation and the driver vblank setting is off. No external limiter is used. SDL reported swap interval zero on every measured frame. We observed intervals faster than 60 FPS, though these checks cannot rule out an internal engine ceiling at a higher rate.

First attempts with `bc59daa`, measured by `1a14807`. Each column shows median / p95 in ms except counts.

| Run | Wall | Game process CPU | Renderer process CPU | Draws | Under 16⅔ ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| [1](.bench/bn/native1/phase1.tsv) | 18.640 / 27.501 | 19.467 / 25.606 | 16.647 / 23.933 | 1939 / 2200 | 67 |
| [2](.bench/bn/native2/phase1.tsv) | 19.721 / 26.169 | 20.029 / 26.695 | 17.627 / 22.841 | 1928 / 2189 | 51 |
| [3](.bench/bn/native3/phase1.tsv) | 17.897 / 24.011 | 18.422 / 25.278 | 16.014 / 21.080 | 1933 / 2201 | 233 |
| [4](.bench/bn/native4/phase1.tsv) | 18.663 / 23.326 | 18.924 / 23.477 | 16.686 / 20.725 | 1935 / 2200 | 146 |

Runs 1–3 failed with 8.25% / 5.54% spread in game CPU. The monotonic clock reset between runs 1 and 2. The same-boot set 2–4 also failed at 8.49% / 12.73%. Both sets failed wall and renderer CPU repeatability as well. The native renderer continued linking programs after driving started. These results are retained in full.

### Shader-warmed native series

`3ec973f` adds one unmeasured drive to collect the program definitions in an anonymous temporary file. Each fresh process prelinks that set, clears the game resource IDs and performs the normal 180-Present driving warmup. The warmup process itself grew from 241 to 249 linked programs over offsets 180–1180. The three timed processes all started and ended that window at 249. All 24 sampled HUD checks passed. The timing changes between the first and warmed series cannot be attributed to shader warmup alone. The host was already under sustained load and the final series also ran with silent output.

| Run | Wall ms | Game CPU ms | Renderer CPU ms | Draws | Under 16⅔ ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| [1](.bench/bn/nativewarm/1/phase1.tsv) | 22.985 / 28.763 | 23.312 / 29.855 | 20.389 / 25.319 | 1905 / 2186 | 0 |
| [2](.bench/bn/nativewarm/2/phase1.tsv) | 22.752 / 27.847 | 23.336 / 29.059 | 20.197 / 24.562 | 1903 / 2192 | 2 |
| [3](.bench/bn/nativewarm/3/phase1.tsv) | 22.808 / 27.637 | 23.181 / 29.055 | 20.257 / 24.391 | 1908.5 / 2196 | 0 |
| Spread % | 1.02 / 4.05 | 0.67 / 2.75 | 0.95 / 3.78 | 0.29 / 0.46 | |

The measured windows began at Presents 3290, 3300 and 3190. Each contains 1,000 consecutive intervals. The provisional 1.146× figure replaces the earlier 1.8× estimate and allocates the full frame budget to game-process CPU. It is an upper bound for planning. Browser overhead also needs time, and the native CPU sum spans multiple threads. The decisive measurement remains browser wall time.

### Reproduction commands

Run serially from the repository root with fresh output names. Raw profiles, logs, screenshots, temporary programs and per-frame TSVs stay local. From `e575f56` onward, headless Chrome tests and the native CPU probe silence their final output. The [silent menu test](.bench/bn/quietmenu.log) finished at Present 1813 with Web Audio connected and peak 0.248535. The native Wwise stream reported a signal while both desktop output channels read 0%. Browser runs B–D and native runs 1–4 preceded this change.

```bash
export __NV_PRIME_RENDER_OFFLOAD=1 __GLX_VENDOR_LIBRARY_NAME=nvidia DSF_LOW_DETAIL=0
mkdir -p .bench/bn
# Clock and browser runtime at 8354aac. Attempt A used b4bcd31 with name phase1a.
(cd driver-wasm-port && node tests/clock.mjs)
for name in phase1b phase1c phase1d; do
  DSF_MUTE=0 python3 -B driver-wasm-port/x86/serve.py --test phase1 --port 0 --timeout 900 --out ".bench/bn/$name" > ".bench/bn/$name.log" 2>&1
done
# Browser report at 1a14807
python3 -B driver-wasm-port/tests/phase1.py .bench/bn/phase1{b,c,d}.log
# Original native probe at bc59daa, reports at 1a14807
unset DSF_MUTE
for name in native1 native2 native3 native4; do
  python3 -B driver-wasm-port/tools/native-cpu.py ".bench/bn/$name" > ".bench/bn/$name.log" 2>&1
done
python3 -B driver-wasm-port/tests/phase1.py --native .bench/bn/native{1,2,3}
python3 -B driver-wasm-port/tests/phase1.py --native .bench/bn/native{2,3,4}
# Warm series at e575f56
python3 -B driver-wasm-port/tools/native-cpu.py --warm-series .bench/bn/nativewarm > .bench/bn/nativewarm.log 2>&1
python3 -B driver-wasm-port/tests/phase1.py --native .bench/bn/nativewarm/{1,2,3}
# Silent menu at e575f56
DSF_MUTE=0 python3 -B driver-wasm-port/x86/serve.py --test menu --port 0 --timeout 155 --out .bench/bn/quietmenu > .bench/bn/quietmenu.log 2>&1
```

## Phase 0 follow-up · Alternating driving comparison

**The Phase 0 p95 difference is inconclusive.** The three longer samples had higher p95 after the change, with large variation on the same build. The midpoint rerun and regression investigation were stopped at the user’s request. No causal attribution is established. The median of the three run p95s increased from 258.48 ms to 372.67 ms. Typical frame times stayed close at 201.51 ms before and 201.24 ms after, taking the median of each set of three medians. None reached the 33.3 ms target. See the [measurements and file hashes](docs/phase0-comparison.json).

### Original runs and playback path

The earlier [before](.bench/bn/phase0-before.log) and [after](.bench/bn/phase0-after.log) runs were `9f3ca76` and `521fa8c`. Both opened `/?audit&free` on a fresh loopback origin through `x86/serve.py`. The URL serves `html/index-native.html` with `worker/native-page.mjs`. Both used the same 19,704-byte checkpoint, progression fixture, graphics.ini hash, default model detail, WebGL2 on the MX450, 960×540 and sound enabled. Both recorded connected Web Audio and nonzero samples during driving. Neither enabled profiling, dispatch counting or per-call clocks.

- `worker/x86-worker.mjs` loads `build/x86/tuned.wasm`, `regions.wasm`, `link.wasm` and on-demand `cold-*.wasm` modules from `build/` and `build/x86/`. It calls `worker/play-native.mjs` for gameplay.
- `worker/renderer-worker.mjs` uses the transferred canvas and two shared slots. Its `/worker/host.wasm` URL maps to `build/renderer/host.wasm`. Movie decoding uses `build/renderer/movies.wasm`. DirectSound and movie PCM go to `runtime/pcm.mjs`.
- The earlier logs identify the settings and tuned path. They lack hashes and the list of on-demand modules. Those identities come from the source at each commit. The six new drives recorded the actual requested URLs and hashes. All requested Wasm files shared across runs matched. Only the first baseline requested `/build/cold-18.wasm` in this series.

### Six alternating drives

The test uses the same page and workers, with a common in-memory page edit for the input schedule, watchdog and measurement length. Each worker matches its revision byte for byte. The first driving HUD Present is offset 0. Accelerator down at offsets 0, 300, 540 and 780, up at 120, 360, 600 and 840. Every measured trace contained precisely these eight events. Navigation before driving remains event-driven and excluded. Six disposable Chrome profiles used the same settings, seed, fixture and no detail override.

| Order | Revision | Driving Presents | Median ms | p95 ms | FPS | First 120 Presents p95 ms | Heavy intervals¹ |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1 | [1-before](.bench/bn/phase0-coast/1-before.log) | 2940–3940 | 241.375 | 415.735 | 3.855 | 337.49 | 126 |
| 2 | [1-after](.bench/bn/phase0-coast/1-after.log) | 2860–3860 | 243.728 | 427.545 | 3.762 | 325.82 | 164 |
| 3 | [2-before](.bench/bn/phase0-coast/2-before.log) | 2730–3730 | 201.510 | 258.480 | 4.820 | 255.69 | 24 |
| 4 | [2-after](.bench/bn/phase0-coast/2-after.log) | 3060–4060 | 201.045 | 357.185 | 4.551 | 254.70 | 170 |
| 5 | [3-before](.bench/bn/phase0-coast/3-before.log) | 3070–4070 | 195.012 | 246.785 | 4.974 | 258.34 | 27 |
| 6 | [3-after](.bench/bn/phase0-coast/3-after.log) | 3070–4070 | 201.238 | 372.670 | 4.554 | 257.69 | 163 |

Each sample uses 1,001 unique consecutive driving Presents and all 1,000 differences between renderer timestamps. Median averages the middle two intervals. P95 uses sorted rank 950. Screenshots every 60 Presents gave 100/100 HUD hits at 960×540 with no consecutive low-motion samples. The first 120 Presents comparison uses 119 intervals from the same logs. Its p95 improved slightly in all three pairs, so the original short-run timing gap did not reproduce in that segment.

¹ Diagnostic windows with at least a million combined guest blocks per Present on threads 2 and 3. No intervals were excluded. The original series ran AB, AB, AB. The updated launcher uses AB, BA, AB for future comparisons.

### Full-throttle stall

[`d1b7c75` full throttle](.bench/bn/phase0-pairs/1-before.log) stopped producing Presents at frame 3768 after 959 driving frames with `9f3ca76`. The guest continued executing through 34 progress reports with the same frame number. This attempt is excluded from the completed series. The first midpoint test at `b15c47f` missed the final scheduled PNG, so it failed the screenshot check. No midpoint timing is used.

**Reproduced on the original route** using `c129893` over `9f3ca76`, real guest time and a single accelerator-down event. The [90-second watchdog](.bench/bn/stall1.log) fired after 1,018 driving Presents (2920–3937). The [last Present](.bench/bn/stall1/3937.png) at 307244.375 ms had 2,062 draws, 3,997,020 packet bytes and 9.915 ms renderer time. All 45 snapshots at that frame had queue flags 0–15 equal to `[0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0]`. Both slots were empty and the stop flag was clear. The following snapshot captures the guest during the retry loop.

| Thread | State | PC | Wait |
| ---: | --- | --- | --- |
| 1 | Running | 0x85aa96 | |
| 2 | Waiting | 0xbc85fe | Sleep |
| 3 | Waiting | 0xbc85fe | Sleep |
| 4 | Waiting | 0xbab6fe | 0x80000 |
| 5 | Waiting | 0x847a59 | 0x80054 |
| 6 | Waiting | 0x847b77 | 0x8005c |
| 7 | Waiting | 0x84e366 | 0x802ac |
| 8 | Waiting | 0xc6558f | 0x80094 |
| 9 | Runnable | 0xcb1e3f | |
| 10 | Waiting | 0x84ee98 | 0x800c0 |
| 11 | Waiting | 0x8f0b66 | 0x80178 |

The API counter grew by 168,827,917 while the Present stayed fixed. The trace alternated `WriteFile` (return 0x85aab8) and `GetLastError` (0x85aa96) with `dng.replay` at exactly 16,777,216 bytes. The original shim rejects growth beyond that with error 112. The earlier 959-frame log lacks this trace, so its exact cause is unconfirmed. In `b4bcd31` only temporary replay files grow in sparse 64 KiB pages. [Sequential and overlapped reads and writes crossed 16 MiB](.bench/bn/replay-check.log) and other files retained the cap.

**File-only verification passed.** The [second full-throttle drive](.bench/bn/stallfixed.log) completed 1,801 consecutive driving Presents, 2910–4710. The first sample past 16 MiB was at 3956, followed by 754 more Presents. The final sampled replay size was 28,409,856 bytes. The seed, fixture, renderer, detail and single throttle input matched. Only `runtime/files.mjs` differed among shared requested files. One drive also requested the on-demand `cold-18.wasm`. Both used real guest time. The desktop mixer muted the test browser late in verification at the user's request, while audio processing continued.

```bash
# d1b7c75, original attempt
python3 -B driver-wasm-port/tests/phase0-pairs.py .bench/bn/phase0-pairs
# 62352d7, six completed drives
python3 -B driver-wasm-port/tests/phase0-pairs.py .bench/bn/phase0-coast
# 7a681f7, six-run comparison
python3 -B driver-wasm-port/tests/phase0-compare.py .bench/bn/phase0-coast
# c129893 and b4bcd31
__NV_PRIME_RENDER_OFFLOAD=1 __GLX_VENDOR_LIBRARY_NAME=nvidia DSF_LOW_DETAIL=0 DSF_MUTE=0 python3 -B driver-wasm-port/tests/phase0-pairs.py --stall .bench/bn/stall1 > .bench/bn/stall1.log 2>&1
(cd driver-wasm-port && node tests/runtime.mjs) > .bench/bn/replay-check.log 2>&1
# 06803d6 harness run at 1a14807 and e30a078 audit
__NV_PRIME_RENDER_OFFLOAD=1 __GLX_VENDOR_LIBRARY_NAME=nvidia DSF_LOW_DETAIL=0 DSF_MUTE=0 python3 -B driver-wasm-port/tests/phase0-pairs.py --verify-stall-fix .bench/bn/stallfixed > .bench/bn/stallfixed.log 2>&1
python3 -B driver-wasm-port/tests/replay-stall.py .bench/bn/stall{1,fixed}.log
```

## Phase 0 · Renderer startup and packet errors

[Play at default detail](http://127.0.0.1:5193/?fps) · [Historical record](docs/HISTORY.md) · [Local evidence](.bench/bn/)

The current target is three fresh five-minute driving runs at 960×540 with p95 frame time at most 33.3 ms. Phase 0 checks startup and error handling. See Phase 1 above for the measurements replacing the earlier 16–18 ms assumption.

| Check | Before | After |
| --- | --- | --- |
| Canvas in the browser gameplay workers | `a5475a8` had one 2D probe at play-native.mjs line 20 and ignored the submit result at line 98 | `9f3ca76` already had zero probes and transferred the canvas to the renderer worker. `521fa8c` preserves this path. |
| Invalid packets, return codes −1 through −8 | [`65e0381`](.bench/bn/phase0-errors-before.log) passed 0/8. Each error was reported as an unexpected frame and the next queued Present still ran. | [`521fa8c`](.bench/bn/phase0-errors-after.log) passed 8/8. Each error preserved the exact negative code and stopped the queue with zero subsequent Presents. |
| Short Free Drive | [`9f3ca76`](.bench/bn/phase0-before.log) · [menu](.bench/bn/phase0-before/1740.png) · [driving](.bench/bn/phase0-before/3180.png) · 120 distinct Presents, 3090–3209, 6.25 FPS, p95 192.43 ms | [`521fa8c`](.bench/bn/phase0-after.log) · [menu](.bench/bn/phase0-after/1620.png) · [80 mph](.bench/bn/phase0-after/2940.png) · [86 mph](.bench/bn/phase0-after/3000.png) · 120 distinct Presents, 2900–3019, 4.95 FPS, p95 342.48 ms |

The Chrome packet test feeds the actual Wasm renderer a malformed packet followed by a valid Present. A shared stop flag prevents later submissions and wakes a producer waiting for either slot. The older socket renderer uses the same check. The standalone replay clear probe also rejects negative codes immediately. Only the shared worker path was exercised in Chrome. At `cec98a3`, 16/16 slot waits woke and all 16 subsequent acquire attempts rejected with the original error code.

Both short drives used the MX450, 960×540, default detail, sound on and the same disposable Free Drive fixture and autosave. Only consecutive game Presents with the driving HUD from throttle onward count. Each sample contains 119 intervals. The second drive was slower, taking 24.06 seconds versus 19.03. Its audio checks found 4,541 repeated regions in 7,500 checks. The runs do not establish a speed change, a warmed baseline or the five-minute gate. The measured improvement here is correct handling of all eight packet failures.

### Reproduction

Run each command from the repository root at the indicated commit. The history file in `65e0381` restores the full 4,672-line snapshot at the parent of `f6016c5`. Both Git blob IDs are `15d3a9018b593720b68501a5112d8c2598bc98e7`.

```sh
git show a5475a8:driver-wasm-port/worker/play-native.mjs | grep -nE 'getContext|M[.]_submit'
git grep -nE 'getContext|M[.]_submit' 521fa8c -- driver-wasm-port/worker driver-wasm-port/tools/replay-frames.mjs
git show f6016c5^:PORT_STATUS.md | cmp - docs/HISTORY.md
wc -l docs/HISTORY.md
git rev-parse f6016c5^:PORT_STATUS.md 65e0381:docs/HISTORY.md

# Use the respective commit and a fresh output name for each run.
phase0_test() {
  name="$1"
  systemd-run --user --unit="dsf-test-$name" --working-directory="$PWD" \
    --setenv=__NV_PRIME_RENDER_OFFLOAD=1 --setenv=__GLX_VENDOR_LIBRARY_NAME=nvidia \
    --setenv=DSF_LOW_DETAIL=0 --setenv=DSF_MUTE=0 --property=LimitCORE=0 \
    --property="StandardOutput=file:$PWD/.bench/bn/$name.log" --property=StandardError=inherit \
    --property="RuntimeMaxSec=$2" --wait /usr/bin/python3 driver-wasm-port/x86/serve.py \
    --test "$3" --port 0 --timeout "$4" "${@:5}"
}
# 9f3ca76
phase0_test phase0-before 510s free 480 --out .bench/bn/phase0-before
# 65e0381, expected failure
phase0_test phase0-errors-before 120s packets 90
# 521fa8c
phase0_test phase0-errors-after 120s packets 90
phase0_test phase0-after 510s free 480 --out .bench/bn/phase0-after
python3 driver-wasm-port/x86/report.py .bench/bn/phase0-{before,after}.log
# cec98a3, run against both pairs of captured logs
python3 driver-wasm-port/tests/phase0.py
node driver-wasm-port/tests/queue-stop.mjs
```

The earlier diagnostics below used different settings. [free18](.bench/bn/free18.log) recorded 2,026 repeated DirectSound regions in 3,750 checks during complete driving windows. [mute1](.bench/bn/mute1.log) verified disconnected output with a nonzero internal mix. Both were captured before Phase 0. Gameplay audio continuity remains unresolved.

## Earlier browser build checks through December 31, 2026

[Launch and tests](driver-wasm-port/BROWSER-NATIVE.md) · [Local game](http://127.0.0.1:5193/?fps) · [Local test logs and screenshots](.bench/bn/)

This file tracks verified progress. The [implementation roadmap](/home/maqa/.opencode/plan/ROADMAP.md) defines the acceptance criteria. The table below supersedes its initial status list.

The browser displays the game at 960×540. With gameplay audio active, the short Free Drive test on external power recorded **5.51 FPS** and a **282.99 ms p95 frame time**. The earlier silent build averaged 8.86 FPS. Translated game work increased from about 3.65 million to 5.52 million blocks per frame. The 30 FPS target remains open.

| Free Drive sample | Average FPS | p95 frame time | Power | C upload blocks per frame |
| --- | ---: | ---: | --- | ---: |
| [free17](.bench/bn/free17.log) with sound | 5.51 | 282.99 ms | External | 29,735 |
| [free15](.bench/bn/free15.log) | 8.86 | 131.54 ms | External | 30,081 |
| [free14](.bench/bn/free14.log) | 8.91 | 137.84 ms | External | 29,606 |
| [free12](.bench/bn/free12.log) | 8.17 | 151.55 ms | External | 29,808 |
| [free11](.bench/bn/free11.log) | 8.09 | 140.79 ms | External | 29,718 |
| [free10](.bench/bn/free10.log) | 8.29 | 144.47 ms | External | 4.77 |
| [free9](.bench/bn/free9.log) | 3.39 | 622.98 ms | Low battery | Before C upload |

Each sample measures 119 frame intervals with low model detail. Passing requires three fresh five-minute drives at 30 FPS or higher with p95 at or below 33.3 ms.

| Gate | State | Evidence |
| --- | --- | --- |
| BN-1.1 | Entry verified | C translation of the PE entry at 0xc2fbd0, guest return address 0xc2fbd5 and 99,208 blocks in the startup probe. C handles 1,200 integer regions, two shader loops and a three-block vector operation. The remaining code uses direct offline Wasm translation. |
| BN-1.2 | Gameplay reached | The logo, Story menu, highlight changes and driving are visible in Chrome. The separate Free Drive fixture selected a vehicle via Shift and accelerated. Ordinary profile progression to Free Drive still needs verification. |
| BN-2.1 | Browser bridge verified | Two real workers, shared frame slots and a shared input queue. The drive2 sample averaged 1,391 draws per frame. |
| BN-2.2 | Verified | COOP and COEP active, shared Wasm memory and shared draw buffers confirmed. |
| BN-3.1 | Partial | Movie audio reached Web Audio with zero movie underruns across 63 reports in movie6. DirectSound gameplay reached Web Audio in free17. Continuous playback still needs verification. |
| BN-3.2 | Logo and Story transition verified | Chrome played the 193-frame logo. Story played through the scripted pause and in-engine chase. The game then closed the movie and returned to driving. The strict all-frames check in-game remains unmet. A separate decoder test completed all 5,167 frames and the close callback. |
| BN-3.3 | Verified | Chrome wrote a 19,704-byte Story autosave to IndexedDB. drive6 verified the stored bytes, reloaded the page, terminated Chrome, then launched a new process at the same origin and matched the original SHA-256. |
| BN-4 | Open | No passing five-minute drives. |
| BN-5 | In progress | The tuning pass covers 120 blocks, folding 5,482 checks. All 1,320 state and fault comparisons passed. C translations passed 440 lookup, 270 upload, 28 prologue and 220 vector wrapper comparisons. |

### Local evidence

- [free17](.bench/bn/free17.log) completed frames 3090–3209 over 21.61 seconds. [Frame 3180](.bench/bn/free17/3180.png) shows the pickup at 86 mph. The game read 6,107,136 bytes from the sound package in 42 reads. DirectSound peaked at 21,512 and the three complete five-second driving windows peaked at 0.656, 0.614 and 0.491 in Web Audio. The movie underrun counter covers a separate source.
- [rebuild6](.bench/bn/rebuild6.log) checks the mixer's SIMD conversion and saturation across 64 lanes including all four rounding modes, overflow and NaN. The 37 linked cold modules now cover 332,664 entries, for 613,757 translated addresses overall. Runtime, access, state comparison and movie audio tests passed.

- [free13](.bench/bn/free13/worker.cpuprofile) sampled the game worker 21,064 times. The Wasm dispatcher accounted for 2,686 samples. The compiler now specializes 1,136,367 memory checks in the main module using cached permissions for neighboring pages. The 11,180 access test cases cover protection changes, page crossings and invalid addresses. The two subsequent Free Drive runs took 13.35 and 13.43 seconds.
- The startup probe found the Wwise streaming pool request failing at 0xc9bab5. The allocator now supplies ordinary read/write data for this request and the scheduler implements WaitForMultipleObjectsEx. [The new trace](.bench/bn/bank-cold.log) shows successful bank callbacks. [free16](.bench/bn/free16.log) then reached the previously unused mixer at 0xc7004b and stopped on CVTPS2DQ.

- [free12](.bench/bn/free12.log) recorded frames 3030–3149 over 14.56 seconds with [the pickup in motion](.bench/bn/free12/3120.png). The new C vector path handled 64,608 blocks per frame out of 3.65 million. Renderer submission averaged 14.01 ms. Four GPU queries averaged 16.40 ms. The result is close to free10 and free11, with no clear overall speedup. DirectSound received 17,768,448 silent bytes. Only two reads totaling 6,144 bytes from WWiseDefault.pck were observed through the final sound report.

- [movie6](.bench/bn/movie6.log) recorded the game pausing and closing the introduction at frame 3,602. After the [loading screen](.bench/bn/movie6/11940.png), Chrome displayed the [driving HUD](.bench/bn/movie6/12120.png) and completed 120 frames with over 1,000 draws each. Audio decoding now runs up to 1.2 seconds ahead. The worklet recorded a peak of 1 and no movie underruns. The separate DirectSound mix stayed silent across 58,855,424 bytes. [runtime2](.bench/bn/runtime2.log) includes 113 frames of PCM comparisons with the combined FFmpeg decoder, plus pause, seek, trim and drain tests.

- [rebuild5](.bench/bn/rebuild5.log) verifies the new C vector wrapper and both sets of 257 reference comparisons. Its isolated 50,000-call test took 5.09 ms in C and 5.70 ms through the original path. In-game progress reports count all three blocks per call under `clearBlocks`.
- [movie4](.bench/bn/movie4.log) timed out without a reported guest fault. [movie5](.bench/bn/movie5.log) ran beyond both previous missing copy targets, showed [the chase](.bench/bn/movie5/9060.png), then failed the strict full-file check at the guest's close call. It reported one movie underrun. [story-file1](.bench/bn/story-file1.log) exercised all 5,167 frames, 16,550,950 individual PCM samples and one release callback through the movie API in Node. That test runs independently of the game script and Chrome pacing.

- [free11](.bench/bn/free11.log) ran from frame 3030 through 3149 in 14.71 seconds. The jump at the end of the shader prologue now reaches the linked C loop. [The comparison tests](.bench/bn/upload3.log) cover both entry paths, including invalid pointers, stack aliases and a fault in the second iteration. The two external-power runs show no clear gain in overall FPS. The latest build averaged 3.66 million translated blocks and 21,388 API calls per frame.

- `.bench/bn/free10.log` recorded 119 intervals in 14.35 seconds on external power. The CPU governor was set to performance with a 4.2 GHz limit. Renderer submissions averaged 13.44 ms and four GPU queries averaged 24.67 ms. The translated game executed about 3.63 million blocks per frame, including 122,111 C lookup blocks and just 4.77 C upload blocks. Power settings differ from free9, so the change in FPS cannot be attributed to the new code alone.

- `.bench/bn/upload1.log` shows the specialized C upload loop took 6.67 ms versus 17.71 ms for 12,000 calls of 16 iterations. The 270 comparisons cover overlapping data, alignment, protected memory boundaries and exact execution budgets. `.bench/bn/rebuild4.log` checks the linked image against 257 stored CPU cases.

- `.bench/bn/menu3/1620.png` shows the main menu. `.bench/bn/drive1/1380.png` shows the highlight moving to Challenges.
- `.bench/bn/drive2/2760.png` shows the player car on the road. The drive2 log records completed frame numbers 2714–2833. The 119 intervals averaged 4.28 FPS with p95 394.52 ms. Four GPU queries during this sample measured 16.9–18.9 ms. This is a short Story sample with profiling enabled.
- `.bench/bn/drive3.log` records 119 consecutive intervals in 24.40 s at 4.88 FPS with p95 344.32 ms. Sampled guest execution averaged 171.48 ms per frame. The drive4 DevTools profile is separate from this timing sample.
- `.bench/bn/free6.log` records 6.05 FPS, 123.30 ms of translated execution and 24.19 ms of API time per frame with per-call profiling. Compressed texture mipmaps reduced visible road noise in `.bench/bn/free6/2880.png`.
- `.bench/bn/drive6/worker.cpuprofile` includes 20,681 samples. Of the 1,891 in execute, 1,133 landed on per-call timing lines. Use `--breakdown` for these diagnostics. The normal FPS test measures every renderer submission without this instrumentation.
- `.bench/bn/free7.log` records Shift at frame 2960 and frames 2990–3109 with the accelerator held. The browser reported all 120 frames and its completion event before the shell exited with status 143. The 119 intervals took 17.61 s. `.bench/bn/free7/3060.png` shows the pickup at 84 MPH. The laptop was on battery. These short probes cannot certify sustained driving or isolate the speedup from one change.
- `.bench/bn/free8.log` contains an instrumented 90-frame sample of 18,557 distinct indirect targets. It averaged 1,015,562 dispatcher calls per frame, including 27,953 to 0xbc6ff0 and 11,934 to 0xbc6d30. This profiling run completed successfully. It averaged 5.66 FPS over the full 119 intervals with counting enabled during the middle 90 frames.
- The tuning pass keeps six long self-loops inside their Wasm functions. Nine iterations of 0xbc6ff0 used one dispatch in the counted test. The tuned and instrumented modules both passed 257 reference comparisons and ten targeted loop checks.
- `.bench/bn/shader2.log` compares 12,000 calls over 64 records. The mixed lookup workload took 8.97 ms with Emscripten C versus 28.04 ms with the previous Wasm path. The linked build retired 672 C lookup blocks across 257 reference comparisons in `.bench/bn/linked-diff.log`. Chrome completed the startup probe in `.bench/bn/entry4.log`. Isolated loop timings cannot predict driving FPS.
- `.bench/bn/free9.log` captured 119 intervals in 35.10 seconds after the C and loop changes. It recorded about 120,535 C lookup blocks per frame. The battery fell from 20% to 19% during the drive. Immediately afterward the CPU frequency preference was `power` and the limit was 2,400,000 kHz. The renderer averaged 26.43 ms versus 16.69 ms in free7. This does not establish whether the compiler changes helped whole-game performance. Future probes record available power settings at startup, throttle and finish.
- A supplemental offline pass added 16 cold modules for a total of 613,756 main and cold block addresses. This covered the previously missing Free Drive target 0x682510, window procedure 0x8641c0, backward-copy and alignment branches. All 37 cold modules linked, with 332,663 entries.
- `.bench/bn/movie2.log` and `.bench/bn/movie3.log` exposed missing targets 0xc2a81c and 0xc2a788 during the in-engine scene. The updated table discovery passed 16 reverse-branch cases and 3,888 complete copy calls including overlapping ranges.
- `.bench/bn/tuned-test.log` records differential tests and isolated block timings. Whole-game results are measured separately.

The browser path uses the shared queue directly from the JavaScript D3D9 implementation. The native loader and its draw transport do not run in this path. The native uplay_strip.c remains intact. The translated image lists 14 Orbit imports. The tested offline browser path does not link or load that native component.

**Unchanged (keep):**
- `renderer.cpp`, `sm3.hpp`, `pipeline.hpp`, `tone.hpp` — Wasm-ready
- `uplay_strip.c` — DRM stub (14 imports)
- `dfengine.c`, `bink_replacement.c`, `dsound_stub.c`, `xinput_stub.c` — shims
- `bridge.h` — D3D9 wire format
- `/home/maqa/standalone-pe-wasm/` — translator reference (do not modify)

## shortlog
- f6016c5: Browser-native translator build
- 1403452: Fix frame-queue deadlock + graphics diagnostics
- a93a2bb: Add maxFrames limit
- d77a9a1: Document maxFrames behavior
- 607c6b7: Add canvas diagnostic test patterns
- fc2c7c7: Add canvas diagnostic test patterns (native-page.mjs)
