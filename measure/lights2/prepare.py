"""Source configuration, never used as an input to PE discovery."""
import re
from pathlib import Path
src=Path('upstream')
def select(unit,names,extra=''):
    text=(src/(unit+'.c')).read_text()
    notice=text[:text.index('*/')+2]
    result=[notice,'// Altered raylib 5.5, selected functions for a fixed-size ES2 platform.',
            '#include "platform.h"\n#include "raylib.h"\n#include "rlgl.h"\n#include <math.h>\n#include <stdlib.h>\n#include <string.h>',extra]
    for name in names.split():
        fn,=re.findall(r'^(?:extern |unsigned )?\w+ '+name+r'\([^;\n]*\)[ \t]*\n\{.*?^\}',text,re.M|re.S)
        result.append(fn)
    Path(unit+'.inc').write_text('\n'.join(result)+'\n')

select('rtextures','''UnloadImage GenImageChecked ImageFromImage GetPixelDataSize
LoadTextureFromImage LoadRenderTexture UnloadTexture UnloadRenderTexture
SetTextureWrap DrawTextureRec DrawTexturePro ColorAlpha''')
select('rtext','''LoadFontDefault UnloadFontDefault GetFontDefault DrawText
DrawTextEx DrawTextCodepoint GetGlyphIndex TextLength GetCodepointNext''',
'''extern bool isGpuReady;
static Font defaultFont;
static int textLineSpacing=2;''')
select('rcore','''GetScreenWidth GetScreenHeight SetupViewport ClearBackground
BeginDrawing BeginTextureMode EndTextureMode SetRandomSeed GetRandomValue''')
# Same deterministic frame as Build 1. Flush in the guest before the host reads pixels.
p=Path('lights.c')
s=p.read_text()
assert s.count('BenchInspect(')==1
s=s.replace('BenchInspect(', 'if (BenchConfig(2)) rlDrawRenderBatchActive();\n        BenchInspect(')
s=s.replace('DrawRectangleLines((int)boxes[b].x, (int)boxes[b].y, (int)boxes[b].width, (int)boxes[b].height, DARKBLUE);',
'''DrawRectangleLinesEx((Rectangle){(int)boxes[b].x-1.f,(int)boxes[b].y-1.f,
                        (int)boxes[b].width+1.f,(int)boxes[b].height+1.f},1.f,DARKBLUE);''')
assert 'DrawRectangleLines(' not in s
p.write_text(s)
