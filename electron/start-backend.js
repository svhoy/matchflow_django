const {spawn} = require("child_process");
const path = require("path");
const http = require("http");

let backend = null;

function waitForServer(port, timeout = 15000) {
    return new Promise((resolve, reject) => {
        const start = Date.now();

        function tryConnect() {
            const req = http.get(`http://127.0.0.1:${port}`, () => resolve());

            req.on("error", () => {
                if (Date.now() - start > timeout) {
                    return reject("Django Server Start Timeout");
                }
                setTimeout(tryConnect, 300);
            });
        }

        tryConnect();
    });
}

async function startBackend() {
    console.log("Starte Django Backend...");

    backend = spawn("python", ["manage.py", "runserver", "8000"], {
        cwd: path.join(__dirname, "../"),
        shell: true
    });

    backend.stdout.on("data", data => console.log("Django:", data.toString()));
    backend.stderr.on("data", data => console.error("Django ERROR:", data.toString()));

    await waitForServer(8000);
    console.log("Django Backend läuft!");
}

function stopBackend(timeoutMs = 5000) {
    if (backend) {
        console.log('Shutting down Django server...');
        backend.kill('SIGTERM');
    }
}

module.exports = {startBackend, stopBackend};
