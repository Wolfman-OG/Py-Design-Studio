"""File → New Project → "Desktop GUI App — visual designer": a form file plus code, per toolkit.
Contents use str.format: {name}, {ident}, {slug}; literal braces are doubled."""

QT_UI = '''<?xml version="1.0" encoding="UTF-8"?>
<ui version="4.0">
 <class>MainWindow</class>
 <widget class="QMainWindow" name="MainWindow">
  <property name="geometry">
   <rect><x>0</x><y>0</y><width>420</width><height>260</height></rect>
  </property>
  <property name="windowTitle">
   <string>{name}</string>
  </property>
  <widget class="QWidget" name="centralwidget">
   <layout class="QVBoxLayout" name="verticalLayout">
    <item>
     <widget class="QLabel" name="greetingLabel">
      <property name="text">
       <string>Hello! Type your name:</string>
      </property>
     </widget>
    </item>
    <item>
     <widget class="QLineEdit" name="nameEdit">
      <property name="placeholderText">
       <string>Your name</string>
      </property>
     </widget>
    </item>
    <item>
     <widget class="QPushButton" name="helloButton">
      <property name="text">
       <string>Say Hello</string>
      </property>
     </widget>
    </item>
    <item>
     <spacer name="verticalSpacer">
      <property name="orientation">
       <enum>Qt::Vertical</enum>
      </property>
     </spacer>
    </item>
   </layout>
  </widget>
  <widget class="QMenuBar" name="menubar">
   <widget class="QMenu" name="menuFile">
    <property name="title">
     <string>&amp;File</string>
    </property>
    <addaction name="actionQuit"/>
   </widget>
   <addaction name="menuFile"/>
  </widget>
  <widget class="QStatusBar" name="statusbar"/>
  <action name="actionQuit">
   <property name="text">
    <string>&amp;Quit</string>
   </property>
   <property name="shortcut">
    <string>Ctrl+Q</string>
   </property>
  </action>
 </widget>
 <resources/>
 <connections/>
</ui>
'''

PY_MAIN = '''"""{name}: the window is designed visually in mainwindow.ui (double-click it in Py Design Studio).

Double-click mainwindow.ui in Py Design Studio to open it in Qt Designer. Right-click it →
"Connect Widgets to Code…" to add event handlers below.
"""
import sys
from pathlib import Path

from PySide6.QtUiTools import QUiLoader
from PySide6.QtWidgets import QApplication

# Where mainwindow.ui is: next to this file, or inside the packaged app (PyInstaller).
HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


class MainWindow:
    def __init__(self):
        self.ui = QUiLoader().load(str(HERE / "mainwindow.ui"))
        # --- Py Design Studio: connections (start) ---
        self.ui.helloButton.clicked.connect(self.on_helloButton_clicked)
        self.ui.actionQuit.triggered.connect(self.on_actionQuit_triggered)
        # --- Py Design Studio: connections (end) ---

    def show(self):
        self.ui.show()

    # --- Py Design Studio: handlers ---

    def on_helloButton_clicked(self):
        name = self.ui.nameEdit.text().strip() or "world"
        self.ui.greetingLabel.setText(f"Hello, {{name}}!")

    def on_actionQuit_triggered(self):
        self.ui.close()


def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
'''

CPP_CMAKE = '''cmake_minimum_required(VERSION 3.16)
project({ident} VERSION 1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_AUTOMOC ON)
set(CMAKE_AUTOUIC ON)      # turns mainwindow.ui into ui_mainwindow.h

find_package(Qt6 REQUIRED COMPONENTS Widgets)

add_executable({ident} main.cpp mainwindow.cpp mainwindow.h mainwindow.ui)
target_link_libraries({ident} PRIVATE Qt6::Widgets)
set_target_properties({ident} PROPERTIES WIN32_EXECUTABLE ON MACOSX_BUNDLE ON)
'''

CPP_MAIN = '''#include "mainwindow.h"

#include <QApplication>

int main(int argc, char *argv[])
{{
    QApplication app(argc, argv);
    MainWindow window;
    window.show();
    return app.exec();
}}
'''

