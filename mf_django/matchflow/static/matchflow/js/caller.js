// Globales Tracking für Aufrufe pro Match/Team
const callCounts = {};
let selectedCallType = '2'; // Standardmäßig 2ter Aufruf

/**
 * Lädt die gespeicherten Aufruf-Zähler aus localStorage und zeigt sie an
 */
function loadCountersFromStorage() {
    document.querySelectorAll('.call-counter').forEach(counter => {
        const matchId = counter.getAttribute('data-match-id');
        const team = counter.getAttribute('data-team');
        const storageKey = `callCounts_${matchId}_${team}`;
        
        // Hole Wert aus localStorage
        const savedCount = localStorage.getItem(storageKey);
        if (savedCount !== null) {
            const count = parseInt(savedCount);
            counter.textContent = `${count}x`;
            // Styling anpassen
            counter.classList.remove('first-call', 'final-call');
            if (count >= 3) {
                counter.classList.add('final-call');
            } else if (count > 0) {
                counter.classList.add('first-call');
            }
        }
    });
}

/**
 * Spielt TTS-Audio ab
 * @param {string} text - Der Text, der gesprochen werden soll
 * @param {HTMLElement} statusDiv - Das Status-Element für Feedback
 */
function playTTS(text, statusDiv) {
    statusDiv.textContent = 'Audio wird generiert...';
    statusDiv.className = 'tts-status loading';
    
    const formData = new FormData();
    formData.append('text', text);
    formData.append('csrfmiddlewaretoken', document.querySelector('[name=csrfmiddlewaretoken]').value);
    
    // Verwende CALLER_CONFIG.ttsUrl (wird im HTML definiert)
    fetch(CALLER_CONFIG.ttsUrl, {
        method: 'POST',
        body: formData
    })
    .then(response => {
        if (response.ok) {
            return response.blob();
        } else {
            return response.json().then(data => {
                throw new Error(data.error || 'Fehler bei der TTS-Generierung');
            });
        }
    })
    .then(blob => {
        const audioUrl = URL.createObjectURL(blob);
        const audioElement = document.getElementById('tts-audio');
        audioElement.src = audioUrl;
        audioElement.play();
        statusDiv.textContent = 'Audio wird abgespielt...';
        statusDiv.className = 'tts-status success';
    })
    .catch(error => {
        statusDiv.textContent = 'Fehler: ' + error.message;
        statusDiv.className = 'tts-status error';
    });
}

/**
 * Initialisiert alle Event-Listener nach dem Laden der Seite
 */
function initializeCallerHandlers() {
    // Call-Type Button Handler
    document.querySelectorAll('.call-type-btn').forEach(button => {
        button.addEventListener('click', function() {
            // Entferne active von allen Buttons
            document.querySelectorAll('.call-type-btn').forEach(btn => {
                btn.classList.remove('active');
            });
            // Setze active auf geklickten Button
            this.classList.add('active');
            selectedCallType = this.getAttribute('data-call-type');
        });
    });

    // TTS Play Button Handler
    const ttsPlayBtn = document.getElementById('tts-play-btn');
    if (ttsPlayBtn) {
        ttsPlayBtn.addEventListener('click', function() {
            const text = document.getElementById('tts-text').value.trim();
            const statusDiv = document.getElementById('tts-status');
            
            if (!text) {
                statusDiv.textContent = 'Fehler: Text ist leer';
                statusDiv.className = 'tts-status error';
                return;
            }
            
            playTTS(text, statusDiv);
        });
    }
    
    // Team-Button Handler mit Aufrufe-Tracking
    document.querySelectorAll('.team-btn').forEach(button => {
        button.addEventListener('click', function() {
            const matchId = this.getAttribute('data-match-id');
            const team = this.getAttribute('data-team');
            const court = this.getAttribute('data-court');
            const discipline = this.getAttribute('data-discipline');
            const teamName = this.getAttribute('data-team-name');
            
            // Bestimme den Aufruf-Text basierend auf gewähltem Typ
            let callText = '';
            if (selectedCallType === '2') {
                callText = '2ter Aufruf';
            } else if (selectedCallType === '3') {
                callText = 'dritter und letzter Aufruf';
            }
            
            // Update Counter-Anzeige
            const counterDiv = document.querySelector(`.call-counter[data-match-id="${matchId}"][data-team="${team}"]`);
            if (counterDiv) {
                const currentCount = parseInt(counterDiv.textContent) || 0;
                const newCount = currentCount + 1;
                counterDiv.textContent = `${newCount}x`;
                counterDiv.className = selectedCallType === '3' ? 'call-counter final-call' : 'call-counter first-call';
                
                // Speichere in localStorage
                const storageKey = `callCounts_${matchId}_${team}`;
                localStorage.setItem(storageKey, newCount);
            }
            
            // Generiere Text für TTS
            const text = `${callText} im ${discipline} auf Feld ${court} für ${teamName}`;
            document.getElementById('tts-text').value = text;
            
            // Trigger TTS-Play
            const statusDiv = document.getElementById('tts-status');
            playTTS(text, statusDiv);
        });
    });
    
    // Reset-Button Handler
    document.querySelectorAll('.reset-btn').forEach(button => {
        button.addEventListener('click', function() {
            const matchId = this.getAttribute('data-match-id');
            
            // Reset beide Teams
            document.querySelectorAll(`.call-counter[data-match-id="${matchId}"]`).forEach(counter => {
                const team = counter.getAttribute('data-team');
                
                // Reset DOM
                counter.textContent = '-';
                counter.className = 'call-counter';
                
                // Lösche aus localStorage
                const storageKey = `callCounts_${matchId}_${team}`;
                localStorage.removeItem(storageKey);
            });
        });
    });
}

// Starte alles beim Laden der Seite
document.addEventListener('DOMContentLoaded', () => {
    loadCountersFromStorage();
    initializeCallerHandlers();
});
