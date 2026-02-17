/**
 * ╔══════════════════════════════════════════════════════╗
 * ║       J.A.R.V.I.S  —  LOCAL SYSTEM SERVER          ║
 * ║    Just A Rather Very Intelligent System            ║
 * ║    Full laptop/desktop control via WebSocket        ║
 * ╚══════════════════════════════════════════════════════╝
 *
 * Run:  node jarvis-server.js
 * Then: Open JARVIS-Ultimate.html in your browser
 */

const WebSocket = require('ws');
const { exec, execSync } = require('child_process');
const os   = require('os');
const path = require('path');
const fs   = require('fs');

const PORT     = 3001;
const PLATFORM = os.platform(); // 'win32' | 'darwin' | 'linux'
const HOME     = os.homedir();

console.log('\n╔═══════════════════════════════════════╗');
console.log('║   J.A.R.V.I.S LOCAL SERVER — ONLINE  ║');
console.log('╚═══════════════════════════════════════╝');
console.log(`Platform : ${PLATFORM}`);
console.log(`User Home: ${HOME}`);
console.log(`Port     : ${PORT}`);
console.log('─────────────────────────────────────────\n');

// ═══════════════════════════════════════════════════════
// APP COMMAND MAP
// ═══════════════════════════════════════════════════════
const appCmds = {
  win32: {
    chrome      : 'start chrome',
    'google chrome': 'start chrome',
    firefox     : 'start firefox',
    edge        : 'start msedge',
    notepad     : 'start notepad',
    calculator  : 'start calc',
    paint       : 'start mspaint',
    explorer    : 'start explorer',
    'file explorer': 'start explorer',
    cmd         : 'start cmd',
    powershell  : 'start powershell',
    'task manager': 'start taskmgr',
    settings    : 'start ms-settings:',
    control     : 'start control',
    vlc         : 'start vlc',
    spotify     : 'start spotify:',
    steam       : 'start steam:',
    discord     : 'start discord:',
    word        : 'start winword',
    excel       : 'start excel',
    powerpoint  : 'start powerpnt',
    outlook     : 'start outlook',
    teams       : 'start teams:',
    zoom        : 'start zoommtg:',
    skype       : 'start skype:',
    wordpad     : 'start wordpad',
    snipping    : 'start snippingtool',
    'snipping tool': 'start snippingtool',
    camera      : 'start microsoft.windows.camera:',
    store       : 'start ms-windows-store:',
    maps        : 'start bingmaps:',
    mail        : 'start outlookmail:',
    calendar    : 'start outlookcal:',
    photos      : 'start ms-photos:',
    'sticky notes': 'start ms-officeapp:onenote-crd:',
    clock       : 'start ms-clock:',
    weather     : 'start bingweather:',
    // Folders
    downloads   : `start explorer "${HOME}\\Downloads"`,
    documents   : `start explorer "${HOME}\\Documents"`,
    desktop     : `start explorer "${HOME}\\Desktop"`,
    pictures    : `start explorer "${HOME}\\Pictures"`,
    music       : `start explorer "${HOME}\\Music"`,
    videos      : `start explorer "${HOME}\\Videos"`,
  },
  darwin: {
    chrome      : 'open -a "Google Chrome"',
    firefox     : 'open -a Firefox',
    safari      : 'open -a Safari',
    finder      : 'open -a Finder',
    terminal    : 'open -a Terminal',
    calculator  : 'open -a Calculator',
    textedit    : 'open -a TextEdit',
    notes       : 'open -a Notes',
    calendar    : 'open -a Calendar',
    photos      : 'open -a Photos',
    music       : 'open -a Music',
    vlc         : 'open -a VLC',
    spotify     : 'open -a Spotify',
    xcode       : 'open -a Xcode',
    vscode      : 'open -a "Visual Studio Code"',
    slack       : 'open -a Slack',
    zoom        : 'open -a zoom.us',
    mail        : 'open -a Mail',
    maps        : 'open -a Maps',
    preview     : 'open -a Preview',
    imovie      : 'open -a iMovie',
    downloads   : `open "${HOME}/Downloads"`,
    documents   : `open "${HOME}/Documents"`,
    desktop     : `open "${HOME}/Desktop"`,
    pictures    : `open "${HOME}/Pictures"`,
    movies      : `open "${HOME}/Movies"`,
  },
  linux: {
    chrome      : 'google-chrome &',
    firefox     : 'firefox &',
    terminal    : 'gnome-terminal &',
    calculator  : 'gnome-calculator &',
    files       : 'nautilus &',
    gedit       : 'gedit &',
    vlc         : 'vlc &',
    spotify     : 'spotify &',
    vscode      : 'code &',
    slack       : 'slack &',
    zoom        : 'zoom &',
    downloads   : `nautilus "${HOME}/Downloads" &`,
    documents   : `nautilus "${HOME}/Documents" &`,
    desktop     : `nautilus "${HOME}/Desktop" &`,
    pictures    : `nautilus "${HOME}/Pictures" &`,
  }
};

