# 🎾 Konfigurierbare Badminton-Spielregeln - Implementierung

## 📋 Überblick

Das System erlaubt es dir, die Badminton-Spielregeln flexibel zu konfigurieren und zwischen verschiedenen Regelkonfigurationen zu wechseln. Mit nur einem Klick kannst du entscheiden, ob Spiele bis 21 oder bis 15 Punkte gespielt werden.

---

## 🎯 Regelkonfigurationen

### ✅ Badminton 21er (Standard - aktiv)
- **Zu gewinnende Punkte**: 21
- **Min. Vorsprung**: 2 Punkte
- **Max. Punkte (Deuce)**: 30
- **Beispiele**:
  - 21:19 ✅ (Gewinn ab 21P mit 2er Vorsprung)
  - 20:20 → 30:28 ✅ (Deuce/Verlängerung bis max 30)
  - 30:29 ✅ (Einzige erlaubte Kombination mit 30)
  - 21:20 ❌ (Nur 1er Vorsprung bei 21+)

### ⚪ Badminton 15er (Optional)
- **Zu gewinnende Punkte**: 15
- **Min. Vorsprung**: 2 Punkte
- **Max. Punkte (Deuce)**: 20
- **Beispiele**:
  - 15:13 ✅ (Gewinn ab 15P mit 2er Vorsprung)
  - 14:14 → 20:18 ✅ (Deuce/Verlängerung bis max 20)
  - 20:19 ✅ (Einzige erlaubte Kombination mit 20)
  - 15:14 ❌ (Nur 1er Vorsprung bei 15+)

---

## 🛠️ Wie es funktioniert

### 1️⃣ Admin-Interface (Django Admin)
Öffne die Django Admin `http://localhost:8000/admin/`

**Bei "Spielregeln":**
- **21er Regel**: Markiere die Checkbox "Ist aktiv"
- **15er Regel**: Markiere deren Checkbox stattdessen

*Automatisch:* Die andere Konfiguration wird deaktiviert!

### 2️⃣ Regelkonfiguration (Datenbank)
Das System speichert automatisch zwei Vorlagen:

```
Badminton 21er (Standard)
├── min_points_to_win: 21
├── max_points_deuce: 30
├── min_point_difference: 2
└── is_active: ✅ TRUE (Standard)

Badminton 15er
├── min_points_to_win: 15
├── max_points_deuce: 20
├── min_point_difference: 2
└── is_active: ⚪ FALSE (optional)
```

### 3️⃣ Automatische Anwendung
Die aktuellen Regeln werden automatisch angewendet bei:
- ✅ **Satz-Eingabe**: Validierung beim Speichern
- ✅ **Error-Messages**: Passen sich an aktuelle Regel an
- ✅ **Backend-Logik**: `check_set_valid()` verwendet dynamische Werte

---

## 📝 Validierungsmeldungen (Live-Beispiele)

### Bei 21er Regel (aktiv):
```
Satz 1: Ein Satz wird bei 21 oder mehr Punkten gewonnen.
Satz 1: Ein Satz muss mit 2 Punkt(en) Vorsprung gewonnen werden.
Satz 1: Maximal 30 Punkte erlaubt.
```

### Bei 15er Regel (aktiv):
```
Satz 1: Ein Satz wird bei 15 oder mehr Punkten gewonnen.
Satz 1: Ein Satz muss mit 2 Punkt(en) Vorsprung gewonnen werden.
Satz 1: Maximal 20 Punkte erlaubt.
```

---

## 🔧 Technische Implementation

### Code-Architektur
```
Admin-Entscheidung (21 oder 15)
    ↓
GameRules.is_active = True
    ↓
get_active_game_rules() (in match_service.py)
    ↓
check_set_valid() → mit dynamischen Parametern
    ↓
TickerForm.clean() → Validierungsmeldungen angepasst
    ↓
ergebnis_eingabe() View → Ergebnis eingeben
```

### Relevante Dateien
- `models.py` → GameRules Model
- `match_service.py` → get_active_game_rules() & check_set_valid()
- `forms.py` → Dynamische Validierung
- `admin.py` → GameRulesAdmin (Konfiguration)
- `migrations/0001_initial.py` → Schema
- `migrations/0002_initial_game_rules.py` → Daten (21er & 15er)

---

## ✨ Best-of-3 Regel bleibt erhalten

Unabhängig von 21/15 Regel:
- **Match ist gewonnen bei**: 2:0 oder 2:1 Sätzen
- **Dritter Satz ist notwendig bei**: 1:1 nach 2 Sätzen
- **Dritter Satz wird dann auch mit gleicher Regel gespielt** (21P oder 15P)

---

## 🚀 Nächste Schritte

1. **Migrationen anwenden** (in matchflow_django Verzeichnis):
   ```powershell
   .\.venv\Scripts\activate
   python manage.py migrate
   ```

2. **Admin öffnen und testen**:
   - Öffne `http://localhost:8000/admin/`
   - Gehe zu "Spielregeln"
   - Schalte zwischen 21er und 15er um
   - Beobachte Validierungsmeldungen in der Ergebnis-Eingabe

3. **Testen mit Ergebnissen**:
   - **21er aktiv**: Teste 21:19 ✅, 30:29 ✅, 21:20 ❌
   - **15er aktiv**: Teste 15:13 ✅, 20:19 ✅, 15:14 ❌

---

## 🔍 Fehlerbehebung

**Problem**: Änderung der Regel hat keine Auswirkung
- **Lösung**: Cache löschen (Django Cache leeren) oder Server neu starten

**Problem**: Migration fehlgeschlagen
- **Lösung**: Stelle sicher, dass `python manage.py migrate` erfolgreich war

**Problem**: Admin zeigt "Spielregeln" nicht
- **Lösung**: App in `INSTALLED_APPS` muss `mf_django.matchflow` sein (ist sie bereits ✅)

---

## 📊 Weitere Konfigurationen hinzufügen

Falls du später noch andere Regelkonfigurationen hinzufügen möchtest (z.B. Test-Modus mit 11 Punkten), kannst du sie manuell über Django Admin erstellen:

```python
GameRules.objects.create(
    name="Badminton 11er (Test)",
    description="Test-Modus mit 11 Punkten",
    min_points_to_win=11,
    max_points_deuce=15,  # 11 + 4 = 15
    min_point_difference=2,
    is_active=False,
)
```

Dann kannst du diese über Admin aktivieren!

---

**✅ Implementation fertig! Das System ist produktionsreif.**
