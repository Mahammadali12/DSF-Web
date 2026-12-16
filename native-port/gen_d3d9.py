#!/usr/bin/env python3
"""Generate the IDirect3D9 / IDirect3DDevice9 COM vtables as real 32-bit
stdcall stubs.  Every entry logs its name and returns D3D_OK (0); peloader.c
then patches the entries that need real behaviour.

Arity matters: a COM method is stdcall, so each stub must `ret <argbytes>` or
the caller's stack drifts and the game dies somewhere unrelated.
"""
import sys

# (index, name, argbytes)
D3D9 = [
    (0,  'QueryInterface', 12), (1, 'AddRef', 0), (2, 'Release', 0),
    (3,  'RegisterSoftwareDevice', 4),
    (4,  'GetAdapterCount', 0),
    (5,  'GetAdapterIdentifier', 12),
    (6,  'GetAdapterModeCount', 8),
    (7,  'EnumAdapterModes', 16),
    (8,  'GetAdapterDisplayMode', 8),
    (9,  'CheckDeviceType', 20),
    (10, 'CheckDeviceFormat', 24),
    (11, 'CheckDeviceMultiSampleType', 24),
    (12, 'CheckDepthStencilMatch', 20),
    (13, 'GetDeviceCaps', 12),
    (14, 'GetAdapterMonitor', 4),
    (15, 'CreateDevice', 24),
    (16, 'CreateDeviceEx', 24),
]

DEV = [
    (0,  'QueryInterface', 12), (1, 'AddRef', 0), (2, 'Release', 0),
    (3,  'TestCooperativeLevel', 0),
    (4,  'GetAvailableTextureMem', 0),
    (5,  'EvictManagedResources', 0),
    (6,  'GetDirect3D', 4),
    (7,  'GetDeviceCaps', 4),
    (8,  'GetDisplayMode', 8),
    (9,  'GetCreationParameters', 4),
    (10, 'SetCursorProperties', 12),
    (11, 'SetCursorPosition', 12),
    (12, 'ShowCursor', 4),
    (13, 'CreateAdditionalSwapChain', 8),
    (14, 'GetSwapChain', 8),
    (15, 'GetNumberOfSwapChains', 0),
    (16, 'Reset', 4),
    (17, 'Present', 16),
    (18, 'GetBackBuffer', 16),
    (19, 'GetRasterStatus', 8),
    (20, 'SetDialogBoxMode', 4),
    (21, 'SetGammaRamp', 12),
    (22, 'GetGammaRamp', 8),
    (23, 'CreateTexture', 32),
    (24, 'CreateVolumeTexture', 36),
    (25, 'CreateCubeTexture', 28),
    (26, 'CreateVertexBuffer', 24),
    (27, 'CreateIndexBuffer', 24),
    (28, 'CreateRenderTarget', 32),
    (29, 'CreateDepthStencilSurface', 32),
    (30, 'UpdateSurface', 16),
    (31, 'UpdateTexture', 8),
    (32, 'GetRenderTargetData', 8),
    (33, 'GetFrontBufferData', 8),
    (34, 'StretchRect', 20),
    (35, 'ColorFill', 12),
    (36, 'CreateOffscreenPlainSurface', 24),
    (37, 'SetRenderTarget', 8),
    (38, 'GetRenderTarget', 8),
    (39, 'SetDepthStencilSurface', 4),
    (40, 'GetDepthStencilSurface', 4),
    (41, 'BeginScene', 0),
    (42, 'EndScene', 0),
    (43, 'Clear', 24),
    (44, 'SetTransform', 8),
    (45, 'GetTransform', 8),
    (46, 'MultiplyTransform', 8),
    (47, 'SetViewport', 4),
    (48, 'GetViewport', 4),
    (49, 'SetMaterial', 4),
    (50, 'GetMaterial', 4),
    (51, 'SetLight', 8),
    (52, 'GetLight', 8),
    (53, 'LightEnable', 8),
    (54, 'GetLightEnable', 8),
    (55, 'SetClipPlane', 8),
    (56, 'GetClipPlane', 8),
    (57, 'SetRenderState', 8),
    (58, 'GetRenderState', 8),
    (59, 'CreateStateBlock', 8),
    (60, 'BeginStateBlock', 0),
    (61, 'EndStateBlock', 4),
    (62, 'SetClipStatus', 4),
    (63, 'GetClipStatus', 4),
    (64, 'GetTexture', 8),
    (65, 'SetTexture', 8),
    (66, 'GetTextureStageState', 12),
    (67, 'SetTextureStageState', 12),
    (68, 'GetSamplerState', 12),
    (69, 'SetSamplerState', 12),
    (70, 'ValidateDevice', 4),
    (71, 'SetPaletteEntries', 8),
    (72, 'GetPaletteEntries', 8),
    (73, 'SetCurrentTexturePalette', 4),
    (74, 'GetCurrentTexturePalette', 4),
    (75, 'SetScissorRect', 4),
    (76, 'GetScissorRect', 4),
    (77, 'SetSoftwareVertexProcessing', 4),
    (78, 'GetSoftwareVertexProcessing', 0),
    (79, 'SetNPatchMode', 4),
    (80, 'GetNPatchMode', 0),
    (81, 'DrawPrimitive', 12),
    (82, 'DrawIndexedPrimitive', 24),
    (83, 'DrawPrimitiveUP', 16),
    (84, 'DrawIndexedPrimitiveUP', 32),
    (85, 'ProcessVertices', 28),
    (86, 'CreateVertexDeclaration', 8),
    (87, 'SetVertexDeclaration', 4),
    (88, 'GetVertexDeclaration', 4),
    (89, 'SetFVF', 4),
    (90, 'GetFVF', 4),
    (91, 'CreateVertexShader', 8),
    (92, 'SetVertexShader', 4),
    (93, 'GetVertexShader', 4),
    (94, 'SetVertexShaderConstantF', 12),
    (95, 'GetVertexShaderConstantF', 12),
    (96, 'SetVertexShaderConstantI', 12),
    (97, 'GetVertexShaderConstantI', 12),
    (98, 'SetVertexShaderConstantB', 12),
    (99, 'GetVertexShaderConstantB', 12),
    (100, 'SetStreamSource', 16),
    (101, 'GetStreamSource', 16),
    (102, 'SetStreamSourceFreq', 8),
    (103, 'GetStreamSourceFreq', 8),
    (104, 'SetIndices', 4),
    (105, 'GetIndices', 4),
    (106, 'CreatePixelShader', 8),
    (107, 'SetPixelShader', 4),
    (108, 'GetPixelShader', 4),
    (109, 'SetPixelShaderConstantF', 12),
    (110, 'GetPixelShaderConstantF', 12),
    (111, 'SetPixelShaderConstantI', 12),
    (112, 'GetPixelShaderConstantI', 12),
    (113, 'SetPixelShaderConstantB', 12),
    (114, 'GetPixelShaderConstantB', 12),
    (115, 'DrawRectPatch', 12),
    (116, 'DrawTriPatch', 12),
    (117, 'DeletePatch', 4),
    (118, 'CreateQuery', 8),
]


