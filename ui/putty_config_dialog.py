import json

from PyQt6.QtCore import Qt, QSettings
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QVBoxLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QComboBox,
    QPushButton,
    QCheckBox,
    QRadioButton,
    QButtonGroup,
    QListWidget,
    QListWidgetItem,
    QTreeWidget,
    QTreeWidgetItem,
    QStackedWidget,
    QWidget,
    QColorDialog,
    QFileDialog,
    QDoubleSpinBox,
)
from PyQt6.QtWidgets import QFontComboBox


class PuttyConfigDialog(QDialog):
    """PuTTY-like Configuration dialog (category tree + stacked pages).

    This dialog reads/writes profiles from QSettings (profiles_json) and returns an action.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("PortLink Configuration")
        self.resize(720, 520)

        self._settings = QSettings("IEC104_Master", "terminal_app")
        self._profiles: dict = {}

        self._result_action = "cancel"  # open/cancel
        self._result_profile_name = ""
        self._result_type = "ssh"  # ssh/serial
        self._result_conn: dict = {}

        root = QHBoxLayout()

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setMinimumWidth(210)

        self.pages = QStackedWidget()

        root.addWidget(self.tree)
        root.addWidget(self.pages, 1)

        main = QVBoxLayout()
        main.addLayout(root, 1)

        # bottom bar like PuTTY
        bottom = QHBoxLayout()
        self.btn_about = QPushButton("About")
        self.btn_help = QPushButton("Help")
        bottom.addWidget(self.btn_about)
        bottom.addWidget(self.btn_help)
        bottom.addStretch(1)
        self.btn_open = QPushButton("Open")
        self.btn_cancel = QPushButton("Cancel")
        self.btn_open.setDefault(True)
        bottom.addWidget(self.btn_open)
        bottom.addWidget(self.btn_cancel)
        main.addLayout(bottom)

        self.setLayout(main)

        self._build_pages()
        self._build_tree()

        self.tree.currentItemChanged.connect(self._on_tree_changed)
        self.btn_cancel.clicked.connect(self._cancel)
        self.btn_open.clicked.connect(self._open)

        self._load_profiles()
        self._refresh_saved_sessions()

        self._load_settings_into_ui()

        # default page
        self.tree.setCurrentItem(self._tree_items.get("Session"))

    def result(self) -> dict:
        return {
            "action": self._result_action,
            "profile": self._result_profile_name,
            "type": self._result_type,
            "conn": dict(self._result_conn or {}),
        }

    def _qsettings_apply_dict(self, d: dict):
        if not isinstance(d, dict):
            return
        for k, v in d.items():
            try:
                self._settings.setValue(str(k), v)
            except Exception:
                pass

    def _settings_dict_from_ui(self) -> dict:
        # keys must match MainWindow/SettingsDialog keys
        try:
            font_family = self.font_family.currentFont().family()
        except Exception:
            font_family = 'Courier New'

        cursor_style = self.cmb_cursor_style.currentText() or 'Block'
        backspace_mode = 'BS' if self.cmb_backspace.currentIndex() == 0 else 'DEL'

        d = {
            'font_family': font_family,
            'font_size': int(self.spin_font_size.value()),
            'cursor_blink': bool(self.chk_cursor_blink.isChecked()),
            'cursor_style': cursor_style,
            'color_fg': str(self._fg.name()),
            'color_bg': str(self._bg.name()),
            'color_cursor': str(self._cursor.name()),
            'copy_on_select': bool(self.chk_copy_on_select.isChecked()),
            'right_click_paste': bool(self.chk_right_click_paste.isChecked()),
            'bold_as_bright': bool(self.chk_bold_bright.isChecked()),
            'show_scrollbar': bool(self.chk_show_scrollbar.isChecked()),
            'scrollback_lines': int(self.spin_scrollback.value()),
            'backspace_mode': backspace_mode,
            'line_ending': str(self.cmb_line_ending.currentText() or 'CR'),
            'ansi': bool(self.chk_ansi.isChecked()),
            'local_echo': bool(self.chk_local_echo.isChecked()),
            'auto_log': bool(self.chk_auto_log.isChecked()),
            'log_dir': str(self._log_dir or ''),
            'ssh_user': str(self.ed_ssh_user.text().strip() or ''),
            'ssh_allow_agent': bool(self.chk_ssh_agent.isChecked()),
            'ssh_look_for_keys': bool(self.chk_ssh_look_keys.isChecked()),
            'ssh_keepalive': int(self.spin_ssh_keepalive.value()),
            'serial_bytesize': int(self.cmb_data_bits.currentText()),
            'serial_parity': str(self.cmb_parity.currentText()),
            'serial_stopbits': str(self.cmb_stop_bits.currentText()),
            'serial_rtscts': bool(self.chk_rtscts.isChecked()),
            'serial_dsrdtr': bool(self.chk_dsrdtr.isChecked()),
            'serial_xonxoff': bool(self.chk_xonxoff.isChecked()),
            'serial_timeout': float(self.spin_timeout.value()),
            'serial_write_timeout': float(self.spin_write_timeout.value()),
            'serial_rts': bool(self.chk_rts.isChecked()),
            'serial_dtr': bool(self.chk_dtr.isChecked()),
        }

        try:
            d['ansi_palette_json'] = json.dumps(list(self._palette))
        except Exception:
            pass

        return d

    def _load_settings_into_ui(self):
        s = self._settings
        self.chk_local_echo.setChecked(s.value('local_echo', False, type=bool))

        le = str(s.value('line_ending', 'CR'))
        idx = self.cmb_line_ending.findText(le)
        if idx >= 0:
            self.cmb_line_ending.setCurrentIndex(idx)

        self.chk_ansi.setChecked(s.value('ansi', True, type=bool))

        self.spin_font_size.setValue(s.value('font_size', 10, type=int))
        ff = s.value('font_family', 'Courier New')
        try:
            self.font_family.setCurrentFont(ff)
        except Exception:
            pass

        self._fg = QColor(str(s.value('color_fg', '#c0c0c0')))
        self._bg = QColor(str(s.value('color_bg', '#000000')))
        self._cursor = QColor(str(s.value('color_cursor', '#00ff00')))
        self._apply_color_buttons()

        self.chk_cursor_blink.setChecked(s.value('cursor_blink', False, type=bool))
        cs = str(s.value('cursor_style', 'Block'))
        idx2 = self.cmb_cursor_style.findText(cs)
        if idx2 >= 0:
            self.cmb_cursor_style.setCurrentIndex(idx2)

        bs = str(s.value('backspace_mode', 'BS')).upper()
        self.cmb_backspace.setCurrentIndex(0 if bs == 'BS' else 1)

        self.chk_copy_on_select.setChecked(s.value('copy_on_select', True, type=bool))
        self.chk_right_click_paste.setChecked(s.value('right_click_paste', True, type=bool))
        self.chk_bold_bright.setChecked(s.value('bold_as_bright', True, type=bool))
        self.chk_show_scrollbar.setChecked(s.value('show_scrollbar', True, type=bool))
        self.spin_scrollback.setValue(s.value('scrollback_lines', 3000, type=int))

        self.chk_auto_log.setChecked(s.value('auto_log', False, type=bool))
        self._log_dir = str(s.value('log_dir', ''))
        self._update_log_dir_button()

        # ssh defaults
        self.ed_ssh_user.setText(str(s.value('ssh_user', '')))
        self.chk_ssh_agent.setChecked(s.value('ssh_allow_agent', True, type=bool))
        self.chk_ssh_look_keys.setChecked(s.value('ssh_look_for_keys', True, type=bool))
        self.spin_ssh_keepalive.setValue(s.value('ssh_keepalive', 30, type=int))

        # serial defaults
        self.cmb_data_bits.setCurrentText(str(s.value('serial_bytesize', 8, type=int)))
        par = str(s.value('serial_parity', 'None'))
        ip = self.cmb_parity.findText(par)
        if ip >= 0:
            self.cmb_parity.setCurrentIndex(ip)
        sb = str(s.value('serial_stopbits', '1'))
        isb = self.cmb_stop_bits.findText(sb)
        if isb >= 0:
            self.cmb_stop_bits.setCurrentIndex(isb)
        self.chk_rtscts.setChecked(s.value('serial_rtscts', False, type=bool))
        self.chk_dsrdtr.setChecked(s.value('serial_dsrdtr', False, type=bool))
        self.chk_xonxoff.setChecked(s.value('serial_xonxoff', False, type=bool))
        try:
            self.spin_timeout.setValue(float(s.value('serial_timeout', 0.10)))
        except Exception:
            self.spin_timeout.setValue(0.10)
        try:
            self.spin_write_timeout.setValue(float(s.value('serial_write_timeout', 0.0)))
        except Exception:
            self.spin_write_timeout.setValue(0.0)
        self.chk_rts.setChecked(s.value('serial_rts', False, type=bool))
        self.chk_dtr.setChecked(s.value('serial_dtr', False, type=bool))

        # palette
        try:
            raw = s.value('ansi_palette_json', '')
            if raw:
                arr = json.loads(raw) if isinstance(raw, str) else list(raw)
                if isinstance(arr, list) and len(arr) == 16:
                    self._palette = [str(x) for x in arr]
        except Exception:
            pass
        self._apply_palette_buttons()

    # ---------------- UI construction ----------------

    def _build_pages(self):
        self._tree_items = {}
        self._page_index = {}

        # Session page
        self.page_session = QWidget()
        lay = QVBoxLayout()

        title = QLabel("Basic options for your PuTTY session")
        title.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        lay.addWidget(title)

        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Host Name (or IP address)"))
        self.ed_host = QLineEdit("")
        row1.addWidget(self.ed_host, 1)
        row1.addWidget(QLabel("Port"))
        self.spin_port = QSpinBox()
        self.spin_port.setRange(1, 65535)
        self.spin_port.setValue(22)
        row1.addWidget(self.spin_port)
        lay.addLayout(row1)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Connection type:"))
        self.rb_ssh = QRadioButton("SSH")
        self.rb_serial = QRadioButton("Serial")
        self.rb_ssh.setChecked(True)
        self._conn_group = QButtonGroup(self)
        self._conn_group.addButton(self.rb_ssh)
        self._conn_group.addButton(self.rb_serial)
        row2.addWidget(self.rb_ssh)
        row2.addWidget(self.rb_serial)
        row2.addStretch(1)
        lay.addLayout(row2)

        # Serial extra row (shown always; PuTTY shows it in Serial category, but keep simple)
        row_serial = QHBoxLayout()
        row_serial.addWidget(QLabel("Serial line"))
        self.ed_serial_port = QLineEdit("COM3")
        row_serial.addWidget(self.ed_serial_port)
        row_serial.addWidget(QLabel("Speed"))
        self.cmb_serial_baud = QComboBox()
        for b in [1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200, 230400, 460800, 921600]:
            self.cmb_serial_baud.addItem(str(b))
        self.cmb_serial_baud.setCurrentText("115200")
        row_serial.addWidget(self.cmb_serial_baud)
        row_serial.addStretch(1)
        lay.addLayout(row_serial)

        row_saved = QHBoxLayout()
        row_saved.addWidget(QLabel("Saved Sessions"))
        row_saved.addStretch(1)
        lay.addLayout(row_saved)

        content = QHBoxLayout()
        self.lst_sessions = QListWidget()
        self.lst_sessions.setMinimumWidth(260)
        content.addWidget(self.lst_sessions, 1)

        right = QVBoxLayout()
        self.ed_session_name = QLineEdit("")
        self.ed_session_name.setPlaceholderText("Session name")
        right.addWidget(self.ed_session_name)

        self.btn_load = QPushButton("Load")
        self.btn_save = QPushButton("Save")
        self.btn_delete = QPushButton("Delete")
        right.addWidget(self.btn_load)
        right.addWidget(self.btn_save)
        right.addWidget(self.btn_delete)
        right.addStretch(1)
        content.addLayout(right)
        lay.addLayout(content, 1)

        self.page_session.setLayout(lay)

        # Logging page
        self.page_logging = QWidget()
        llog = QVBoxLayout()
        llog.addWidget(QLabel('Logging'))
        self.chk_auto_log = QCheckBox('Auto logging')
        self.btn_log_dir = QPushButton('Log folder')
        self._log_dir = ''
        self.btn_log_dir.clicked.connect(self._pick_log_dir)
        llog.addWidget(self.chk_auto_log)
        llog.addWidget(self.btn_log_dir)
        llog.addStretch(1)
        self.page_logging.setLayout(llog)

        # Terminal/Keyboard page
        self.page_terminal_keyboard = QWidget()
        ltk = QVBoxLayout()
        ltk.addWidget(QLabel('Terminal / Keyboard'))
        self.chk_local_echo = QCheckBox('Local Echo')
        ltk.addWidget(self.chk_local_echo)
        rowle = QHBoxLayout()
        rowle.addWidget(QLabel('Line ending'))
        self.cmb_line_ending = QComboBox()
        self.cmb_line_ending.addItems(['CR', 'LF', 'CRLF'])
        rowle.addWidget(self.cmb_line_ending)
        rowle.addStretch(1)
        ltk.addLayout(rowle)
        self.chk_ansi = QCheckBox('ANSI')
        ltk.addWidget(self.chk_ansi)
        rowbs = QHBoxLayout()
        rowbs.addWidget(QLabel('Backspace'))
        self.cmb_backspace = QComboBox()
        self.cmb_backspace.addItems(['Backspace (BS)', 'Delete (DEL)'])
        rowbs.addWidget(self.cmb_backspace)
        rowbs.addStretch(1)
        ltk.addLayout(rowbs)
        ltk.addStretch(1)
        self.page_terminal_keyboard.setLayout(ltk)

        # Window/Appearance page
        self.page_window_appearance = QWidget()
        lap = QVBoxLayout()
        lap.addWidget(QLabel('Window / Appearance'))
        rowf = QHBoxLayout()
        rowf.addWidget(QLabel('Font'))
        self.font_family = QFontComboBox()
        rowf.addWidget(self.font_family, 1)
        rowf.addWidget(QLabel('Size'))
        self.spin_font_size = QSpinBox()
        self.spin_font_size.setRange(6, 72)
        rowf.addWidget(self.spin_font_size)
        lap.addLayout(rowf)

        rowc = QHBoxLayout()
        self.btn_fg = QPushButton('Text color')
        self.btn_bg = QPushButton('Background')
        self.btn_cursor = QPushButton('Cursor')
        self._fg = QColor('#00ff88')
        self._bg = QColor('#000000')
        self._cursor = QColor('#00ff88')
        self.btn_fg.clicked.connect(lambda: self._pick_color('fg'))
        self.btn_bg.clicked.connect(lambda: self._pick_color('bg'))
        self.btn_cursor.clicked.connect(lambda: self._pick_color('cursor'))
        rowc.addWidget(self.btn_fg)
        rowc.addWidget(self.btn_bg)
        rowc.addWidget(self.btn_cursor)
        rowc.addStretch(1)
        lap.addLayout(rowc)

        rowcur = QHBoxLayout()
        self.chk_cursor_blink = QCheckBox('Cursor blink')
        self.cmb_cursor_style = QComboBox()
        self.cmb_cursor_style.addItems(['Block', 'Underline', 'Bar'])
        rowcur.addWidget(self.chk_cursor_blink)
        rowcur.addWidget(QLabel('Cursor style'))
        rowcur.addWidget(self.cmb_cursor_style)
        rowcur.addStretch(1)
        lap.addLayout(rowcur)
        lap.addStretch(1)
        self.page_window_appearance.setLayout(lap)

        # Window/Behaviour page
        self.page_window_behaviour = QWidget()
        lwb = QVBoxLayout()
        lwb.addWidget(QLabel('Window / Behaviour'))
        self.chk_bold_bright = QCheckBox('Bold as bright')
        self.chk_show_scrollbar = QCheckBox('Show scrollbar')
        rowsb = QHBoxLayout()
        rowsb.addWidget(QLabel('Scrollback lines'))
        self.spin_scrollback = QSpinBox()
        self.spin_scrollback.setRange(100, 200000)
        self.spin_scrollback.setSingleStep(500)
        rowsb.addWidget(self.spin_scrollback)
        rowsb.addStretch(1)
        lwb.addWidget(self.chk_bold_bright)
        lwb.addWidget(self.chk_show_scrollbar)
        lwb.addLayout(rowsb)
        lwb.addStretch(1)
        self.page_window_behaviour.setLayout(lwb)

        # Window/Selection page
        self.page_window_selection = QWidget()
        lws = QVBoxLayout()
        lws.addWidget(QLabel('Window / Selection'))
        self.chk_copy_on_select = QCheckBox('Copy on select')
        self.chk_right_click_paste = QCheckBox('Right-click paste')
        lws.addWidget(self.chk_copy_on_select)
        lws.addWidget(self.chk_right_click_paste)
        lws.addStretch(1)
        self.page_window_selection.setLayout(lws)

        # Window/Colours page (ANSI palette)
        self.page_window_colours = QWidget()
        lwc = QVBoxLayout()
        lwc.addWidget(QLabel('Window / Colours'))
        self._palette = [
            '#000000', '#cd0000', '#00cd00', '#cdcd00',
            '#0000ee', '#cd00cd', '#00cdcd', '#e5e5e5',
            '#7f7f7f', '#ff0000', '#00ff00', '#ffff00',
            '#5c5cff', '#ff00ff', '#00ffff', '#ffffff',
        ]
        self._palette_buttons = []
        lwc.addWidget(QLabel('ANSI Palette (16 colors)'))
        for r in range(4):
            rowp = QHBoxLayout()
            for c in range(4):
                i = r * 4 + c
                b = QPushButton(str(i))
                b.setMinimumWidth(34)
                b.clicked.connect(lambda _=False, idx=i: self._pick_palette(idx))
                self._palette_buttons.append(b)
                rowp.addWidget(b)
            rowp.addStretch(1)
            lwc.addLayout(rowp)
        lwc.addStretch(1)
        self.page_window_colours.setLayout(lwc)

        # Connection/SSH page
        self.page_connection_ssh = QWidget()
        lssh = QVBoxLayout()
        lssh.addWidget(QLabel('Connection / SSH'))
        rowu = QHBoxLayout()
        rowu.addWidget(QLabel('User'))
        self.ed_ssh_user = QLineEdit('')
        rowu.addWidget(self.ed_ssh_user)
        rowu.addStretch(1)
        lssh.addLayout(rowu)

        rowpw = QHBoxLayout()
        rowpw.addWidget(QLabel('Password'))
        self.ed_ssh_password = QLineEdit('')
        try:
            self.ed_ssh_password.setEchoMode(QLineEdit.EchoMode.Password)
        except Exception:
            pass
        rowpw.addWidget(self.ed_ssh_password)
        rowpw.addStretch(1)
        lssh.addLayout(rowpw)
        self.chk_ssh_agent = QCheckBox('Allow SSH agent')
        self.chk_ssh_look_keys = QCheckBox('Look for keys')
        self.chk_ssh_agent.setChecked(True)
        self.chk_ssh_look_keys.setChecked(True)
        lssh.addWidget(self.chk_ssh_agent)
        lssh.addWidget(self.chk_ssh_look_keys)
        rowk = QHBoxLayout()
        rowk.addWidget(QLabel('Keepalive (s)'))
        self.spin_ssh_keepalive = QSpinBox()
        self.spin_ssh_keepalive.setRange(0, 3600)
        self.spin_ssh_keepalive.setValue(30)
        rowk.addWidget(self.spin_ssh_keepalive)
        rowk.addStretch(1)
        lssh.addLayout(rowk)
        lssh.addStretch(1)
        self.page_connection_ssh.setLayout(lssh)

        # Connection/Serial page
        self.page_connection_serial = QWidget()
        lser = QVBoxLayout()
        lser.addWidget(QLabel('Connection / Serial'))

        row3 = QHBoxLayout()
        row3.addWidget(QLabel('Data bits'))
        self.cmb_data_bits = QComboBox()
        for n in [5, 6, 7, 8]:
            self.cmb_data_bits.addItem(str(n))
        self.cmb_data_bits.setCurrentText('8')
        row3.addWidget(self.cmb_data_bits)
        row3.addWidget(QLabel('Parity'))
        self.cmb_parity = QComboBox()
        self.cmb_parity.addItems(['None', 'Even', 'Odd', 'Mark', 'Space'])
        self.cmb_parity.setCurrentText('None')
        row3.addWidget(self.cmb_parity)
        row3.addWidget(QLabel('Stop bits'))
        self.cmb_stop_bits = QComboBox()
        self.cmb_stop_bits.addItems(['1', '1.5', '2'])
        self.cmb_stop_bits.setCurrentText('1')
        row3.addWidget(self.cmb_stop_bits)
        row3.addStretch(1)
        lser.addLayout(row3)

        row4 = QHBoxLayout()
        row4.addWidget(QLabel('Flow control'))
        self.chk_rtscts = QCheckBox('RTS/CTS')
        self.chk_dsrdtr = QCheckBox('DSR/DTR')
        self.chk_xonxoff = QCheckBox('XON/XOFF')
        row4.addWidget(self.chk_rtscts)
        row4.addWidget(self.chk_dsrdtr)
        row4.addWidget(self.chk_xonxoff)
        row4.addStretch(1)
        lser.addLayout(row4)

        row5 = QHBoxLayout()
        row5.addWidget(QLabel('Timeout (s)'))
        self.spin_timeout = QDoubleSpinBox()
        self.spin_timeout.setRange(0.0, 60.0)
        self.spin_timeout.setDecimals(2)
        self.spin_timeout.setSingleStep(0.1)
        self.spin_timeout.setValue(0.10)
        row5.addWidget(self.spin_timeout)
        row5.addWidget(QLabel('Write timeout (s)'))
        self.spin_write_timeout = QDoubleSpinBox()
        self.spin_write_timeout.setRange(0.0, 60.0)
        self.spin_write_timeout.setDecimals(2)
        self.spin_write_timeout.setSingleStep(0.1)
        self.spin_write_timeout.setValue(0.0)
        row5.addWidget(self.spin_write_timeout)
        row5.addStretch(1)
        lser.addLayout(row5)

        row6 = QHBoxLayout()
        row6.addWidget(QLabel('Line state'))
        self.chk_rts = QCheckBox('RTS')
        self.chk_dtr = QCheckBox('DTR')
        row6.addWidget(self.chk_rts)
        row6.addWidget(self.chk_dtr)
        row6.addStretch(1)
        lser.addLayout(row6)

        lser.addStretch(1)
        self.page_connection_serial.setLayout(lser)

        self._add_page("Session", self.page_session)
        self._add_page("Logging", self.page_logging)
        self._add_page("Terminal/Keyboard", self.page_terminal_keyboard)
        self._add_page("Window/Appearance", self.page_window_appearance)
        self._add_page("Window/Behaviour", self.page_window_behaviour)
        self._add_page("Window/Selection", self.page_window_selection)
        self._add_page("Window/Colours", self.page_window_colours)
        self._add_page("Connection/SSH", self.page_connection_ssh)
        self._add_page("Connection/Serial", self.page_connection_serial)

        self.btn_load.clicked.connect(self._load_clicked)
        self.btn_save.clicked.connect(self._save_clicked)
        self.btn_delete.clicked.connect(self._delete_clicked)
        self.lst_sessions.itemSelectionChanged.connect(self._on_session_selected)

    def _pick_log_dir(self):
        path = QFileDialog.getExistingDirectory(self, 'Select log folder', self._log_dir or '')
        if path:
            self._log_dir = path
            self._update_log_dir_button()

    def _update_log_dir_button(self):
        if self._log_dir:
            self.btn_log_dir.setText(f'Log folder ({self._log_dir})')
        else:
            self.btn_log_dir.setText('Log folder')

    def _pick_color(self, which: str):
        cur = self._fg if which == 'fg' else self._bg if which == 'bg' else self._cursor
        col = QColorDialog.getColor(cur, self, 'Select color')
        if not col.isValid():
            return
        if which == 'fg':
            self._fg = col
        elif which == 'bg':
            self._bg = col
        else:
            self._cursor = col
        self._apply_color_buttons()

    def _apply_color_buttons(self):
        try:
            self.btn_fg.setText(f'Text color ({self._fg.name()})')
            self.btn_bg.setText(f'Background ({self._bg.name()})')
            self.btn_cursor.setText(f'Cursor ({self._cursor.name()})')
        except Exception:
            pass

    def _pick_palette(self, idx: int):
        try:
            cur = QColor(self._palette[int(idx)])
        except Exception:
            cur = QColor('#000000')
        col = QColorDialog.getColor(cur, self, f'Select ANSI color {idx}')
        if not col.isValid():
            return
        self._palette[int(idx)] = col.name()
        self._apply_palette_buttons()

    def _apply_palette_buttons(self):
        for i, b in enumerate(getattr(self, '_palette_buttons', [])):
            try:
                b.setStyleSheet(f"QPushButton {{ background-color: {self._palette[i]}; }}")
                b.setToolTip(self._palette[i])
            except Exception:
                pass

    def _add_page(self, key: str, widget: QWidget):
        idx = self.pages.addWidget(widget)
        self._page_index[key] = idx

    def _build_tree(self):
        self.tree.clear()

        def add_item(parent: QTreeWidgetItem | None, text: str, page_key: str | None = None) -> QTreeWidgetItem:
            it = QTreeWidgetItem([text])
            if page_key:
                it.setData(0, Qt.ItemDataRole.UserRole, page_key)
            if parent is None:
                self.tree.addTopLevelItem(it)
            else:
                parent.addChild(it)
            return it

        self._tree_items = {}

        it_session = add_item(None, "Session", "Session")
        self._tree_items["Session"] = it_session
        it_logging = add_item(it_session, "Logging", "Logging")
        self._tree_items["Logging"] = it_logging

        it_terminal = add_item(None, "Terminal", None)
        it_keyboard = add_item(it_terminal, "Keyboard", "Terminal/Keyboard")
        self._tree_items["Terminal/Keyboard"] = it_keyboard

        it_window = add_item(None, "Window", None)
        it_app = add_item(it_window, "Appearance", "Window/Appearance")
        it_beh = add_item(it_window, "Behaviour", "Window/Behaviour")
        it_sel = add_item(it_window, "Selection", "Window/Selection")
        it_col = add_item(it_window, "Colours", "Window/Colours")
        self._tree_items["Window/Appearance"] = it_app
        self._tree_items["Window/Behaviour"] = it_beh
        self._tree_items["Window/Selection"] = it_sel
        self._tree_items["Window/Colours"] = it_col

        it_conn = add_item(None, "Connection", None)
        it_ssh = add_item(it_conn, "SSH", "Connection/SSH")
        it_ser = add_item(it_conn, "Serial", "Connection/Serial")
        self._tree_items["Connection/SSH"] = it_ssh
        self._tree_items["Connection/Serial"] = it_ser

        self.tree.expandAll()

    # ---------------- data + actions ----------------

    def _load_profiles(self):
        raw = self._settings.value('profiles_json', '{}')
        try:
            self._profiles = json.loads(raw) if isinstance(raw, str) else dict(raw)
        except Exception:
            self._profiles = {}

    def _save_profiles(self):
        try:
            self._settings.setValue('profiles_json', json.dumps(self._profiles))
        except Exception:
            pass

    def _refresh_saved_sessions(self):
        self.lst_sessions.clear()
        for name in sorted(self._profiles.keys(), key=lambda x: x.lower()):
            self.lst_sessions.addItem(QListWidgetItem(name))

    def _on_tree_changed(self, current: QTreeWidgetItem, _prev: QTreeWidgetItem | None):
        if not current:
            return
        key = current.data(0, Qt.ItemDataRole.UserRole)
        if not key:
            return
        idx = self._page_index.get(str(key))
        if idx is not None:
            self.pages.setCurrentIndex(int(idx))

    def _on_session_selected(self):
        it = self.lst_sessions.currentItem()
        if not it:
            return
        self.ed_session_name.setText(it.text())

    def _load_clicked(self):
        name = (self.ed_session_name.text() or '').strip()
        if not name:
            it = self.lst_sessions.currentItem()
            name = (it.text() if it else '').strip()
        if not name or name not in self._profiles:
            return
        prof = self._profiles.get(name) or {}
        ctype = str(prof.get('type') or 'ssh')
        conn = dict(prof.get('conn') or {})
        st = dict(prof.get('settings') or {})

        if ctype == 'serial':
            self.rb_serial.setChecked(True)
            self.ed_serial_port.setText(str(conn.get('port', 'COM3')))
            self.cmb_serial_baud.setCurrentText(str(conn.get('baudrate', 115200)))
        else:
            self.rb_ssh.setChecked(True)
            self.ed_host.setText(str(conn.get('host', '')))
            try:
                self.spin_port.setValue(int(conn.get('port', 22)))
            except Exception:
                self.spin_port.setValue(22)

        # Apply saved settings snapshot into QSettings and UI
        if isinstance(st, dict) and st:
            self._qsettings_apply_dict(st)
            self._load_settings_into_ui()

    def _save_clicked(self):
        name = (self.ed_session_name.text() or '').strip()
        if not name:
            return

        if self.rb_serial.isChecked():
            ctype = 'serial'
            conn = {
                'port': self.ed_serial_port.text().strip(),
                'baudrate': int(self.cmb_serial_baud.currentText()),
            }
        else:
            ctype = 'ssh'
            conn = {
                'host': self.ed_host.text().strip(),
                'port': int(self.spin_port.value()),
            }

        settings_snapshot = self._settings_dict_from_ui()
        self._profiles[name] = {
            'type': ctype,
            'conn': conn,
            'settings': settings_snapshot,
        }
        self._save_profiles()
        self._load_profiles()
        self._refresh_saved_sessions()

    def _delete_clicked(self):
        name = (self.ed_session_name.text() or '').strip()
        if not name:
            it = self.lst_sessions.currentItem()
            name = (it.text() if it else '').strip()
        if not name:
            return
        if name in self._profiles:
            del self._profiles[name]
            self._save_profiles()
            self._load_profiles()
            self._refresh_saved_sessions()

    def _open(self):
        self._result_action = 'open'
        self._result_profile_name = (self.ed_session_name.text() or '').strip()

        # apply current UI settings into QSettings so MainWindow picks them up immediately
        try:
            self._qsettings_apply_dict(self._settings_dict_from_ui())
        except Exception:
            pass

        if self.rb_serial.isChecked():
            self._result_type = 'serial'
            self._result_conn = {
                'port': self.ed_serial_port.text().strip(),
                'baudrate': int(self.cmb_serial_baud.currentText()),
            }
        else:
            self._result_type = 'ssh'
            self._result_conn = {
                'host': self.ed_host.text().strip(),
                'port': int(self.spin_port.value()),
                'user': str(self.ed_ssh_user.text().strip() or ''),
                'password': str(self.ed_ssh_password.text()),
                'allow_agent': bool(self.chk_ssh_agent.isChecked()),
                'look_for_keys': bool(self.chk_ssh_look_keys.isChecked()),
                'keepalive': int(self.spin_ssh_keepalive.value()),
            }

        self.accept()

    def _cancel(self):
        self._result_action = 'cancel'
        self.reject()
