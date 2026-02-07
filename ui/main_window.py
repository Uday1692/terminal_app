import json
import os
import datetime

from PyQt6.QtWidgets import QMainWindow, QWidget, QVBoxLayout, QPushButton, QDialog
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QHBoxLayout, QCheckBox, QComboBox, QLabel, QSpinBox, QFileDialog, QInputDialog
import threading

from core.session_manager import SessionManager
from core.serial_session import SerialSession
from core.ssh_session import SSHSession
from core.local_session import LocalSession
from ui.settings_dialog import SettingsDialog
from ui.connection_dialogs import SerialDialog, SSHDialog
from ui.putty_config_dialog import PuttyConfigDialog
from ui.terminal_session_window import TerminalSessionWindow
from PyQt6.QtGui import QFont
try:
    from ui.xterm_widget import XTermWidget
except Exception:
    XTermWidget = None
from ui.terminal_widget import TerminalWidget
from PyQt6.QtCore import QSettings

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Multi-Protocol Terminal")
        self.resize(900, 600)

        self.manager = SessionManager()
        self.terminal = XTermWidget() if XTermWidget else TerminalWidget()
        self.terminal.data_entered.connect(self.on_data_entered)
        self.terminal.terminal_resized.connect(self.on_terminal_resized)

        btn_serial = QPushButton("Connect Serial")
        btn_ssh = QPushButton("Connect SSH")
        btn_local = QPushButton("Connect Local Echo")
        btn_settings = QPushButton("Settings")
        btn_putty = QPushButton("PuTTY Config")
        btn_connect_profile = QPushButton("Connect Profile")
        # Settings controls
        settings_layout = QHBoxLayout()
        self.chk_local_echo = QCheckBox("Local Echo")
        self.cmb_line_end = QComboBox()
        self.cmb_line_end.addItems(["CR", "LF", "CRLF"])
        self.chk_ansi = QCheckBox("ANSI")
        self.spin_font = QSpinBox()
        self.spin_font.setRange(6, 28)
        self.spin_font.setValue(11)
        self.btn_log = QPushButton("Start Logging")

        self.cmb_profile = QComboBox()
        self.cmb_profile.setMinimumWidth(180)
        self.btn_profile_save = QPushButton("Save Profile")
        self.btn_profile_delete = QPushButton("Delete")
        self.btn_profile_default = QPushButton("Set Default")
        self.btn_profile_rename = QPushButton("Rename")
        self.btn_profile_export = QPushButton("Export")
        self.btn_profile_import = QPushButton("Import")

        settings_layout.addWidget(QLabel("Profile"))
        settings_layout.addWidget(self.cmb_profile)
        settings_layout.addWidget(self.btn_profile_save)
        settings_layout.addWidget(self.btn_profile_delete)
        settings_layout.addWidget(self.btn_profile_rename)
        settings_layout.addWidget(self.btn_profile_export)
        settings_layout.addWidget(self.btn_profile_import)
        settings_layout.addWidget(self.btn_profile_default)
        settings_layout.addWidget(btn_connect_profile)
        settings_layout.addWidget(self.chk_local_echo)
        settings_layout.addWidget(QLabel("Line Ending"))
        settings_layout.addWidget(self.cmb_line_end)
        settings_layout.addWidget(self.chk_ansi)
        settings_layout.addWidget(QLabel("Font size"))
        settings_layout.addWidget(self.spin_font)
        settings_layout.addWidget(self.btn_log)

        btn_serial.clicked.connect(self.connect_serial)
        btn_ssh.clicked.connect(self.connect_ssh)
        btn_local.clicked.connect(self.connect_local)
        btn_settings.clicked.connect(self.open_settings)
        btn_putty.clicked.connect(self.open_putty_config)
        self.chk_local_echo.stateChanged.connect(lambda s: self.terminal.set_local_echo(bool(s)))
        self.cmb_line_end.currentTextChanged.connect(lambda v: self.terminal.set_line_ending(v))
        self.chk_ansi.stateChanged.connect(lambda s: self.terminal.set_ansi_enabled(bool(s)))
        self.spin_font.valueChanged.connect(lambda v: self.terminal.set_font_size(v))
        self.btn_log.clicked.connect(self.toggle_logging)

        self.btn_profile_save.clicked.connect(self.save_profile)
        self.btn_profile_delete.clicked.connect(self.delete_profile)
        self.btn_profile_default.clicked.connect(self.set_default_profile)
        self.btn_profile_rename.clicked.connect(self.rename_profile)
        self.btn_profile_export.clicked.connect(self.export_profiles)
        self.btn_profile_import.clicked.connect(self.import_profiles)
        self.cmb_profile.currentTextChanged.connect(self.apply_selected_profile)
        btn_connect_profile.clicked.connect(self.connect_selected_profile)

        layout = QVBoxLayout()
        layout.addLayout(settings_layout)
        layout.addWidget(btn_settings)
        layout.addWidget(btn_putty)
        layout.addWidget(btn_serial)
        layout.addWidget(btn_ssh)
        layout.addWidget(btn_local)
        layout.addWidget(self.terminal)

        container = QWidget()
        container.setLayout(layout)
        self.setCentralWidget(container)

        self.timer = QTimer()
        self.timer.timeout.connect(self.poll)
        self.timer.start(50)

        try:
            self.statusBar().showMessage('Ready')
        except Exception:
            pass

        self._status_timer = QTimer()
        self._status_timer.timeout.connect(self._update_backend_status)
        self._status_timer.start(500)

        self._profiles = {}
        self._active_profile = ''
        self._last_conn_type = ''
        self._last_conn_cfg = {}

        # Separate terminal windows (PuTTY-like)
        self._session_windows: list[TerminalSessionWindow] = []

        # PuTTY-like interactive SSH prompts (login as / password)
        self._ssh_prompt_state = None  # None | 'user' | 'password'
        self._ssh_prompt_buf = ''
        self._ssh_prompt_cfg = None
        self._ssh_prompt_user = ''

        self._load_profiles()
        self._load_startup_settings()

    def _update_backend_status(self):
        try:
            st = self.terminal.backend_status()
            msg = f"ANSI={int(st.get('ansi_enabled'))} pyte={int(st.get('pyte_available'))} mode={st.get('mode')} size={st.get('cols')}x{st.get('rows')}"
            self.setWindowTitle(f"Multi-Protocol Terminal [{msg}]")
            try:
                self.statusBar().showMessage(msg)
            except Exception:
                pass
        except Exception:
            pass

    def open_putty_config(self):
        try:
            dlg = PuttyConfigDialog(self)
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return
            res = dlg.result()
            if not isinstance(res, dict) or res.get('action') != 'open':
                return

            # PuTTY dialog writes directly to QSettings; reload+apply immediately.
            try:
                self._load_startup_settings()
            except Exception:
                pass

            # If user picked a saved session name that exists, prefer connecting that full profile
            name = str(res.get('profile') or '').strip()
            if name and name in getattr(self, '_profiles', {}):
                try:
                    self._open_profile_in_new_window(name)
                except Exception:
                    pass
                return

            ctype = str(res.get('type') or '')
            conn = dict(res.get('conn') or {})
            if ctype == 'serial':
                # Minimal: port/baud from dialog. For full serial settings use SerialDialog or profile.
                s = self._settings()
                cfg = {
                    'port': conn.get('port', 'COM3'),
                    'baudrate': int(conn.get('baudrate', 115200)),
                    'bytesize': s.value('serial_bytesize', 8, type=int),
                    'parity': str(s.value('serial_parity', 'None')),
                    'stopbits': str(s.value('serial_stopbits', '1')),
                    'rtscts': s.value('serial_rtscts', False, type=bool),
                    'dsrdtr': s.value('serial_dsrdtr', False, type=bool),
                    'xonxoff': s.value('serial_xonxoff', False, type=bool),
                    'timeout': float(s.value('serial_timeout', 0.1)),
                    'write_timeout': float(s.value('serial_write_timeout', 0.0)),
                    'rts': s.value('serial_rts', False, type=bool),
                    'dtr': s.value('serial_dtr', False, type=bool),
                }
                self._last_conn_type = 'serial'
                self._last_conn_cfg = dict(cfg)
                w = TerminalSessionWindow(conn_type='serial', conn_cfg=cfg, profile_name=name)
                w.show()
                self._session_windows.append(w)
            else:
                s = self._settings()
                host = str(conn.get('host', '')).strip()
                try:
                    port = int(conn.get('port', 22))
                except Exception:
                    port = 22
                if not host:
                    try:
                        self.terminal.append_text("\n[SSH connect error] Host is empty\n")
                    except Exception:
                        pass
                    return
                cfg = {
                    'host': host,
                    'port': port,
                    # Prefer PuTTY dialog connection fields; fallback to QSettings
                    'user': str(conn.get('user') or s.value('ssh_user', '')),
                    'password': str(conn.get('password') or ''),
                    'key_path': str(conn.get('key_path') or ''),
                    'key_passphrase': str(conn.get('key_passphrase') or ''),
                    'allow_agent': bool(conn.get('allow_agent')) if 'allow_agent' in conn else s.value('ssh_allow_agent', True, type=bool),
                    'look_for_keys': bool(conn.get('look_for_keys')) if 'look_for_keys' in conn else s.value('ssh_look_for_keys', True, type=bool),
                    'keepalive': int(conn.get('keepalive')) if 'keepalive' in conn else s.value('ssh_keepalive', 30, type=int),
                }
                self._last_conn_type = 'ssh'
                self._last_conn_cfg = dict(cfg)
                w = TerminalSessionWindow(conn_type='ssh', conn_cfg={}, profile_name=name)
                w.show()
                self._session_windows.append(w)
                w.connect_ssh_putty_style(cfg)
        except Exception:
            try:
                self.terminal.append_text("\n[PuTTY Config error] Failed to open/connect\n")
            except Exception:
                pass

    def _open_profile_in_new_window(self, name: str):
        name = (name or '').strip()
        if not name or name not in getattr(self, '_profiles', {}):
            return
        p = self._profiles.get(name) or {}
        self.apply_selected_profile(name)
        ctype = str(p.get('type') or '')
        cfg = dict(p.get('conn') or {})
        self._last_conn_type = ctype
        self._last_conn_cfg = dict(cfg)

        if ctype == 'serial':
            w = TerminalSessionWindow(conn_type='serial', conn_cfg=cfg, profile_name=name)
            w.show()
            self._session_windows.append(w)
        elif ctype == 'ssh':
            w = TerminalSessionWindow(conn_type='ssh', conn_cfg={}, profile_name=name)
            w.show()
            self._session_windows.append(w)
            w.connect_ssh_putty_style(cfg)
        else:
            w = TerminalSessionWindow(conn_type='', conn_cfg={}, profile_name=name)
            w.show()
            self._session_windows.append(w)

    def _start_ssh_prompt(self, *, host: str, port: int, base_cfg: dict, user: str = ''):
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
        """Returns True if input was consumed by SSH prompt."""
        try:
            if not self._ssh_prompt_state:
                return False

            # Normalize enter/backspace
            if data in (b"\r", b"\n", b"\r\n"):
                # finish current field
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

                # password state
                pwd = self._ssh_prompt_buf
                cfg = dict(self._ssh_prompt_cfg or {})
                cfg['user'] = self._ssh_prompt_user
                cfg['password'] = pwd

                # clear prompt state before connecting
                self._ssh_prompt_state = None
                self._ssh_prompt_buf = ''
                self._ssh_prompt_cfg = None

                self._last_conn_type = 'ssh'
                self._last_conn_cfg = dict(cfg)
                self._maybe_auto_start_logging()
                self._connect_ssh_cfg(cfg)
                return True

            if data in (b"\x08", b"\x7f"):
                if self._ssh_prompt_buf:
                    self._ssh_prompt_buf = self._ssh_prompt_buf[:-1]
                    # erase one char visually
                    try:
                        self.terminal.append_text("\b \b")
                    except Exception:
                        pass
                return True

            # printable character(s)
            try:
                s = data.decode(errors='ignore')
            except Exception:
                s = ''
            if not s:
                return True

            # PuTTY-style: accept only non-control characters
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

    def _load_startup_settings(self):
        try:
            settings = QSettings("IEC104_Master", "terminal_app")
            local_echo = settings.value("local_echo", False, type=bool)
            line_ending = settings.value("line_ending", "CR")
            ansi = settings.value("ansi", True, type=bool)
            font_size = settings.value("font_size", 11, type=int)
            font_family = settings.value("font_family", "Courier New")
            color_fg = settings.value("color_fg", "#00ff88")
            color_bg = settings.value("color_bg", "#000000")
            color_cursor = settings.value("color_cursor", color_fg)
            cursor_blink = settings.value("cursor_blink", True, type=bool)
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

            self.chk_local_echo.setChecked(bool(local_echo))
            idx = self.cmb_line_end.findText(str(line_ending))
            if idx >= 0:
                self.cmb_line_end.setCurrentIndex(idx)
            self.chk_ansi.setChecked(bool(ansi))
            self.spin_font.setValue(int(font_size))

            # Apply to terminal as well (in case signals weren't emitted yet)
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
                opts = {
                    'fontFamily': str(font_family),
                    'fontSize': int(font_size) + 3,
                    'foreground': str(color_fg),
                    'background': str(color_bg),
                    'cursor': str(color_cursor),
                    'cursorBlink': bool(cursor_blink),
                    'cursorStyle': cs_map.get(str(cursor_style), 'block'),
                    'copyOnSelect': bool(copy_on_select),
                    'rightClickPaste': bool(right_click_paste),
                    'drawBoldTextInBrightColors': bool(bold_as_bright),
                    'showScrollbar': bool(show_scrollbar),
                    'scrollback': int(scrollback_lines),
                    'backspaceMode': 'DEL' if str(backspace_mode).upper() == 'DEL' else 'BS',
                }
                if isinstance(ansi_palette, list) and len(ansi_palette) == 16:
                    opts['palette'] = [str(x) for x in ansi_palette]
                self.terminal.set_appearance(opts)
            except Exception:
                pass
        except Exception:
            pass

    def connect_serial(self):
        dlg = SerialDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        cfg = dlg.values()
        self._last_conn_type = 'serial'
        self._last_conn_cfg = dict(cfg)
        self._maybe_auto_start_logging()
        self._connect_serial_cfg(cfg)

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

    def connect_ssh(self):
        dlg = SSHDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        cfg = dlg.values()
        self._last_conn_type = 'ssh'
        self._last_conn_cfg = dict(cfg)
        self._maybe_auto_start_logging()
        self._connect_ssh_cfg(cfg)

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

    def poll(self):
        data = self.manager.receive()
        if data:
            # route through terminal widget handler (handles ANSI/logging)
            self.terminal.handle_incoming(data)

    def on_data_entered(self, data: bytes):
        # If we are prompting for SSH credentials (PuTTY-like), consume input locally.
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

    def on_terminal_resized(self, cols: int, rows: int):
        try:
            self.manager.resize(cols, rows)
        except Exception:
            pass

    def connect_local(self):
        session = LocalSession()
        self._last_conn_type = 'local'
        self._last_conn_cfg = {}
        self._maybe_auto_start_logging()
        def worker():
            try:
                self.manager.set_session(session)
                QTimer.singleShot(0, lambda: self.terminal.append_text("\n[Local echo connected]\n"))
            except Exception as e:
                QTimer.singleShot(0, lambda: self.terminal.append_text(f"\n[Local connect error] {e}\n"))
        threading.Thread(target=worker, daemon=True).start()

    def open_settings(self):
        dlg = SettingsDialog(self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            dlg.save()
            # apply settings immediately
            s = dlg
            self.terminal.set_local_echo(s.chk_local_echo.isChecked())
            self.terminal.set_line_ending(s.cmb_line_end.currentText())
            self.terminal.set_ansi_enabled(s.chk_ansi.isChecked())
            self.terminal.set_font_size(s.spin_font.value())

            try:
                self.terminal.set_backspace_mode('BS' if s.cmb_backspace.currentIndex() == 0 else 'DEL')
            except Exception:
                pass

            try:
                cs_map = {'Block': 'block', 'Underline': 'underline', 'Bar': 'bar'}
                opts = {
                    'fontFamily': s.font_family.currentFont().family(),
                    'fontSize': int(s.spin_font.value()) + 3,
                    'foreground': s._fg.name(),
                    'background': s._bg.name(),
                    'cursor': s._cursor.name(),
                    'cursorBlink': s.chk_cursor_blink.isChecked(),
                    'cursorStyle': cs_map.get(s.cmb_cursor_style.currentText(), 'block'),
                    'copyOnSelect': s.chk_copy_on_select.isChecked(),
                    'rightClickPaste': s.chk_right_click_paste.isChecked(),
                    'drawBoldTextInBrightColors': s.chk_bold_bright.isChecked(),
                    'showScrollbar': s.chk_show_scrollbar.isChecked(),
                    'scrollback': int(s.spin_scrollback.value()),
                    'backspaceMode': 'BS' if s.cmb_backspace.currentIndex() == 0 else 'DEL',
                }
                pal = list(getattr(s, '_palette', [])) if hasattr(s, '_palette') else []
                if isinstance(pal, list) and len(pal) == 16:
                    opts['palette'] = [str(x) for x in pal]
                self.terminal.set_appearance(opts)
            except Exception:
                pass

            # keep main controls in sync
            try:
                self.chk_local_echo.setChecked(s.chk_local_echo.isChecked())
                idx = self.cmb_line_end.findText(s.cmb_line_end.currentText())
                if idx >= 0:
                    self.cmb_line_end.setCurrentIndex(idx)
                self.chk_ansi.setChecked(s.chk_ansi.isChecked())
                self.spin_font.setValue(s.spin_font.value())
            except Exception:
                pass

    def toggle_logging(self):
        if not self.terminal._logger:
            path, _ = QFileDialog.getSaveFileName(self, "Save log file", "terminal.log", "Log Files (*.log);;All Files (*)")
            if path:
                try:
                    self.terminal.start_logging_advanced(path=path, mode='text_split', rx_path=path + '.rx.log', tx_path=path + '.tx.log')
                except Exception:
                    self.terminal.start_logging(path)
                self.btn_log.setText("Stop Logging")
        else:
            self.terminal.stop_logging()
            self.btn_log.setText("Start Logging")

    def _settings(self) -> QSettings:
        return QSettings("IEC104_Master", "terminal_app")

    def _load_profiles(self):
        s = self._settings()
        raw = s.value('profiles_json', '{}')
        try:
            self._profiles = json.loads(raw) if isinstance(raw, str) else dict(raw)
        except Exception:
            self._profiles = {}

        default_name = str(s.value('default_profile', ''))
        self.cmb_profile.blockSignals(True)
        self.cmb_profile.clear()
        self.cmb_profile.addItem('')
        for name in sorted(self._profiles.keys(), key=lambda x: x.lower()):
            self.cmb_profile.addItem(name)
        if default_name and default_name in self._profiles:
            self.cmb_profile.setCurrentText(default_name)
        self.cmb_profile.blockSignals(False)
        self._active_profile = self.cmb_profile.currentText().strip()

    def _save_profiles(self):
        s = self._settings()
        try:
            s.setValue('profiles_json', json.dumps(self._profiles))
        except Exception:
            pass

    def _current_settings_snapshot(self) -> dict:
        s = self._settings()
        snap = {
            'local_echo': s.value('local_echo', False, type=bool),
            'line_ending': s.value('line_ending', 'CR'),
            'ansi': s.value('ansi', True, type=bool),
            'font_size': s.value('font_size', 11, type=int),
            'font_family': s.value('font_family', 'Courier New'),
            'color_fg': s.value('color_fg', '#00ff88'),
            'color_bg': s.value('color_bg', '#000000'),
            'color_cursor': s.value('color_cursor', s.value('color_fg', '#00ff88')),
            'cursor_blink': s.value('cursor_blink', True, type=bool),
            'cursor_style': s.value('cursor_style', 'Block'),
            'backspace_mode': s.value('backspace_mode', 'BS'),
            'copy_on_select': s.value('copy_on_select', True, type=bool),
            'right_click_paste': s.value('right_click_paste', True, type=bool),
            'bold_as_bright': s.value('bold_as_bright', True, type=bool),
            'show_scrollbar': s.value('show_scrollbar', True, type=bool),
            'auto_log': s.value('auto_log', False, type=bool),
            'log_dir': s.value('log_dir', ''),
            'scrollback_lines': s.value('scrollback_lines', 3000, type=int),
            'ansi_palette_json': s.value('ansi_palette_json', ''),
        }
        return snap

    def rename_profile(self):
        old = (self.cmb_profile.currentText() or '').strip()
        if not old or old not in self._profiles:
            return
        new, ok = QInputDialog.getText(self, 'Rename Profile', 'New name', text=old)
        if not ok:
            return
        new = (new or '').strip()
        if not new or new == old:
            return
        if new in self._profiles:
            return
        self._profiles[new] = self._profiles.pop(old)
        self._save_profiles()
        s = self._settings()
        if str(s.value('default_profile', '')) == old:
            s.setValue('default_profile', new)
        self._load_profiles()
        self.cmb_profile.setCurrentText(new)

    def export_profiles(self):
        path, _ = QFileDialog.getSaveFileName(self, 'Export profiles', 'profiles.json', 'JSON Files (*.json);;All Files (*)')
        if not path:
            return
        try:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(self._profiles, f, indent=2)
        except Exception:
            pass

    def import_profiles(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Import profiles', '', 'JSON Files (*.json);;All Files (*)')
        if not path:
            return
        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return
            for k, v in data.items():
                if isinstance(k, str) and isinstance(v, dict):
                    self._profiles[k] = v
            self._save_profiles()
            self._load_profiles()
        except Exception:
            pass

    def apply_selected_profile(self, name: str):
        name = (name or '').strip()
        self._active_profile = name
        if not name or name not in self._profiles:
            return
        p = self._profiles.get(name) or {}
        st = p.get('settings') or {}
        s = self._settings()
        for k, v in st.items():
            try:
                s.setValue(k, v)
            except Exception:
                pass
        self._load_startup_settings()

    def save_profile(self):
        name, ok = QInputDialog.getText(self, 'Save Profile', 'Profile name')
        if not ok:
            return
        name = (name or '').strip()
        if not name:
            return

        prof = {
            'type': self._last_conn_type or 'ssh',
            'conn': dict(self._last_conn_cfg or {}),
            'settings': self._current_settings_snapshot(),
        }
        self._profiles[name] = prof
        self._save_profiles()
        self._load_profiles()
        self.cmb_profile.setCurrentText(name)

    def delete_profile(self):
        name = (self.cmb_profile.currentText() or '').strip()
        if not name:
            return
        if name in self._profiles:
            del self._profiles[name]
            self._save_profiles()
            self._load_profiles()

    def set_default_profile(self):
        name = (self.cmb_profile.currentText() or '').strip()
        if not name:
            return
        s = self._settings()
        s.setValue('default_profile', name)

    def connect_selected_profile(self):
        name = (self.cmb_profile.currentText() or '').strip()
        if not name or name not in self._profiles:
            return
        try:
            self._open_profile_in_new_window(name)
        except Exception:
            pass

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
                self.btn_log.setText('Stop Logging')
            except Exception:
                self.terminal.start_logging(base)
                self.btn_log.setText('Stop Logging')
        except Exception:
            pass
