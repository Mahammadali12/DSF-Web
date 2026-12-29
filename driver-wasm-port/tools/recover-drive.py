"""Use the benchmark's existing screenshots to back up and steer after collisions."""
import argparse
import json
from pathlib import Path
import time

from PIL import Image, ImageChops


def multiple_digits(img):
    """Check the right-hand strokes of the tens digit at 960x540.

    Every digit has at least one. Compare the stroke to its immediate
    surroundings on both sides since road brightness varies behind the HUD.
    """
    crop=img.crop((829,442,842,463)).convert('L')
    pixel=crop.load()
    for x,y in ((7,4),(5,17)):
        contrast=0
        for j in range(y-2,y+3):
            center=max(pixel[x-1,j],pixel[x,j],pixel[x+1,j])
            contrast+=center-(pixel[x-4,j]+pixel[x+4,j])/2
        if contrast>5*35:
            return True
    return False


def send(run,script):
    # The relay polls concurrently. Publish complete scripts in one rename.
    pending=run/'keys.pending'
    pending.write_text(script)
    pending.replace(run/'keys')


def monitor(run):
    cfg=json.loads((run/'settings.json').read_text())
    every=cfg['every']
    if not cfg['autoShift'] or not cfg['begin'] or not 0<every<=250:
        raise ValueError('This helper needs a scripted drive with frequent screenshots')
    start=cfg['begin']
    last=None
    attempt=selecting=0
    for frame in range((start+every-1)//every*every,100000,every):
        path=run/f'{frame}.png'
        deadline=time.monotonic()+150
        while not path.exists():
            if time.monotonic()>deadline or (run/'stop').exists():
                return
            time.sleep(.2)
        with Image.open(path) as img:
            area=img.crop((426,34,533,95)).convert('L')
            mph=img.crop((861,453,885,467)).convert('L').load()
            speed=sum(abs(mph[x,y]-mph[x+1,y]) for x in range(23) for y in range(14))
            bars=img.crop((778,310,858,378)).convert('RGB')
            shift=sum(r>205 and 110<g<210 and b<95 for r,g,b in bars.getdata())
            moving=speed>4000 and multiple_digits(img)
        if speed<4000 and (shift>130 or selecting):
            # A wreck is initially highlighted but can't be driven. Move
            # the Shift camera across the lanes to find passing traffic.
            if selecting%3==0:
                turn='D' if (selecting//3)%2==0 else 'A'
                script=f'1 {turn} 32 1 W 16 36 Left_Shift 8 60 Up 50000'
            else:
                script='1 Left_Shift 8 20 Up 50000'
            send(run,script)
            selecting+=1
            last=None
            continue
        selecting=0
        if last is not None:
            delta=sum(ImageChops.difference(last,area).histogram()[30:])
            print(frame,delta,flush=True)
            if (run/'keys').exists():
                continue
            if delta==0 and speed<4000:
                # A stopped minimap also occurs on the Free Drive tutorial
                # prompt after the first encounter with a police vehicle.
                send(run,'1 Return 8 12 Up 50000')
            elif delta<900 and not moving:
                turn,opposite=('Left','Right') if attempt%2==0 else ('Right','Left')
                # Back away from a barrier, turn the wheels, then accelerate.
                send(run,f'1 Down 106 30 {turn} 76 108 Up 50000 120 {opposite} 55')
                attempt+=1
            elif frame>start+750 and moving:
                # Ease off the accelerator periodically in traffic. At
                # single-digit speeds, keep accelerating out of the stop.
                script=' '.join(f'{n} Up 36' for n in range(1,every-35,75))
                send(run,f'{script} {every+1} Up 50000')
        last=area


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    monitor(parser.parse_args().run)
