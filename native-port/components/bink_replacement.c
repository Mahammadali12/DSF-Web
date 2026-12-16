/*
 * bink_replacement.c — "Replace Bink Video" component.
 *
 * Driver.exe imports 27 stdcall Bink functions from binkw32.dll
 * (_BinkOpen@8, _BinkDoFrame@4, _BinkNextFrame@4, _BinkWait@4, ...).
 * ELF has no stdcall decoration, so this native library exports the base
 * names (BinkOpen, BinkDoFrame, ...) with SysV calling convention and
 * provides a working handle-based video player that:
 *   - parses the .bik header for width/height/frame-count,
 *   - advances frames on BinkDoFrame/BinkNextFrame,
 *   - never blocks (BinkWait/BinkShouldSkip return 0),
 *   - presents black frames via BinkCopyToBuffer (no Bink codec needed).
 * Result: cutscene playback completes instead of hanging.
 *
 * Build: gcc -shared -fPIC -O2 -o libbinkw32.so bink_replacement.c
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint32_t u32;
typedef int32_t  s32;
typedef void    *HBINK;

typedef struct BINK {
    u32  Width, Height;
    u32  Frames, FrameNum;
    u32  Flags;
    int  paused;
    int  sound_on;
    int  video_on;
    u32  volume;
    u32  io_size;
} BINK;

static u32 rd32(const unsigned char *p) {
    return (u32)p[0] | ((u32)p[1]<<8) | ((u32)p[2]<<16) | ((u32)p[3]<<24);
}

/* Parse the Bink1/Bink2 header for dimensions + frame count. */
static int parse_bik_header(const char *path, BINK *b) {
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    unsigned char hdr[64];
    size_t n = fread(hdr, 1, sizeof(hdr), f);
    fclose(f);
    if (n < 16) return 0;
    int bink2 = (hdr[0]=='K' && hdr[1]=='B' && hdr[2]=='2');
    int bink1 = (hdr[0]=='B' && hdr[1]=='I' && hdr[2]=='K');
    if (!bink1 && !bink2) return 0;
    if (bink1) {
        /* Bink1: [0]=magic [4]=filesize [8]=framecount [12]=maxframesize
           dims at [20]/[24] */
        b->Frames = rd32(hdr + 8);
        b->Width  = rd32(hdr + 20) & 0xFFF;
        b->Height = (rd32(hdr + 20) >> 16) & 0xFFF;
    } else {
        /* Bink2: dims/framecount encoded differently; take sane defaults */
        b->Frames = rd32(hdr + 8);
        b->Width  = 1280;
        b->Height = 720;
    }
    if (!b->Frames) b->Frames = 1;
    if (!b->Width)  b->Width  = 1280;
    if (!b->Height) b->Height = 720;
    return 1;
}

/* ---- Bink API (base names; PE imports are _BinkX@N stdcall) ---- */
__attribute__((visibility("default")))
HBINK BinkOpen(const char *name, u32 flags) {
    BINK *b = calloc(1, sizeof(BINK));
    if (!b) return NULL;
    b->Flags = flags;
    b->FrameNum = 0;
    b->sound_on = 1;
    b->video_on = 1;
    b->volume = 0x8000;
    b->io_size = 0;
    if (!parse_bik_header(name, b)) {
        /* still hand back a valid handle so callers don't treat it as fatal */
        b->Width = 1280; b->Height = 720; b->Frames = 1;
    }
    fprintf(stderr, "[bink] BinkOpen(%s) %ux%u frames=%u\n",
            name?name:"?", b->Width, b->Height, b->Frames);
    return b;
}

__attribute__((visibility("default")))
void BinkClose(HBINK h) { if (h) { fprintf(stderr, "[bink] BinkClose frame %u/%u\n", ((BINK*)h)->FrameNum, ((BINK*)h)->Frames); free(h); } }

__attribute__((visibility("default")))
void BinkDoFrame(HBINK h) { (void)h; }

