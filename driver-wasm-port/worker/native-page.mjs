// native-page.mjs — Main page module for browser-native Driver.exe
// Creates the x86 worker, handles input, and displays rendered frames.
import {controls} from '../runtime/controls.mjs';

const params = new URLSearchParams(location.search);
const status = document.querySelector('output');
const canvas = document.querySelector('canvas');
const ctx = canvas.getContext('2d');

// Draw a test pattern immediately so we know the canvas works
ctx.fillStyle = '#ff0000';
ctx.fillRect(0, 0, 960, 540);
ctx.fillStyle = '#ffffff';
ctx.font = '48px sans-serif';
ctx.textAlign = 'center';
ctx.fillText('TEST PATTERN - Canvas Working', 480, 270);
postMessageIfPossible('Canvas test pattern drawn');

const worker = new Worker('/worker/x86-worker.mjs', {type: 'module'});

function postMessageIfPossible(msg) {
  try {
    if (typeof postMessage !== 'undefined') postMessage(msg);
  } catch(e) {}
}

const report = data => {
  window.latest = data;
  if (params.has('audit')) {
    fetch('/audit', {method: 'POST', body: JSON.stringify(data)});
  }
  if (data.event === 'entry') {
    status.textContent = 'Starting game…';
    ctx.fillStyle = '#00ff00';
    ctx.fillRect(0, 0, 960, 540);
    ctx.fillStyle = '#000000';
    ctx.font = '48px sans-serif';
    ctx.textAlign = 'center';
    ctx.fillText('Entry Point Reached', 480, 270);
  }
  if (data.event === 'log') {
    status.textContent = data.message;
  }
  if (data.event === 'startup') {
    status.textContent = 'Startup · ' + data.reason + ' · ' + data.pc;
    ctx.fillStyle = '#0000ff';
    ctx.fillRect(0, 0, 960, 540);
    ctx.fillStyle = '#ffffff';
    ctx.font = '48px sans-serif';
    ctx.textAlign = 'center';
    ctx.fillText('Renderer Loaded', 480, 270);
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
    ctx.fillStyle = '#ff0000';
    ctx.fillRect(0, 0, 960, 540);
    ctx.fillStyle = '#ffffff';
    ctx.font = '48px sans-serif';
    ctx.textAlign = 'center';
    ctx.fillText('ERROR: ' + data.message, 480, 270);
  }
};

worker.onmessage = ({data}) => report(data);
worker.onerror = e => {
  console.log('WORKER ERROR:', e.message);
  report({event: 'error', message: e.message});
  ctx.fillStyle = '#ff0000';
  ctx.fillRect(0, 0, 960, 540);
  ctx.fillStyle = '#ffffff';
  ctx.font = '48px sans-serif';
  ctx.textAlign = 'center';
  ctx.fillText('WORKER ERROR: ' + e.message, 480, 270);
};

controls(worker);
const maxFrames = params.has('maxFrames') ? parseInt(params.get('maxFrames'), 10) : 0;
worker.postMessage({kind: 'start', entryOnly: params.has('entry'), maxFrames});
canvas.ondblclick = () => canvas.requestFullscreen();
