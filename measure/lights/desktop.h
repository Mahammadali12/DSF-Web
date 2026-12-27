#pragma once
// Browser host policy for this screen-space 2D workload, shared by both
// translations and the direct source build. Leave the native DLL unchanged.
#include "raylib.h"
#include "rlgl.h"
#include <stdio.h>
#include <stdlib.h>
static inline void desktop_window(int w,int h,const char *title){
    InitWindow(w,h,title);
    // raylib's ES2 path can run without VAOs. It rebinds all attributes on
    // every flush, even the inactive normal slot it reset to -1 at init.
    int *loc=rlGetShaderLocsDefault();
    if(!loc)abort();
    int n=RL_DEFAULT_SHADER_ATTRIB_LOCATION_NORMAL;
    if(loc[RL_SHADER_LOC_VERTEX_NORMAL]==-1){
        if(n==loc[RL_SHADER_LOC_VERTEX_POSITION] || n==loc[RL_SHADER_LOC_VERTEX_TEXCOORD01] ||
           n==loc[RL_SHADER_LOC_VERTEX_COLOR])abort();
        printf("Default batch normal attribute -1 -> %d\n",n);
        loc[RL_SHADER_LOC_VERTEX_NORMAL]=n;
    }
}
static inline Texture2D desktop_texture(Image image){
    Texture2D t=LoadTextureFromImage(image);
    SetTextureWrap(t,TEXTURE_WRAP_REPEAT);
    return t;
}
static inline void desktop_outline(int x,int y,int w,int h,Color c){
    // The Win32 GL_LINES footprint spans [x-1,x+w-1] and [y-1,y+h-1].
    // Filled one-pixel strips avoid driver-specific pixel-center line ties.
    DrawRectangleLinesEx((Rectangle){x-1.f,y-1.f,w+1.f,h+1.f},1.f,c);
}
#define InitWindow desktop_window
#define LoadTextureFromImage desktop_texture
#ifndef REPLAY
#define DrawRectangleLines desktop_outline
#endif
