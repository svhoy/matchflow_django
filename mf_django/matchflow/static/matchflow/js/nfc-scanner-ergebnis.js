/**
 * NFC Scanner für Ergebnis-Eingabe Seite
 * Verbindet sich zu WebSocket und zeigt gescannte NFC-Tags an
 */

(() => {
    // Konfiguration aus HTML (NFC_CONFIG)
    const config = window.NFC_CONFIG || {
        infoDiv: 'nfc-scanned-info',
        urlDisplay: 'nfc-url-display'
    };

    const nfcInfoDiv = document.getElementById(config.infoDiv);
    const nfcUrlDisplay = document.getElementById(config.urlDisplay);
    let ws = null;

    /**
     * Baut WebSocket-Verbindung zum NFC-Scanner auf
     */
    function connectWebSocket() {
        // WebSocket URL basierend auf aktuellem Host
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const wsUrl = `${protocol}//${window.location.host}/ws/nfc-scans/`;

        console.log('🔌 Verbinde zu NFC WebSocket:', wsUrl);

        try {
            ws = new WebSocket(wsUrl);

            ws.onopen = function() {
                console.log('✅ NFC WebSocket verbunden');
                nfcInfoDiv.style.display = 'none'; // Verstecke bis zum ersten Scan
            };

            ws.onmessage = function(event) {
                try {
                    const data = JSON.parse(event.data);
                    console.log('📟 NFC Daten empfangen:', data);

                    const url = data.url || '';

                    // Zeige die gescannte Info an
                    nfcUrlDisplay.textContent = url;
                    nfcInfoDiv.style.display = 'block';

                    // Versuche aus URL Match-ID zu extrahieren
                    extractAndFillForm(url);

                    // Nach 3 Sekunden verstecke die Info wieder
                    setTimeout(() => {
                        nfcInfoDiv.style.display = 'none';
                    }, 3000);

                } catch (e) {
                    console.error('❌ Fehler beim Parsen NFC-Daten:', e);
                }
            };

            ws.onerror = function(error) {
                console.error('❌ WebSocket Fehler:', error);
            };

            ws.onclose = function() {
                console.log('❌ WebSocket geschlossen, versuche in 3 Sekunden erneut...');
                setTimeout(connectWebSocket, 3000);
            };

        } catch (e) {
            console.error('❌ WebSocket Verbindungsfehler:', e);
            setTimeout(connectWebSocket, 3000);
        }
    }

    /**
     * Verarbeitet die gescannte URL
     * Beispiele: "/ergebnis/1" oder "/ergebnis_eintragen"
     * @param {string} url - Die gescannte URL
     */
    function extractAndFillForm(url) {
        console.log('📝 Extracted URL:', url);

        // Optional: Bei Bedarf könnte hier automatisches Ausfüllen implementiert werden
        // z.B. fetch der Match-Daten für diese ID und automatisches Ausfüllen
    }

    /**
     * Initialisierung beim Laden der Seite
     */
    function init() {
        console.log('🚀 NFC Scanner initialisiert');
        connectWebSocket();

        // Cleanup beim Unload
        window.addEventListener('beforeunload', () => {
            if (ws && ws.readyState === WebSocket.OPEN) {
                ws.close();
            }
        });
    }

    // Starte beim DOM Ready
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
