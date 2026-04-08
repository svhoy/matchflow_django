(function () {
	const statusEl = document.getElementById("status");
	const bodyEl = document.getElementById("matches-body");

	function setStatus(text) {
		if (statusEl) {
			statusEl.textContent = text;
		}
	}

	function loadInitialMatches() {
		fetch("/spiele/api/")
			.then((r) => r.json())
			.then((data) => {
				renderMatches(data.spiele, data.error);
				setStatus("✅ Live verbunden");
				connectWebSocket();
			})
			.catch(() => {
				setStatus("❌ Fehler beim Laden der Spiele");
			});
	}

	function formatPlayers(match) {
		if (Array.isArray(match.players) && match.players.length > 0) {
			return match.players
				.map((team) => {
					if (Array.isArray(team)) {
						return team
							.map(
								(p) =>
									`${p?.Firstname || p?.Name || ""} ${p?.Lastname || ""}`.trim() ||
									p?.FullName ||
									"?"
							)
							.join(" / ");
					}
					return (
						`${team?.Firstname || team?.Name || ""} ${team?.Lastname || ""}`.trim() ||
						team?.FullName ||
						"?"
					);
				})
				.join(" vs ");
		}
		if (Array.isArray(match.winners) && match.winners.length > 0) {
			return match.winners
				.map(
					(p) =>
						`${p?.Firstname || p?.Name || ""} ${p?.Lastname || ""}`.trim() ||
						p?.FullName ||
						"?"
				)
				.join(" / ");
		}
		return "-";
	}

	function renderMatches(spiele, error) {
		if (!bodyEl) return;

		if (error) {
			if (spiele && spiele.length > 0) {
				// Fehler ignorieren, wenn Spiele vorhanden sind
			} else {
				bodyEl.innerHTML = `<tr><td colspan="4"><pre style="color:red;">${error}</pre></td></tr>`;
				return;
			}
		}

		if (!spiele || spiele.length === 0) {
			bodyEl.innerHTML =
				"<tr><td colspan=\"4\">Keine Spiele auf dem Feld</td></tr>";
			return;
		}

		bodyEl.innerHTML = spiele
			.map((match) => {
				const court = match.CourtName || "-";
				const discipline = match.discipline_name || "-";
				const players = formatPlayers(match);
				const matchNr = match.MatchNr || match.MatchID || "-";
				return `
					<tr>
						<td>${court}</td>
						<td>${discipline}</td>
						<td>${players}</td>
						<td>${matchNr}</td>
					</tr>
				`;
			})
			.join("");
	}


	function connectWebSocket() {
		const wsScheme = window.location.protocol === "https:" ? "wss" : "ws";
		const wsUrl = `${wsScheme}://${window.location.host}/ws/live-matches/`;
		const socket = new WebSocket(wsUrl);

		socket.onerror = function () {
			setStatus("❌ WebSocket Fehler");
		};

		socket.onopen = function () {
		};

		socket.onmessage = function (e) {
			try {
				const data = JSON.parse(e.data);
				renderMatches(data.spiele, data.error);
			} catch (err) {
				setStatus("⚠️ Fehler beim Parsen der Daten");
			}
		};

		socket.onclose = function () {
			setStatus("⚠️ Verbindung geschlossen");
		};
	}

	// Initial matches laden
	loadInitialMatches();
})();