// ═══════════════════════════════════════════════════════
// SYSTEM COMMAND MAP
// ═══════════════════════════════════════════════════════
const sysCmds = {
  win32: {
    shutdown        : 'shutdown /s /t 5',
    restart         : 'shutdown /r /t 5',
    sleep           : 'rundll32.exe powrprof.dll,SetSuspendState 0,1,0',
    hibernate       : 'shutdown /h',
    lock            : 'rundll32.exe user32.dll,LockWorkStation',
    'sign out'      : 'logoff',
    screenshot      : 'powershell -command "Add-Type -AssemblyName System.Windows.Forms; [System.Windows.Forms.SendKeys]::SendWait(\'{PRTSC}\')"',
    'volume up'     : 'powershell -command "$obj = New-Object -ComObject WScript.Shell; $obj.SendKeys([char]175)"',
    'volume down'   : 'powershell -command "$obj = New-Object -ComObject WScript.Shell; $obj.SendKeys([char]174)"',
    mute            : 'powershell -command "$obj = New-Object -ComObject WScript.Shell; $obj.SendKeys([char]173)"',
    'empty recycle' : 'powershell -command "Clear-RecycleBin -Force -ErrorAction SilentlyContinue"',
    'ip address'    : 'powershell -command "(Get-NetIPAddress -AddressFamily IPv4 | Where-Object {$_.InterfaceAlias -ne \'Loopback Pseudo-Interface 1\'}).IPAddress"',
    'battery'       : 'powershell -command "(Get-WmiObject Win32_Battery).EstimatedChargeRemaining"',
    'clear temp'    : 'del /Q /F /S %TEMP%\\*',
    'wifi'          : 'netsh wlan show interfaces',
    'processes'     : 'tasklist',
    'disk'          : 'wmic logicaldisk get size,freespace,caption',
    'system info'   : 'systeminfo',
  },
  darwin: {
    shutdown    : 'sudo shutdown -h now',
    restart     : 'sudo shutdown -r now',
    sleep       : 'pmset sleepnow',
    lock        : '/System/Library/CoreServices/"Menu Extras"/User.menu/Contents/Resources/CGSession -suspend',
    screenshot  : `screencapture "${HOME}/Desktop/jarvis-screenshot.png"`,
    'volume up' : 'osascript -e "set volume output volume ((output volume of (get volume settings)) + 10)"',
    'volume down': 'osascript -e "set volume output volume ((output volume of (get volume settings)) - 10)"',
    mute        : 'osascript -e "set volume output muted true"',
    'ip address': 'ipconfig getifaddr en0',
    battery     : 'pmset -g batt',
    wifi        : 'networksetup -getairportnetwork en0',
    processes   : 'ps aux | head -20',
    disk        : 'df -h',
    'system info': 'system_profiler SPSoftwareDataType | head -10',
  },
  linux: {
    shutdown    : 'shutdown now',
    restart     : 'reboot',
    sleep       : 'systemctl suspend',
    lock        : 'gnome-screensaver-command -l',
    screenshot  : `gnome-screenshot -f "${HOME}/Desktop/jarvis-screenshot.png"`,
    'volume up' : 'amixer set Master 10%+',
    'volume down': 'amixer set Master 10%-',
    mute        : 'amixer set Master toggle',
    'ip address': 'hostname -I',
    battery     : 'upower -i /org/freedesktop/UPower/devices/battery_BAT0',
    wifi        : 'nmcli device wifi list',
    processes   : 'ps aux | head -20',
    disk        : 'df -h',
    'system info': 'uname -a',
  }
};

