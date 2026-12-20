# Driver San Francisco in BottleShip

Run the local offline build from this directory.

```sh
cd bottleship
bun run dev
```

Open [Driver in the dev player](http://localhost:5174/?game=dev&load=/apps/external-wgb/driver-sf.wgb) in a WebGPU-capable Chromium browser. Click inside the game to focus it. The first load compiles shaders and reads game data. A black canvas can appear before the loading screen.

## Files and rebuild

The public link `bottleship/public/apps/external-wgb/driver-sf.wgb` points at `driver-sf-full.wgb`. The dev player streams this file with Vite's range endpoint. The original `driver-sf.wgb` is an incomplete archive lacking Install and Locale. Keep it for its registry and manifest.

Run `python3 build-driver.py` from this directory to rebuild the ZIP64 archive after changing the local game files. Close the game first. The build reads game data from the parent installation and the two INI files from staging. It does not copy the desktop save or replay into the browser. BottleShip keeps subsequent writes in a per-game browser storage overlay.

The bundle passes `-offline` and places the supplied profile under the guest's My Documents folder. The emulator reports two logical processors to Driver's startup check. Guest threads still share the v86 scheduler. The manifest keeps video skipping enabled. The original executable is unchanged.

The game files and bundles are for local use only. Keep the dev server on a trusted network. BottleShip has its own [license](bottleship/LICENSE).
