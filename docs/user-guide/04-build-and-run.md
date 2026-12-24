# Building and running

## Build and Run

| Action | Shortcut | What happens |
|---|---|---|
| **Run** | Ctrl+F5 (or ▶ Run) | Saves, builds compiled languages first, then runs the program in the **Terminal**, so it can read keyboard input |
| **Start debugging / Run** | F5 | With breakpoints set, starts the debugger; without breakpoints, runs (see [Debugging](05-debugging.md)) |
| **Build** | Ctrl+Shift+B | Saves and builds. Output goes to the **Output** tab |
| **Stop** | Shift+F5 | Stops a build, a debug session or the running program |
| **Clean Build Folder** | | Deletes the build output (e.g. `build/`, `bin/` + `obj/`) |

**What runs:** the language of the open file wins. Otherwise Py Design Studio looks at the project (for example `CMakeLists.txt` means C++, `package.json` means JavaScript, `main.py` means Python).

| Language | Build | Run |
|---|---|---|
| Python | Syntax check of every file | The open `.py` file, otherwise `main.py` / `app.py`, using the project's `.venv` |
| C / C++ | gcc / g++ into `build/` (CMake projects use CMake) | `build/<name>` |
| C# | `dotnet build` | `dotnet run` |
| Java | `javac` (Maven and Gradle projects use them) | `java` with the main class found automatically |
| JavaScript / TypeScript | `npm run build` or a syntax check | `npm start` or `node` (Bun and Deno projects use them) |
| PHP | Syntax check | `php <file>`, or for web pages a local server that opens in your browser |
| Assembly | NASM + linker for your system | `build/<name>` |
| COBOL | GnuCOBOL (`cobc`) | `build/<name>` |

If a compiler is missing, Py Design Studio offers to install the right extension.

## Errors and the Problems tab

- Errors in the **Output** tab are underlined. **Click one** to jump to the file and line.
- The **Problems** tab lists errors and warnings from the last build, and opens by itself when a build fails.
- Errors are also **underlined in red in the editor**. Hover over them to read the message.
- Language servers add errors **while you type**, without building (see [Smart editing](06-smart-editing.md)).

![An error in Problems](../screenshots/04_problems.png)

## Project setup prompts

- A Python project with `requirements.txt` and no `.venv`: Py Design Studio offers to create one and install the requirements (**Build → Set Up Python Environment** does this any time).
- A JavaScript project without `node_modules`: Py Design Studio offers `npm install` (**Build → Install npm Dependencies**).

## Run configuration

**Build → Run Configuration…** sets **program arguments**, the **working folder** and **environment variables** for Run and Debug. It's saved in the project as `.py-design-studio/launch.json` (`.pycode/` in projects made with PyCode), so it can be shared through Git.

![Run configuration](../screenshots/23_run_config.png)

## Templates

**File → New Project** has starter projects for every language: **Console App** for all, **Desktop GUI App** (Python with PySide6, C++ with Qt 6, C# with Avalonia, Java with Swing, JavaScript with Electron), and **Web App** for PHP.
