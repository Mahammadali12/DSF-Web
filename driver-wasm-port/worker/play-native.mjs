// play-native.mjs — Gameplay loop for browser-native translated Driver.exe
// Receives (cpu, hooks, options) from x86-worker.mjs.
// Creates an OffscreenCanvas, renders translated D3D9 commands via the
// Emscripten-compiled renderer module, and posts each frame as an
// ImageBitmap to the main page for display.

import {createDraw} from './draw.mjs';
import {slotSize} from './shared.mjs';
import create from '../build/renderer/host.mjs';

export async function play(cpu, hooks, options) {
    try {
        postMessage({event: 'log', message: 'play() starting'});

        // ---- OffscreenCanvas for rendering (stays in this worker) ----
        const offscreen = new OffscreenCanvas(960, 540);
        postMessage({event: 'log', message: 'OffscreenCanvas created 960x540'});

        // ---- Verify canvas is writable: clear to bright red ----
        const ctx2d = offscreen.getContext('2d');
        ctx2d.fillStyle = '#ff0000';
        ctx2d.fillRect(0, 0, 960, 540);
        postMessage({event: 'log', message: 'Canvas cleared to red (pre-Emscripten)'});

        // ---- Give Emscripten access to the canvas BEFORE loading the module ----
        globalThis.canvas = offscreen;
        self.document = globalThis.document = {
            querySelector: s => s === '#canvas' ? offscreen : null,
            getElementById: id => id === 'canvas' ? offscreen : null,
            createElement: () => offscreen,
            createElementNS: () => offscreen,
            addEventListener: () => {},
            removeEventListener: () => {},
            body: { addEventListener: () => {}, removeEventListener: () => {} },
            head: { addEventListener: () => {}, removeEventListener: () => {} },
            styleSheets: [],
            readyState: 'complete',
            hidden: false,
            visibilityState: 'visible',
            location: { href: 'http://localhost:5192/html/index-native.html' },
            navigator: { userAgent: 'Driver SF Browser Native' },
            write: () => {},
            writeln: () => {},
            open: () => ({ write: () => {}, close: () => {} }),
            close: () => {}
        };
        postMessage({event: 'log', message: 'Global canvas and document shim set'});

        // ---- Create renderer module (Emscripten-compiled renderer.cpp) ----
        postMessage({event: 'log', message: 'Loading renderer module…'});
        const M = await create({printErr: s => postMessage({event: 'log', message: 'renderer: ' + s})});
        postMessage({event: 'log', message: 'Renderer module loaded'});

        postMessage({event: 'log', message: 'Calling M._start()…'});
        M._start();
        postMessage({event: 'log', message: 'M._start() completed'});
        delete self.document;
        const gl = M.ctx;
        postMessage({event: 'log', message: 'GL context acquired'});

        // ---- Verify Emscripten is rendering to OUR canvas: clear to green ----
        gl.clearColor(0, 1, 0, 1);
        gl.clear(gl.COLOR_BUFFER_BIT);
        gl.flush();
        const testBitmap = offscreen.transferToImageBitmap();
        postMessage({event: 'log', message: 'Post-M._start() clear to green, bitmap ' + testBitmap.width + 'x' + testBitmap.height});
        postMessage({event: 'frame', bitmap: testBitmap}, [testBitmap]);

        // ---- WebGL2 capability check ----
        if (!gl.getExtension('WEBGL_compressed_texture_s3tc') ||
            !gl.getExtension('EXT_color_buffer_float')) {
            throw Error('WebGL2 requires S3TC and float render targets');
        }
        postMessage({event: 'log', message: 'WebGL2 extensions OK'});

        // ---- Shared memory state (populated by draw.mjs postMessage) ----
        let sharedBuffer = null;
        let flagView = null;

        // ---- Fake renderer that draw.mjs posts to ----
        let framesPosted = 0;
        const fakeRenderer = {
            postMessage(msg) {
                if (msg.shared !== undefined) {
                    sharedBuffer = new Uint8Array(msg.shared);
                    flagView = new Int32Array(msg.shared, 0, 16);
                    postMessage({event: 'log', message: 'Shared buffer connected'});
                } else if (msg.slot !== undefined) {
                    const slot = msg.slot;
                    const size = flagView[slot];
                    if (!size || size > slotSize) return;
                    try {
                        const slotData = sharedBuffer.subarray(
                            64 + slot * slotSize, 64 + slot * slotSize + size
                        );
                        const ptr = M._malloc(size);
                        M.HEAPU8.set(slotData, ptr);
                        M._submit(ptr, size);
                        M._free(ptr);
                        gl.flush();
                        const bitmap = offscreen.transferToImageBitmap();
                        framesPosted++;
                        postMessage({event: 'log', message: `Frame posted #${framesPosted}, bitmap ${bitmap.width}x${bitmap.height}`});
                        postMessage({event: 'frame', bitmap}, [bitmap]);
                    } finally {
                        flagView[slot] = 0;
                    }
                }
            }
        };

        // ---- Attach draw serializer to cpu.d3d9 ----
        postMessage({event: 'log', message: 'Creating draw serializer…'});
        const draw = createDraw(cpu, fakeRenderer, offscreen, options);
        postMessage({event: 'log', message: 'Draw serializer created'});
        cpu.d3d9.attach(draw);
        postMessage({event: 'log', message: 'Draw renderer attached to D3D9'});

        // ---- Frame loop with per-call timeout ----
        postMessage({event: 'log', message: 'Entering frame loop'});
        let sliceCount = 0;
        const maxFrames = options.maxFrames || 0;
        while (true) {
            const result = await Promise.race([
                cpu.execute(100000),
                new Promise((_, rej) => setTimeout(() => rej(new Error('execute timeout')), 30000))
            ]);
            sliceCount++;

            if (maxFrames > 0 && sliceCount >= maxFrames) {
                postMessage({event: 'log', message: `Reached maxFrames ${maxFrames}, stopping`});
                break;
            }

            if (result.reason === 'Unsupported instruction') {
                postMessage({
                    event: 'error',
                    message: 'Unsupported instruction at 0x' + result.pc.toString(16)
                });
                break;
            }
            if (result.reason === 'Untranslated target') {
                postMessage({
                    event: 'error',
                    message: 'Untranslated target at 0x' + result.pc.toString(16)
                });
                break;
            }
            if (result.reason === 'Error') {
                postMessage({
                    event: 'error',
                    message: result.message || 'Unknown execute error'
                });
                break;
            }
            if (sliceCount % 10 === 0) {
                const g = result.graphics || {};
                const ds = draw.stats || {};
                postMessage({event: 'log', message: `slice ${sliceCount}, blocks ${result.blocks}, apiCalls ${result.apiCalls}, presents ${g.presents || 0}, draws ${g.draws || 0}, req ${g.requests || 0}, tex ${g.textures || 0}, serializer ${ds.frame || 0}/${ds.total || 0}, skipped ${ds.skipped || 0}, uploads ${ds.uploads || 0}, framesPosted ${framesPosted}`});
            }
        }
    } catch (e) {
        postMessage({
            event: 'error',
            message: 'play() threw: ' + String(e),
            stack: e.stack
        });
    }
}
