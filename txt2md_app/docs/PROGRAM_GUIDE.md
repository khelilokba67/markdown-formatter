# txt2md program guide

This guide explains how the program is organised, how it was built step by step, what a person can do with it, and what every function does, why it exists, and when it runs.

## 1. What changed in the structure, and why

The original project already froze with PyInstaller. The problems were in how the pieces were arranged, and they would have cost time later:

| Problem in the old layout | Change |
| --- | --- |
| Conversion code, command line and window lived in one flat package | Split into `core` (engine), `cli` (terminal) and `gui` (window). The dependency direction is one way: `gui` and `cli` import `core`; `core` imports nothing from them |
| Three modules patched `sys.path` and `__package__` so they could be started directly | Removed. Programs now start from scripts outside the package (`run_gui.py`, `run_cli.py`, `packaging/*_entry.py`) that use normal absolute imports |
| `bootstrap.py` ran `pip install` from inside the package | Moved into `run_gui.py` only (developer launcher). The packaged app never installs anything |
| No place for fonts and icons, no way to find them inside a bundle | `txt2md/assets` plus `resources.py`, which finds the same files in source and inside a PyInstaller bundle |
| A one-line build command, no icon, no version, no spec | `packaging/txt2md.spec` builds the window and the console tool, with icon, version resource, assets, customtkinter data and the one hidden import Pillow needs |
| A crash in a windowed exe is invisible | `diagnostics.py` writes `crash.log` and shows a dialog |

Import rule to keep: **`core` never imports `gui` or `cli`; modules inside `gui` import only from modules listed above them in section 3.**

## 2. Folder layout

    run_gui.py              developer launcher for the window (installs customtkinter once if missing)
    run_cli.py              developer launcher for the command line
    requirements.txt        runtime: customtkinter
    requirements-dev.txt    build: + pyinstaller, pillow
    txt2md/
      __init__.py           version and public API
      __main__.py           python -m txt2md (window without arguments, CLI with arguments)
      resources.py          resource_path(): locates assets in source and in a bundle
      diagnostics.py        crash log and error dialog
      core/                 conversion engine
      cli/                  command line
      gui/                  window
      assets/               fonts and icons
    packaging/              spec file, entry scripts, build scripts
    design/                 generated tokens (PALETTE.md, tokens.css, tokens.json)
    tools/                  make_tokens.py, make_icon.py
    docs/                   this guide, preview image

## 3. Order of the window modules (lowest first)

`tokens` (generated) -> `theme`, `settings` -> `fonts`, `motion`, `icons` -> `widgets`, `indicators` -> `feedback`, `dialogs` -> `util`, `highlight`, `mdrender`, `samples` -> `editor_view`, `batch_view`, `sidebar`, `settings_panel` -> `app`.

## 4. Steps of creation

