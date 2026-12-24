# Debugging

Debugging works for **Python, C, C++, C#, COBOL and Assembly**. The debugger extension installs with the language.

![Paused at a breakpoint](../screenshots/18_debugging.png)

## Breakpoints

- **Click in the margin** to the left of a line number to set a breakpoint (a red dot), or press **F9** on the line. Click again to remove it.
- Breakpoints move with the code when you edit lines above them.
- The **Breakpoints** list in Run and Debug shows them all. Double-click one to jump to it, or use **Remove All Breakpoints**.

## Starting and stepping

| Action | Shortcut |
|---|---|
| Start debugging / Continue | **F5** |
| Step over (next line) | **F10** |
| Step into (go inside a function) | **F11** |
| Step out (finish the function) | **Shift+F11** |
| Stop | **Shift+F5** |
| Run without debugging | **Ctrl+F5** |

**F5 is smart:** with breakpoints in the project it starts the debugger; without any, it simply runs. While paused, F5 continues. Compiled languages are built with debug information first.

## Run and Debug sidebar

Open it from the ▶ icon in the activity bar, or with **Ctrl+Shift+D**.
- **Toolbar:** continue, pause, step over / into / out, restart, stop.
- **Variables:** local variables and arguments. Expand lists, objects and structs.
- **Watch:** type an expression and press Enter. It's re-evaluated each time the program pauses. Double-click to remove it.
- **Call Stack:** click a function to see its code and variables.
- The paused line is highlighted with a yellow arrow in the editor.

## Debug Console

The **Debug Console** tab shows the program's output while debugging. While paused, type an expression (a variable name, `len(items)`, `x * 2`…) and press Enter to see its value.

## Arguments and environment

Use **Build → Run Configuration…** (see [Building and running](04-build-and-run.md#run-configuration)).

## Good to know

- C / C++ / COBOL / Assembly use **gdb 14 or newer**. Linux Mint 22 has gdb 15.
- Java and JavaScript debugging aren't included yet. Running them works.
