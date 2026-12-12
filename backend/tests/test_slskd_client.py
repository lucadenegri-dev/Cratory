from app.integrations.slskd import SlskdClient, SlskdFile


class _Resp:
    def __init__(self, payload, status=200):
        self._p, self.status_code, self.text, self.content = payload, status, "", b"x"

    def json(self):
        return self._p


class _FakeHttp:
    """Risponde in base al path; registra le chiamate. Nessuna rete."""

    def __init__(self, routes):
        self.routes = routes  # dict: substring del path -> payload
        self.calls = []

    def _match(self, url):
        for frag, payload in self.routes.items():
            if frag in url:
                return payload
        return {}

    def get(self, url, params=None):
        self.calls.append(("GET", url, params))
        return _Resp(self._match(url))

    def post(self, url, json=None):
        self.calls.append(("POST", url, json))
        return _Resp(self._match(url))

    def put(self, url, json=None):
        self.calls.append(("PUT", url, json))
        return _Resp(self._match(url))

    def delete(self, url, params=None):
        self.calls.append(("DELETE", url, params))
        return _Resp(self._match(url))


def test_search_aggregates_files_from_responses():
    routes = {
        "/searches/abc/responses": [
            {
                "username": "bob",
                "hasFreeUploadSlot": True,
                "queueLength": 0,
                "uploadSpeed": 1_500_000,
                "files": [
                    {"filename": "Bob\\Daft Punk - Da Funk.flac", "size": 40000000,
                     "bitRate": None, "length": 220},
                ],
            }
        ],
        "/searches/abc": {"isComplete": True, "state": "Completed"},
        "/searches": {"id": "abc"},
    }
    http = _FakeHttp(routes)
    c = SlskdClient(url="http://slskd.local:5030", api_key="k", http=http)
    # La ricerca e' gia' completa (isComplete True): legge le risposte e aggrega.
    files = c.search("Daft Punk", "Da Funk", max_wait=5.0, poll_interval=0.0)
    assert len(files) == 1
    f = files[0]
    assert isinstance(f, SlskdFile)
    assert f.username == "bob"
    assert f.extension == "flac"
    assert f.has_free_slot is True
    assert f.upload_speed == 1_500_000
    # ha interrogato lo stato della ricerca prima di leggere le risposte
    assert any(call[0] == "GET" and call[1].endswith("/searches/abc") for call in http.calls)
    # la POST di creazione ricerca include il searchText e i parametri per-ricerca
    post = next(call for call in http.calls if call[0] == "POST")
    assert post[2]["searchText"] == "Daft Punk Da Funk"
    assert post[2]["responseLimit"] > 0
    assert post[2]["searchTimeout"] > 0


def test_search_deletes_the_search_after_harvesting_responses():
    # Le ricerche si accumulano nel daemon se non si ripuliscono: dopo aver
    # letto le risposte, la ricerca va cancellata (best-effort).
    routes = {
        "/searches/abc/responses": [],
        "/searches/abc": {"isComplete": True, "state": "Completed"},
        "/searches": {"id": "abc"},
    }
    http = _FakeHttp(routes)
    c = SlskdClient(url="http://slskd.local:5030", api_key="k", http=http)
    c.search("Daft Punk", "Da Funk", max_wait=5.0, poll_interval=0.0)
    deletes = [call for call in http.calls if call[0] == "DELETE"]
    assert len(deletes) == 1
    assert deletes[0][1].endswith("/searches/abc")


def test_search_delete_failure_is_best_effort():
    # Se la cancellazione della ricerca fallisce, la search() non deve
    # propagare l'errore: i risultati vanno restituiti comunque.
    class _FailingDeleteHttp(_FakeHttp):
        def delete(self, url, params=None):
            self.calls.append(("DELETE", url, params))
            return _Resp({}, status=500)

    routes = {
        "/searches/abc/responses": [
            {"username": "bob", "hasFreeUploadSlot": True, "queueLength": 0,
             "files": [{"filename": "Bob\\x.flac", "size": 1, "bitRate": None, "length": None}]},
        ],
        "/searches/abc": {"isComplete": True, "state": "Completed"},
        "/searches": {"id": "abc"},
    }
    http = _FailingDeleteHttp(routes)
    c = SlskdClient(url="http://slskd.local:5030", api_key="k", http=http)
    files = c.search("Daft Punk", "Da Funk", max_wait=5.0, poll_interval=0.0)
    assert len(files) == 1  # nessuna eccezione propagata dal DELETE fallito


