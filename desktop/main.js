const { app, BrowserWindow, shell, session } = require('electron');
const fs = require('fs');
const path = require('path');

function configPath() {
  if (process.env.MIM_ADMIN_CONFIG) return process.env.MIM_ADMIN_CONFIG;
  const candidates = [
    path.join(process.resourcesPath || '', 'config.json'),
    path.join(__dirname, 'config.json'),
    path.join(process.cwd(), 'config.json')
  ];
  return candidates.find(p => {
    try { return fs.existsSync(p); } catch (_) { return false; }
  }) || candidates[1];
}

function adminUrl() {
  if (process.env.MIM_ADMIN_URL) return process.env.MIM_ADMIN_URL;
  try {
    const cfg = JSON.parse(fs.readFileSync(configPath(), 'utf8'));
    if (cfg.url) return cfg.url;
  } catch (_) {}
  return 'http://127.0.0.1:5000/login';
}

function createWindow() {
  const target = adminUrl();
  const origin = new URL(target).origin;
  const win = new BrowserWindow({
    width: 1280,
    height: 800,
    minWidth: 900,
    minHeight: 600,
    title: 'MIM ATTENDENCE Admin',
    icon: path.join(__dirname, '..', 'static', 'icon.ico'),
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true,
      sandbox: true
    }
  });
  win.setMenuBarVisibility(false);
  win.loadURL(target);
  win.webContents.setWindowOpenHandler(({ url }) => {
    shell.openExternal(url);
    return { action: 'deny' };
  });
  win.webContents.on('will-navigate', (event, url) => {
    try {
      if (new URL(url).origin !== origin) {
        event.preventDefault();
        shell.openExternal(url);
      }
    } catch (_) {}
  });
}

app.whenReady().then(async () => {
  await session.defaultSession.clearCache();
  createWindow();
  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit();
});

app.on('before-quit', () => {
  session.defaultSession.clearCache();
});
