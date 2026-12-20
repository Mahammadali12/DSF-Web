"""Build the local offline Driver bundle without changing the installed game or saves."""
import json
import os
from pathlib import Path
from zipfile import ZipFile, ZIP_STORED

ROOT = Path(__file__).resolve().parent
GAME = ROOT.parent
STAGE = ROOT / 'staging' / 'driver-sf'
PROFILE = 'My Documents/Ubisoft/Driver San Francisco'
TARGET = ROOT / 'driver-sf-full.wgb'


def build():
    with ZipFile(ROOT / 'driver-sf.wgb') as original:
        manifest = json.loads(original.read('manifest.json'))
        registry = original.read('registry.json')
    manifest['args'] = '-offline'
    manifest['emulator']['createDirs'] = [
        f'{PROFILE}/temp/dfroot', f'{PROFILE}/temp/dftemp',
        f'{PROFILE}/player/savegames', f'{PROFILE}/player/replays',
    ]
    temp = TARGET.with_suffix('.wgb.building')
    with ZipFile(temp, 'w', compression=ZIP_STORED, allowZip64=True) as archive:
        archive.writestr('manifest.json', json.dumps(manifest, indent=2))
        archive.writestr('registry.json', registry)
        for name in ('offline.ini', 'graphics.ini'):
            archive.write(STAGE / 'Ubisoft' / name, f'rom/{PROFILE}/{name}')
        for name in ('Driver.exe', 'DFEngine.dll', 'ubiorbitapi_r2_loader.dll',
                     'binkw32.dll', 'uplay_r1_loader.dll', 'gameconfig.txt',
                     'OnlineConfig.ini', 'orbit_api.ini', 'actions.ctrl',
                     'libspeex.dll', 'libspeexdsp.dll'):
            archive.write(GAME / name, 'rom/' + name)
        for tree in ('Input', 'Install', 'Locale', 'media', 'Common', 'bin'):
            directory = GAME / tree
            if not directory.is_dir():
                raise FileNotFoundError(directory)
            for path in sorted(directory.rglob('*')):
                if path.is_file():
                    archive.write(path, 'rom/' + path.relative_to(GAME).as_posix())
    temp.replace(TARGET)
    link = ROOT / 'bottleship/public/apps/external-wgb/driver-sf.wgb'
    link.parent.mkdir(parents=True, exist_ok=True)
    if link.is_symlink():
        if link.resolve() == TARGET:
            print(TARGET, TARGET.stat().st_size)
            return
        if link.resolve() != ROOT / 'driver-sf.wgb':
            raise FileExistsError(f'Unexpected bundle link at {link}')
        link.unlink()
    link.symlink_to(os.path.relpath(TARGET, link.parent))
    print(TARGET, TARGET.stat().st_size)


if __name__ == '__main__':
    build()