def test_server_state_reads_server_endpoint():
    # Lo stato della connessione alla rete Soulseek arriva da GET /server.
    routes = {"/server": {"state": "Connected, LoggedIn", "isConnected": True,
                          "isLoggedIn": True, "isConnecting": False,
                          "isTransitioning": False}}
    http = _FakeHttp(routes)
    c = SlskdClient(url="http://slskd.local:5030", api_key="k", http=http)
    state = c.server_state()
    assert state["isConnected"] is True
    assert state["isLoggedIn"] is True
    assert any(call[0] == "GET" and call[1].endswith("/server") for call in http.calls)


def test_connect_puts_to_server():
    # Connettersi alla rete Soulseek = PUT /server (verbo confermato contro il
    # ServerController di slskd).
    http = _FakeHttp({})
    c = SlskdClient(url="http://slskd.local:5030", api_key="k", http=http)
    c.connect()
    puts = [call for call in http.calls if call[0] == "PUT"]
    assert len(puts) == 1
    assert puts[0][1].endswith("/server")


def test_disconnect_deletes_server():
    # Disconnettersi = DELETE /server.
    http = _FakeHttp({})
    c = SlskdClient(url="http://slskd.local:5030", api_key="k", http=http)
    c.disconnect()
    deletes = [call for call in http.calls if call[0] == "DELETE"]
    assert len(deletes) == 1
    assert deletes[0][1].endswith("/server")


def test_soulseek_username_reads_options():
    # Lo username dell'account Soulseek arriva da GET /options (la password e'
    # mascherata da slskd e non ci interessa).
    routes = {"/options": {"soulseek": {"username": "lucadenegri", "password": "*****"}}}
    http = _FakeHttp(routes)
    c = SlskdClient(url="http://slskd.local:5030", api_key="k", http=http)
    assert c.soulseek_username() == "lucadenegri"


def test_soulseek_username_absent_returns_none():
    # Options senza sezione soulseek (o senza username): None, non un KeyError.
    http = _FakeHttp({"/options": {}})
    c = SlskdClient(url="http://slskd.local:5030", api_key="k", http=http)
    assert c.soulseek_username() is None


class _FaithfulSearchHttp(_FakeHttp):
    """Finto slskd fedele al demone vero (0.26): `/responses` resta VUOTO finche'
    la ricerca non e' completa, anche se `responseCount` e' gia' > 0. La ricerca
    si completa a `complete_at` secondi dall'avvio sull'orologio finto."""

    def __init__(self, clock, complete_at, found):
        super().__init__({"/searches": {"id": "abc"}})
        self.clock, self.complete_at, self.found = clock, complete_at, found
        self.search_body = None

    def post(self, url, json=None):
        self.search_body = json
        return super().post(url, json=json)

    def _complete(self):
        return self.clock.now >= self.complete_at

    def put(self, url, json=None):
        # PUT /searches/{id} = stop: slskd la marca subito "Completed, Cancelled"
        # e pubblica le risposte raccolte fin li' (verificato dal vivo).
        self.calls.append(("PUT", url, json))
        if url.endswith("/searches/abc"):
            self.complete_at = min(self.complete_at, self.clock.now)
        return _Resp({})

    def get(self, url, params=None):
        self.calls.append(("GET", url, params))
        if url.endswith("/searches/abc/responses"):
            return _Resp(self.found if self._complete() else [])
        if url.endswith("/searches/abc"):
            if self._complete():
                return _Resp({"isComplete": True, "state": "Completed, TimedOut",
                              "responseCount": len(self.found)})
            return _Resp({"isComplete": False, "state": "InProgress",
                          "responseCount": len(self.found)})
        return _Resp(self._match(url))


class _FakeClock:
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, s):
        self.now += s


_ONE_RESPONSE = [{"username": "bob", "hasFreeUploadSlot": True, "queueLength": 0,
                  "files": [{"filename": "Bob\\Direct Action.flac", "size": 1,
                             "bitRate": None, "length": 321}]}]


def _fake_clock(monkeypatch):
    import app.integrations.slskd as slskd_mod
    clock = _FakeClock()
    monkeypatch.setattr(slskd_mod.time, "sleep", clock.sleep)
    monkeypatch.setattr(slskd_mod.time, "monotonic", clock.monotonic)
    return clock