1. **Read the old program** and separate three jobs: converting text (no window), reading arguments (terminal), drawing a window.
2. **Create the packages** `core`, `cli`, `gui`; move files; delete the path hacks; fix imports (`from ..core.convert import ...`).
3. **Add launchers outside the package**, so PyInstaller and VS Code both start from a script with absolute imports.
4. **Generate the design tokens** with `tools/make_tokens.py`: one seed hue (255), OKLCH maths, Main and Accent solved for contrast, a 12-step neutral ramp, brand ramp, status colours, syntax colours, 82 contrast checks, then exports (Python, CSS, JSON, report).
5. **Bundle fonts and icon**: IBM Plex Sans and Mono (self-hosted, SIL OFL), icon drawn by `tools/make_icon.py`.
6. **Build the foundation**: `theme` (tokens as customtkinter colour pairs), `fonts`, `motion` (easing, tween, reduced motion).
7. **Build the widgets** (`widgets`, `indicators`, `feedback`) that give every control a 44 px target, a keyboard path and a focus ring.
8. **Build the pages**: `editor_view`, `batch_view`, `sidebar`; then `app` ties them together with one mailbox for worker threads.
9. **Test in a virtual display**: functional script (theme and accent switching, odometer, Tab order, popups, settings, row collapse, batch), run with customtkinter 5.2.2 and 6.0.0.
10. **Freeze with PyInstaller**, run the frozen program, fix what freezing exposed (Pillow's `PIL._tkinter_finder`).
11. **Round two**: Source/Formatted view and free editing of the Markdown pane; Confirm popups instead of hold buttons; the settings store, the drawer, and live accent switching (five generated palettes).

## 5. Use cases

| A person wants to | Does | What runs |
| --- | --- | --- |
| Convert pasted text | Types or pastes in "Plain text" | `_on_modified` -> `_after_edit` -> `schedule_preview` -> `_start_preview` -> `_worker` -> `on_preview` |
| Convert one file | Open file (Ctrl+O), choose it | `open_dialog` -> `load_file` -> same preview chain |
| Keep the result | Copy Markdown, or Save as .md (Ctrl+S) | `copy_markdown`, `save_markdown` |
| See the Markdown as formatted text | Source / Formatted buttons (Ctrl+Shift+M) | `set_view_option` -> `_show_markdown` -> `MarkdownView.render` |
| Edit the Markdown by hand | Edit button (Ctrl+E), then type | `set_editing` -> `_on_output_modified` -> `_after_hand_edit`; later conversions end in `_note_stale` |
| Go back to the converted text | Reconvert, then Confirm | `ask_reconvert` -> `App.confirm` -> `ConfirmDialog` -> `reconvert` -> `_start_preview` |
| Copy only part of a pane | Selects text, uses the floating Copy | `SelectionToolbar.refresh` -> `_copy_selection` |
| Convert many files | Batch page, add files or a folder, Convert all | `pick_files` / `pick_folder` -> `add_files` -> `convert_all` -> `_worker` -> `on_row`, `on_progress`, `on_done` |
| Remove files from the list | Remove on a row, or Clear list then Confirm | `remove`; `ask_clear_all` -> `App.confirm` -> `clear_all` |
| Empty the plain text | Clear, then Confirm | `ask_clear` -> `App.confirm` -> `ConfirmDialog` -> `clear_text` |
| Change colors, text size, wrapping, messages and more | Gear button (Ctrl+,) | `App.open_settings` -> `SettingsPanel.open`; each control calls `Settings.set` -> `App._on_setting` |
| Change the output | Sidebar switches and Save location | `options_changed`, `choose_output_folder`, `reset_output_folder` |
| Switch dark and light | Settings > Theme | `Segmented.select` -> `Settings.set` -> `App._on_setting` -> `App.set_appearance` -> `App.recolor` |
| Build an app | `packaging\build_windows.bat` | `txt2md.spec` (section 7) |

## 6. Function reference

Columns: what the function does, why the program needs it, and when it is called. Methods starting with `_` are internal.

### 6.1 Package level

| Function | What it does | Purpose | When it is called |
| --- | --- | --- | --- |
| `resources.app_root()` | Returns the folder holding the `txt2md` package: PyInstaller's extraction folder when frozen, the project folder otherwise | One place that knows where bundled files are | By `resource_path` |
| `resources.resource_path(*parts)` | Builds the absolute path of a file inside `txt2md/assets` | Fonts and icons load the same way in source and in the exe | Fonts at start-up, icon in the sidebar and window |
| `diagnostics.data_dir()` | Returns (and creates) the per-user folder for logs | Windows `%LOCALAPPDATA%\txt2md`, macOS Application Support, Linux XDG state | By `log_exception` |
| `diagnostics.log_exception(t, e, tb)` | Appends a traceback to `crash.log`, returns the path | A windowed exe has no console, so the details must go to a file | When Tk reports a callback error or an uncaught exception occurs |
| `diagnostics.show_error_dialog(path)` | Shows a native message box with the log path | Tells the person something broke when no window can show a toast | From the exception hook |
| `diagnostics.install_excepthook()` | Replaces `sys.excepthook` | Routes start-up crashes to log and dialog | Once, at the start of `gui.app.run` |
| `__main__._run()` | Opens the window without arguments, the CLI with arguments | One entry for `python -m txt2md` | When the module is executed |
| `run_gui.ensure_dependencies()` | Explains a missing tkinter, installs customtkinter if absent | Friendly first launch from source | At the top of `run_gui.py` |

### 6.2 Design tools (run by the developer, not by the app)

| Function | What it does | Purpose | When it is called |
| --- | --- | --- | --- |
| `make_tokens.oklch_to_linear` | OKLCH to linear sRGB | Colour maths | By `Color`, `max_chroma` |
| `make_tokens.gamma_encode` | Linear to display sRGB channel | Colour maths | By `Color` |
| `make_tokens.in_gamut` | Tests whether a colour fits sRGB | Gamut check | By `max_chroma` |
| `make_tokens.max_chroma(L, h)` | Largest chroma that fits sRGB (binary search) | The "80 percent of maximum chroma" rule needs the maximum | By the solvers |
| `make_tokens.luminance`, `contrast` | WCAG luminance and contrast ratio | Every pair is checked against 4.5:1 or 3:1 | By `solve_*`, `run_checks` |
| `make_tokens.Color` (`oklch`, `on`) | Holds one colour with hex, HSB and OKLCH text; `on` gives contrast against another | The report needs all notations | Everywhere a colour is made |
| `make_tokens.color_from_hex_free` | Builds a colour, reducing chroma if it would leave sRGB | Keeps every token displayable | By `build` |
| `make_tokens.solve_fill(hue, share, floor)` | Walks lightness down until white text reaches 4.5:1 | Produces Main and Accent | Twice in `build` for the accent candidates, once for Main |
| `make_tokens.solve_text_on(hue, bg, target)` | Finds the tone closest to a background that still reaches the target contrast | Muted text, status colours, syntax colours, borders | Many times in `build` |
| `make_tokens.build()` | Computes every primitive and role token for light and dark | The palette itself | By `main` |
| `make_tokens.run_checks(data)` | Tests 82 foreground and background pairs | The build fails if a pair is too weak | By `main` |
| `make_tokens.css_name`, `write_tokens_py`, `write_css`, `write_json`, `write_report` | Export the tokens | The window imports `tokens.py`; the others serve design tools and documentation | By `main` |
| `make_tokens.main()` | Runs build, checks and exports | Entry point | `python tools/make_tokens.py` |
| `make_icon.draw_icon()`, `main()` | Draws the # icon at 1024 px, writes PNG and a 7-size ICO | App icon | `python tools/make_icon.py` |

### 6.3 `gui/theme.py`, `gui/fonts.py`, `gui/motion.py`

| Function | What it does | Purpose | When it is called |
| --- | --- | --- | --- |
| `theme.pair(role)` | Returns `(light_hex, dark_hex)` | customtkinter switches pairs by itself when the appearance changes | Every time a widget colour is set |
| `theme.is_dark()` | True in the dark appearance | Needed by `resolve` | By `resolve` |
| `theme.resolve(role)` | Hex of a role for the current appearance | Raw canvases and Tk tags cannot take pairs | Canvases, syntax tags, animations |
| `theme.ui_scale(widget)` | DPI scaling customtkinter applies | Raw canvases must scale themselves | By `Odometer`, `StatusIcon`, `burst` |
| `theme.space(step)`, `type_px(name)` | Spacing and type-size tokens | No hard-coded numbers in layouts | While building layouts |
| `fonts.load_bundled_fonts()` | Registers the TTF files for this process (Windows) | Self-hosted fonts, no dependence on what is installed | First line of `Fonts.__init__` |
| `fonts.pick_family(candidates, installed)` | First family Tk can render | Fallbacks (Segoe UI, Consolas, ...) if loading fails | By `Fonts.__init__` |
| `fonts.Fonts(root)` | Builds the `CTkFont` set: body, medium, caption, lead, heading, title, mono | One font vocabulary for all widgets | Once, in `App.__init__` |
| `motion.reduced_motion()` | True if the OS or `TXT2MD_REDUCE_MOTION=1` asks for less animation | Respect the person's setting | Before every animation |
| `motion.ease_out`, `ease_in_out` | Easing curves | Slow-out for arrivals, slow-in and slow-out for moves | Passed to `Tween` |
| `motion.lerp`, `lerp_color` | Blend numbers and hex colours | Fades without real transparency | Inside animation steps |
| `motion.Tween(...).start()` | Runs a callback with eased progress 0 to 1 over a duration, time-based | The single animation engine | Every animation |
| `Tween.cancel()` | Stops without the done callback | A newer animation replaces an older one | Before restarting, on removal |
| `Tween._tick()`, `_finish()` | One frame; deliver the end state | Frame loop at about 60 fps | Internally |

### 6.4 `gui/widgets.py`

| Function | What it does | Purpose | When it is called |
| --- | --- | --- | --- |
| `use_fonts(fonts)` | Stores the font set | Widgets are built before they could receive it otherwise | `App.__init__` |
| `Button(...)` | CTkButton with token colours, 44 px height, one-line width from the text, Tab focus, Enter and Space | The only button class of the app | Everywhere |
| `Button._focus_in/_focus_out` | Draw and remove the 2 px focus ring | Keyboard users must see where they are | On focus change |
| `Button._key_invoke` | Runs the command from the keyboard | Enter and Space work like a click | On those keys |
| `Button.set_enabled(flag)` | Enables or disables; a disabled primary loses its accent fill | Only one thing looks clickable | Copy, Save, Convert all, Clear list |
| `Switch(...)` | Switch with optional helper line; the row shows a focus ring | The four options and the sub-folder option | Sidebar, Batch toolbar |
| `Segmented(...)`, `select`, `set_value`, `_restyle` | Exclusive choice of buttons; `set_value` changes it without notifying | Appearance control, Source / Formatted | Sidebar, Markdown pane header |
| `ToggleButton(...)`, `set_active` | A button that stays pressed (tinted fill, brand outline) | The Edit control | Markdown pane header |
| `TabBar(...)`, `select`, `_step`, `_style`, `_place_line` | Page tabs; arrows move between them; the underline slides 200 ms | Editor and Batch navigation | `App.__init__`, `show_tab` |
| `SelectionToolbar(...)`, `refresh`, `hide` | Floating Copy above selected text, hidden when the selection clears | Quick copy of a part | After a selection ends |

### 6.5 `gui/indicators.py`, `gui/feedback.py`, `gui/util.py`, `gui/highlight.py`

| Function | What it does | Purpose | When it is called |
| --- | --- | --- | --- |
| `Odometer(...)`, `set(value, animate)` | A number whose changed digits roll up in 220 ms | Statistics under the editor | After each conversion |
| `Odometer._build`, `_font`, `recolor` | Create digit slots, scaled font, theme colours | Layout and theming | On width change, on appearance change |
| `StatusIcon(...)`, `set_state(state)` | Glyph: success draws circle then check, failed a cross, skipped a dash, info an i, busy spins | Words and icons, never colour alone | Batch rows, toasts |
| `StatusIcon._paint/_spin/_stop/_px/_color/recolor` | Draw a frame, spinner loop, stop it, scaled size, state colour, repaint | Support | Internally |
| `Toast(...)` | One message card with icon, text, Close | Feedback without a dialog | By `ToastHost.show` |
| `ToastHost.show(message, kind, seconds)` | Adds a card; error shakes, success draws its check | Every confirmation and error | `App.toast` |
| `ToastHost._target/_apply/_layout` | Pile layout (compressed or spread) and glide | Toast stack | When toasts change or the pointer moves |
| `ToastHost._pointer_changed/_check_hover/_collapse` | Expand while hovered, collapse 250 ms after leaving | Readable list on demand | On pointer events |
| `ToastHost.dismiss/_expire/_shake/recolor` | Slide out, time out (paused while spread), shake, repaint icons | Lifecycle | Close button, 200 ms ticker, errors, theme change |
| `burst(root, widget)` | 10 tiny particles fade in 360 ms | Light celebration after a clean batch | `BatchView.on_done` |
| `decode_text(label, text)` | Scrambled characters resolve left to right in 300 ms | The output folder path changes | `Sidebar.set_folder` |
| `util.shorten_middle`, `plural`, `noun`, `friendly_error` | Shorten paths, count words, plain-language errors | Keep lines short and readable | In rows, labels, worker |
| `highlight.apply_colours(text, markdown)` | Tags headings, code, quotes, tables, list markers, links | Readable output pane | After each preview and appearance change |

### 6.5a Popup, settings and icons

| Function | What it does | Purpose | When it is called |
| --- | --- | --- | --- |
| `dialogs.ConfirmDialog(...)` | Centred card with a warning icon, title, explanation, Cancel and a red Confirm; rises 16 px in 180 ms, takes the input grab, traps Tab, focuses Cancel | The Confirm and Cancel popup | By `App.confirm` |
| `ConfirmDialog.cancel()`, `confirm()`, `_close()`, `_outside_click()` | Close without or with the action; Esc and clicks outside cancel; the grab goes back to an open drawer | Safe, predictable popup | Buttons, Esc, outside click |
| `App.confirm(...)`, `has_dialog()` | Shows the popup (or runs the action at once when "Ask before clearing" is off); one popup at a time | One entry point for every confirmation | From Clear, Clear list, Reconvert, Reset |
| `settings.Settings` (`load`, `get`, `set`, `subscribe`, `reset`, `save`) | Holds validated settings, saves `settings.json` atomically, tells listeners about changes | Persistence and live changes | At start-up and on every change |
| `settings.sanitize(key, value)` | Returns the value if valid for its key, otherwise the default | A damaged file can never break the app | By `load` and `set` |
| `SettingsPanel(app)` | The drawer: six groups with controls bound to settings | The settings screen | Created once by `App.__init__` |
| `SettingsPanel.open()`, `close()`, `_outside_click()`, `_fit_height()` | Slide in 220 ms or out 160 ms, hold the input grab, close on Esc or an outside click, follow the window height | Drawer behaviour | Gear button, Ctrl+, , Close |
| `SettingsPanel._switch/_segmented/_field/_group` | Build one setting row of each kind | Keep the six groups short | While building the drawer |
| `SettingsPanel._style_swatches()`, `refresh()`, `_ask_reset()`, `_do_reset()` | Mark the chosen accent, copy stored values into controls, reset with a mandatory Confirm | Drawer state | On open, after a reset, on reset |
| `App._on_setting(key, value)` | Applies a changed setting immediately (theme, accent, text size, motion, wrapping, syntax colors, remembered switches) | One place that maps settings to effects | After every `Settings.set` |
| `App.apply_accent(name)` | Activates a palette and swaps every widget's old colour pair for the new one | Live accent colour | When the accent setting changes |
| `theme.apply_palette(name)`, `remap_colors(widget, pair_map)` | Replace the active colour dictionaries in place; walk the widget tree and swap colour pairs | The mechanism behind live accent switching | By `apply_accent` and at start-up |
| `theme.palette_names()`, `current_palette()`, `swatch(name)` | Preset list, active preset, a preset's brand colour | Swatches in the drawer | While building and styling the drawer |
| `App._restore_geometry()`, `_on_close()` | Restore a saved window size and position if valid and on screen; save it on close | "Remember window" setting | At start, on closing |
| `icons.gear_image(size)` | Draws the gear at 8x and returns a CTkImage for both appearances | Settings button icon | By `Sidebar`, `refresh_icon` |
| `widgets.Stepper` | Minus, value and plus with 44 px buttons | Editor text size | Drawer |
| `motion.set_forced_reduced(flag)` | Turns every animation off regardless of the system setting | Reduce motion switch | When that setting changes |
| `util.open_folder(path)` | Opens a folder in Explorer, Finder or the Linux file manager | Open the output folder, open the settings folder | After a batch (if enabled), drawer button |
| `Sidebar.refresh_icon()`, `set_folder(path, animate)` | Redraw the gear; show the folder with or without the decode effect | Gear follows the palette; start-up shows the folder without animation | After accent changes, on folder changes and at start |

### 6.5b `gui/mdrender.py` (formatted view)

| Function | What it does | Purpose | When it is called |
| --- | --- | --- | --- |
| `protect(text)`, `restore(text)` | Swap backslash escapes (`\*`) for hidden characters and back | The patterns for bold or italic must not see escaped symbols | Around inline parsing |
| `inline_segments(text)` | Splits a line into plain, bold, italic, code and link pieces | Inline styling | By `_inline`, `plain` |
| `plain(text)` | The visible text of a line without markup | Column widths of tables and heading anchors | By `_table`, `_heading` |
| `open_external(href)` | Opens http, https and mailto links only | Links must work but nothing else may be launched | When an outside link is clicked |
| `MarkdownView.render(markdown)` | Clears the widget and draws front matter, headings, paragraphs, lists, tables, code, quotes and notes | The formatted view | Each time the pane needs redrawing in Formatted mode |
| `MarkdownView.clear()` | Removes all tags and anchor marks | Returning to Source needs a clean widget | Before rendering and when leaving Formatted |
| `MarkdownView._configure_tags`, `_font` | Define the look of every block and inline style at DPI-scaled pixel sizes | Sizes come from the type scale, colours from the active appearance | At the start of `render` |
| `MarkdownView._heading/_item/_code/_quote/_table/_inline/_close_list` | Draw one block kind each | Block rendering | From the loop in `render` |
| `MarkdownView._follow(href)` | Jumps to a heading for `#anchor` links, otherwise opens the link | Table-of-contents links work | When a link is clicked |

### 6.6 Pages and window

| Function | What it does | Purpose | When it is called |
| --- | --- | --- | --- |
| `EditorView._build_toolbar/_make_pane/_build_panes/_build_footer` | Build toolbar, two panes with hints and selection toolbars, statistics | Layout | Constructor |
| `EditorView.open_dialog`, `load_file(path)` | Choose and read a file (encoding detected) | Open text | Open file, Ctrl+O, Batch Preview |
| `EditorView.clear_text`, `copy_markdown`, `save_markdown`, `_copy_selection` | Clear, copy, save, copy selection | Output actions | Buttons and shortcuts |
| `EditorView._on_modified`, `_after_edit`, `schedule_preview` | Detect edits, update the empty hint, restart the 150 ms debounce | Live preview without lag | On every change |
| `EditorView._start_preview`, `_worker` | Convert on a worker thread and post the result | Typing never stalls | When the debounce ends |
| `EditorView.on_preview`, `on_preview_error`, `_update_stats` | Show the result unless outdated; update counters (roll only after a 1.2 s pause) | Display | From the mailbox |
| `EditorView._build_headers` | Builds the pane titles; the Markdown title carries the Source / Formatted control and the Edit toggle | Layout of the new controls | Constructor |
| `EditorView.set_view_option(option)`, `toggle_view()` | Switch the Markdown pane between Source and Formatted; Formatted ends editing because a rendered view cannot be typed into | The formatted-text request | Segmented control, Ctrl+Shift+M |
| `EditorView.set_editing(flag)`, `toggle_edit()` | Unlock or lock the pane for typing; editing always happens in Source | The free-edit request | Edit button, Ctrl+E |
| `EditorView._show_markdown()` | Draws `last_markdown` in the current view and sets the pane writable or read-only | One place that decides what the pane shows | After conversions, view changes, edit changes, appearance changes |
| `EditorView._on_output_modified`, `_after_hand_edit` | Notice real typing in the pane, store it as the current Markdown, mark it edited, refresh colours and numbers after 150 ms | Copy, Save and the statistics must use what the person typed | On every change of the Markdown pane |
| `EditorView.ask_clear()`, `ask_reconvert()` | Open the Confirm popup for Clear and Reconvert; an empty pane only shows a message | Destructive actions ask first | Clear and Reconvert buttons |
| `EditorView.set_wrap`, `refresh_view`, `_syntax_on` | Apply the wrap, text size and syntax-color settings | Live settings | When those settings change |
| `EditorView.reconvert()` | Drops hand edits and converts again at once | Only way back to the generated text (asked for through `ask_reconvert`) | After Confirm |
| `EditorView._note_stale()` | Says once that the plain text changed but the edits were kept | Nothing is overwritten silently | When a conversion arrives while edits exist |
| `EditorView._update_output_hint`, `_after_output_change` | Empty-pane invitation, button states, "(edited)" title, statistics | Keeps the page consistent after any change | After conversions and hand edits |
| `EditorView.recolor` | Reapply selection, caret, syntax and counter colours | Raw Tk colours after a theme change | `App.recolor` |
| `BatchView.pick_files`, `pick_folder`, `add_files` | Add files, create rows | Fill the list | Buttons, Ctrl+O |
| `BatchView.ask_clear_all()` | Opens the Confirm popup naming how many files will leave the list | Destructive action asks first | Clear list button |
| `BatchView.remove`, `clear_all`, `_restripe` | Row folds in 200 ms, rows glide up, bands re-alternate | Delete collapse | Remove, or Clear list after Confirm |
| `BatchView._show_empty`, `_hide_empty` | Empty state rises into place in 220 ms | Last removed row | After the last row collapses |
| `BatchView._set_progress`, `_refresh_controls` | Eased progress bar, button states and summary | Feedback | During the batch, after list changes |
| `BatchView.convert_all`, `_worker` | Start the batch thread; convert each file | Main job | Convert all, Ctrl+S on Batch |
| `BatchView.on_row`, `on_progress`, `on_done` | Update a row, the bar, the summary; toast and burst | Results | From the mailbox |
| `Row`, `Row.set_band` | Widgets of one file row; change its band | Flat banded rows | When files are added or removed |
| `Sidebar(...)`, `set_folder(path)` | Brand, switches, save location, appearance | Settings shared by both pages | Constructor, folder changes |
| `App.__init__` | Builds fonts, state, sidebar, tabs, pages, shortcuts, mailbox polling | The window | Once |
| `App.snapshot_options` | Copies switch values into `Options` | Worker threads must not read Tk variables | Before every conversion |
| `App.options_changed` | Refreshes the preview | A switch changed | Switch toggled |
| `App.toast`, `show_tab`, `_raise_page` | Show a message, change page | Shared services | From pages, shortcuts |
| `App.choose_output_folder`, `reset_output_folder` | Pick or clear the output folder | Batch destination | Sidebar buttons |
| `App.set_appearance`, `recolor` | Dark, Light or System, then refresh raw colours | Theme | Appearance buttons |
| `App._bind_shortcuts`, `_shortcut_*` | Ctrl+O, Ctrl+S, Ctrl+Shift+C, Ctrl+E, Ctrl+Shift+M, Ctrl+1, Ctrl+2 (also on the text widgets, where Tk's own Ctrl+O and Ctrl+E would edit the text) | Power users | Constructor, key presses |
| `App._poll`, `_dispatch` | Every 50 ms deliver worker messages to the right page | Safe thread to window communication | After start, repeatedly |
| `App._set_icon`, `report_callback_exception` | Set window icon (after customtkinter sets its own); log callback errors and toast them | Polish, no silent failures | 250 ms after start, on any error |
| `gui.app.run()` | Installs the exception hook, sets System appearance, opens the window | The entry used by every launcher | `run_gui.py`, `gui_entry.py`, `__main__` |

### 6.7 Core engine (unchanged by the restructuring)

`core/convert.py` provides `convert_text`, `convert_file`, `collect_inputs`, `target_path`. `Options.newline` (LF or CRLF) was added for the line-endings setting; its default keeps the old behaviour. The other modules (`constants`, `models`, `textio`, `detect`, `inline`, `parser`, `headings`, `render`, `toc`) hold the options, file reading with encoding detection, line classification, block parsing, heading inference, Markdown rendering and the table of contents.

## 7. Packaging

| Piece | Role |
| --- | --- |
| `packaging/gui_entry.py`, `cli_entry.py` | Start scripts for PyInstaller (absolute imports, no logic) |
| `packaging/txt2md.spec` | One recipe, chosen by `TXT2MD_TARGET` (`gui` or `cli`) and `TXT2MD_ONEFILE`. Step 1 `Analysis` follows imports and copies assets and customtkinter data; step 2 `PYZ` packs modules; step 3 `EXE` (+ `COLLECT` for folder builds) writes the program. Adds icon and a version resource generated from `__version__` on Windows |
| `packaging/build_windows.bat`, `build.sh` | Install requirements, build both targets |
| Hidden import `PIL._tkinter_finder` | Pillow loads it by name when drawing an image in Tk; static analysis cannot see it, so the spec lists it |

Folder build or one file: the folder build starts faster and triggers fewer antivirus warnings; the one-file build is one exe that unpacks to a temporary folder on every start.