__attribute__((visibility("default")))
s32 BinkDoFrameAsync(HBINK h, u32 a, u32 b) { (void)h;(void)a;(void)b; return 0; }

__attribute__((visibility("default")))
s32 BinkDoFrameAsyncWait(HBINK h, s32 a) { (void)h;(void)a; return 1; }

__attribute__((visibility("default")))
void BinkNextFrame(HBINK h) { if (h) { BINK *b=h; if (b->FrameNum < b->Frames) b->FrameNum++; } }

__attribute__((visibility("default")))
s32 BinkWait(HBINK h) { (void)h; return 0; }        /* never block */

__attribute__((visibility("default")))
s32 BinkShouldSkip(HBINK h) { (void)h; return 0; }

__attribute__((visibility("default")))
void BinkGoto(HBINK h, u32 frame, s32 flags) { (void)flags; if (h) ((BINK*)h)->FrameNum = frame; }

__attribute__((visibility("default")))
void BinkPause(HBINK h, s32 pause) { if (h) ((BINK*)h)->paused = pause; }

__attribute__((visibility("default")))
void BinkCopyToBuffer(HBINK h, void *dest, s32 destpitch, u32 destheight, u32 x, u32 y, u32 flags) {
    (void)flags;(void)x;(void)y;
    if (!h || !dest) return;
    BINK *b = h;
    if (!b->video_on) return;
    /* No codec: present a black frame. */
    u32 hgt = destheight < b->Height ? destheight : b->Height;
    size_t row = (size_t)(b->Width < destpitch ? b->Width : destpitch);
    for (u32 i = 0; i < hgt; i++)
        memset((unsigned char*)dest + (size_t)i * destpitch, 0, row);
}

__attribute__((visibility("default")))
void BinkSetVolume(HBINK h, u32 track, s32 vol) { (void)track; if (h) ((BINK*)h)->volume = (u32)vol; }

__attribute__((visibility("default")))
void BinkSetSoundOnOff(HBINK h, s32 on) { if (h) ((BINK*)h)->sound_on = on; }

__attribute__((visibility("default")))
void BinkSetVideoOnOff(HBINK h, s32 on) { if (h) ((BINK*)h)->video_on = on; }

__attribute__((visibility("default")))
void BinkSetSoundSystem(void *fn, void *param) { (void)fn;(void)param; }

__attribute__((visibility("default")))
void BinkSetSoundTrack(u32 a, u32 b) { (void)a;(void)b; }

__attribute__((visibility("default")))
void BinkSetMemory(void *a, void *b) { (void)a;(void)b; }

__attribute__((visibility("default")))
void BinkSetIOSize(u32 sz) { (void)sz; }

__attribute__((visibility("default")))
s32 BinkGetRealtime(HBINK h, void *out, u32 a) { (void)h;(void)out;(void)a; return 0; }

__attribute__((visibility("default")))
u32 BinkGetTrackID(HBINK h, u32 track) { (void)h;(void)track; return 0; }

__attribute__((visibility("default")))
u32 BinkGetPlatformInfo(HBINK h, void *out) { (void)h;(void)out; return 0; }

__attribute__((visibility("default")))
void BinkGetFrameBuffersInfo(HBINK h, void *out) { (void)h;(void)out; }

__attribute__((visibility("default")))
void BinkRegisterFrameBuffers(HBINK h, void *fb) { (void)h;(void)fb; }

__attribute__((visibility("default")))
void BinkStartAsyncThread(HBINK h, void *a) { (void)h;(void)a; }

__attribute__((visibility("default")))
void BinkRequestStopAsyncThread(HBINK h) { (void)h; }

__attribute__((visibility("default")))
void BinkWaitStopAsyncThread(HBINK h) { (void)h; }

__attribute__((visibility("default")))
void BinkFreeGlobals(void) { }

__attribute__((visibility("default")))
void *BinkOpenDirectSound(void *param) { (void)param; return NULL; }
