"""Deterministic stress build of raylib 5.5 shapes_top_down_lights.c.
Run from .bench/lights with the selected upstream example in ../pe/shortlist.
"""
from pathlib import Path
import hashlib
src=Path('../pe/shortlist/shapes_top_down_lights.c').read_bytes()
assert hashlib.sha256(src).hexdigest()=='ab11451869c709b77de19bde8bd3017bd9a02cf695617de37a61d9003b1e2782'
s=src.decode()
def change(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
def span(a,b,new):
    change(s[s.index(a):s.index(b,s.index(a))],new)
change('#include "raylib.h"', '''// Modified benchmark version. Fixed inputs, scalable scene, timed frame callback.
#include "raylib.h"
#include "bench.h"''')
change('#define MAX_BOXES     20','#define MAX_BOXES 4096')
change('#define MAX_LIGHTS    16','#define MAX_LIGHTS 24')
# Keep the first five fixed boxes. Leave a clear strip for the moving lights
# so CheckCollisionPointRec cannot reject almost every light at high density.
change('i < MAX_BOXES','i < boxLimit')
change('GetRandomValue(0,GetScreenWidth())','GetRandomValue(124,GetScreenWidth()-10)')
change('GetRandomValue(0,GetScreenHeight())','GetRandomValue(0,GetScreenHeight()-10)')
s=s.replace('GetRandomValue(10,100)','GetRandomValue(3,10)')
change('*count = MAX_BOXES;', '*count = boxLimit;')
change('void SetupBoxes(', 'static int boxLimit;\nvoid SetupBoxes(')
# Pull the existing frame body into an address-taken function for both
# Windows and the event-driven web build. All shadow and draw loops stay.
a=s.index('        // Update the lights')
b=s.index('    // De-Initialization',a)
loop=s[a:s.rindex('    }',a,b)]
s=s[:a]+s[b:]
span('    // Setup initial light','    // De-Initialization','''    int active=BenchConfig(1);
    for (int i=0;i<active;i++) SetupLight(i, 60, 100, i?200:300);
    BenchLoop(Frame);
    //--------------------------------------------------------------------------------------
''')
span('    // Initialization','    InitWindow(','''    boxLimit=BenchConfig(0);
''')
span('    int boxCount = 0;', '    SetupBoxes(','''    SetRandomSeed(1234);
''')
s=s.replace('Texture2D backgroundTexture =','backgroundTexture =').replace('RenderTexture lightMask =','lightMask =')
change('int main(void)', '''static const int screenWidth=800, screenHeight=450;
static int boxCount;
static Rectangle boxes[MAX_BOXES];
static Texture2D backgroundTexture;
static RenderTexture lightMask;

static void Frame(unsigned frame)
{
    int showLines=BenchConfig(2) && (frame%12==5);
    for (unsigned i=0; i<MAX_LIGHTS; i++) if (lights[i].active)
        MoveLight(i, 12+(frame*3+i*29)%100, 16+(frame*5+i*47)%416);
'''+loop+'''}

int main(void)''')
change('DrawFPS(screenWidth - 80, 10);','// Variable wall-clock FPS text omitted for pixel comparisons.')
change('        EndDrawing();','''        BenchInspect(frame,lights,sizeof(LightInfo),sizeof(ShadowGeometry),
                     (unsigned)((char*)&lights[0].shadowCount-(char*)&lights[0]),
                     (unsigned)((char*)&lights[0].shadows-(char*)&lights[0]));
        EndDrawing();''')
# Use the Win32 default masked PC53 explicitly, independent of host startup.
change('    boxLimit=BenchConfig(0);','''#ifdef _WIN32
    unsigned short cw=0x27f;
    __asm__ volatile("fninit; fldcw %0"::"m"(cw):"memory");
#endif
    boxLimit=BenchConfig(0);''')
Path('lights.c').write_text(s)
