import paramiko
from .base_session import BaseSession

class SSHSession(BaseSession):
    def __init__(self, host, user, password='', *, port=22, key_path='', key_passphrase='',
                 allow_agent=True, look_for_keys=True, keepalive=30):
        self.host = host
        self.port = int(port)
        self.user = user
        self.password = password or ''
        self.key_path = key_path or ''
        self.key_passphrase = key_passphrase or ''
        self.allow_agent = bool(allow_agent)
        self.look_for_keys = bool(look_for_keys)
        self.keepalive = int(keepalive) if keepalive is not None else 0
        self.cols = 80
        self.rows = 24
        self.client = None
        self.channel = None

    def connect(self):
        self.client = paramiko.SSHClient()
        self.client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        self.client.connect(
            hostname=self.host,
            port=self.port,
            username=self.user,
            password=self.password if self.password else None,
            key_filename=self.key_path if self.key_path else None,
            passphrase=self.key_passphrase if self.key_passphrase else None,
            allow_agent=self.allow_agent,
            look_for_keys=self.look_for_keys,
        )
        # Request a PTY so interactive programs (htop/vim) work.
        self.channel = self.client.invoke_shell(
            term='xterm-256color',
            width=self.cols,
            height=self.rows,
        )

        if self.keepalive and self.keepalive > 0:
            try:
                transport = self.client.get_transport() if self.client else None
                if transport:
                    transport.set_keepalive(self.keepalive)
            except Exception:
                pass

    def resize(self, cols: int, rows: int):
        self.cols = int(cols)
        self.rows = int(rows)
        try:
            if self.channel:
                self.channel.resize_pty(width=self.cols, height=self.rows)
        except Exception:
            pass

    def disconnect(self):
        try:
            if self.channel:
                try:
                    self.channel.close()
                except Exception:
                    pass
        finally:
            self.channel = None

        try:
            if self.client:
                try:
                    self.client.close()
                except Exception:
                    pass
        finally:
            self.client = None

    def send(self, data: bytes):
        if not self.channel:
            return
        try:
            # Prefer sending bytes; fallback to decoded string if needed
            self.channel.send(data)
        except TypeError:
            self.channel.send(data.decode(errors='ignore'))

    def receive(self) -> bytes:
        try:
            if not self.channel:
                return b""
            if self.channel.recv_ready():
                return self.channel.recv(4096)
        except Exception:
            return b""
        return b""
