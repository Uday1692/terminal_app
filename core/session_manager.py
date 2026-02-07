class SessionManager:
    def __init__(self):
        self.session = None
        self._lock = None
        try:
            import threading
            self._lock = threading.RLock()
        except Exception:
            self._lock = None

    def resize(self, cols: int, rows: int):
        if self._lock:
            with self._lock:
                s = self.session
        else:
            s = self.session

        if not s:
            return

        # Optional API: sessions may implement resize(cols, rows)
        try:
            fn = getattr(s, 'resize', None)
            if callable(fn):
                fn(cols, rows)
        except Exception:
            pass

    def set_session(self, session):
        if self._lock:
            with self._lock:
                if self.session:
                    self.session.disconnect()
                self.session = session
                self.session.connect()
        else:
            if self.session:
                self.session.disconnect()
            self.session = session
            self.session.connect()

    def send(self, data):
        if self._lock:
            with self._lock:
                if self.session:
                    self.session.send(data)
        else:
            if self.session:
                self.session.send(data)

    def receive(self):
        if self._lock:
            with self._lock:
                if self.session:
                    try:
                        return self.session.receive()
                    except Exception:
                        return b""
                return b""
        else:
            if self.session:
                try:
                    return self.session.receive()
                except Exception:
                    return b""
            return b""
