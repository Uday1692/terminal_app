import sys
import json
import os
import traceback
import faulthandler

from PyQt6.QtWidgets import QApplication

from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QDialog, QMessageBox

from ui.putty_config_dialog import PuttyConfigDialog
from ui.terminal_session_window import TerminalSessionWindow


def _portlink_log_path() -> str:
    try:
        d = os.path.dirname(os.path.abspath(__file__))
        return os.path.join(d, 'portlink_startup.log')
    except Exception:
        return 'portlink_startup.log'


_LOG_PATH = _portlink_log_path()


def _debug_enabled() -> bool:
    try:
        return str(os.environ.get('PORTLINK_DEBUG') or '').strip().lower() in ('1', 'true', 'yes', 'on')
    except Exception:
        return False


class _Tee:
    def __init__(self, *streams):
        self._streams = [s for s in streams if s is not None]

    def write(self, data):
        for s in self._streams:
            try:
                s.write(data)
                s.flush()
            except Exception:
                pass

    def flush(self):
        for s in self._streams:
            try:
                s.flush()
            except Exception:
                pass


try:
    _log_fp = open(_LOG_PATH, 'a', encoding='utf-8', errors='replace')
except Exception:
    _log_fp = None

try:
    if _log_fp is not None:
        sys.stderr = _Tee(sys.stderr, _log_fp)
        sys.stdout = _Tee(sys.stdout, _log_fp)
        faulthandler.enable(file=_log_fp)
except Exception:
    pass


def _format_exc(etype, value, tb) -> str:
    try:
        return ''.join(traceback.format_exception(etype, value, tb))
    except Exception:
        try:
            return str(value)
        except Exception:
            return 'Unknown error'


def _excepthook(etype, value, tb):
    msg = _format_exc(etype, value, tb)
    try:
        print(msg, file=sys.stderr)
    except Exception:
        pass
    try:
        QMessageBox.critical(None, 'PortLink unhandled error', msg)
    except Exception:
        pass


sys.excepthook = _excepthook


try:
    app = QApplication(sys.argv)
except Exception:
    # QApplication construction can fail before we can show any Qt UI.
    msg = _format_exc(*sys.exc_info())
    try:
        print(msg, file=sys.stderr)
    except Exception:
        pass
    raise
try:
    app.setApplicationName("PortLink")
    app.setOrganizationName("IEC104_Master")
except Exception:
    pass

try:
    session_windows: list[TerminalSessionWindow] = []
    s = QSettings("IEC104_Master", "terminal_app")

    while True:
        dlg = PuttyConfigDialog()
        rc = dlg.exec()
        if rc != QDialog.DialogCode.Accepted:
            break

        res = dlg.result()
        if not isinstance(res, dict) or res.get('action') != 'open':
            continue

        # Prefer saved session if user typed/selected a saved name that exists
        profile_name = str(res.get('profile') or '').strip()
        profile = None
        if profile_name:
            try:
                raw = s.value('profiles_json', '{}')
                profiles = json.loads(raw) if isinstance(raw, str) else dict(raw)
                if isinstance(profiles, dict) and profile_name in profiles:
                    profile = profiles.get(profile_name) or None
            except Exception:
                profile = None

        if isinstance(profile, dict):
            conn_type = str(profile.get('type') or '')
            conn_cfg = dict(profile.get('conn') or {})
            # Apply profile settings into QSettings so the new terminal window picks them up.
            st = dict(profile.get('settings') or {})
            for k, v in st.items():
                try:
                    s.setValue(str(k), v)
                except Exception:
                    pass
        else:
            conn_type = str(res.get('type') or '')
            conn_cfg = dict(res.get('conn') or {})

        try:
            try:
                simple = str(os.environ.get('PORTLINK_SIMPLE_WINDOW') or '').strip().lower() in (
                    '1', 'true', 'yes', 'on'
                )
            except Exception:
                simple = False

            try:
                min_session = str(os.environ.get('PORTLINK_MIN_SESSION') or '').strip().lower() in (
                    '1', 'true', 'yes', 'on'
                )
            except Exception:
                min_session = False

            if _debug_enabled():
                try:
                    print(
                        f"[PortLink] creating session window: simple={simple} min_session={min_session} conn_type={conn_type}",
                        file=sys.stderr,
                    )
                except Exception:
                    pass

            if simple:
                from PyQt6.QtWidgets import QMainWindow, QLabel
                w = QMainWindow()
                w.setWindowTitle('PortLink (simple window)')
                w.setCentralWidget(QLabel('Simple window mode (no terminal backend).'))
            else:
                w = TerminalSessionWindow(conn_type=conn_type, conn_cfg={}, profile_name=profile_name)

            if _debug_enabled():
                try:
                    print("[PortLink] calling w.show()", file=sys.stderr)
                except Exception:
                    pass
            w.show()

            if _debug_enabled():
                try:
                    print("[PortLink] w.show() returned", file=sys.stderr)
                except Exception:
                    pass
            session_windows.append(w)

            if not simple:
                if conn_type == 'ssh' and hasattr(w, 'connect_ssh_putty_style'):
                    w.connect_ssh_putty_style(conn_cfg)
                elif conn_type == 'serial' and hasattr(w, '_connect_serial_cfg'):
                    w._connect_serial_cfg(conn_cfg)
        except Exception:
            msg = _format_exc(*sys.exc_info())
            try:
                QMessageBox.critical(None, 'PortLink session error', msg)
            except Exception:
                pass
            continue

    # If user cancelled and there are open sessions, keep them running.
    if session_windows:
        sys.exit(app.exec())
    sys.exit(0)
except Exception:
    msg = _format_exc(*sys.exc_info())
    try:
        QMessageBox.critical(None, 'PortLink startup error', msg)
    except Exception:
        pass
    sys.exit(1)
