"""Languages Py Design Studio knows about, file-type detection and starter project templates.

In Phase 2 each language becomes an installable Extension; this module then
becomes the fallback list for syntax colouring when no extension is installed.
"""
import os
import sys
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Language:
    id: str                      # Py Design Studio id (also used for extensions later)
    name: str                    # Display name in menus
    monaco: str                  # Monaco editor language id
    extensions: tuple            # File extensions (lower case)
    files: dict = field(default_factory=dict)  # starter files: name -> content ({name} = project name)
    extension_phase: int = 3     # Phase where its Build/Run extension arrives
    gui_files: dict = field(default_factory=dict)  # "Desktop GUI App — code only" template
    gui_note: str = ""           # what the GUI template needs
    web_files: dict = field(default_factory=dict)  # "Web App" template
    web_note: str = ""
    os_files: dict = field(default_factory=dict)   # console files that differ per OS: {"windows": {...}}


PY = '''def main():
    print("Hello from {name}!")


if __name__ == "__main__":
    main()
'''

C = '''#include <stdio.h>

int main(void) {{
    printf("Hello from {name}!\\n");
    return 0;
}}
'''

CPP = '''#include <iostream>

int main() {{
    std::cout << "Hello from {name}!" << std::endl;
    return 0;
}}
'''

CS = '''using System;

namespace {ident}
{{
    internal class Program
    {{
        static void Main(string[] args)
        {{
            Console.WriteLine("Hello from {name}!");
        }}
    }}
}}
'''

CSPROJ = '''<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>Exe</OutputType>
    <TargetFramework>net8.0</TargetFramework>
    <Nullable>enable</Nullable>
  </PropertyGroup>
</Project>
'''

JAVA = '''public class Main {{
    public static void main(String[] args) {{
        System.out.println("Hello from {name}!");
    }}
}}
'''

JS = '''function main() {{
  console.log("Hello from {name}!");
}}

main();
'''

PACKAGE_JSON = '''{{
  "name": "{slug}",
  "version": "1.0.0",
  "main": "main.js",
  "scripts": {{ "start": "node main.js" }}
}}
'''

PHP = '''<?php

echo "Hello from {name}!" . PHP_EOL;
'''

ASM = '''; {name} — x86-64 Linux (NASM)
; Build:  nasm -f elf64 main.asm -o main.o && ld main.o -o main
; On Windows and macOS, Py Design Studio creates a version of this file for that system.

section .data
    msg     db  "Hello from {name}!", 10
    len     equ $ - msg

section .text
    global _start

_start:
    mov     rax, 1          ; sys_write
    mov     rdi, 1          ; stdout
    mov     rsi, msg
    mov     rdx, len
    syscall

    mov     rax, 60         ; sys_exit
    xor     rdi, rdi
    syscall
'''

COBOL = '''      *> {name} — GnuCOBOL
       IDENTIFICATION DIVISION.
       PROGRAM-ID. HELLO.
       PROCEDURE DIVISION.
           DISPLAY "Hello from {name}!".
           STOP RUN.
'''

PY_GUI = '''"""{name} — a PySide6 desktop app."""
import sys

from PySide6.QtWidgets import QApplication, QLabel, QMainWindow, QPushButton, QVBoxLayout, QWidget


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("{name}")
        self.resize(480, 320)
        self.count = 0

        self.label = QLabel("Hello from {name}!")
        button = QPushButton("Click me")
        button.clicked.connect(self.on_click)

        layout = QVBoxLayout()
        layout.addWidget(self.label)
        layout.addWidget(button)
        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)

    def on_click(self):
        self.count += 1
        self.label.setText(f"Clicked {{self.count}} times")


def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
'''

CPP_GUI = '''#include <QApplication>
#include <QLabel>
#include <QMainWindow>
#include <QPushButton>
#include <QVBoxLayout>
#include <QWidget>

int main(int argc, char *argv[]) {{
    QApplication app(argc, argv);

    QMainWindow window;
    window.setWindowTitle("{name}");
    window.resize(480, 320);

    auto *central = new QWidget;
    auto *layout = new QVBoxLayout(central);
    auto *label = new QLabel("Hello from {name}!");
    auto *button = new QPushButton("Click me");
    layout->addWidget(label);
    layout->addWidget(button);

    int count = 0;
    QObject::connect(button, &QPushButton::clicked, [&]() {{
        count++;
        label->setText(QString("Clicked %1 times").arg(count));
    }});

    window.setCentralWidget(central);
    window.show();
    return app.exec();
}}
'''

CPP_GUI_CMAKE = '''cmake_minimum_required(VERSION 3.16)
project({ident} LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_AUTOMOC ON)

find_package(Qt6 REQUIRED COMPONENTS Widgets)

add_executable({ident} main.cpp)
target_link_libraries({ident} PRIVATE Qt6::Widgets)

if(WIN32)
    set_target_properties({ident} PROPERTIES WIN32_EXECUTABLE ON)
endif()
'''