// ═══════════════════════════════════════════════════════
// WEBSOCKET SERVER
// ═══════════════════════════════════════════════════════
const wss = new WebSocket.Server({ port: PORT, host: '127.0.0.1' });

wss.on('listening', () => {
  console.log(`✅ WebSocket server ready on ws://127.0.0.1:${PORT}`);
  console.log('📡 Waiting for JARVIS browser client...\n');
});

wss.on('connection', (ws, req) => {
  const ip = req.socket.remoteAddress;
  // Only allow localhost
  if (!['127.0.0.1','::1','::ffff:127.0.0.1'].includes(ip)) {
    console.log(`❌ Rejected connection from ${ip}`);
    ws.close(); return;
  }

  console.log('🟢 JARVIS client connected');
  send(ws, 'connected', { platform: PLATFORM, home: HOME, message: 'JARVIS local system server online' });

  ws.on('message', data => {
    try {
      const msg = JSON.parse(data.toString());
      console.log(`📨 Command: ${msg.type} → ${msg.command || msg.payload || ''}`);
      handleMessage(ws, msg);
    } catch(e) {
      send(ws, 'error', { message: e.message });
    }
  });

  ws.on('close', () => console.log('🔴 JARVIS client disconnected'));
  ws.on('error', e => console.error('WebSocket error:', e.message));
});

// ═══════════════════════════════════════════════════════
// MESSAGE HANDLER
// ═══════════════════════════════════════════════════════
function handleMessage(ws, msg) {
  switch (msg.type) {
    case 'ping':
      send(ws, 'pong', { time: Date.now() });
      break;

    case 'open_app':
      openApp(ws, msg.command);
      break;

    case 'system_command':
      runSystemCommand(ws, msg.command);
      break;

    case 'open_url':
      openURL(ws, msg.payload);
      break;

    case 'open_path':
      openFilePath(ws, msg.payload);
      break;

    case 'search_web':
      openURL(ws, `https://www.google.com/search?q=${encodeURIComponent(msg.payload)}`);
      break;

    case 'get_sysinfo':
      getSysInfo(ws);
      break;

    case 'run_shell':
      // Only whitelist safe read-only queries
      const safe = ['ipconfig', 'ifconfig', 'hostname', 'whoami', 'date', 'uptime', 'ver', 'uname'];
      if (safe.some(s => msg.command.toLowerCase().startsWith(s))) {
        exec(msg.command, (err, stdout) => {
          send(ws, 'shell_result', { success: !err, output: stdout || err.message });
        });
      } else {
        send(ws, 'shell_result', { success: false, output: 'Command not whitelisted for security.' });
      }
      break;

    default:
      send(ws, 'error', { message: `Unknown command type: ${msg.type}` });
  }
}

// ═══════════════════════════════════════════════════════
// OPEN APP
// ═══════════════════════════════════════════════════════
function openApp(ws, appName) {
  const lower = appName.toLowerCase().trim();
  const map   = appCmds[PLATFORM] || appCmds.linux;

  let cmd = null;
  for (const [key, val] of Object.entries(map)) {
    if (lower.includes(key)) { cmd = val; break; }
  }

  if (!cmd) {
    // Fallback: try generic OS launch
    if      (PLATFORM === 'win32')  cmd = `start "${appName}"`;
    else if (PLATFORM === 'darwin') cmd = `open -a "${appName}"`;
    else                            cmd = `${appName} &`;
  }

  exec(cmd, err => {
    if (err) {
      send(ws, 'app_result', { success: false, app: appName, message: `Could not launch ${appName}. Please check if it is installed.` });
    } else {
      send(ws, 'app_result', { success: true, app: appName, message: `${appName} launched successfully.` });
    }
  });
}

