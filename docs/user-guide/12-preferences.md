# Preferences

**Preferences → All Preferences…** (Ctrl+,). Changes apply immediately and are saved automatically.

| Page | What's there |
|---|---|
| **Appearance** | Theme (Light, Dark, Follow System, plus installed theme extensions) and the **App icon** |
| **Code Completion** | Automatic suggestions on/off, and **AI line completion** (provider, model, delay) |
| **Editor** | Font size, tab size, word wrap, minimap; what double-clicking a form opens (Py Design Studio's designer, an external designer, or text) |
| **Extensions** | Auto-detect mode, auto-update, registry address, Run Setup Again, Py Design Studio updates |
| **AI Models** | Chat provider and model, Ollama/OpenAI addresses, API keys |
| **AI & MCP** | MCP server, access level, allowed folders, port |

The **Preferences menu** also has quick switches for the theme and Auto Code Completion.

## Your own app icon

**Preferences → Appearance → App icon**

![App icon](../screenshots/26_app_icon.png)

- **Choose Image…** picks a PNG, JPG, SVG, ICO, BMP, WebP or GIF. Non-square images use the middle square. Use at least 64×64 pixels (256×256 or larger looks best).
- The window, taskbar or dock, About box, and Py Design Studio's app-menu launcher and shortcuts change straight away.
- **Reset to Default** brings back Py Design Studio's icon.

## Where settings are kept

| System | Folder |
|---|---|
| Linux | `~/.config/Py Design Studio/` |
| Windows | `%LOCALAPPDATA%\Py Design Studio\` |
| macOS | `~/Library/Preferences/Py Design Studio/` |

Extensions and downloaded tools live in `~/.local/share/Py Design Studio/` (Linux), `%LOCALAPPDATA%\Py Design Studio\` (Windows) or `~/Library/Application Support/Py Design Studio/` (macOS).
