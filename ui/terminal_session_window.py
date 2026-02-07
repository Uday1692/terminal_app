import datetime
import json
import os
import threading

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtWidgets import QMainWindow, QMenu, QMessageBox, QLabel
from PyQt6.QtCore import QSettings
from PyQt6.QtGui import QCursor
from PyQt6.QtWidgets import QWidget, QVBoxLayout

from core.session_manager import SessionManager
from core.serial_session import SerialSession
from core.ssh_session import SSHSession

XTermWidget = None

from ui.terminal_widget import TerminalWidget
from ui.putty_config_dialog import PuttyConfigDialog


class TerminalSessionWindow(QMainWindow):
    def __init__(self, *, conn_type: str = '', conn_cfg: dict | None = None, profile_name: str = ''):
        super().__init__()

        try:
            minimal = str(os.environ.get('PORTLINK_MIN_SESSION') or '').strip().lower() in (
                '1', 'true', 'yes', 'on'
            )
        except Exception:
            minimal = False

        if minimal:
            self.setWindowTitle('PortLink (minimal session window)')
            self.setCentralWidget(QLabel('Minimal session window mode (diagnostic).'))
            self.resize(900, 600)
            return

        self.manager = SessionManager()
        # Prefer xterm.js backend, but QtWebEngine can hard-crash the process on some machines.
        # So we keep it opt-in and import lazily.
        self.terminal = None
        use_xterm = True
        xterm_requested = False
        try:
            import os
            env_disable = str(os.environ.get('PORTLINK_DISABLE_XTERM') or '').strip().lower() in (
                '1', 'true', 'yes', 'on'
            )
            if env_disable:
                use_xterm = False
            env = str(os.environ.get('PORTLINK_USE_XTERM') or '').strip().lower()
            if env in ('1', 'true', 'yes', 'on'):
                use_xterm = True
        except Exception:
            pass
        try:
            s = QSettings("IEC104_Master", "terminal_app")
            if bool(s.value('use_xterm_webengine', True, type=bool)) is False:
                use_xterm = False
        except Exception:
            pass

        xterm_requested = bool(use_xterm)

        if use_xterm:
            try:
                from ui.xterm_widget import XTermWidget as _XTermWidget
                self.terminal = _XTermWidget()
            except Exception:
                self.terminal = None

        if self.terminal is None:
            self.terminal = TerminalWidget()

        try:
            self._backend_name = 'xterm' if getattr(self.terminal, '_view', None) is not None else 'fallback'
        except Exception:
            self._backend_name = 'fallback'

        if xterm_requested and self._backend_name != 'xterm':
            try:
                dbg = str(os.environ.get('PORTLINK_DEBUG') or '').strip().lower() in ('1', 'true', 'yes', 'on')
            except Exception:
                dbg = False
            if dbg:
                try:
                    QMessageBox.information(
                        self,
                        'PortLink',
                        'PuTTY-like terminal backend (xterm.js) could not be started.\n'
                        'PortLink is using fallback mode.',
                    )
                except Exception:
                    pass
        self.terminal.data_entered.connect(self.on_data_entered)
        self.terminal.terminal_resized.connect(self.on_terminal_resized)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.terminal)
        self.setCentralWidget(container)
        self.resize(900, 600)

        # For xterm (QWebEngineView) the right-click lands in the web view, not on QMainWindow.
        # For TerminalWidget, QTextEdit has its own context menu by default.
        # Attach a custom context menu handler so the same PuTTY-like menu appears.
        try:
            view = getattr(self.terminal, '_view', None)
            if view is not None:
                view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                view.customContextMenuRequested.connect(lambda p: self._show_context_menu(view.mapToGlobal(p)))
            else:
                self.terminal.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                self.terminal.customContextMenuRequested.connect(lambda p: self._show_context_menu(self.terminal.mapToGlobal(p)))
        except Exception:
            pass

        self._active_profile = (profile_name or '').strip()
        self._last_conn_type = str(conn_type or '').strip()
        self._last_conn_cfg = dict(conn_cfg or {})

        # PuTTY-like interactive SSH prompts (login as / password)
        self._ssh_prompt_state = None  # None | 'user' | 'password'
        self._ssh_prompt_buf = ''
        self._ssh_prompt_cfg = None
        self._ssh_prompt_user = ''

        self._load_startup_settings()

        self._poll_timer = QTimer()
        self._poll_timer.timeout.connect(self.poll)
        self._poll_timer.start(50)

        self._status_timer = QTimer()
        self._status_timer.timeout.connect(self._update_title)
        self._status_timer.start(500)

        self._update_title()

        # auto-connect if provided
        if self._last_conn_type and self._last_conn_cfg:
            self._maybe_auto_start_logging(profile_name=self._active_profile)
            if self._last_conn_type == 'ssh':
                self._connect_ssh_cfg(self._last_conn_cfg)
            elif self._last_conn_type == 'serial':
                self._connect_serial_cfg(self._last_conn_cfg)

    def _settings(self) -> QSettings:
        return QSettings("IEC104_Master", "terminal_app")

    def _load_profiles(self) -> dict:
        s = self._settings()
        raw = s.value('profiles_json', '{}')
        try:
            return json.loads(raw) if isinstance(raw, str) else dict(raw)
        except Exception:
            return {}

    def _spawn_new_session(self, *, conn_type: str, conn_cfg: dict, profile_name: str = ''):
        try:
            w = TerminalSessionWindow(conn_type=conn_type, conn_cfg={}, profile_name=profile_name)
            w.show()
            if conn_type == 'ssh':
                w.connect_ssh_putty_style(conn_cfg)
            elif conn_type == 'serial':
                w._connect_serial_cfg(conn_cfg)
        except Exception:
            pass

    def _copy(self):
        try:
            fn = getattr(self.terminal, 'copy_selection_to_clipboard', None)
            if callable(fn):
                fn()
                return
            # QTextEdit fallback
            try:
                self.terminal.copy()
            except Exception:
                pass
        except Exception:
            pass

    def _paste(self):
        try:
            fn = getattr(self.terminal, 'paste_clipboard', None)
            if callable(fn):
                fn()
                return
            try:
                self.terminal.paste()
            except Exception:
                pass
        except Exception:
            pass

    def _clear_scrollback(self):
        try:
            fn = getattr(self.terminal, 'clear_scrollback', None)
            if callable(fn):
                fn()
                return
            try:
                self.terminal.clear()
            except Exception:
                pass
        except Exception:
            pass

    def _reset_terminal(self):
        try:
            fn = getattr(self.terminal, 'reset_terminal', None)
            if callable(fn):
                fn()
                return
            try:
                self.terminal.clear()
            except Exception:
                pass
        except Exception:
            pass

    def _change_settings(self):
        try:
            dlg = PuttyConfigDialog(self)
            if dlg.exec() != dlg.DialogCode.Accepted:
                return
            res = dlg.result()
            if not isinstance(res, dict) or res.get('action') != 'open':
                return
            # Apply (dialog already writes QSettings)
            self._load_startup_settings()
        except Exception:
            pass

    def _show_context_menu(self, global_pos):
        try:
            m = QMenu(self)

            act_copy = m.addAction('Copy')
            act_paste = m.addAction('Paste')
            m.addSeparator()

            act_new = m.addAction('New Session...')
            act_dup = m.addAction('Duplicate Session')

            sub_saved = m.addMenu('Saved Sessions')
            profiles = self._load_profiles()
            for name in sorted(profiles.keys(), key=lambda x: str(x).lower()):
                a = sub_saved.addAction(str(name))
                a.setData(str(name))

            m.addSeparator()
            act_settings = m.addAction('Change Settings...')
            m.addSeparator()
            act_copy_all = m.addAction('Copy All to Clipboard')
            act_clear = m.addAction('Clear Scrollback')
            act_reset = m.addAction('Reset Terminal')
            m.addSeparator()
            act_full = m.addAction('Full Screen')
            m.addSeparator()
            act_about = m.addAction('About PortLink')

            chosen = m.exec(global_pos)
            if not chosen:
                return

            if chosen == act_copy:
                self._copy()
                return
            if chosen == act_paste:
                self._paste()
                return
            if chosen == act_new:
                try:
                    dlg = PuttyConfigDialog(self)
                    if dlg.exec() != dlg.DialogCode.Accepted:
                        return
                    res = dlg.result()
                    if not isinstance(res, dict) or res.get('action') != 'open':
                        return
                    ctype = str(res.get('type') or '')
                    conn_cfg = dict(res.get('conn') or {})
                    self._spawn_new_session(conn_type=ctype, conn_cfg=conn_cfg, profile_name=str(res.get('profile') or ''))
                except Exception:
                    pass
                return
            if chosen == act_dup:
                self._spawn_new_session(conn_type=self._last_conn_type, conn_cfg=dict(self._last_conn_cfg or {}), profile_name=self._active_profile)
                return
            if chosen in sub_saved.actions():
                try:
                    pname = str(chosen.data() or '')
                    p = profiles.get(pname) or {}
                    ctype = str(p.get('type') or '')
                    conn_cfg = dict(p.get('conn') or {})
                    st = dict(p.get('settings') or {})
                    s = self._settings()
                    for k, v in st.items():
                        try:
                            s.setValue(str(k), v)
                        except Exception:
                            pass
                    self._spawn_new_session(conn_type=ctype, conn_cfg=conn_cfg, profile_name=pname)
                except Exception:
                    pass
                return
            if chosen == act_settings:
                self._change_settings()
                return
            if chosen == act_copy_all:
                try:
                    fn = getattr(self.terminal, 'copy_selection_to_clipboard', None)
                    if callable(fn):
                        # No easy "get all" for xterm; use select all + copy.
                        try:
                            self.terminal._view.page().runJavaScript("window.term && window.term.selectAll ? window.term.selectAll() : null;")
                        except Exception:
                            pass
                        self._copy()
                    else:
                        self.terminal.selectAll()
                        self.terminal.copy()
                except Exception:
                    pass
                return
            if chosen == act_clear:
                self._clear_scrollback()
                return
            if chosen == act_reset:
                self._reset_terminal()
                return
            if chosen == act_full:
                try:
                    if self.isFullScreen():
                        self.showNormal()
                    else:
                        self.showFullScreen()
                except Exception:
                    pass
                return
            if chosen == act_about:
                try:
                    QMessageBox.information(self, 'About PortLink', 'PortLink\nPuTTY-like terminal for SSH/Serial.')
                except Exception:
                    pass
                return
        except Exception:
            pass

    def contextMenuEvent(self, event):
        try:
            self._show_context_menu(event.globalPos())
        except Exception:
            pass

    def nativeEvent(self, eventType, message):
        """Enable right-click context menu on the Windows title bar (non-client area).

        PuTTY shows its menu when right-clicking on the title bar/top area.
        Qt does not emit a normal contextMenuEvent for non-client clicks, so we
        intercept WM_NCRBUTTONUP and open our menu at the cursor position.
        """
        try:
            import os
            enabled = str(os.environ.get('PORTLINK_ENABLE_NATIVE_MENU') or '').strip().lower() in (
                '1', 'true', 'yes', 'on'
            )
        except Exception:
            enabled = False

        if not enabled:
            return False, 0

        try:
            if eventType in ("windows_generic_MSG", "windows_dispatcher_MSG"):
                try:
                    import ctypes
                    from ctypes import wintypes

                    msg = ctypes.cast(int(message), ctypes.POINTER(wintypes.MSG)).contents
                    WM_NCRBUTTONUP = 0x00A5
                    if int(msg.message) == WM_NCRBUTTONUP:
                        # Show our PuTTY-like menu at current cursor pos
                        QTimer.singleShot(0, lambda: self._show_context_menu(QCursor.pos()))
                        return True, 0
                except Exception:
                    pass
        except Exception:
            pass
        return False, 0

    def _update_title(self):
        try:
            host = ''
            if self._last_conn_type == 'ssh':
                host = str((self._last_conn_cfg or {}).get('host') or '')
            elif self._last_conn_type == 'serial':
                host = str((self._last_conn_cfg or {}).get('port') or '')

            if host:
                try:
                    dbg = str(os.environ.get('PORTLINK_DEBUG') or '').strip().lower() in ('1', 'true', 'yes', 'on')
                except Exception:
                    dbg = False
                if dbg:
                    self.setWindowTitle(f"{host} - PortLink ({getattr(self, '_backend_name', 'fallback')})")
                else:
                    self.setWindowTitle(f"{host} - PortLink")
            else:
                try:
                    dbg = str(os.environ.get('PORTLINK_DEBUG') or '').strip().lower() in ('1', 'true', 'yes', 'on')
                except Exception:
                    dbg = False
                if dbg:
                    self.setWindowTitle(f"PortLink ({getattr(self, '_backend_name', 'fallback')})")
                else:
                    self.setWindowTitle("PortLink")
        except Exception:
            pass

    def _load_startup_settings(self):
        try:
            settings = self._settings()
            local_echo = settings.value("local_echo", False, type=bool)
            line_ending = settings.value("line_ending", "CR")
            ansi = settings.value("ansi", True, type=bool)
            font_size = settings.value("font_size", 10, type=int)
            font_family = settings.value("font_family", "Courier New")
            color_fg = settings.value("color_fg", "#c0c0c0")
            color_bg = settings.value("color_bg", "#000000")
            color_cursor = settings.value("color_cursor", "#00ff00")
            cursor_blink = settings.value("cursor_blink", False, type=bool)
            cursor_style = settings.value("cursor_style", "Block")

            backspace_mode = settings.value("backspace_mode", "BS")
            copy_on_select = settings.value("copy_on_select", True, type=bool)
            right_click_paste = settings.value("right_click_paste", True, type=bool)
            bold_as_bright = settings.value("bold_as_bright", True, type=bool)
            show_scrollbar = settings.value("show_scrollbar", True, type=bool)

            scrollback_lines = settings.value('scrollback_lines', 3000, type=int)
            ansi_palette = None
            try:
                rawp = settings.value('ansi_palette_json', '')
                if rawp:
                    ansi_palette = json.loads(rawp) if isinstance(rawp, str) else list(rawp)
            except Exception:
                ansi_palette = None

            # Apply to terminal
            self.terminal.set_local_echo(bool(local_echo))
            self.terminal.set_line_ending(str(line_ending))
            self.terminal.set_ansi_enabled(bool(ansi))
            self.terminal.set_font_size(int(font_size))

            try:
                self.terminal.set_backspace_mode(str(backspace_mode))
            except Exception:
                pass

            try:
                cs_map = {'Block': 'block', 'Underline': 'underline', 'Bar': 'bar'}
                # XTermWidget uses CSS pixels and looks closer to PuTTY if we bump it slightly.
                # TerminalWidget uses point sizes, so do NOT bump there.
                try:
                    is_xterm = getattr(self.terminal, '_view', None) is not None
                except Exception:
                    is_xterm = False
                size_for_appearance = int(font_size) + 3 if is_xterm else int(font_size)
                opts = {
                    'fontFamily': str(font_family),
                    'fontSize': size_for_appearance,
                    'foreground': str(color_fg),
                    'background': str(color_bg),
                    'cursor': str(color_cursor),
                    'cursorBlink': bool(cursor_blink),
                    'cursorStyle': cs_map.get(str(cursor_style), 'block'),
                    'copyOnSelect': bool(copy_on_select),
                    'rightClickPaste': bool(right_click_paste),
                    'boldAsBright': bool(bold_as_bright),
                    'showScrollbar': bool(show_scrollbar),
                    'scrollback': int(scrollback_lines),
                }
                if isinstance(ansi_palette, list) and len(ansi_palette) == 16:
                    opts['palette'] = [str(x) for x in ansi_palette]
                self.terminal.set_appearance(opts)
            except Exception:
                pass
        except Exception:
            pass

    def poll(self):
        data = self.manager.receive()
        if data:
            self.terminal.handle_incoming(data)

    def on_terminal_resized(self, cols: int, rows: int):
        try:
            self.manager.resize(cols, rows)
        except Exception:
            pass

    def _connect_serial_cfg(self, cfg: dict):
        session = SerialSession(
            cfg.get('port'),
            cfg.get('baudrate'),
            bytesize=cfg.get('bytesize', 8),
            parity=cfg.get('parity', 'None'),
            stopbits=cfg.get('stopbits', '1'),
            rtscts=cfg.get('rtscts', False),
            dsrdtr=cfg.get('dsrdtr', False),
            xonxoff=cfg.get('xonxoff', False),
            timeout=cfg.get('timeout', 0.1),
            write_timeout=cfg.get('write_timeout', 0.0),
            rts=cfg.get('rts', False),
            dtr=cfg.get('dtr', False),
        )

        def worker():
            try:
                self.manager.set_session(session)
                QTimer.singleShot(0, lambda: self.terminal.append_text("\n[Serial connected]\n"))
            except Exception as e:
                QTimer.singleShot(0, lambda: self.terminal.append_text(f"\n[Serial connect error] {e}\n"))

        threading.Thread(target=worker, daemon=True).start()

    def _connect_ssh_cfg(self, cfg: dict):
        session = SSHSession(
            cfg.get('host'),
            cfg.get('user'),
            cfg.get('password', ''),
            port=cfg.get('port', 22),
            key_path=cfg.get('key_path', ''),
            key_passphrase=cfg.get('key_passphrase', ''),
            allow_agent=cfg.get('allow_agent', True),
            look_for_keys=cfg.get('look_for_keys', True),
            keepalive=cfg.get('keepalive', 30),
        )

        def worker():
            try:
                self.manager.set_session(session)
                QTimer.singleShot(0, lambda: self.terminal.append_text("\n[SSH connected]\n"))
            except Exception as e:
                QTimer.singleShot(0, lambda: self.terminal.append_text(f"\n[SSH connect error] {e}\n"))

        threading.Thread(target=worker, daemon=True).start()

    def _maybe_auto_start_logging(self, profile_name: str = ''):
        try:
            s = self._settings()
            auto_log = s.value('auto_log', False, type=bool)
            log_dir = str(s.value('log_dir', ''))
            if not auto_log or not log_dir:
                return
            if getattr(self.terminal, '_logger', None):
                return

            safe_profile = (profile_name or self._active_profile or self._last_conn_type or 'session').strip() or 'session'
            safe_profile = ''.join([c if c.isalnum() or c in ('-', '_') else '_' for c in safe_profile])
            ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
            base = os.path.join(log_dir, f"{safe_profile}_{ts}.log")
            try:
                self.terminal.start_logging_advanced(path=base, mode='text_split', rx_path=base + '.rx.log', tx_path=base + '.tx.log')
            except Exception:
                self.terminal.start_logging(base)
        except Exception:
            pass

    def _start_ssh_prompt(self, *, host: str, base_cfg: dict, user: str = ''):
        try:
            self._ssh_prompt_cfg = dict(base_cfg or {})
            self._ssh_prompt_buf = ''
            self._ssh_prompt_user = str(user or '').strip()

            if self._ssh_prompt_user:
                self._ssh_prompt_state = 'password'
                self.terminal.append_text(f"\n{self._ssh_prompt_user}@{host}'s password: ")
            else:
                self._ssh_prompt_state = 'user'
                self.terminal.append_text("\nlogin as: ")
        except Exception:
            self._ssh_prompt_state = None
            self._ssh_prompt_cfg = None
            self._ssh_prompt_buf = ''
            self._ssh_prompt_user = ''

    def _handle_ssh_prompt_input(self, data: bytes) -> bool:
        try:
            if not self._ssh_prompt_state:
                return False

            if data in (b"\r", b"\n", b"\r\n"):
                try:
                    self.terminal.append_text("\r\n")
                except Exception:
                    pass

                if self._ssh_prompt_state == 'user':
                    self._ssh_prompt_user = self._ssh_prompt_buf.strip()
                    self._ssh_prompt_buf = ''
                    self._ssh_prompt_state = 'password'
                    host = str((self._ssh_prompt_cfg or {}).get('host') or '')
                    try:
                        self.terminal.append_text(f"{self._ssh_prompt_user}@{host}'s password: ")
                    except Exception:
                        pass
                    return True

                pwd = self._ssh_prompt_buf
                cfg = dict(self._ssh_prompt_cfg or {})
                cfg['user'] = self._ssh_prompt_user
                cfg['password'] = pwd

                self._ssh_prompt_state = None
                self._ssh_prompt_buf = ''
                self._ssh_prompt_cfg = None

                self._connect_ssh_cfg(cfg)
                return True

            if data in (b"\x08", b"\x7f"):
                if self._ssh_prompt_buf:
                    self._ssh_prompt_buf = self._ssh_prompt_buf[:-1]
                    try:
                        self.terminal.append_text("\b \b")
                    except Exception:
                        pass
                return True

            try:
                s = data.decode(errors='ignore')
            except Exception:
                s = ''
            if not s:
                return True

            cleaned = ''.join(ch for ch in s if ch >= ' ' and ch != '\x7f')
            if not cleaned:
                return True

            self._ssh_prompt_buf += cleaned
            try:
                if self._ssh_prompt_state == 'password':
                    self.terminal.append_text('*' * len(cleaned))
                else:
                    self.terminal.append_text(cleaned)
            except Exception:
                pass

            return True
        except Exception:
            return True

    def on_data_entered(self, data: bytes):
        try:
            if self._handle_ssh_prompt_input(data):
                return
        except Exception:
            pass

        def send_worker(payload: bytes):
            try:
                try:
                    self.terminal.log_tx(payload)
                except Exception:
                    pass
                self.manager.send(payload)
            except Exception as e:
                QTimer.singleShot(0, lambda: self.terminal.append_text(f"\n[Send error] {e}\n"))

        threading.Thread(target=send_worker, args=(data,), daemon=True).start()

    def connect_ssh_putty_style(self, cfg: dict):
        """Connect to SSH. If no password/key provided, prompt like PuTTY."""
        self._last_conn_type = 'ssh'
        self._last_conn_cfg = dict(cfg or {})
        self._update_title()

        host = str((cfg or {}).get('host') or '').strip()
        user = str((cfg or {}).get('user') or '').strip()
        password = str((cfg or {}).get('password') or '').strip()
        key_path = str((cfg or {}).get('key_path') or '').strip()

        if not host:
            self.terminal.append_text("\n[SSH connect error] Host is empty\n")
            return

        if not user:
            self._start_ssh_prompt(host=host, base_cfg=cfg)
            return

        if not password and not key_path:
            self._start_ssh_prompt(host=host, base_cfg=cfg, user=user)
            return

        self._connect_ssh_cfg(cfg)
