const {contextBridge, ipcRenderer} = require("electron");

contextBridge.exposeInMainWorld("electronAPI", {
    openSubWindow: (url) => ipcRenderer.invoke("open-subwindow", url)
});