def emit(table, prefix):
    # MSVC compiles `pObj->lpVtbl->Method(pObj, args...)` by pushing `this` as
    # the first stack argument, so every entry pops 4 more bytes than its
    # declared argument count.
    out = []
    for i, name, nb in table:
        nb += 4
        s = '%s_%d' % (prefix, i)
        out.append('static const char __attribute__((used)) %s_n[] = "%s";' % (s, name))
        out.append('extern void %s(void);' % s)
        out.append('__asm__(".text\\n.globl %s\\n.type %s, @function\\n"'
                   '"%s:\\n push $%s_n\\n call d3d9_note\\n add $4, %%esp\\n"'
                   '" xor %%eax, %%eax\\n ret $%d\\n.size %s, .-%s\\n");'
                   % (s, s, s, s, nb, s, s))
    return out


out = ['/* AUTO-GENERATED by gen_d3d9.py - do not edit. */']
out += emit(D3D9, 'd3d9m')
out += emit(DEV, 'dev9m')
out.append('static void *g_d3d9_vtbl[] = {')
out.append('  ' + ', '.join('(void*)d3d9m_%d' % i for i, _, _ in D3D9))
out.append('};')
out.append('static void *g_dev9_vtbl[] = {')
out.append('  ' + ', '.join('(void*)dev9m_%d' % i for i, _, _ in DEV))
out.append('};')
out.append('#define D3D9_VTBL_N %d' % len(D3D9))
out.append('#define DEV9_VTBL_N %d' % len(DEV))
open('d3d9_gen.h', 'w').write('\n'.join(out) + '\n')
print('d3d9_gen.h: %d + %d entries' % (len(D3D9), len(DEV)))
