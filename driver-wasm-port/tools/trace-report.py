"""Read the DevTools CPU samples for the worker doing the replay."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

trace = json.loads(Path(sys.argv[1]).read_text())['traceEvents']
profiles = defaultdict(dict)
samples = defaultdict(list)
threads = {}
for event in trace:
    key = (event.get('pid'), event.get('tid'))
    if event['name'] == 'thread_name':
        threads[key] = event['args']['name']
    if event['name'] != 'ProfileChunk':
        continue
    key = (*key, event.get('id'))
    profile = event['args']['data'].get('cpuProfile', {})
    for node in profile.get('nodes', []):
        call = node['callFrame']
        profiles[key][node['id']] = (call['functionName'], call.get('url', ''))
    samples[key].extend(profile.get('samples', []))

seen = 0
for key, nodes in profiles.items():
    if not any('host.mjs' in url or 'reference.mjs' in url or 'host.wasm' in url
               for _, url in nodes.values()):
        continue
    counts = Counter(nodes.get(i, ('unknown', ''))[0] for i in samples[key])
    print(threads.get(key[:2]), 'sample count', len(samples[key]))
    for function, count in counts.most_common(15):
        print(count, function[:110])
    seen += len(samples[key])
if not seen:
    raise SystemExit('No renderer profile in the trace')
