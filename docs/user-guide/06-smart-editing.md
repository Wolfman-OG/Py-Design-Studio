# Smart editing (language servers)

Language servers understand your code the way a compiler does. Py Design Studio installs one with each language (Python, C/C++, C#, Java, PHP, Go, JavaScript/TypeScript, Rust).

![Completion from the language server](../screenshots/17_completion.png)

| Feature | How |
|---|---|
| Completion with real names from your code and libraries | Type, or press Ctrl+Space |
| Errors underlined **while you type** | Hover over the squiggle |
| Documentation | Rest the mouse on a name |
| Parameter hints | Type `(` after a function name |
| Go to Definition | **F12** or Ctrl+click; opens the other file when needed |
| Find All References | **Shift+F12**; the full clickable list also goes to the Output tab |
| Rename everywhere | **F2**; changes every file, including closed ones |
| Format Document | **Shift+Alt+F** |

**C and C++:** CMake projects are understood automatically. For other layouts, clangd uses the files next to your code.

**Java:** the Java language server needs JDK 21 or newer to run.

If nothing happens, check that the language server extension is installed (Extensions panel, category **Tools**).
