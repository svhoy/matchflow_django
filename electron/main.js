const {app, BrowserWindow, ipcMain, Menu} = require("electron");
const path = require("path");

const {startBackend, stopBackend} = require("./start-backend");

let main_window = null;

async function createWindow() {
    await startBackend();

    main_window = new BrowserWindow({
        width: 1920,
        height: 1080,
        webPreferences: {
            preload: path.join(__dirname, "preload.js"),
            contextIsolation: true
        }
    });

    main_window.loadURL("http://127.0.0.1:8000/");
    //main_window.webContents.openDevTools();
}


function createSubWindow(url = null) {
    const sub = new BrowserWindow({
        width: 800,
        height: 600,
        parent: main_window,
        modal: false, // true = echtes Modal
        webPreferences: {
            preload: path.join(__dirname, "preload.js"),
            contextIsolation: true
        }
    });

    // Kann auch eine Django-URL sein!
    sub.loadURL(url);
    sub.webContents.openDevTools()
}

ipcMain.handle("open-subwindow", (event, url) => {
    createSubWindow(url);
});

app.whenReady().then(createWindow);


// Sicherstellen, dass Backend auch bei quit beendet wird
app.on("before-quit", async (event) => {
    // optional: block quit until backend stopped
    event.preventDefault();
    try {
        await stopBackend();
    } catch (e) {
    }
    app.exit();
});

app.on('window-all-closed', () => {
    app.quit();
});


/* Menu Defintion */
const template = [
    ...(process.platform === 'darwin'
        ? [{role: 'appMenu'}]
        : []),
    {role: 'fileMenu'},
    {role: 'editMenu'},
    {role: 'viewMenu'},
    {role: 'windowMenu'},
    {
        label: 'Urkunden',
        submenu: [{
            label: 'Urkunden Fenster öffnen',
            click: async () => {
                createSubWindow("http://127.0.0.1:8000/urkunden/");
            }
        }]
    },
    {role: 'help'},
];

const menu = Menu.buildFromTemplate(template)
Menu.setApplicationMenu(menu)
