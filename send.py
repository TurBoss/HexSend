## Title:       main.py
## Author:      Jeroen Venema
## Created:     25/10/2022
## Last update: 29/01/2024
##
## Edited by Steve Lovejoy for linux DTR issue.
##           turboss Adds ui.
##
## syntax
## main.py FILENAME <PORT> <BAUDRATE>
##

## Modinfo:
## 25/10/2022 initial version
## 10/09/2023 Script converts binary file to Intel Hex during transmission.
##            Using defaults as constants.
## 11/09/2023 Wait time variable introduced for handling PC serial drivers with low buffer memory
## 29/01/2024 OS-specific serial settings to prevent board reset upon opening of serial port
## 30/10/2025 Added UI with pyside6

# from pself.log_message import pself.log_message


import sys
import time
import os
import os.path
import tempfile

if os.name == 'posix':
    import termios
import serial
import serial.tools.list_ports
import crcmod

from intelhex import IntelHex

from PySide6.QtWidgets import (

    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QComboBox, QPushButton,
    QFileDialog, QLabel, QMessageBox, QTextEdit, QLineEdit
)
from PySide6.QtCore import Qt

DEFAULT_START_ADDRESS = 0x40000
DEFAULT_SERIAL_PORT = '/dev/ttyUSB0'
DEFAULT_BAUDRATE = 115200
DEFAULT_LINE_WAITTIME = 0.000  ## A value of +/- 0.003 Helps PC serial drivers with low buffer memory
IHEXBYTELENGTH = 255
WAIT_CRC = False  # request extended format, if available from the VDP


