from PyQt6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QSpinBox, QPushButton, QComboBox, QFileDialog, QDoubleSpinBox, QCheckBox

class SerialDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Serial Connect")
        self.ed_port = QLineEdit("COM3")
        self.cmb_baud = QComboBox()
        for b in [1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200, 230400, 460800, 921600]:
            self.cmb_baud.addItem(str(b))

        self.cmb_data_bits = QComboBox()
        for n in [5, 6, 7, 8]:
            self.cmb_data_bits.addItem(str(n))
        self.cmb_data_bits.setCurrentText("8")

        self.cmb_parity = QComboBox()
        self.cmb_parity.addItems(["None", "Even", "Odd", "Mark", "Space"])
        self.cmb_parity.setCurrentText("None")

        self.cmb_stop_bits = QComboBox()
        self.cmb_stop_bits.addItems(["1", "1.5", "2"])
        self.cmb_stop_bits.setCurrentText("1")

        self.chk_rtscts = QCheckBox("RTS/CTS")
        self.chk_dsrdtr = QCheckBox("DSR/DTR")
        self.chk_xonxoff = QCheckBox("XON/XOFF")

        self.spin_timeout = QDoubleSpinBox()
        self.spin_timeout.setRange(0.0, 60.0)
        self.spin_timeout.setDecimals(2)
        self.spin_timeout.setSingleStep(0.1)
        self.spin_timeout.setValue(0.10)

        self.spin_write_timeout = QDoubleSpinBox()
        self.spin_write_timeout.setRange(0.0, 60.0)
        self.spin_write_timeout.setDecimals(2)
        self.spin_write_timeout.setSingleStep(0.1)
        self.spin_write_timeout.setValue(0.0)

        self.chk_rts = QCheckBox("RTS")
        self.chk_dtr = QCheckBox("DTR")
        ok = QPushButton("OK")
        cancel = QPushButton("Cancel")
        ok.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        layout = QVBoxLayout()

        row = QHBoxLayout()
        row.addWidget(QLabel("Port"))
        row.addWidget(self.ed_port)
        layout.addLayout(row)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Baud"))
        row2.addWidget(self.cmb_baud)
        layout.addLayout(row2)

        row3 = QHBoxLayout()
        row3.addWidget(QLabel("Data bits"))
        row3.addWidget(self.cmb_data_bits)
        row3.addWidget(QLabel("Parity"))
        row3.addWidget(self.cmb_parity)
        row3.addWidget(QLabel("Stop bits"))
        row3.addWidget(self.cmb_stop_bits)
        layout.addLayout(row3)

        row4 = QHBoxLayout()
        row4.addWidget(QLabel("Flow control"))
        row4.addWidget(self.chk_rtscts)
        row4.addWidget(self.chk_dsrdtr)
        row4.addWidget(self.chk_xonxoff)
        row4.addStretch(1)
        layout.addLayout(row4)

        row5 = QHBoxLayout()
        row5.addWidget(QLabel("Timeout (s)"))
        row5.addWidget(self.spin_timeout)
        row5.addWidget(QLabel("Write timeout (s)"))
        row5.addWidget(self.spin_write_timeout)
        row5.addStretch(1)
        layout.addLayout(row5)

        row6 = QHBoxLayout()
        row6.addWidget(QLabel("Line state"))
        row6.addWidget(self.chk_rts)
        row6.addWidget(self.chk_dtr)
        row6.addStretch(1)
        layout.addLayout(row6)

        btn_row = QHBoxLayout()
        btn_row.addWidget(ok)
        btn_row.addWidget(cancel)
        layout.addLayout(btn_row)
        self.setLayout(layout)

    def values(self):
        return {
            "port": self.ed_port.text().strip(),
            "baudrate": int(self.cmb_baud.currentText()),
            "bytesize": int(self.cmb_data_bits.currentText()),
            "parity": self.cmb_parity.currentText(),
            "stopbits": self.cmb_stop_bits.currentText(),
            "rtscts": self.chk_rtscts.isChecked(),
            "dsrdtr": self.chk_dsrdtr.isChecked(),
            "xonxoff": self.chk_xonxoff.isChecked(),
            "timeout": float(self.spin_timeout.value()),
            "write_timeout": float(self.spin_write_timeout.value()),
            "rts": self.chk_rts.isChecked(),
            "dtr": self.chk_dtr.isChecked(),
        }

class SSHDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("SSH Connect")
        self.ed_host = QLineEdit("192.168.1.10")
        self.spin_port = QSpinBox()
        self.spin_port.setRange(1, 65535)
        self.spin_port.setValue(22)

        self.ed_user = QLineEdit("root")

        self.cmb_auth = QComboBox()
        self.cmb_auth.addItems(["Password", "Private Key"])

        self.ed_pass = QLineEdit("")
        self.ed_pass.setEchoMode(QLineEdit.EchoMode.Password)

        self.ed_key = QLineEdit("")
        self.btn_browse_key = QPushButton("Browse")
        self.ed_key_passphrase = QLineEdit("")
        self.ed_key_passphrase.setEchoMode(QLineEdit.EchoMode.Password)

        self.chk_allow_agent = QCheckBox("Allow SSH agent")
        self.chk_allow_agent.setChecked(True)
        self.chk_look_for_keys = QCheckBox("Look for keys")
        self.chk_look_for_keys.setChecked(True)

        self.spin_keepalive = QSpinBox()
        self.spin_keepalive.setRange(0, 3600)
        self.spin_keepalive.setValue(30)
        ok = QPushButton("OK")
        cancel = QPushButton("Cancel")
        ok.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)

        self.btn_browse_key.clicked.connect(self._browse_key)
        self.cmb_auth.currentTextChanged.connect(self._apply_auth_mode)

        layout = QVBoxLayout()
        row = QHBoxLayout()
        row.addWidget(QLabel("Host"))
        row.addWidget(self.ed_host)
        row.addWidget(QLabel("Port"))
        row.addWidget(self.spin_port)
        layout.addLayout(row)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("User"))
        row2.addWidget(self.ed_user)
        layout.addLayout(row2)

        row_auth = QHBoxLayout()
        row_auth.addWidget(QLabel("Auth"))
        row_auth.addWidget(self.cmb_auth)
        row_auth.addStretch(1)
        layout.addLayout(row_auth)

        row3 = QHBoxLayout()
        row3.addWidget(QLabel("Password"))
        row3.addWidget(self.ed_pass)
        layout.addLayout(row3)

        row4 = QHBoxLayout()
        row4.addWidget(QLabel("Key file"))
        row4.addWidget(self.ed_key)
        row4.addWidget(self.btn_browse_key)
        layout.addLayout(row4)

        row5 = QHBoxLayout()
        row5.addWidget(QLabel("Key passphrase"))
        row5.addWidget(self.ed_key_passphrase)
        layout.addLayout(row5)

        row6 = QHBoxLayout()
        row6.addWidget(self.chk_allow_agent)
        row6.addWidget(self.chk_look_for_keys)
        row6.addStretch(1)
        layout.addLayout(row6)

        row7 = QHBoxLayout()
        row7.addWidget(QLabel("Keepalive (s)"))
        row7.addWidget(self.spin_keepalive)
        row7.addStretch(1)
        layout.addLayout(row7)

        btn_row = QHBoxLayout()
        btn_row.addWidget(ok)
        btn_row.addWidget(cancel)
        layout.addLayout(btn_row)
        self.setLayout(layout)

        self._apply_auth_mode(self.cmb_auth.currentText())

    def _browse_key(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select private key", "", "All Files (*)")
        if path:
            self.ed_key.setText(path)

    def _apply_auth_mode(self, mode: str):
        is_key = mode == "Private Key"
        self.ed_pass.setEnabled(not is_key)
        self.ed_key.setEnabled(is_key)
        self.btn_browse_key.setEnabled(is_key)
        self.ed_key_passphrase.setEnabled(is_key)

    def values(self):
        mode = self.cmb_auth.currentText()
        key_path = self.ed_key.text().strip() if mode == "Private Key" else ""
        passphrase = self.ed_key_passphrase.text() if mode == "Private Key" else ""
        password = self.ed_pass.text() if mode == "Password" else ""
        return {
            "host": self.ed_host.text().strip(),
            "port": int(self.spin_port.value()),
            "user": self.ed_user.text().strip(),
            "auth": mode,
            "password": password,
            "key_path": key_path,
            "key_passphrase": passphrase,
            "allow_agent": self.chk_allow_agent.isChecked(),
            "look_for_keys": self.chk_look_for_keys.isChecked(),
            "keepalive": int(self.spin_keepalive.value()),
        }
