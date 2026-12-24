"""Build → Run Configuration…: arguments, working folder and environment for Run and Debug.
Saved in the project's settings folder (.py-design-studio/launch.json)."""
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QPlainTextEdit, QVBoxLayout

from pycode.debug.session import load_launch, save_launch


class RunConfigDialog(QDialog):
    def __init__(self, folder: str, parent=None):
        super().__init__(parent)
        self.folder = folder
        self.setWindowTitle("Run Configuration")
        self.resize(560, 320)
        data = load_launch(folder)
        self.args = QLineEdit(data["args"])
        self.args.setPlaceholderText('e.g. --verbose input.txt "two words"')
        self.cwd = QLineEdit(data["cwd"])
        self.cwd.setPlaceholderText("(the project folder)")
        self.env = QPlainTextEdit("\n".join(f"{k}={v}" for k, v in data["env"].items()))
        self.env.setPlaceholderText("One per line, e.g.\nDEBUG=1\nAPI_URL=http://localhost:8000")
        form = QFormLayout()
        form.addRow("Program arguments:", self.args)
        form.addRow("Working folder:", self.cwd)
        form.addRow("Environment:", self.env)
        note = QLabel("Used by Run (Ctrl+F5) and Start Debugging (F5). Saved in the project's .py-design-studio folder.")
        note.setObjectName("PhaseNote")
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        from pycode.help.viewer import add_help_to_buttons
        add_help_to_buttons(self, buttons, "04-build-and-run.md", "run-configuration")
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(note)
        layout.addWidget(buttons)

    def _save(self):
        env = {}
        for line in self.env.toPlainText().splitlines():
            if "=" in line and line.split("=", 1)[0].strip():
                key, value = line.split("=", 1)
                env[key.strip()] = value.strip()
        save_launch(self.folder, {"args": self.args.text().strip(), "cwd": self.cwd.text().strip(), "env": env})
        self.accept()
