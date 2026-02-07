from .base_session import BaseSession
import queue

class LocalSession(BaseSession):
    """A simple in-memory echo session for testing UI send/receive."""
    def __init__(self):
        self._in = queue.Queue()
        self._out = queue.Queue()
        self.running = False
        self._buffer = bytearray()

    def connect(self):
        self.running = True

    def disconnect(self):
        self.running = False
        # clear queues
        with self._in.mutex:
            self._in.queue.clear()
        with self._out.mutex:
            self._out.queue.clear()

    def send(self, data: bytes):
        if not self.running:
            return
        # Buffer input and only produce a remote response when a newline is received.
        try:
            self._buffer.extend(data)
            # check for newline (\n) to flush lines
            while True:
                if b"\n" in self._buffer:
                    idx = self._buffer.index(b"\n")
                    line = bytes(self._buffer[:idx])
                    # remove processed part including newline
                    del self._buffer[:idx+1]
                    try:
                        text = line.decode(errors='replace')
                    except Exception:
                        text = str(line)
                    resp_text = f"REMOTE: {text}\n"
                    self._in.put(resp_text.encode())
                else:
                    break
        except Exception:
            # on any error, ignore and keep buffer intact
            return

    def receive(self) -> bytes:
        if not self.running:
            return b""
        try:
            chunks = []
            while True:
                part = self._in.get_nowait()
                chunks.append(part)
        except Exception:
            pass
        if chunks:
            return b"".join(chunks)
        return b""
