const {app, BrowserWindow} = require("electron");

const {startBackend, stopBackend} = require("./start-backend");

async function createWindow() {
    await startBackend();

    const win = new BrowserWindow({
        width: 1200,
        height: 800
    });

    win.loadURL("http://127.0.0.1:8000/");
}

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