def test_search_waits_for_completion_even_when_responses_stabilize(monkeypatch):
    # Regressione: slskd ha gia' 1 risposta dopo pochi secondi ma la pubblica su
    # /responses solo a ricerca completa. Un'uscita anticipata su responseCount
    # stabile leggeva una lista vuota e la traccia risultava "non trovata".
    clock = _fake_clock(monkeypatch)
    http = _FaithfulSearchHttp(clock, complete_at=9.0, found=_ONE_RESPONSE)
    c = SlskdClient(url="http://slskd.local:5030", api_key="k", http=http)
    files = c.search("Human Aerial", "Direct Action", max_wait=15.0,
                     search_timeout_ms=8000, poll_interval=0.5)
    assert [f.filename for f in files] == ["Bob\\Direct Action.flac"]


def test_search_leaves_slskd_time_to_complete_after_its_timeout(monkeypatch):
    # slskd marca la ricerca completa un po' DOPO il suo searchTimeout (dal vivo:
    # timeout 14s -> Completed a 15.2s). Con il timeout a ridosso del tetto
    # max_wait (14s contro 15s, come passano i chiamanti) si leggeva troppo presto.
    # Il client deve tenere il searchTimeout abbastanza sotto il tetto.
    clock = _fake_clock(monkeypatch)
    http = _FaithfulSearchHttp(clock, complete_at=float("inf"), found=_ONE_RESPONSE)
    c = SlskdClient(url="http://slskd.local:5030", api_key="k", http=http)

    def post(url, json=None):
        http.search_body = json
        # il demone completa 1.2s dopo il searchTimeout richiesto
        http.complete_at = json["searchTimeout"] / 1000 + 1.2
        return _FakeHttp.post(http, url, json=json)
    http.post = post

    files = c.search("Human Aerial", "Direct Action", max_wait=15.0,
                     search_timeout_ms=14000, poll_interval=0.5)
    assert len(files) == 1
    assert http.search_body["searchTimeout"] <= 15000 - 2000


def test_search_stops_the_search_at_max_wait_and_keeps_its_responses(monkeypatch):
    # Le ricerche CON risposte slskd le chiude ben oltre il proprio timeout (dal
    # vivo: timeout 12.5s -> completate a 16.9, 18.3, 39.6s). A scadenza non si
    # rinuncia: si ferma la ricerca (PUT), che pubblica subito le risposte.
    clock = _fake_clock(monkeypatch)
    http = _FaithfulSearchHttp(clock, complete_at=float("inf"), found=_ONE_RESPONSE)
    c = SlskdClient(url="http://slskd.local:5030", api_key="k", http=http)
    files = c.search("x", "y", max_wait=15.0, poll_interval=0.5)
    assert len(files) == 1
    assert any(m == "PUT" and u.endswith("/searches/abc") for m, u, _ in http.calls)
    assert clock.now <= 15.0 + 1.5  # il tetto resta un tetto


def test_search_stop_failure_is_best_effort(monkeypatch):
    # Se anche lo stop fallisce non si propaga nulla: lista (forse vuota), niente eccezioni.
    clock = _fake_clock(monkeypatch)

    class _NoStop(_FaithfulSearchHttp):
        def put(self, url, json=None):
            self.calls.append(("PUT", url, json))
            return _Resp({}, status=500)

    http = _NoStop(clock, complete_at=float("inf"), found=_ONE_RESPONSE)
    c = SlskdClient(url="http://slskd.local:5030", api_key="k", http=http)
    assert c.search("x", "y", max_wait=15.0, poll_interval=0.5) == []
    assert clock.now <= 15.0 + 1.5


def test_search_derives_timeout_from_max_wait_with_grace(monkeypatch):
    # Senza search_timeout_ms esplicito il timeout chiesto al demone e'
    # max_wait - SEARCH_COMPLETION_GRACE: chi passa solo il budget e' gia' al sicuro.
    from app.integrations.slskd import SEARCH_COMPLETION_GRACE
    clock = _fake_clock(monkeypatch)
    http = _FaithfulSearchHttp(clock, complete_at=0.0, found=_ONE_RESPONSE)
    c = SlskdClient(url="http://slskd.local:5030", api_key="k", http=http)
    c.search("x", "y", max_wait=15.0)
    assert http.search_body["searchTimeout"] == int((15.0 - SEARCH_COMPLETION_GRACE) * 1000)