// ═══════════════════════════════════════════════════════
// SYSTEM COMMAND
// ═══════════════════════════════════════════════════════
function runSystemCommand(ws, command) {
  const lower = command.toLowerCase().trim();
  const map   = sysCmds[PLATFORM] || sysCmds.linux;

  let cmd = null;
  for (const [key, val] of Object.entries(map)) {
    if (lower.includes(key)) { cmd = val; break; }
  }

  if (!cmd) {
    send(ws, 'sys_result', { success: false, command, message: `System command "${command}" not recognised.` });
    return;
  }

  exec(cmd, (err, stdout) => {
    send(ws, 'sys_result', {
      success : !err,
      command,
      output  : stdout ? stdout.trim().substring(0, 400) : '',
      message : err ? err.message : `"${command}" executed successfully.`
    });
  });
}

// ═══════════════════════════════════════════════════════
// OPEN URL
// ═══════════════════════════════════════════════════════
function openURL(ws, url) {
  let cmd;
  if      (PLATFORM === 'win32')  cmd = `start "" "${url}"`;
  else if (PLATFORM === 'darwin') cmd = `open "${url}"`;
  else                            cmd = `xdg-open "${url}"`;

  exec(cmd, err => {
    send(ws, 'url_result', { success: !err, url, message: err ? err.message : 'URL opened in default browser.' });
  });
}

// ═══════════════════════════════════════════════════════
// OPEN FILE PATH
// ═══════════════════════════════════════════════════════
function openFilePath(ws, filePath) {
  const resolved = filePath.replace('~', HOME);
  let cmd;
  if      (PLATFORM === 'win32')  cmd = `start "" "${resolved}"`;
  else if (PLATFORM === 'darwin') cmd = `open "${resolved}"`;
  else                            cmd = `xdg-open "${resolved}"`;

  exec(cmd, err => {
    send(ws, 'path_result', { success: !err, path: resolved, message: err ? err.message : 'Path opened.' });
  });
}

// ═══════════════════════════════════════════════════════
// SYSTEM INFO
// ═══════════════════════════════════════════════════════
function getSysInfo(ws) {
  const info = {
    platform    : PLATFORM,
    hostname    : os.hostname(),
    username    : os.userInfo().username,
    arch        : os.arch(),
    cpus        : os.cpus().length,
    cpuModel    : os.cpus()[0]?.model || 'Unknown',
    totalMemGB  : (os.totalmem() / 1024**3).toFixed(1),
    freeMemGB   : (os.freemem()  / 1024**3).toFixed(1),
    uptime      : Math.floor(os.uptime() / 3600) + 'h ' + Math.floor((os.uptime() % 3600) / 60) + 'm',
    homeDir     : HOME,
    release     : os.release(),
    version     : os.version ? os.version() : os.release(),
    networkIfaces: Object.values(os.networkInterfaces())
      .flat()
      .filter(i => i.family === 'IPv4' && !i.internal)
      .map(i => i.address)
      .join(', ') || 'N/A',
  };
  send(ws, 'sysinfo', info);
}

// ═══════════════════════════════════════════════════════
// HELPER
// ═══════════════════════════════════════════════════════
function send(ws, type, data) {
  if (ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ type, ...data }));
  }
}

// ═══════════════════════════════════════════════════════
// GRACEFUL SHUTDOWN
// ═══════════════════════════════════════════════════════
process.on('SIGINT', () => {
  console.log('\n\n🔴 JARVIS Server shutting down...');
  wss.close(() => process.exit(0));
});
