# Graphics coverage

## D3D9 and SM3

runtime/d3d9.mjs tracks resources, render state, streams, indices, declarations and effect parameters in the worker. GetPassDesc exposes the embedded shader pair. The CTAB header's first word describes just the header. Using the enclosing comment size instead lets the original game enumerate sampler records and bind the actual textures. Bink plane addresses are associated with texture locks. A decode marks those planes dirty even if the game kept them locked.

runtime/sm3.mjs decodes the observed Shader Model 3 instruction streams, maps semantics across stages and translates masked writes, swizzles, vector operations, relative constant registers, conditionals, texture instructions and derivatives to WGSL. It binds CTAB parameters and evaluates a subset of FXLC preshaders on changing values. Chrome compiled 106 of 106 captured early 3D shader and layout combinations in an isolated validation run. More shaders occur later. Unsupported instructions are reported by the renderer. Pipeline creation and a completed queue alone cannot establish visual correctness.

runtime/gpu.mjs uses the original indexed triangle lists with 16 or 32 bit indices, multiple vertex streams, packed integer and half-float inputs, depth, stencil, blend state, scissor and viewport. It tracks offscreen targets across passes, clears, filtered blits, sampler states and cube maps. Static geometry stays on the GPU. Dynamic uploads use disjoint aligned ranges within a batch. A full arena submits a batch before allocating the next draw. Only a guest Present can publish a frame.

## Display and tests

WebGPU renders in a dedicated worker. Chrome on the hybrid laptop sometimes left a transferred canvas transparent even after WebGPU completed its queue. The default uses a three-buffer local readback pool, transfers final RGBA buffers to the page, and recycles them after putImageData. There is no remote renderer or video stream. The ?direct switch retains the transferred WebGPU canvas for comparison. Test ?direct visually on each adapter. The visible output is 960 × 540. The game initially requested a 1280 × 720 target and also uses smaller shadow, luminance and bloom targets.

With a running server and a dedicated Chrome CDP profile on localhost port 9232, open the page in that profile. Run `node tests/browser.mjs` for startup and `node tests/navigate.mjs` for a longer input trace. Inspect local build/navigation-N.png and matching JSON files. The startup test checks the actual canvas color range. Check screenshot timestamps before using them since a shorter run can leave stale captures.

## Limits

The worldPresents diagnostic requires a depth-writing large float color target. The game also does this work under loading screens and in cinematics. This count is unsuitable for gameplay FPS. Check delivered and dropped counters and visible content. First-pass selection, volumes, special surface formats, extra render targets, mipmaps, subrect clears, nonindexed draws, occlusion queries, CPU readbacks and sampler fallbacks remain incomplete. The graphics API table includes no-op methods.

## Physical render resolution

The menu expects a 1280×720 adapter mode on this install. WebGPU allocates full-screen render targets at 960×540, and builds matching depth surfaces using the actual color size. The translation adjusts draw viewports, scissors and blit rectangles. Source texture uploads, movie planes, cube maps and smaller auxiliary surfaces retain their original size. Compare with ?fullSize to allocate the original 720p targets. The visible canvas remains 960×540 in either mode. Inspect gpu.worldSize for actual scene target dimensions and graphics.backbuffer for the guest request. The opening road is visibly overexposed and grainy. A zero skipped count does not establish correct lighting.
