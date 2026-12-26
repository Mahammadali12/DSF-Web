#include <SDL2/SDL.h>
#include <cstdio>
#include <unistd.h>

static void checkpoint(unsigned frame) {
    if (!getenv("PROFILE")) return;
    if (frame != unsigned(atoi(getenv("BEGIN"))) && frame != unsigned(atoi(getenv("END")))) return;
    char name[64];
    snprintf(name,sizeof(name),"pause-%u",frame);
    fclose(fopen(name,"w"));
    snprintf(name,sizeof(name),"go-%u",frame);
    for (int i=0; i<10000; ++i) {
        if (access(name,F_OK)==0) return;
        usleep(1000);
    }
    abort();
}

void tick(unsigned frame, unsigned draws) {
    static FILE *out = fopen("frames.tsv","w");
    static auto frequency = SDL_GetPerformanceFrequency();
    static Uint64 last = 0;
    static unsigned count = 0, total = 0;
    const auto now = SDL_GetPerformanceCounter();
    if (!last) {
        fprintf(out, "frame\tticks\tdraws\tfrequency\n");
        last = now;
    } else {
        total += draws;
        if (++count == 60) {
            double ms = (now-last)*1000./frequency;
            fprintf(stderr,"[perf] end=%u frames=%u fps=%.3f ms/frame=%.3f draws/frame=%.2f interval=%d\n",
                    frame,count,1000*count/ms,ms/count,double(total)/count,SDL_GL_GetSwapInterval());
            count=total=0;
            last=now;
        }
    }
    fprintf(out,"%u\t%llu\t%u\t%llu\n",frame,(unsigned long long)now,draws,(unsigned long long)frequency);
    fflush(out);
    checkpoint(frame);
}