CPP_H = '''#pragma once

#include <QMainWindow>

QT_BEGIN_NAMESPACE
namespace Ui {{ class MainWindow; }}
QT_END_NAMESPACE

// The window is designed visually in mainwindow.ui (double-click it in Py Design Studio). Slots named on_<widget>_<signal>
// are connected automatically. Right-click mainwindow.ui → "Connect Widgets to Code…" adds them.
class MainWindow : public QMainWindow
{{
    Q_OBJECT

public:
    explicit MainWindow(QWidget *parent = nullptr);
    ~MainWindow() override;

private slots:
    // Py Design Studio: slots (start)
    void on_helloButton_clicked();
    void on_actionQuit_triggered();
    // Py Design Studio: slots (end)

private:
    Ui::MainWindow *ui;
}};
'''

CPP_CPP = '''#include "mainwindow.h"
#include "ui_mainwindow.h"

MainWindow::MainWindow(QWidget *parent)
    : QMainWindow(parent), ui(new Ui::MainWindow)
{{
    ui->setupUi(this);
}}

MainWindow::~MainWindow()
{{
    delete ui;
}}

void MainWindow::on_helloButton_clicked()
{{
    QString name = ui->nameEdit->text().trimmed();
    if (name.isEmpty())
        name = "world";
    ui->greetingLabel->setText(QString("Hello, %1!").arg(name));
}}

void MainWindow::on_actionQuit_triggered()
{{
    close();
}}
'''

FX_MAIN = '''import javafx.application.Application;
import javafx.fxml.FXMLLoader;
import javafx.scene.Parent;
import javafx.scene.Scene;
import javafx.stage.Stage;

/** {name}: the window is designed visually in main.fxml (double-click it in Py Design Studio). */
public class Main extends Application {{
    @Override
    public void start(Stage stage) throws Exception {{
        Parent root = FXMLLoader.load(Main.class.getResource("main.fxml"));
        stage.setTitle("{name}");
        stage.setScene(new Scene(root, 420, 260));
        stage.show();
    }}

    public static void main(String[] args) {{
        launch(args);
    }}
}}
'''

FX_CONTROLLER = '''import javafx.event.ActionEvent;
import javafx.fxml.FXML;
import javafx.scene.control.Label;
import javafx.scene.control.TextField;

/** Handles events from main.fxml. Right-click main.fxml → "Connect Widgets to Code…" adds handlers. */
public class MainController {{
    @FXML private TextField nameEdit;
    @FXML private Label greetingLabel;

    @FXML
    private void onHelloButtonAction(ActionEvent event) {{
        String name = nameEdit.getText().isBlank() ? "world" : nameEdit.getText().trim();
        greetingLabel.setText("Hello, " + name + "!");
    }}

    // Py Design Studio: handlers
}}
'''

FX_FXML = '''<?xml version="1.0" encoding="UTF-8"?>

<?import javafx.geometry.Insets?>
<?import javafx.scene.control.Button?>
<?import javafx.scene.control.Label?>
<?import javafx.scene.control.TextField?>
<?import javafx.scene.layout.VBox?>

<VBox spacing="10.0" xmlns="http://javafx.com/javafx/21" xmlns:fx="http://javafx.com/fxml/1"
      fx:controller="MainController">
   <padding>
      <Insets bottom="20.0" left="20.0" right="20.0" top="20.0" />
   </padding>
   <Label fx:id="greetingLabel" text="Hello! Type your name:" />
   <TextField fx:id="nameEdit" promptText="Your name" />
   <Button fx:id="helloButton" text="Say Hello" onAction="#onHelloButtonAction" />
</VBox>
'''

AV_CSPROJ = '''<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>WinExe</OutputType>
    <TargetFramework>net8.0</TargetFramework>
    <Nullable>enable</Nullable>
    <RootNamespace>{ident}</RootNamespace>
    <BuiltInComInteropSupport>true</BuiltInComInteropSupport>
    <AvaloniaUseCompiledBindingsByDefault>true</AvaloniaUseCompiledBindingsByDefault>
  </PropertyGroup>
  <ItemGroup>
    <PackageReference Include="Avalonia" Version="11.*" />
    <PackageReference Include="Avalonia.Desktop" Version="11.*" />
    <PackageReference Include="Avalonia.Themes.Fluent" Version="11.*" />
    <PackageReference Include="Avalonia.Fonts.Inter" Version="11.*" />
  </ItemGroup>
</Project>
'''

