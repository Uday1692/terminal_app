from PyQt6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QCheckBox, QComboBox, QSpinBox, QPushButton, QColorDialog, QFileDialog
from PyQt6.QtWidgets import QFontComboBox
from PyQt6.QtGui import QColor
from PyQt6.QtCore import QSettings

class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Terminal Settings")
        self.settings = QSettings("IEC104_Master", "terminal_app")

        self.chk_local_echo = QCheckBox("Local Echo")
        self.cmb_line_end = QComboBox()
        self.cmb_line_end.addItems(["CR", "LF", "CRLF"])
        self.chk_ansi = QCheckBox("ANSI Colors")
        self.spin_font = QSpinBox()
        self.spin_font.setRange(6, 28)

        self.font_family = QFontComboBox()

        self.btn_fg = QPushButton("Text color")
        self.btn_bg = QPushButton("Background")
        self.btn_cursor = QPushButton("Cursor")
        self._fg = QColor("#00ff88")
        self._bg = QColor("#000000")
        self._cursor = QColor("#00ff88")

        self.chk_cursor_blink = QCheckBox("Cursor blink")
        self.cmb_cursor_style = QComboBox()
        self.cmb_cursor_style.addItems(["Block", "Underline", "Bar"])

        self.cmb_backspace = QComboBox()
        self.cmb_backspace.addItems(["Backspace (BS)", "Delete (DEL)"])

        self.chk_copy_on_select = QCheckBox("Copy on select")
        self.chk_right_click_paste = QCheckBox("Right-click paste")
        self.chk_bold_bright = QCheckBox("Bold as bright")
        self.chk_show_scrollbar = QCheckBox("Show scrollbar")

        self.chk_auto_log = QCheckBox("Auto logging")
        self.ed_log_dir = QPushButton("Log folder")
        self._log_dir = ""

        self.spin_scrollback = QSpinBox()
        self.spin_scrollback.setRange(100, 200000)
        self.spin_scrollback.setSingleStep(500)

        self._palette = [
            '#000000', '#cd0000', '#00cd00', '#cdcd00',
            '#0000ee', '#cd00cd', '#00cdcd', '#e5e5e5',
            '#7f7f7f', '#ff0000', '#00ff00', '#ffff00',
            '#5c5cff', '#ff00ff', '#00ffff', '#ffffff',
        ]
        self._palette_buttons = []

        self.load()

        self.btn_fg.clicked.connect(lambda: self._pick_color('fg'))
        self.btn_bg.clicked.connect(lambda: self._pick_color('bg'))
        self.btn_cursor.clicked.connect(lambda: self._pick_color('cursor'))
        self.ed_log_dir.clicked.connect(self._pick_log_dir)

        btn_ok = QPushButton("OK")
        btn_cancel = QPushButton("Cancel")
        btn_ok.clicked.connect(self.accept)
        btn_cancel.clicked.connect(self.reject)

        layout = QVBoxLayout()
        layout.addWidget(self.chk_local_echo)
        row = QHBoxLayout()
        row.addWidget(QLabel("Line Ending"))
        row.addWidget(self.cmb_line_end)
        layout.addLayout(row)
        layout.addWidget(self.chk_ansi)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Font Size"))
        row2.addWidget(self.spin_font)
        layout.addLayout(row2)

        row_font = QHBoxLayout()
        row_font.addWidget(QLabel("Font"))
        row_font.addWidget(self.font_family)
        layout.addLayout(row_font)

        row_colors = QHBoxLayout()
        row_colors.addWidget(self.btn_fg)
        row_colors.addWidget(self.btn_bg)
        row_colors.addWidget(self.btn_cursor)
        layout.addLayout(row_colors)

        row_cursor = QHBoxLayout()
        row_cursor.addWidget(self.chk_cursor_blink)
        row_cursor.addWidget(QLabel("Cursor style"))
        row_cursor.addWidget(self.cmb_cursor_style)
        layout.addLayout(row_cursor)

        row_keys = QHBoxLayout()
        row_keys.addWidget(QLabel("Backspace"))
        row_keys.addWidget(self.cmb_backspace)
        row_keys.addStretch(1)
        layout.addLayout(row_keys)

        row_beh = QHBoxLayout()
        row_beh.addWidget(self.chk_copy_on_select)
        row_beh.addWidget(self.chk_right_click_paste)
        row_beh.addWidget(self.chk_bold_bright)
        row_beh.addWidget(self.chk_show_scrollbar)
        row_beh.addStretch(1)
        layout.addLayout(row_beh)

        row_log = QHBoxLayout()
        row_log.addWidget(self.chk_auto_log)
        row_log.addWidget(self.ed_log_dir)
        row_log.addStretch(1)
        layout.addLayout(row_log)

        row_scroll = QHBoxLayout()
        row_scroll.addWidget(QLabel('Scrollback lines'))
        row_scroll.addWidget(self.spin_scrollback)
        row_scroll.addStretch(1)
        layout.addLayout(row_scroll)

        layout.addWidget(QLabel('ANSI Palette (16 colors)'))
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
            layout.addLayout(rowp)
        btn_row = QHBoxLayout()
        btn_row.addWidget(btn_ok)
        btn_row.addWidget(btn_cancel)
        layout.addLayout(btn_row)
        self.setLayout(layout)

    def _pick_color(self, which: str):
        current = self._fg if which == 'fg' else self._bg if which == 'bg' else self._cursor
        col = QColorDialog.getColor(current, self, "Select color")
        if not col.isValid():
            return
        if which == 'fg':
            self._fg = col
            self.btn_fg.setText(f"Text color ({col.name()})")
        elif which == 'bg':
            self._bg = col
            self.btn_bg.setText(f"Background ({col.name()})")
        else:
            self._cursor = col
            self.btn_cursor.setText(f"Cursor ({col.name()})")

    def _pick_log_dir(self):
        path = QFileDialog.getExistingDirectory(self, "Select log folder", self._log_dir or "")
        if path:
            self._log_dir = path
            self.ed_log_dir.setText(f"Log folder ({path})")

    def _pick_palette(self, idx: int):
        try:
            cur = QColor(self._palette[int(idx)])
        except Exception:
            cur = QColor('#000000')
        col = QColorDialog.getColor(cur, self, f"Select ANSI color {idx}")
        if not col.isValid():
            return
        self._palette[int(idx)] = col.name()
        self._apply_palette_buttons()

    def _apply_palette_buttons(self):
        for i, b in enumerate(self._palette_buttons):
            try:
                b.setStyleSheet(f"QPushButton {{ background-color: {self._palette[i]}; }}")
                b.setToolTip(self._palette[i])
            except Exception:
                pass

    def load(self):
        self.chk_local_echo.setChecked(self.settings.value("local_echo", False, type=bool))
        le = self.settings.value("line_ending", "CR")
        idx = self.cmb_line_end.findText(le)
        if idx >= 0:
            self.cmb_line_end.setCurrentIndex(idx)
        self.chk_ansi.setChecked(self.settings.value("ansi", True, type=bool))
        self.spin_font.setValue(self.settings.value("font_size", 11, type=int))

        ff = self.settings.value("font_family", "Courier New")
        try:
            self.font_family.setCurrentFont(ff)
        except Exception:
            pass

        self._fg = QColor(self.settings.value("color_fg", "#00ff88"))
        self._bg = QColor(self.settings.value("color_bg", "#000000"))
        self._cursor = QColor(self.settings.value("color_cursor", self._fg.name()))
        self.btn_fg.setText(f"Text color ({self._fg.name()})")
        self.btn_bg.setText(f"Background ({self._bg.name()})")
        self.btn_cursor.setText(f"Cursor ({self._cursor.name()})")

        self.chk_cursor_blink.setChecked(self.settings.value("cursor_blink", True, type=bool))
        cs = self.settings.value("cursor_style", "Block")
        idx2 = self.cmb_cursor_style.findText(cs)
        if idx2 >= 0:
            self.cmb_cursor_style.setCurrentIndex(idx2)

        bs_mode = self.settings.value("backspace_mode", "BS")
        self.cmb_backspace.setCurrentIndex(0 if str(bs_mode) == "BS" else 1)

        self.chk_copy_on_select.setChecked(self.settings.value("copy_on_select", True, type=bool))
        self.chk_right_click_paste.setChecked(self.settings.value("right_click_paste", True, type=bool))
        self.chk_bold_bright.setChecked(self.settings.value("bold_as_bright", True, type=bool))
        self.chk_show_scrollbar.setChecked(self.settings.value("show_scrollbar", True, type=bool))

        self.chk_auto_log.setChecked(self.settings.value("auto_log", False, type=bool))
        self._log_dir = str(self.settings.value("log_dir", ""))
        if self._log_dir:
            self.ed_log_dir.setText(f"Log folder ({self._log_dir})")

        self.spin_scrollback.setValue(self.settings.value('scrollback_lines', 3000, type=int))

        try:
            raw = self.settings.value('ansi_palette_json', '')
            if raw:
                arr = raw
                if isinstance(raw, str):
                    import json as _json
                    arr = _json.loads(raw)
                if isinstance(arr, list) and len(arr) == 16:
                    self._palette = [str(x) for x in arr]
        except Exception:
            pass
        self._apply_palette_buttons()

    def save(self):
        self.settings.setValue("local_echo", self.chk_local_echo.isChecked())
        self.settings.setValue("line_ending", self.cmb_line_end.currentText())
        self.settings.setValue("ansi", self.chk_ansi.isChecked())
        self.settings.setValue("font_size", self.spin_font.value())

        try:
            self.settings.setValue("font_family", self.font_family.currentFont().family())
        except Exception:
            self.settings.setValue("font_family", "Courier New")

        self.settings.setValue("color_fg", self._fg.name())
        self.settings.setValue("color_bg", self._bg.name())
        self.settings.setValue("color_cursor", self._cursor.name())
        self.settings.setValue("cursor_blink", self.chk_cursor_blink.isChecked())
        self.settings.setValue("cursor_style", self.cmb_cursor_style.currentText())

        self.settings.setValue("backspace_mode", "BS" if self.cmb_backspace.currentIndex() == 0 else "DEL")
        self.settings.setValue("copy_on_select", self.chk_copy_on_select.isChecked())
        self.settings.setValue("right_click_paste", self.chk_right_click_paste.isChecked())
        self.settings.setValue("bold_as_bright", self.chk_bold_bright.isChecked())
        self.settings.setValue("show_scrollbar", self.chk_show_scrollbar.isChecked())

        self.settings.setValue("auto_log", self.chk_auto_log.isChecked())
        self.settings.setValue("log_dir", self._log_dir)

        self.settings.setValue('scrollback_lines', int(self.spin_scrollback.value()))
        try:
            import json as _json
            self.settings.setValue('ansi_palette_json', _json.dumps(self._palette))
        except Exception:
            pass
