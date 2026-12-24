# Troubleshooting

| Problem | What to do |
|---|---|
| **"… isn't installed"** when building | Click **Install** on the bar, or install the language from the Extensions panel |
| An extension shows **⚠ Needs setup** | Open its details, install the tool from the link, then click **Repair** |
| An extension install fails on Linux | Check the Output tab. Running `sudo apt update` in the terminal, then **Repair**, often fixes it |
| An installation was **interrupted** or stopped part-way | **Extensions → History…** shows what it changed. **Undo These Changes** removes only what it added; **Try Again** runs it again |
| **AI tool stopped connecting after updating from PyCode** | AI → Connect AI Tools → add Py Design Studio again (see *Coming from PyCode* on the Installing page) |
| **No completion / errors while typing** | Install the language server for the language (Extensions → Tools). Java's needs JDK 21+ |
| **Debugging doesn't start** | Install the debugger extension (Python: Python Language Server & Debugger; C/C++: GDB Debugger). C/C++ needs gdb 14+ |
| **Breakpoints are ignored** | For C/C++, build again (debug information is added when building) |
| **AI: "Ollama isn't running"** | Start Ollama (`ollama serve`, or open the Ollama app) and check the address in Preferences → AI Models |
| **AI: model not found** | Download it: `ollama pull <model>`, then **Refresh List** |
| **AI: error 401** | The API key is wrong or expired: Preferences → AI Models → Set Key… |
| **AI tool can't connect** | AI → Connect AI Tools: is the server on? For Claude Desktop, restart it after adding Py Design Studio |
| **GitHub push asks for a password** | Git → Sign in to GitHub… |
| **Cloud Build fails** | The end of the log is in the Output tab. Open on GitHub shows the full log |
| **The editor is plain (no colours)** | Qt WebEngine is missing: reinstall Py Design Studio |
| **Windows/macOS warn about the installer** | Py Design Studio isn't code-signed: Windows → More info → Run anyway; macOS → right-click → Open |

**Where to look for details:** the **Output** tab logs everything Py Design Studio does (installs, builds, Git). The **AI Activity** tab logs every AI request.

**Reporting a problem:** include your system, Py Design Studio's version (Help → About Py Design Studio) and the end of the Output tab.
