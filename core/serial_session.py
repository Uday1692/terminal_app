import serial
from .base_session import BaseSession

class SerialSession(BaseSession):
    def __init__(self, port, baudrate, *, bytesize=8, parity='None', stopbits='1',
                 rtscts=False, dsrdtr=False, xonxoff=False, timeout=0.1, write_timeout=0.0,
                 rts=False, dtr=False):
        self.port = port
        self.baudrate = baudrate
        self.bytesize = bytesize
        self.parity = parity
        self.stopbits = stopbits
        self.rtscts = bool(rtscts)
        self.dsrdtr = bool(dsrdtr)
        self.xonxoff = bool(xonxoff)
        self.timeout = timeout
        self.write_timeout = write_timeout
        self.rts = bool(rts)
        self.dtr = bool(dtr)
        self.ser = None

    def connect(self):
        parity_map = {
            'None': serial.PARITY_NONE,
            'Even': serial.PARITY_EVEN,
            'Odd': serial.PARITY_ODD,
            'Mark': serial.PARITY_MARK,
            'Space': serial.PARITY_SPACE,
        }
        stopbits_map = {
            '1': serial.STOPBITS_ONE,
            '1.5': serial.STOPBITS_ONE_POINT_FIVE,
            '2': serial.STOPBITS_TWO,
        }

        self.ser = serial.Serial(
            port=self.port,
            baudrate=self.baudrate,
            bytesize=self.bytesize,
            parity=parity_map.get(self.parity, serial.PARITY_NONE),
            stopbits=stopbits_map.get(self.stopbits, serial.STOPBITS_ONE),
            xonxoff=self.xonxoff,
            rtscts=self.rtscts,
            dsrdtr=self.dsrdtr,
            timeout=self.timeout,
            write_timeout=self.write_timeout if self.write_timeout and self.write_timeout > 0 else None,
        )

        try:
            self.ser.rts = self.rts
        except Exception:
            pass
        try:
            self.ser.dtr = self.dtr
        except Exception:
            pass

    def disconnect(self):
        if self.ser:
            try:
                self.ser.close()
            except Exception:
                pass
        self.ser = None

    def send(self, data: bytes):
        if not self.ser:
            return
        self.ser.write(data)

    def receive(self) -> bytes:
        try:
            if not self.ser:
                return b""
            return self.ser.read(1024)
        except Exception:
            return b""