AV_PROGRAM = '''using Avalonia;
using System;

namespace {ident};

internal class Program
{{
    [STAThread]
    public static void Main(string[] args) =>
        BuildAvaloniaApp().StartWithClassicDesktopLifetime(args);

    public static AppBuilder BuildAvaloniaApp() =>
        AppBuilder.Configure<App>().UsePlatformDetect().WithInterFont().LogToTrace();
}}
'''

AV_APP = '''<Application xmlns="https://github.com/avaloniaui"
             xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
             x:Class="{ident}.App"
             RequestedThemeVariant="Default">
    <Application.Styles>
        <FluentTheme />
    </Application.Styles>
</Application>
'''

AV_APP_CS = '''using Avalonia;
using Avalonia.Controls.ApplicationLifetimes;
using Avalonia.Markup.Xaml;

namespace {ident};

public partial class App : Application
{{
    public override void Initialize() => AvaloniaXamlLoader.Load(this);

    public override void OnFrameworkInitializationCompleted()
    {{
        if (ApplicationLifetime is IClassicDesktopStyleApplicationLifetime desktop)
            desktop.MainWindow = new MainWindow();
        base.OnFrameworkInitializationCompleted();
    }}
}}
'''

AV_WINDOW = '''<Window xmlns="https://github.com/avaloniaui"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        x:Class="{ident}.MainWindow"
        Title="{name}" Width="420" Height="260">
    <StackPanel Margin="20" Spacing="10">
        <TextBlock Name="GreetingLabel" Text="Hello! Type your name:" />
        <TextBox Name="NameEdit" Watermark="Your name" />
        <Button Name="HelloButton" Content="Say Hello" Click="OnHelloButtonClick" />
    </StackPanel>
</Window>
'''

AV_WINDOW_CS = '''using Avalonia.Controls;
using Avalonia.Interactivity;

namespace {ident};

// The window is described in MainWindow.axaml. Right-click it → "Connect Widgets to Code…" adds handlers.
public partial class MainWindow : Window
{{
    public MainWindow()
    {{
        InitializeComponent();
    }}

    private void OnHelloButtonClick(object? sender, RoutedEventArgs e)
    {{
        var name = string.IsNullOrWhiteSpace(NameEdit.Text) ? "world" : NameEdit.Text.Trim();
        GreetingLabel.Text = $"Hello, {{name}}!";
    }}

    // Py Design Studio: handlers
}}
'''

# language id -> (files, note shown in New Project, the form to open first)
TEMPLATES = {
    "python": ({"main.py": PY_MAIN, "mainwindow.ui": QT_UI, "requirements.txt": "PySide6>=6.6\n"},
               "Window designed visually in mainwindow.ui (Py Design Studio's designer or Qt Designer). Run offers to create .venv and install PySide6.",
               "mainwindow.ui"),
    "cpp": ({"CMakeLists.txt": CPP_CMAKE, "main.cpp": CPP_MAIN, "mainwindow.h": CPP_H, "mainwindow.cpp": CPP_CPP,
             "mainwindow.ui": QT_UI},
            "Window designed visually in mainwindow.ui (Py Design Studio's designer or Qt Designer), built with CMake and Qt 6.", "mainwindow.ui"),
    "java": ({"Main.java": FX_MAIN, "MainController.java": FX_CONTROLLER, "main.fxml": FX_FXML},
             "JavaFX window designed visually in main.fxml (Py Design Studio's designer or Scene Builder). Needs the JavaFX extension.", "main.fxml"),
    "csharp": ({"{ident}.csproj": AV_CSPROJ, "Program.cs": AV_PROGRAM, "App.axaml": AV_APP, "App.axaml.cs": AV_APP_CS,
                "MainWindow.axaml": AV_WINDOW, "MainWindow.axaml.cs": AV_WINDOW_CS},
               "Avalonia window described in XAML (MainWindow.axaml), edited in Py Design Studio. "
               "The first build downloads Avalonia from NuGet.", "MainWindow.axaml"),
}
# Extensions each template needs (offered when the project opens)
NEEDS = {"python": ["python", "qt-designer"], "cpp": ["c-cpp", "cmake", "qt", "qt-designer"],
         "java": ["java", "javafx", "scene-builder"], "csharp": ["csharp"]}