class SendHex(QWidget):

    def __init__(self):
        super().__init__()

        self.log_widget = None
        self.ports = list()
        self.upload_button = None
        self.file_path_line_edit = None
        self.file_button = None
        self.refresh_button = None
        self.port_combo = None
        self.crc16 = crcmod.mkCrcFun(0x18005, 0x0, False, 0x0)
        self.crc32 = crcmod.crcmod.predefined.Crc('crc-32')

        self.serial_port = None
        self.selected_file = None
        self.init_ui()
        self.populate_ports()

        self.upload_button.clicked.connect(self.upload_file)
        self.port_combo.currentIndexChanged.connect(self.set_port)

    def init_ui(self):
        self.setWindowTitle("Serial Port File Uploader")
        self.setFixedSize(640, 320)

        layout = QVBoxLayout()

        # Port selection
        port_layout = QHBoxLayout()
        port_layout.addWidget(QLabel("Serial Port:"))

        self.port_combo = QComboBox()
        self.port_combo.setMinimumWidth(400)

        port_layout.addWidget(self.port_combo)

        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.clicked.connect(self.populate_ports)
        self.refresh_button.setMinimumWidth(100)
        port_layout.addWidget(self.refresh_button)
        layout.addLayout(port_layout)

        # File selection
        file_layout = QHBoxLayout()
        file_layout.addWidget(QLabel("File to Upload:"))

        self.file_path_line_edit = QLineEdit("No file selected")
        file_layout.addWidget(self.file_path_line_edit)
        layout.addLayout(file_layout)

        self.file_button = QPushButton("Browse...")
        self.file_button.clicked.connect(self.select_file)
        self.file_button.setMinimumWidth(100)
        file_layout.addWidget(self.file_button)

        # Log widget
        self.log_widget = QTextEdit()
        self.log_widget.setReadOnly(True)
        self.log_widget.setMaximumHeight(150)
        layout.addWidget(QLabel("Upload Log:"))
        layout.addWidget(self.log_widget)

        # Upload button
        # Upload button
        self.upload_button = QPushButton("Upload File")
        self.upload_button.setEnabled(False)

        layout.addWidget(self.upload_button)

        self.setLayout(layout)

    def log_message(self, message):
        self.log_widget.append(f"[{self.get_current_time()}] {message}")

    def get_current_time(self):
        from datetime import datetime
        return datetime.now().strftime("%H:%M:%S")

    def populate_ports(self):
        self.port_combo.clear()
        for port_name, desc, hwid in sorted(serial.tools.list_ports.comports()):
            self.port_combo.addItem(f"{port_name} - {desc}")
            self.ports.append(port_name)

    def set_port(self, port):
        self.serial_port = self.ports[port]

    def select_file(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select File", "", "All Files (*)"
        )
        if file_path:
            self.selected_file = file_path
            self.file_path_line_edit.setText(file_path.split("/")[-1])
            self.upload_button.setEnabled(True)

    def upload_file(self):
        if not self.selected_file:
            QMessageBox.warning(self, "No File", "Please select a file to upload.")
            return

        port = self.port_combo.currentText()
        if not port:
            QMessageBox.warning(self, "No Port", "Please select a serial port.")
            return

        # try:
        self.send_hex(self.selected_file)
        #
        #     QMessageBox.information(self, "Success", f"File uploaded successfully to {port}")
        #
        # except Exception as e:
        #     QMessageBox.critical(self, "Error", f"Upload failed: {str(e)}")

    def send_hex(self, filename):

        self.filename = filename

        native_hex_file = self.filename.endswith('hex') or self.filename.endswith('ihex')

        # report parameters used
        self.log_message(f"Sending {self.filename}")

        if native_hex_file:
            self.log_message('as native hex file')
        else:
            self.log_message('as binary data, in Intel Hex format')
            self.log_message(f'Using start address 0x{DEFAULT_START_ADDRESS:x}')

        if native_hex_file:
            # calculate crc32 of actual hex content data
            ihex = IntelHex()
            ihex.loadhex(self.filename)
            for start, end in ihex.segments():
                while start != end:
                    byte = ihex[start].to_bytes(1, "little")
                    self.crc32.update(byte)
                    start += 1

            # open native hex file for sending
            with open(self.filename, "r") as file:
                content = file.readlines()
        else:
            # Instantiate ihex object and load binary file to it, write out as ihex format to temp file
            ihex = IntelHex()
            file = tempfile.TemporaryFile("w+t")
            ihex.loadbin(self.filename, offset=DEFAULT_START_ADDRESS)
            ihex.write_hex_file(file, byte_count=IHEXBYTELENGTH)
            file.seek(0)

            # Calculate crc from binary file
            with open(self.filename, "rb") as f:
                byte = f.read(1)
                while byte:
                    self.crc32.update(byte)
                    byte = f.read(1)

        reset_port = False

        if os.name == 'posix':
            if not reset_port:
                # to be able to suppress DTR, we need this
                f = open(self.serial_port)
                attrs = termios.tcgetattr(f)
                attrs[2] = attrs[2] & ~termios.HUPCL
                termios.tcsetattr(f, termios.TCSAFLUSH, attrs)
                f.close()
            else:
                f = open(self.serial_port)
                attrs = termios.tcgetattr(f)
                attrs[2] = attrs[2] | termios.HUPCL
                termios.tcsetattr(f, termios.TCSAFLUSH, attrs)
                f.close()

        ser = serial.Serial()
        ser.baudrate = DEFAULT_BAUDRATE
        ser.port = self.serial_port
        ser.timeout = 2

        # OS-specific serial dtr/rts settings
        if os.name == 'nt':
            ser.setDTR(False)
            ser.setRTS(False)
        if os.name == 'posix':
            ser.rtscts = False  # not setting to false prevents communication
            ser.dsrdtr = reset_port  # determines if Agon resets or not

        try:
            ser.open()
            self.log_message('Opening serial port...')

            if not native_hex_file:
                content = file

            if WAIT_CRC:
                start_record = self.create_start_record(self.crc32.crcValue)
                ser.write(start_record.encode())
                sent = self.crc16(start_record.strip().encode('ascii'))
                ser.write(hex(sent)[2:].zfill(4).upper().encode())

                time.sleep(0.5)
                if ser.in_waiting:
                    ret = int.from_bytes(ser.read(2), "little")
                    sent = self.crc16(start_record.strip().encode('ascii'))

                    # pself.log_message(ret)
                    # pself.log_message(sent)

                    if ret != sent:
                        self.errorexit("Extended header sending error, aborting")
                else:
                    WAITCRC = False  # Target VDP has no extended code built in
                    self.log_message('VDP doesn\'t support extended CRC16/32; sending regular format')

            self.log_message('Sending data...')
            for line in content:
                linesent_ok = False
                while not linesent_ok:
                    ser.write(str(line).strip().encode('ascii'))
                    linesent_ok = True

                    if WAIT_CRC:
                        sent = self.crc16(line.strip().encode('ascii'))
                        ser.write(hex(sent)[2:].zfill(4).upper().encode())
                        while ser.in_waiting < 2:
                            pass
                        ret = int.from_bytes(ser.read(2), "little")
                        if ret != sent:
                            self.log_message("CRC error, retransmitting")
                            linesent_ok = False
                    time.sleep(DEFAULT_LINE_WAITTIME)

            if WAIT_CRC:
                while ser.in_waiting == 0:
                    pass
                crc32result = int.from_bytes(ser.read(4), "little")
                if crc32result == self.crc32.crcValue:
                    self.log_message('CRC - OK')
                else:
                    self.log_message('CRC ERROR')
            self.log_message('Done')

            ser.close()
        except serial.SerialException:
            self.errorexit('Error: serial port unavailable')

        file.close()

    def errorexit(self, message):
        self.log_message(message)
        self.log_message('Press ENTER to continue')
        input()
        exit()
        return

    def hexchecksum(self, hexstring):
        result = hexstring[1:]
        checksum = 0
        msn = True
        bytestring = 0

        for digit in result:
            if msn:
                bytestring = digit
                msn = False
            else:
                bytestring += digit
                checksum += int(bytestring, 16)
                msn = True

        checksum = checksum & 0xff
        checksum = (~checksum & 0xff) + 1
        return checksum

    def create_start_record(self, crc32):
        start_record = ':060000FF0000' + hex(crc32)[2:].zfill(8).upper()
        start_record += hex(self.hexchecksum(start_record))[2:].zfill(2).upper()
        return start_record

    def create_stop_record(self):
        stop_record = ':020000FF0001'
        stop_record += hex(self.hexchecksum(stop_record))[2:].zfill(2).upper()
        return stop_record


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = SendHex()
    window.show()
    sys.exit(app.exec())
