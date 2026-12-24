"""Stage the standalone FFmpeg WebAssembly decoder from the local reference checkout."""
import hashlib,os
from pathlib import Path
file=Path(os.environ.get('DSF_DECODER','../driver-sf-web/bottleship/public/video-decoder.wasm'))
data=file.read_bytes()
if hashlib.sha256(data).hexdigest()!='52a80088679e4dc42b0a5a164da9eca86003763312152d1224a31a179c0d9b74':
    raise ValueError('Unsupported standalone FFmpeg build')
Path('build').mkdir(exist_ok=True)
Path('build/video-decoder.wasm').write_bytes(data)
