import json
import datetime
import re
from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot, QUrl
from PyQt6.QtGui import QKeySequence, QGuiApplication
from PyQt6.QtWidgets import QWidget, QVBoxLayout

try:
    from PyQt6.QtWebEngineWidgets import QWebEngineView
    from PyQt6.QtWebChannel import QWebChannel
except Exception as e:  # pragma: no cover
    QWebEngineView = None
    QWebChannel = None


class _Bridge(QObject):
    dataFromJs = pyqtSignal(str)
    resizedFromJs = pyqtSignal(int, int)

    @pyqtSlot(str)
    def sendToPython(self, data: str):
        self.dataFromJs.emit(data)

    @pyqtSlot(int, int)
    def resizeToPython(self, cols: int, rows: int):
        self.resizedFromJs.emit(int(cols), int(rows))

    @pyqtSlot(result=str)
    def clipboardText(self) -> str:
        try:
            cb = QGuiApplication.clipboard()
            return cb.text() or ""
        except Exception:
            return ""

    @pyqtSlot(str)
    def setClipboardText(self, text: str):
        try:
            cb = QGuiApplication.clipboard()
            cb.setText(text or "")
        except Exception:
            pass


class XTermWidget(QWidget):
    """Terminal emulator widget using xterm.js embedded in Qt WebEngine.

    This is significantly closer to PuTTY behavior than QTextEdit+ANSI parsing.
    """

    data_entered = pyqtSignal(bytes)
    terminal_resized = pyqtSignal(int, int)  # cols, rows

    def __init__(self):
        super().__init__()

        if QWebEngineView is None or QWebChannel is None:
            raise RuntimeError(
                "PyQt6-WebEngine is required for XTermWidget. "
                "Install PyQt6-WebEngine and restart the app."
            )

        self.local_echo = False
        self.line_ending = "CR"  # CR, LF, CRLF
        self.ansi_enabled = True

        self._logger = None
        self._logger_path = None
        self._log_mode = 'raw'
        self._logger_rx = None
        self._logger_tx = None
        self._backspace_mode = 'BS'

        self._ansi_re = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")

        self._view = QWebEngineView(self)
        self._bridge = _Bridge()

        self._channel = QWebChannel(self._view.page())
        self._channel.registerObject("bridge", self._bridge)
        self._view.page().setWebChannel(self._channel)

        self._bridge.dataFromJs.connect(self._on_js_data)
        self._bridge.resizedFromJs.connect(self.terminal_resized)

        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._view)
        self.setLayout(layout)

        self._loaded = False
        self._pending_writes: list[str] = []

        self._view.loadFinished.connect(self._on_load_finished)
        self._view.setHtml(self._html(), QUrl("about:blank"))

    def _html(self) -> str:
        # Uses CDN for xterm.js and fit addon.
        # If you need offline support, we can vendor these assets locally.
        return """<!doctype html>
<html>
<head>
  <meta charset='utf-8'>
  <meta name='viewport' content='width=device-width, initial-scale=1'>
  <link rel='stylesheet' href='https://unpkg.com/xterm/css/xterm.css'>
  <style>
    html, body { height: 100%; width: 100%; margin: 0; background: #000; }
    #terminal { height: 100%; width: 100%; }
  </style>
</head>
<body>
  <div id='terminal'></div>

  <script src='qrc:///qtwebchannel/qwebchannel.js'></script>
  <script src='https://unpkg.com/xterm/lib/xterm.js'></script>
  <script src='https://unpkg.com/xterm-addon-fit/lib/xterm-addon-fit.js'></script>

  <script>
    let bridge = null;
    let puttyOpts = {
      copyOnSelect: true,
      rightClickPaste: true,
      showScrollbar: true,
      drawBoldTextInBrightColors: true,
      backspaceMode: 'BS',
    };
    const term = new Terminal({
      convertEol: true,
      cursorBlink: false,
      fontFamily: 'Courier New, monospace',
      fontSize: 10,
      cursorStyle: 'block',
      theme: { background: '#000000', foreground: '#c0c0c0', cursor: '#ffffff', cursorAccent: '#000000' },
      drawBoldTextInBrightColors: true,
    });

    const fitAddon = new FitAddon.FitAddon();
    term.loadAddon(fitAddon);
    term.open(document.getElementById('terminal'));
    fitAddon.fit();

    function notifyResize() {
      try {
        const dims = fitAddon.proposeDimensions();
        if (dims && dims.cols && dims.rows) {
          term.resize(dims.cols, dims.rows);
          if (bridge) bridge.resizeToPython(dims.cols, dims.rows);
        }
      } catch (e) {}
    }

    window.addEventListener('resize', () => {
      fitAddon.fit();
      notifyResize();
    });

    new QWebChannel(qt.webChannelTransport, function(channel) {
      bridge = channel.objects.bridge;

      term.onData(function(data) {
        if (bridge) bridge.sendToPython(data);
      });

      // Initial resize notify
      notifyResize();

      // Copy on select (PuTTY-like)
      try {
        term.onSelectionChange(() => {
          if (!puttyOpts.copyOnSelect) return;
          const sel = term.getSelection();
          if (sel && bridge) bridge.setClipboardText(sel);
        });
      } catch (e) {}

      // Apply initial scrollbar visibility
      try {
        const vp = document.querySelector('.xterm-viewport');
        if (vp) vp.style.overflowY = puttyOpts.showScrollbar ? 'auto' : 'hidden';
      } catch (e) {}
    });

    // Expose a method for Python
    window.termWrite = function(data) {
      term.write(data);
    }

    window.termSetOptions = function(opts) {
      try {
        if (opts && opts.fontFamily) term.options.fontFamily = opts.fontFamily;
        if (opts && opts.fontSize) term.options.fontSize = opts.fontSize;
        if (opts && typeof opts.cursorBlink === 'boolean') term.options.cursorBlink = opts.cursorBlink;
        if (opts && opts.cursorStyle) term.options.cursorStyle = opts.cursorStyle;
        if (opts && typeof opts.drawBoldTextInBrightColors === 'boolean') term.options.drawBoldTextInBrightColors = opts.drawBoldTextInBrightColors;

        if (opts && opts.scrollback) term.options.scrollback = opts.scrollback;
        if (opts && opts.backspaceMode) puttyOpts.backspaceMode = opts.backspaceMode;

        if (opts && typeof opts.copyOnSelect === 'boolean') puttyOpts.copyOnSelect = opts.copyOnSelect;
        if (opts && typeof opts.rightClickPaste === 'boolean') puttyOpts.rightClickPaste = opts.rightClickPaste;
        if (opts && typeof opts.showScrollbar === 'boolean') {
          puttyOpts.showScrollbar = opts.showScrollbar;
          try {
            const vp = document.querySelector('.xterm-viewport');
            if (vp) vp.style.overflowY = puttyOpts.showScrollbar ? 'auto' : 'hidden';
          } catch (e) {}
        }
        if (opts && (opts.foreground || opts.background || opts.cursor)) {
          const th = Object.assign({}, term.options.theme || {});
          if (opts.foreground) th.foreground = opts.foreground;
          if (opts.background) th.background = opts.background;
          if (opts.cursor) th.cursor = opts.cursor;
          term.options.theme = th;
        }

        if (opts && opts.palette && Array.isArray(opts.palette) && opts.palette.length === 16) {
          const th = Object.assign({}, term.options.theme || {});
          const p = opts.palette;
          th.black = p[0];
          th.red = p[1];
          th.green = p[2];
          th.yellow = p[3];
          th.blue = p[4];
          th.magenta = p[5];
          th.cyan = p[6];
          th.white = p[7];
          th.brightBlack = p[8];
          th.brightRed = p[9];
          th.brightGreen = p[10];
          th.brightYellow = p[11];
          th.brightBlue = p[12];
          th.brightMagenta = p[13];
          th.brightCyan = p[14];
          th.brightWhite = p[15];
          term.options.theme = th;
        }
        fitAddon.fit();
        notifyResize();
      } catch (e) {}
    }

    window.term = term;
    window.fitAddon = fitAddon;

    // Force backspace mode like PuTTY (BS or DEL)
    try {
      document.addEventListener('keydown', (ev) => {
        if (!bridge) return;
        if (ev.key !== 'Backspace') return;
        const mode = (puttyOpts.backspaceMode || 'BS').toUpperCase();
        const ch = (mode === 'DEL') ? String.fromCharCode(127) : String.fromCharCode(8);
        bridge.sendToPython(ch);
        ev.preventDefault();
      }, true);
    } catch (e) {}
  </script>
</body>
</html>"""

    def _on_load_finished(self, ok: bool):
        self._loaded = bool(ok)
        if self._loaded and self._pending_writes:
            for s in self._pending_writes:
                self._write_str(s)
            self._pending_writes.clear()

    def _strip_ansi(self, s: str) -> str:
        try:
            return self._ansi_re.sub('', s)
        except Exception:
            return s

    def set_local_echo(self, enabled: bool):
        self.local_echo = bool(enabled)

    def set_line_ending(self, mode: str):
        if mode in ("CR", "LF", "CRLF"):
            self.line_ending = mode

    def set_ansi_enabled(self, enabled: bool):
        self.ansi_enabled = bool(enabled)

    def set_font_size(self, size: int):
        try:
            self.set_appearance({'fontSize': int(size)})
        except Exception:
            pass

    def set_appearance(self, opts: dict):
        if not isinstance(opts, dict):
            return

        if not self._loaded:
            try:
                self._pending_writes.append('')
            except Exception:
                pass

        try:
            payload = json.dumps(opts)
            self._view.page().runJavaScript(f"window.termSetOptions({payload});")
        except Exception:
            pass

    def copy_selection_to_clipboard(self):
        try:
            def _cb(sel):
                try:
                    txt = str(sel or '')
                    QGuiApplication.clipboard().setText(txt)
                except Exception:
                    pass

            self._view.page().runJavaScript("(window.term && window.term.getSelection) ? window.term.getSelection() : ''", _cb)
        except Exception:
            pass

    def paste_clipboard(self):
        try:
            t = QGuiApplication.clipboard().text() or ''
            payload = json.dumps(str(t))
            self._view.page().runJavaScript(f"(window.term && window.term.paste) ? window.term.paste({payload}) : null;")
        except Exception:
            pass

    def clear_scrollback(self):
        try:
            self._view.page().runJavaScript("(window.term && window.term.clear) ? window.term.clear() : null;")
        except Exception:
            pass

    def reset_terminal(self):
        try:
            self._view.page().runJavaScript("(window.term && window.term.reset) ? window.term.reset() : null;")
        except Exception:
            pass

    def set_backspace_mode(self, mode: str):
        try:
            self._backspace_mode = 'DEL' if str(mode).upper() == 'DEL' else 'BS'
        except Exception:
            self._backspace_mode = 'BS'

    def append_text(self, text: str):
        # Compatibility with existing code
        self.write(text.encode(errors='replace'))

    def handle_incoming(self, data: bytes):
        self._log_rx(data)

        self.write(data)

    def start_logging(self, path: str):
        self.start_logging_advanced(path=path, mode='raw')

    def start_logging_advanced(self, *, path: str = '', mode: str = 'raw', rx_path: str | None = None, tx_path: str | None = None):
        self.stop_logging()
        self._log_mode = str(mode or 'raw')
        try:
            if self._log_mode == 'text_split':
                self._logger_rx = open(rx_path or (path + '.rx.log'), 'a', encoding='utf-8', errors='replace')
                self._logger_tx = open(tx_path or (path + '.tx.log'), 'a', encoding='utf-8', errors='replace')
                self._logger = None
                self._logger_path = path
                return

            self._logger = open(path, 'ab')
            self._logger_path = path
        except Exception:
            self._logger = None
            self._logger_path = None
            self._logger_rx = None
            self._logger_tx = None

    def stop_logging(self):
        if self._logger:
            try:
                self._logger.close()
            except Exception:
                pass
        for f in (self._logger_rx, self._logger_tx):
            if f:
                try:
                    f.close()
                except Exception:
                    pass
        self._logger = None
        self._logger_path = None
        self._logger_rx = None
        self._logger_tx = None

    def _log_line(self, fp, direction: str, data: bytes):
        try:
            ts = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]
            try:
                txt = data.decode(errors='replace')
            except Exception:
                txt = str(data)
            fp.write(f"[{ts}] {direction}: {txt}\n")
            fp.flush()
        except Exception:
            pass

    def _log_rx(self, data: bytes):
        if self._logger_rx:
            self._log_line(self._logger_rx, 'RX', data)
            return
        if self._logger:
            try:
                self._logger.write(data)
                self._logger.flush()
            except Exception:
                pass

    def log_tx(self, data: bytes):
        if self._logger_tx:
            self._log_line(self._logger_tx, 'TX', data)

    def backend_status(self) -> dict:
        return {
            'ansi_enabled': bool(self.ansi_enabled),
            'pyte_available': False,
            'ansi2html_available': False,
            'mode': 'xterm',
            'cols': 0,
            'rows': 0,
        }

    def _write_str(self, s: str):
        payload = json.dumps(s)
        self._view.page().runJavaScript(f"window.termWrite({payload});")

    def write(self, data: bytes):
        try:
            text = data.decode(errors='replace')
        except Exception:
            text = str(data)

        if not self.ansi_enabled:
            text = self._strip_ansi(text)

        if not self._loaded:
            self._pending_writes.append(text)
            return

        self._write_str(text)

    def _on_js_data(self, s: str):
        # xterm sends raw keystrokes (including \r for Enter). Apply configured line ending.
        if s == "\r":
            if self.line_ending == "CR":
                out = b"\r"
            elif self.line_ending == "LF":
                out = b"\n"
            else:
                out = b"\r\n"
            self.data_entered.emit(out)
            return

        # Local echo for xterm is handled by xterm itself; keep this only for serial if desired.
        self.data_entered.emit(s.encode(errors='replace'))