ELECTRON_PACKAGE = '''{{
  "name": "{slug}",
  "version": "1.0.0",
  "main": "main.js",
  "scripts": {{ "start": "electron ." }},
  "devDependencies": {{ "electron": "latest" }}
}}
'''

ELECTRON_MAIN = '''const {{ app, BrowserWindow }} = require("electron");

function createWindow() {{
  const win = new BrowserWindow({{ width: 640, height: 420, title: "{name}" }});
  win.loadFile("index.html");
}}

app.whenReady().then(createWindow);

app.on("window-all-closed", () => {{
  if (process.platform !== "darwin") app.quit();
}});

app.on("activate", () => {{
  if (BrowserWindow.getAllWindows().length === 0) createWindow();
}});
'''

ELECTRON_HTML = '''<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self' 'unsafe-inline'">
  <title>{name}</title>
  <style>
    body {{ font-family: sans-serif; display: flex; flex-direction: column; align-items: center;
           justify-content: center; height: 90vh; }}
    button {{ font-size: 16px; padding: 8px 20px; }}
  </style>
</head>
<body>
  <h1 id="label">Hello from {name}!</h1>
  <button id="btn">Click me</button>
  <script>
    let count = 0;
    document.getElementById("btn").addEventListener("click", () => {{
      count += 1;
      document.getElementById("label").textContent = `Clicked ${{count}} times`;
    }});
  </script>
</body>
</html>
'''

CS_GUI = '''using System;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.ApplicationLifetimes;
using Avalonia.Layout;
using Avalonia.Themes.Fluent;

namespace {ident};

public class App : Application
{{
    public override void Initialize() => Styles.Add(new FluentTheme());

    public override void OnFrameworkInitializationCompleted()
    {{
        if (ApplicationLifetime is IClassicDesktopStyleApplicationLifetime desktop)
            desktop.MainWindow = new MainWindow();
        base.OnFrameworkInitializationCompleted();
    }}
}}

public class MainWindow : Window
{{
    private int _count;

    public MainWindow()
    {{
        Title = "{name}";
        Width = 480;
        Height = 320;

        var label = new TextBlock
        {{
            Text = "Hello from {name}!",
            FontSize = 20,
            HorizontalAlignment = HorizontalAlignment.Center,
        }};
        var button = new Button {{ Content = "Click me", HorizontalAlignment = HorizontalAlignment.Center }};
        button.Click += (_, _) => label.Text = $"Clicked {{++_count}} times";

        Content = new StackPanel
        {{
            Spacing = 16,
            VerticalAlignment = VerticalAlignment.Center,
            Children = {{ label, button }},
        }};
    }}
}}

internal static class Program
{{
    [STAThread]
    public static void Main(string[] args) =>
        AppBuilder.Configure<App>().UsePlatformDetect().LogToTrace().StartWithClassicDesktopLifetime(args);
}}
'''

CS_GUI_PROJ = '''<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>WinExe</OutputType>
    <TargetFramework>net8.0</TargetFramework>
    <Nullable>enable</Nullable>
    <BuiltInComInteropSupport>true</BuiltInComInteropSupport>
  </PropertyGroup>
  <ItemGroup>
    <PackageReference Include="Avalonia" Version="11.*" />
    <PackageReference Include="Avalonia.Desktop" Version="11.*" />
    <PackageReference Include="Avalonia.Themes.Fluent" Version="11.*" />
  </ItemGroup>
</Project>
'''

JAVA_GUI = '''import javax.swing.*;
import java.awt.*;

public class Main {{
    public static void main(String[] args) {{
        SwingUtilities.invokeLater(() -> {{
            JFrame frame = new JFrame("{name}");
            frame.setDefaultCloseOperation(JFrame.EXIT_ON_CLOSE);
            frame.setSize(480, 320);

            JLabel label = new JLabel("Hello from {name}!", SwingConstants.CENTER);
            label.setFont(label.getFont().deriveFont(20f));
            JButton button = new JButton("Click me");
            int[] count = {{0}};
            button.addActionListener(e -> label.setText("Clicked " + (++count[0]) + " times"));

            JPanel panel = new JPanel(new BorderLayout(10, 10));
            panel.setBorder(BorderFactory.createEmptyBorder(20, 20, 20, 20));
            panel.add(label, BorderLayout.CENTER);
            panel.add(button, BorderLayout.SOUTH);

            frame.setContentPane(panel);
            frame.setLocationRelativeTo(null);
            frame.setVisible(true);
        }});
    }}
}}
'''

