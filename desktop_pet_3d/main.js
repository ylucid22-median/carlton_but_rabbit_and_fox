const { app, BrowserWindow, screen, ipcMain } = require('electron');
const path = require('path');

// Prevent Electron from showing native "A JavaScript error occurred" alert dialogs
process.on('uncaughtException', (err) => {
  console.error('[main uncaughtException]', err);
});
process.on('unhandledRejection', (err) => {
  console.error('[main unhandledRejection]', err);
});

const BASE_W = 140;
const BASE_H = 157;
let win = null;
let curScale = 1.0;
let dragStartWin = null;
let dragStartMouse = null;

function createWindow() {
  const { width, height } = screen.getPrimaryDisplay().workAreaSize;
  win = new BrowserWindow({
    width: BASE_W,
    height: BASE_H,
    minWidth: 60,
    minHeight: 68,
    x: width - 180,
    y: height - 200,
    transparent: true,
    frame: false,
    resizable: false,
    hasShadow: false,
    alwaysOnTop: true,
    skipTaskbar: true,
    focusable: true,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      backgroundThrottling: false,
    },
  });
  win.setAlwaysOnTop(true, 'screen-saver');
  win.loadFile('index.html');

  if (process.argv.includes('--selftest')) {
    win.webContents.once('did-finish-load', () => {
      setTimeout(async () => {
        try {
          const r = await win.webContents.executeJavaScript(`(async function () {
            const c = document.getElementById('c');
            // simulate a click so the wheel zoom is enabled
            c.dispatchEvent(new PointerEvent('pointerdown', { button: 0, bubbles: true }));
            c.dispatchEvent(new PointerEvent('pointerup', { button: 0, bubbles: true }));
            const focused = window.__petState.focused;
            const z0 = window.__petState.zoom;
            const w0 = window.innerWidth;
            c.dispatchEvent(new WheelEvent('wheel', { deltaY: -120, bubbles: true, cancelable: true }));
            await new Promise(res => setTimeout(res, 150));
            const z1 = window.__petState.zoom;
            const w1 = window.innerWidth;
            c.dispatchEvent(new MouseEvent('dblclick', { bubbles: true, cancelable: true }));
            const slow = window.__petState.animScale;
            c.dispatchEvent(new MouseEvent('dblclick', { bubbles: true, cancelable: true }));
            const normal = window.__petState.animScale;
            const probes = {};
            if (window.__petProbe) {
              [0, 0.375, 0.75, 1.125, 1.5, 2.25, 3.0].forEach(function (t) { probes[t] = window.__petProbe(t); });
            }
            return { ready: window.__petReady, focused: focused, zoomBefore: z0, zoomAfter: z1, widthBefore: w0, widthAfter: w1, slow: slow, backToNormal: normal, probes: probes };
          })()`);
          console.log('SELFTEST ' + JSON.stringify(r));
        } catch (e) {
          console.log('SELFTEST error ' + e);
        }
        app.quit();
      }, 5000);
    });
  }

  win.webContents.on('console-message', (e, level, msg) => {
    console.log('[renderer]', msg);
  });
}

ipcMain.on('drag-start', (e, x, y) => {
  if (!win) return;
  const [wx, wy] = win.getPosition();
  dragStartWin = { x: wx, y: wy };
  dragStartMouse = { x: x, y: y };
});

ipcMain.on('drag-move', (e, x, y) => {
  if (!win || !dragStartWin) return;
  const nx = dragStartWin.x + (x - dragStartMouse.x);
  const ny = dragStartWin.y + (y - dragStartMouse.y);
  win.setPosition(Math.round(nx), Math.round(ny));
});

ipcMain.on('drag-end', () => {
  dragStartWin = null;
  dragStartMouse = null;
});

ipcMain.on('set-scale', (e, s) => {
  if (!win) return;
  const clamped = Math.min(4.5, Math.max(0.45, Number(s) || 1.0));
  curScale = clamped;
  const b = win.getBounds();
  const cx = b.x + b.width / 2;
  const cy = b.y + b.height / 2;
  const nw = Math.max(60, Math.round(BASE_W * clamped));
  const nh = Math.max(68, Math.round(BASE_H * clamped));
  const nx = Math.round(cx - nw / 2);
  const ny = Math.round(cy - nh / 2);
  try {
    win.setResizable(true);
    win.setBounds({ x: nx, y: ny, width: nw, height: nh });
    win.setResizable(false);
  } catch (err) {
    console.error('[set-scale]', err);
  }
});

ipcMain.on('quit', () => app.quit());

app.whenReady().then(createWindow);
app.on('window-all-closed', () => app.quit());
