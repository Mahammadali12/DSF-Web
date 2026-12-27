#pragma once
#include "bench.h"
#include "raylib.h"
#include "rlgl.h"
int ReplayBenchConfig(int i);
void ReplayBeginDrawing(void);
void ReplayClearBackground(Color);
void ReplayDrawCircleGradient(int,int,float,Color,Color);
void ReplayDrawTriangleFan(const Vector2 *,int,Color);
void ReplayDrawTextureRec(Texture2D,Rectangle,Vector2,Color);
void ReplayDrawCircle(int,int,float,Color);
void ReplayDrawRectangleRec(Rectangle,Color);
void ReplayDrawRectangleLines(int,int,int,int,Color);
void ReplayDrawText(const char*,int,int,int,Color);
void ReplayEndDrawing(void);
