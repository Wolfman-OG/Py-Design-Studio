# Editing code

Py Design Studio's editor is **Monaco**, the editor inside VS Code. It's built into Py Design Studio and works offline.

## Files and tabs

- Double-click a file in the **Explorer** to open it. Tabs can be reordered by dragging.
- A **●** on a tab means unsaved changes. It disappears if you undo back to the saved text.
- **File → Save** (Ctrl+S), **Save As…** (Ctrl+Shift+S) and **Save All**. Py Design Studio asks before closing anything unsaved.
- Line endings and UTF-8 are kept as they were. Binary files aren't opened, and you're warned before opening files over 20 MB.
- **New file in a language:** File → New File ▸ pick the language.

## The Explorer

Right-click in the folder tree for **New File**, **New Folder**, **Rename** (F2), **Move to Trash** and **Copy Path**.

## Editing tools

| Action | Shortcut |
|---|---|
| Find / Replace | Ctrl+F / Ctrl+H |
| Go to line | Ctrl+G |
| Comment / uncomment lines | Ctrl+/ |
| Add a cursor at the next match | Ctrl+D |
| Move a line up / down | Alt+↑ / ↓ |
| Format document | Shift+Alt+F |
| Command Palette (every editor command) | Ctrl+Shift+P |
| Form files: switch to Py Design Studio's designer | ◧ Design button beside the tabs |

Brackets are coloured in pairs, and the minimap on the right shows the whole file. Turn the minimap, word wrap, font size and tab size on or off in **Preferences → Editor**.

## Language colouring

Every supported language is coloured, including COBOL and Assembly (NASM), plus JSON, HTML, CSS, Markdown, YAML, SQL, shell scripts and more. The language is picked from the file name. Click the language name in the status bar to change it.

## Completion

- **Suggestions while you type** come from the language server when one is installed (see [Smart editing](06-smart-editing.md)), otherwise from keywords and words in the file. Turn the automatic popup on or off with **Preferences → Auto Code Completion**. **Ctrl+Space** always asks.
- **AI line completion** (grey text, Tab to accept) is described in [AI chat and completion](10-ai-chat-and-completion.md).

## The terminal

The **Terminal** tab is a full terminal: colours, `nano`, `vim`, `top`, Tab completion, history and Ctrl+C all work. It opens in your project folder.
- Copy and paste in the terminal: **Ctrl+Shift+C / Ctrl+Shift+V** (Ctrl+C stops the running program).
- Linux and macOS use your shell (bash or zsh). Windows uses cmd.
