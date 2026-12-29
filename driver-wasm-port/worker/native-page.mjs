// native-page.mjs — Main page module for browser-native Driver.exe
// Creates the x86 worker, handles input, and displays rendered frames.
import {controls} from '../runtime/controls.mjs';

const params = new URLSearchParams(location.search);
const status = document.querySelector('output');
const canvas = document.querySelector('canvas');
const ctx = canvas.getContext('2d');

const worker = new Worker('/worker/x86-worker.mjs', {type: 'module'});

const report = data => {
    window.latest = data;
    if (params.has('audit')) {
        fetch('/audit', {method: 'POST', body: JSON.stringify(data)});
    }
    if (data.event === 'entry') {
        status.textContent = 'Starting game…';
    }
    if (data.event === 'log') {
        status.textContent = data.message;
    }
    if (data.event === 'startup') {
        status.textContent = 'Startup · ' + data.reason + ' · ' + data.pc;
    }
    if (data.event === 'frame') {
        // Draw rendered ImageBitmap to the canvas
        if (data.bitmap) {
            ctx.drawImage(data.bitmap, 0, 0);
            data.bitmap.close();
        }
    }
    if (data.event === 'error') {
        status.textContent = data.message;
    }
};

worker.onmessage = ({data}) => report(data);
worker.onerror = e => report({event: 'error', message: e.message});

controls(worker);
const maxFrames = params.has('maxFrames') ? parseInt(params.get('maxFrames'), 10) : 0;
worker.postMessage({kind: 'start', entryOnly: params.has('entry'), maxFrames});
canvas.ondblclick = () => canvas.requestFullscreen();
