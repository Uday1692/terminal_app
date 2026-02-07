from PyQt6.QtWidgets import QTextEdit
from PyQt6.QtGui import QTextCursor, QFont, QGuiApplication
from PyQt6.QtCore import Qt, pyqtSignal
import os
import re
import time
import datetime
try:
    import pyte
except Exception:
    pyte = None
try:
    from ansi2html import Ansi2HTMLConverter
except Exception:
    Ansi2HTMLConverter = None

class TerminalWidget(QTextEdit):
    data_entered = pyqtSignal(bytes)
    terminal_resized = pyqtSignal(int, int)  # cols, rows

    def __init__(self):
        super().__init__()
        self._appearance = {
            'fontFamily': 'Courier New',
            'fontSize': 10,
            'foreground': '#c0c0c0',
            'background': '#000000',
        }
        self._apply_appearance()
        try:
            self.setReadOnly(True)
        except Exception:
            pass
        self.setAcceptRichText(False)
        self.local_echo = False
        self.line_ending = "CR"  # CR, LF, CRLF
        self.ansi_enabled = False
        self.copy_on_select = True
        self.right_click_paste = True
        self._logger = None
        self._logger_path = None
        self._log_mode = 'raw'
        self._logger_rx = None
        self._logger_tx = None
        self._backspace_mode = 'BS'
        # pyte screen/stream
        self._screen = None
        self._stream = None
        self._cols = 80
        self._rows = 24
        if pyte and self.ansi_enabled:
            self._screen = pyte.Screen(self._cols, self._rows)
            self._stream = pyte.Stream(self._screen)
        # ansi2html converter
        self._a2h = Ansi2HTMLConverter(dark_bg=True) if Ansi2HTMLConverter else None
        self._scrollback = []
        self._scrollback_limit = 1000
        self._last_redraw = 0.0

        # ANSI escape stripping fallback (when pyte isn't available)
        self._ansi_re = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")

        try:
            self.selectionChanged.connect(self._on_selection_changed)
        except Exception:
            pass

        try:
            self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        except Exception:
            pass

    def _on_selection_changed(self):
        try:
            if not bool(getattr(self, 'copy_on_select', True)):
                return
            if not self.textCursor().hasSelection():
                return
            cb = QGuiApplication.clipboard()
            cb.setText(self.textCursor().selectedText() or '')
        except Exception:
            pass

    def mousePressEvent(self, event):
        try:
            if event.button() == Qt.MouseButton.RightButton and bool(getattr(self, 'right_click_paste', True)):
                cb = QGuiApplication.clipboard()
                txt = cb.text() or ''
                if txt:
                    try:
                        self.data_entered.emit(txt.encode())
                    except Exception:
                        self.data_entered.emit(txt.encode(errors='replace'))
                event.accept()
                return
        except Exception:
            pass
        super().mousePressEvent(event)

    def backend_status(self) -> dict:
        return {
            'ansi_enabled': bool(self.ansi_enabled),
            'pyte_available': pyte is not None,
            'ansi2html_available': self._a2h is not None,
            'mode': (
                'pyte' if (self.ansi_enabled and pyte and self._screen and self._stream) else
                'ansi2html' if (self.ansi_enabled and self._a2h and (pyte is None)) else
                'plain'
            ),
            'cols': int(getattr(self, '_cols', 0) or 0),
            'rows': int(getattr(self, '_rows', 0) or 0),
        }

    def _strip_ansi(self, s: str) -> str:
        try:
            return self._ansi_re.sub('', s)
        except Exception:
            return s

    def _render_pyte_as_html(self) -> str:
        # Render pyte screen buffer into simple HTML with fg/bg colors.
        # This is not a perfect VT100 renderer, but it is close enough to look PuTTY-like.
        if not self._screen:
            return ''

        def esc(t: str) -> str:
            return (t.replace('&', '&amp;')
                     .replace('<', '&lt;')
                     .replace('>', '&gt;')
                     .replace('"', '&quot;'))

        lines = []
        try:
            buf = getattr(self._screen, 'buffer', None)
            if not buf:
                # fallback to plain display
                return '<pre style="margin:0">' + esc("\n".join(self._screen.display)) + '</pre>'

            for y in range(self._rows):
                row = buf.get(y, {})
                parts = []
                last_style = None

                for x in range(self._cols):
                    ch = row.get(x)
                    if ch is None:
                        c = ' '
                        fg = 'default'
                        bg = 'default'
                        bold = False
                    else:
                        c = ch.data if getattr(ch, 'data', None) is not None else ' '
                        fg = getattr(ch, 'fg', 'default')
                        bg = getattr(ch, 'bg', 'default')
                        bold = bool(getattr(ch, 'bold', False))

                    style = (fg, bg, bold)
                    if style != last_style:
                        if last_style is not None:
                            parts.append('</span>')

                        css = []
                        if fg and fg != 'default':
                            css.append(f'color:{fg}')
                        if bg and bg != 'default':
                            css.append(f'background-color:{bg}')
                        if bold:
                            css.append('font-weight:bold')

                        css_txt = ';'.join(css)
                        parts.append(f'<span style="{css_txt}">')
                        last_style = style

                    parts.append(esc(c))

                if last_style is not None:
                    parts.append('</span>')
                lines.append(''.join(parts).rstrip())

        except Exception:
            return '<pre style="margin:0">' + esc("\n".join(self._screen.display)) + '</pre>'

        # Use a <pre> block to preserve monospacing and layout
        return '<pre style="margin:0; font-family:Consolas, monospace; font-size:11pt;">' + "\n".join(lines) + '</pre>'

    def append_text(self, text: str):
        self.moveCursor(QTextCursor.MoveOperation.End)
        self.insertPlainText(text)
        self.moveCursor(QTextCursor.MoveOperation.End)

    def set_local_echo(self, enabled: bool):
        self.local_echo = bool(enabled)

    def set_line_ending(self, mode: str):
        if mode in ("CR", "LF", "CRLF"):
            self.line_ending = mode

    def set_backspace_mode(self, mode: str):
        self._backspace_mode = 'DEL' if str(mode).upper() == 'DEL' else 'BS'

    def set_ansi_enabled(self, enabled: bool):
        self.ansi_enabled = bool(enabled)

        # Only initialize pyte if present. ANSI rendering can still work via ansi2html.
        if self.ansi_enabled and pyte and not self._screen:
            self._screen = pyte.Screen(self._cols, self._rows)
            self._stream = pyte.Stream(self._screen)

        # For full-screen apps (htop), prefer pyte screen emulation.
        # If pyte is available we render via HTML (colors) from the screen buffer.
        if self.ansi_enabled and pyte and self._screen:
            self.setAcceptRichText(True)
        elif self.ansi_enabled and (pyte is None) and self._a2h:
            self.setAcceptRichText(True)
        else:
            self.setAcceptRichText(False)

    def set_font_size(self, size: int):
        try:
            ff = self._appearance.get('fontFamily') or 'Courier New'
        except Exception:
            ff = 'Courier New'
        f = QFont(str(ff), int(size))
        self.setFont(f)

    def set_appearance(self, opts: dict):
        if not isinstance(opts, dict):
            return
        for k in ('fontFamily', 'fontSize', 'foreground', 'background'):
            if k in opts and opts[k]:
                self._appearance[k] = opts[k]
        try:
            if 'copyOnSelect' in opts:
                self.copy_on_select = bool(opts.get('copyOnSelect'))
            if 'rightClickPaste' in opts:
                self.right_click_paste = bool(opts.get('rightClickPaste'))
        except Exception:
            pass
        self._apply_appearance()

    def _apply_appearance(self):
        ff = self._appearance.get('fontFamily', 'Consolas')
        fs = int(self._appearance.get('fontSize', 11))
        fg = self._appearance.get('foreground', '#00ff88')
        bg = self._appearance.get('background', '#111111')
        self.setStyleSheet(
            f"QTextEdit {{ background-color: {bg}; color: {fg}; font-family: {ff}; font-size: {fs}pt; }}"
        )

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

            self._logger = open(path, "ab")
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

    def handle_incoming(self, data: bytes):
        self._log_rx(data)

        # Prefer VT-style screen emulation when available (needed for htop/top/vim).
        if self.ansi_enabled and pyte and self._stream and self._screen:
            try:
                self._stream.feed(data.decode(errors="replace"))
                # Throttle redraw to keep CPU reasonable for full-screen apps
                now = time.time()
                if now - self._last_redraw < 0.03:
                    return
                self._last_redraw = now

                # Render to HTML for colors (closer to PuTTY)
                html = self._render_pyte_as_html()
                if html:
                    self.setHtml(html)
                else:
                    self.setPlainText("\n".join(self._screen.display))
                return
            except Exception:
                pass

        # Fallback: ansi2html conversion for colored output when available
        if self.ansi_enabled and self._a2h:
            try:
                html = self._a2h.convert(data.decode(errors="replace"), full=False)
                # append as HTML
                self.moveCursor(QTextCursor.MoveOperation.End)
                self.insertHtml(html)
                self.moveCursor(QTextCursor.MoveOperation.End)
                # maintain scrollback
                self._scrollback.append(html)
                if len(self._scrollback) > self._scrollback_limit:
                    self._scrollback = self._scrollback[-self._scrollback_limit:]
                return
            except Exception:
                pass

        # plain text fallback
        try:
            text = data.decode(errors="replace")
            if self.ansi_enabled:
                text = self._strip_ansi(text)
        except Exception:
            text = str(data)
        self.append_text(text)
    

    def keyPressEvent(self, event):
        # PuTTY-style behavior: do not locally echo keystrokes; send them to session
        key = event.key()
        mods = event.modifiers()

        # Handle Enter -> send configured line ending
        if key == Qt.Key.Key_Return or key == Qt.Key.Key_Enter:
            le = self.line_ending
            if le == "CR":
                tosend = b"\r"
            elif le == "LF":
                tosend = b"\n"
            else:
                tosend = b"\r\n"
            # local echo newline if enabled
            if self.local_echo:
                self.append_text("\n")
            self.data_entered.emit(tosend)
            return

        # Common terminal control keys (VT/xterm style)
        special_map = {
            Qt.Key.Key_Up: b"\x1b[A",
            Qt.Key.Key_Down: b"\x1b[B",
            Qt.Key.Key_Right: b"\x1b[C",
            Qt.Key.Key_Left: b"\x1b[D",
            Qt.Key.Key_Home: b"\x1b[H",
            Qt.Key.Key_End: b"\x1b[F",
            Qt.Key.Key_PageUp: b"\x1b[5~",
            Qt.Key.Key_PageDown: b"\x1b[6~",
            Qt.Key.Key_Insert: b"\x1b[2~",
            Qt.Key.Key_Delete: b"\x1b[3~",
            Qt.Key.Key_Tab: b"\t",
        }
        if key in special_map:
            self.data_entered.emit(special_map[key])
            return

        # Function keys (xterm sequences)
        fn_map = {
            Qt.Key.Key_F1: b"\x1bOP",
            Qt.Key.Key_F2: b"\x1bOQ",
            Qt.Key.Key_F3: b"\x1bOR",
            Qt.Key.Key_F4: b"\x1bOS",
            Qt.Key.Key_F5: b"\x1b[15~",
            Qt.Key.Key_F6: b"\x1b[17~",
            Qt.Key.Key_F7: b"\x1b[18~",
            Qt.Key.Key_F8: b"\x1b[19~",
            Qt.Key.Key_F9: b"\x1b[20~",
            Qt.Key.Key_F10: b"\x1b[21~",
            Qt.Key.Key_F11: b"\x1b[23~",
            Qt.Key.Key_F12: b"\x1b[24~",
        }
        if key in fn_map:
            self.data_entered.emit(fn_map[key])
            return

        # Handle Backspace -> send BS and optionally erase locally
        if key == Qt.Key.Key_Backspace:
            if self.local_echo:
                self.textCursor().deletePreviousChar()
            self.data_entered.emit(b"\x7f" if self._backspace_mode == 'DEL' else b"\x08")
            return

        # Ctrl+C -> send ETX
        if key == Qt.Key.Key_C and mods & Qt.KeyboardModifier.ControlModifier:
            self.data_entered.emit(b"\x03")
            return

        # Printable text input
        ch = event.text()
        if ch:
            if self.local_echo:
                self.append_text(ch)
            try:
                self.data_entered.emit(ch.encode())
            except Exception:
                # fallback for unexpected characters
                self.data_entered.emit(ch.encode(errors='replace'))
            return

        # For any other keys, fall back to default behavior
        super().keyPressEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)

        # Estimate terminal geometry based on current font metrics.
        try:
            fm = self.fontMetrics()
            cw = max(1, fm.horizontalAdvance('M'))
            ch = max(1, fm.height())
            cols = max(20, int(self.viewport().width() / cw))
            rows = max(5, int(self.viewport().height() / ch))
        except Exception:
            cols, rows = 80, 24

        if cols != self._cols or rows != self._rows:
            self._cols, self._rows = cols, rows
            if pyte and self._screen and self._stream:
                try:
                    self._screen.resize(cols, rows)
                except Exception:
                    pass
            self.terminal_resized.emit(cols, rows)

    def insertFromMimeData(self, source):
        # When the user pastes, send the pasted text to the session
        text = source.text()
        if text:
            try:
                self.data_entered.emit(text.encode())
            except Exception:
                self.data_entered.emit(text.encode(errors='replace'))