PHP_WEB = '''<?php
$name = trim($_GET["name"] ?? "");
?>
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>{name}</title>
  <style>
    body {{ font-family: sans-serif; max-width: 520px; margin: 60px auto; }}
    input, button {{ font-size: 16px; padding: 6px 10px; }}
  </style>
</head>
<body>
  <h1>{name}</h1>
  <form method="get">
    <input name="name" placeholder="Your name" value="<?= htmlspecialchars($name) ?>">
    <button type="submit">Say hello</button>
  </form>
  <?php if ($name !== ""): ?>
    <p>Hello, <?= htmlspecialchars($name) ?>! This page was made by PHP <?= PHP_VERSION ?>.</p>
  <?php endif; ?>
</body>
</html>
'''

ASM_WINDOWS = '''; {name} — x86-64 Windows (NASM, linked with MinGW gcc)
; Build:  nasm -f win64 main.asm -o main.obj && gcc main.obj -o main.exe

default rel
extern printf

section .data
    msg     db  "Hello from {name}!", 10, 0

section .text
    global main

main:
    sub     rsp, 40         ; shadow space + stack alignment
    lea     rcx, [msg]      ; 1st argument
    call    printf
    xor     eax, eax        ; return 0
    add     rsp, 40
    ret
'''

ASM_MACOS = '''; {name} — x86-64 macOS (NASM). Runs natively on Intel Macs, through Rosetta on Apple Silicon.
; Build:  nasm -f macho64 main.asm -o main.o && ld -o main main.o -lSystem -syslibroot "$(xcrun --show-sdk-path)" -e _main -arch x86_64

global _main

section .data
msg:    db  "Hello from {name}!", 10
len     equ $ - msg

section .text

_main:
    mov     rax, 0x2000004  ; write
    mov     rdi, 1          ; stdout
    lea     rsi, [rel msg]
    mov     rdx, len
    syscall

    mov     rax, 0x2000001  ; exit
    xor     rdi, rdi
    syscall
'''

LANGUAGES = [
    Language("python", "Python", "python", (".py", ".pyw"), {"main.py": PY}, 3,
             {"main.py": PY_GUI, "requirements.txt": "PySide6\n"},
             "Uses PySide6. The first Run offers to create a virtual environment and install it."),
    Language("c", "C", "c", (".c", ".h"), {"main.c": C}, 3),
    Language("cpp", "C++", "cpp", (".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx"), {"main.cpp": CPP}, 3,
             {"main.cpp": CPP_GUI, "CMakeLists.txt": CPP_GUI_CMAKE},
             "Uses Qt 6 and CMake. Py Design Studio offers the Qt 6 and CMake extensions when you open it."),
    Language("csharp", "C#", "csharp", (".cs",), {"Program.cs": CS, "{ident}.csproj": CSPROJ}, 4,
             {"Program.cs": CS_GUI, "{ident}.csproj": CS_GUI_PROJ},
             "Uses Avalonia, so the app runs on Windows, Linux and macOS. The first build downloads it from NuGet."),
    Language("java", "Java", "java", (".java",), {"Main.java": JAVA}, 4,
             {"Main.java": JAVA_GUI}, "Uses Swing, which is built into the JDK, so nothing extra is downloaded."),
    Language("javascript", "JavaScript", "javascript", (".js", ".mjs", ".cjs"),
             {"main.js": JS, "package.json": PACKAGE_JSON}, 3,
             {"package.json": ELECTRON_PACKAGE, "main.js": ELECTRON_MAIN, "index.html": ELECTRON_HTML},
             "Uses Electron. The first Run offers npm install, which downloads Electron (about 100 MB)."),
    Language("php", "PHP", "php", (".php",), {"index.php": PHP}, 4,
             web_files={"index.php": PHP_WEB},
             web_note="Run starts PHP's built-in web server on port 8000 and opens your browser."),
    Language("assembly", "Assembly", "nasm", (".asm", ".s", ".nasm"), {"main.asm": ASM}, 4,
             os_files={"windows": {"main.asm": ASM_WINDOWS}, "macos": {"main.asm": ASM_MACOS}}),
    Language("cobol", "COBOL", "cobol", (".cob", ".cbl", ".cpy"), {"main.cob": COBOL}, 4),
]

