// WebSocket für NFC-Scans
const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
const wsUrl = `${protocol}//${window.location.host}/ws/nfc-scans/`;

let ws = null;
let reconnectAttempts = 0;
const maxReconnectAttempts = 5;

/**
 * Extrahiert nur den Pfad aus einer URL
 * @param {string} urlString - Die zu parsende URL
 * @returns {string} Der extrahierte Pfad
 */
function getPathFromUrl(urlString) {
    try {
        // Wenn es eine volle URL ist (http://...), extrahiere nur den Pfad
        if (urlString.startsWith('http://') || urlString.startsWith('https://')) {
            const url = new URL(urlString);
            return url.pathname;
        }
        // Wenn es bereits ein Pfad ist, gib ihn zurück
        return urlString;
    } catch (e) {
        console.error('❌ Fehler beim Parsen der URL:', e);
        return urlString;
    }
}

/**
 * Stellt eine WebSocket-Verbindung zum NFC-Scanner her
 */
function connectWebSocket() {
    console.log('🔌 Verbinde zu WebSocket:', wsUrl);
    
    ws = new WebSocket(wsUrl);
    
    ws.onopen = function() {
        console.log('✅ WebSocket verbunden');
        document.getElementById('waiting-status').style.display = 'block';
        document.getElementById('error-status').style.display = 'none';
        reconnectAttempts = 0;
    };
    
    ws.onmessage = function(event) {
        console.log('📨 NFC-Daten empfangen:', event.data);
        
        try {
            const data = JSON.parse(event.data);
            let url = data.url;
            
            if (url) {
                // Extrahiere den Pfad aus der URL
                url = getPathFromUrl(url);
                
                console.log('🔗 Navigiere zu:', url);
                
                // Zeige die erkannte URL kurz an
                document.getElementById('waiting-status').style.display = 'none';
                document.getElementById('nfc-scanned-info').style.display = 'block';
                document.getElementById('nfc-url-display').textContent = url;
                
                // Warte 1.5 Sekunden dann navigiere
                setTimeout(() => {
                    window.location.href = url;
                }, 1500);
            }
        } catch (e) {
            console.error('❌ Fehler beim Parsen der NFC-Daten:', e);
        }
    };
    
    ws.onerror = function(error) {
        console.error('❌ WebSocket Fehler:', error);
    };
    
    ws.onclose = function() {
        console.log('❌ WebSocket getrennt');
        
        // Versuche neu zu verbinden
        if (reconnectAttempts < maxReconnectAttempts) {
            reconnectAttempts++;
            console.log(`🔄 Versuche Neuverbindung... (${reconnectAttempts}/${maxReconnectAttempts})`);
            document.getElementById('waiting-status').innerHTML = `
                <div style="font-size: 48px; margin-bottom: 20px;">📱</div>
                <h2 style="color: #666; margin: 20px 0;">Verbindung wird wiederhergestellt...</h2>
                <p style="color: #999; font-size: 14px;">Versuch ${reconnectAttempts} von ${maxReconnectAttempts}</p>
            `;
            setTimeout(connectWebSocket, 2000);
        } else {
            // Fehler nach zu vielen Versuchen
            console.error('❌ Zu viele Verbindungsfehlschläge');
            document.getElementById('waiting-status').style.display = 'none';
            document.getElementById('error-status').style.display = 'block';
            document.getElementById('error-message').textContent = 
                `Konnte nicht zu WebSocket verbinden. Stelle sicher, dass der Django-Server mit Daphne läuft (nicht python manage.py runserver).`;
        }
    };
}

// Starte WebSocket-Verbindung beim Laden
document.addEventListener('DOMContentLoaded', () => {
    connectWebSocket();
});
