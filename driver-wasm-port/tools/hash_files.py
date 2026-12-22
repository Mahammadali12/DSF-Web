"""Read-only original-file manifest. Never include profiles or development trees."""
from pathlib import Path
import hashlib, json
BASE = Path(__file__).resolve().parents[2]
ROOTS = ('bin','Common','Input','Install','Locale','media')

def paths():
    for f in BASE.iterdir():
        if f.is_file() and f.suffix.lower() in {'.exe','.dll','.ini','.ctrl','.txt'} and not f.name.startswith('.'):
            yield f
    for root in ROOTS:
        for f in (BASE/root).rglob('*'):
            if f.is_file():
                yield f

def inventory():
    rows = {}
    for f in sorted(paths()):
        if f.is_symlink() or not f.resolve().is_relative_to(BASE):
            raise ValueError(f)
        with f.open('rb') as fd:
            digest = hashlib.file_digest(fd,'sha256').hexdigest()
        rows[f.relative_to(BASE).as_posix()] = [f.stat().st_size,digest]
    fingerprint = hashlib.sha256(json.dumps(rows, sort_keys=True,separators=(',',':')).encode()).hexdigest()
    return dict(files=rows,sha256=fingerprint,total=sum(x[0] for x in rows.values()))

if __name__ == '__main__':
    report = inventory()
    out=Path('build/files.json')
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report,indent=2))
    print(len(report['files']),report['total'],report['sha256'])