# Other file types that get syntax colouring (Monaco built-ins).
OTHER_TYPES = {
    ".json": ("json", "JSON"), ".md": ("markdown", "Markdown"), ".html": ("html", "HTML"),
    ".htm": ("html", "HTML"), ".css": ("css", "CSS"), ".scss": ("scss", "SCSS"),
    ".xml": ("xml", "XML"), ".csproj": ("xml", "XML"), ".ui": ("xml", "Qt Designer form"),
    ".fxml": ("xml", "JavaFX form"), ".axaml": ("xml", "Avalonia XAML"), ".qrc": ("xml", "Qt resources"), ".yml": ("yaml", "YAML"),
    ".yaml": ("yaml", "YAML"), ".sh": ("shell", "Shell"), ".bash": ("shell", "Shell"),
    ".bat": ("bat", "Batch"), ".cmd": ("bat", "Batch"), ".ps1": ("powershell", "PowerShell"),
    ".sql": ("sql", "SQL"), ".ts": ("typescript", "TypeScript"), ".tsx": ("typescript", "TypeScript"),
    ".ini": ("ini", "INI"), ".toml": ("ini", "TOML"), ".cfg": ("ini", "INI"),
    ".go": ("go", "Go"), ".rs": ("rust", "Rust"), ".rb": ("ruby", "Ruby"),
    ".kt": ("kotlin", "Kotlin"), ".swift": ("swift", "Swift"), ".lua": ("lua", "Lua"),
    ".dockerfile": ("dockerfile", "Dockerfile"), ".txt": ("plaintext", "Plain Text"),
}
SPECIAL_NAMES = {"dockerfile": ("dockerfile", "Dockerfile"), "makefile": ("plaintext", "Makefile")}

PLAINTEXT = ("plaintext", "Plain Text")


def by_id(lang_id: str) -> Language | None:
    return next((lang for lang in LANGUAGES if lang.id == lang_id), None)


def by_monaco(monaco_id: str) -> Language | None:
    return next((lang for lang in LANGUAGES if lang.monaco == monaco_id), None)


def detect(path: str | None) -> tuple[str, str]:
    """Return (monaco_id, display_name) for a file path."""
    if not path:
        return PLAINTEXT
    base = os.path.basename(path).lower()
    if base in SPECIAL_NAMES:
        return SPECIAL_NAMES[base]
    ext = os.path.splitext(base)[1]
    for lang in LANGUAGES:
        if ext in lang.extensions:
            return lang.monaco, lang.name
    return OTHER_TYPES.get(ext, PLAINTEXT)


def display_name(monaco_id: str) -> str:
    lang = by_monaco(monaco_id)
    if lang:
        return lang.name
    for mid, name in OTHER_TYPES.values():
        if mid == monaco_id:
            return name
    return "Plain Text"


def all_modes() -> list[tuple[str, str]]:
    """Every selectable language mode for the status-bar picker: (monaco_id, name)."""
    modes = {lang.monaco: lang.name for lang in LANGUAGES}
    for mid, name in OTHER_TYPES.values():
        modes.setdefault(mid, name)
    return sorted(modes.items(), key=lambda kv: kv[1].lower())


def _identifier(name: str) -> str:
    ident = "".join(ch if ch.isalnum() else "_" for ch in name).strip("_") or "App"
    return ident if not ident[0].isdigit() else "App_" + ident


def create_project(lang: Language, name: str, location: str, template: str = "console") -> tuple[str, str]:
    """Create a starter project folder. template = "console" | "gui" | "web" | "designer".
    Returns (project_folder, main_file). Raises FileExistsError / OSError on problems."""
    folder = os.path.join(location, name)
    if os.path.exists(folder) and os.listdir(folder):
        raise FileExistsError(f"The folder already exists and is not empty:\n{folder}")
    os.makedirs(folder, exist_ok=True)
    values = {
        "name": name,
        "ident": _identifier(name),
        "slug": "-".join(name.lower().split()) or "app",
    }
    main_file = ""
    os_name = "windows" if sys.platform.startswith("win") else ("macos" if sys.platform == "darwin" else "linux")
    from pycode.designer.templates import TEMPLATES
    if template == "designer" and lang.id in TEMPLATES:
        files = TEMPLATES[lang.id][0]
    elif template == "gui" and lang.gui_files:
        files = lang.gui_files
    elif template == "web" and lang.web_files:
        files = lang.web_files
    else:
        files = lang.os_files.get(os_name, lang.files)
    for file_name, content in files.items():
        target = os.path.join(folder, file_name.format(**values))
        with open(target, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content.format(**values))
        if not main_file and not file_name.endswith((".json", ".txt")):
            main_file = target
    if template == "designer" and lang.id in TEMPLATES:          # open the window's code first
        code = {"python": "main.py", "cpp": "mainwindow.cpp", "java": "MainController.java",
                "csharp": "MainWindow.axaml.cs"}.get(lang.id)
        if code:
            main_file = os.path.join(folder, code)
    with open(os.path.join(folder, "README.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(f"# {name}\n\nA {lang.name} project created with Py Design Studio.\n")
    with open(os.path.join(folder, ".gitignore"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("build/\ndist/\nbin/\nobj/\n__pycache__/\n*.o\n*.class\nnode_modules/\n")
    return folder, main_file
