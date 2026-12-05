<h1 align="center">Shiori VN Maker</h1>

<p align="center">
  <b>Make a visual novel without writing code.</b><br>
  Drag pictures and sounds into place, write the dialogue, and export a finished game as one zip.
</p>

<p align="center">
  <img alt="Windows" src="https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D6">
  <img alt="Python" src="https://img.shields.io/badge/python-3.9%2B-3776AB">
  <img alt="PySide6" src="https://img.shields.io/badge/GUI-PySide6-41CD52">
  <img alt="Version" src="https://img.shields.io/badge/version-0.1.0-8A7CFF">
</p>

<p align="center">
  <img src="docs/images/editor.png" alt="The Shiori VN Maker editor, with the Rainy Station sample open" width="860">
</p>

## Why Shiori

- **No coding.** Scenes, dialogue, characters, choices and variables are all built in the editor.
- **Plays where you build it.** Press F5 to play the story at any point, and F7 to check it for mistakes first.
- **Ready for players.** File > Export game makes a zip with one `.exe` and a game folder. Players need nothing
  else installed.
- **Your style.** Title screen, buttons, gallery, save and load screens, fonts and colours can all be changed.
- **Built-in help.** Press F1 for the full tutorial, with search.

<p align="center">
  <img src="docs/images/title-screen.png" alt="The title screen of the sample story" width="640">
</p>

## Download

Get the latest build from the [Releases](../../releases) page. Unzip the whole folder and read `readme.txt`
inside it. It covers setup, making a first story, exporting a game and troubleshooting.

## Quick start on Windows

1. Unzip the whole folder (don't run it from inside the zip).
2. Double-click **`start_editor.bat`**. The first run sets itself up (a few minutes, needs internet);
   after that it opens straight away. If it says Python is missing, install it from python.org and tick
   **"Add python.exe to PATH"** in the installer.

Other launchers: `edit_sample.bat` opens the example story in the editor, `play_sample.bat` plays it.
You can also drag a `story.vnproj` file onto `start_editor.bat` to open that story.

## Run it from a terminal

```
pip install -r requirements.txt
python tools/make_sample.py                                   # builds samples/rainy_station
python -m vnmaker edit                                        # editor: start or open a story
python -m vnmaker edit samples/rainy_station/story.vnproj     # editor, opening the sample
python -m vnmaker play samples/rainy_station/story.vnproj     # player only
python -m vnmaker check samples/rainy_station/story.vnproj    # find mistakes from the command line
python -m pytest                                              # all tests (headless)
```

## Tutorial

Press **F1** in the editor (or Help > Tutorial) for a full guide: every menu item, panel, step type, setting and
player control, with search and a Save as Markdown button. The same guide is in `docs/TUTORIAL.md`; regenerate
it after editing `vnmaker/tutorial.py` with `python tools/make_tutorial.py`.

## Making a story in the editor

The icons on the far left switch panels. The top bar has New / Open / Save, Undo / Redo, a
**health pill** (green “Ready to play”, or click it to list problems) and the blue **Play** button.

1. **Files panel:** drop pictures and sounds in from Explorer (they are copied into the story's `assets` folder).
2. **Characters panel:** add a character, then drop their pictures onto the sprite box. A file called
   `mira_smile.png` becomes Mira's `smile` expression. Double-click a name to rename it.
3. **Scenes panel:** each scene is a chapter. Add, rename, reorder, and mark which one the story starts in.
4. **Build a scene as a list of steps.** Drag a picture onto the stage for a background; drag a character
   from the Characters tab onto the stage to make them appear (drop position sets where they stand, and
   they snap to left / center / right); drag a character already on stage to move them. Use the **quick-add buttons** (Dialogue, Choice, Character, Background, Music, More) above the step list
   for dialogue, choices, music, sound effects, variables and "if" jumps. Drag steps in the list to reorder.
5. **F5** plays the story (including unsaved edits), **F6** plays from the current scene, **F7** checks for
   problems. Double-click a problem to jump to it.
6. **Story > Story map (Ctrl+M)** draws every scene as a box and every choice, condition and jump as an arrow.
   Drag boxes to arrange them, double-click a box to open its scene. Red boxes have errors, green is the start.
7. **Story > Variables** (the Variables panel): see the Variables section of the tutorial. Each variable has a type
(number, yes / no or text), a starting value, a status (unused, only read, or in use), and a list of the steps
that use it. Search, add with a checked dialog, and delete only when no step uses it.

**Story > Game buttons and config screen** sets up the in-game button bar and the config screen:
   - *Button bar*: which buttons show, their labels and order. Pick the edge it sits on (Top, Bottom,
     Left or Right) and how far from that edge; size is Small, Medium or Large, or any scale you type in.
     A preview on the right shows the result as you change things. Also stacked or in a row, spacing and
     background opacity.
   - *Config screen*: which options the player gets, their names and starting values. Choices, on/off
     toggles and sliders are available.
   - *Look*: the screen title, and the accent and background colours.

Everything is undoable (Ctrl+Z). Steps with problems are tinted red or yellow in the list.

| Shortcut | Action |
| --- | --- |
| Ctrl+N / O / S | New / open / save |
| Ctrl+Z / Ctrl+Shift+Z | Undo / redo |
| Ctrl+Return | Add dialogue after the selected step |
| Ctrl+D | Duplicate step |
| Delete (in the step list) | Delete step |
| F5 / F6 / F7 | Play / play from this scene / check |

The stage preview shows a scene on its own, built from that scene's steps up to the selected one,
so start each scene with its own background and characters.

8. **Story > Title screen** sets up the first screen the player sees:
   - *Layout, music and buttons*: a background picture (or none), title music, whether the story title shows
     and where (top, centre, bottom, left or right), where the six buttons sit and how big they are, plus a
     live preview. Each button's text can be changed, and the buttons can be ticked off or reordered.
     The six buttons are Start, Load, Extra (the CG gallery), Config, Help and Quit.
   - *Gallery*: the pictures the CG gallery shows, with a name and an optional caption for each. The gallery
     screen has its own heading, the number of pictures per row (2 to 6), whether locked pictures show as slots
     or are hidden, and the label on locked pictures. Drag thumbnails to change their order, and use Add all
     pictures to bring in every picture in the story at once. A picture unlocks the first time a
     background step in the story shows it during play, and stays unlocked after restarts. Tick "Unlocked from
     the start" to show a picture before the player has seen it.
   - *Look: fonts, colours and opacity*: for the story title, the button text and the button box, choose a
     font (Add font… brings in a .ttf or .otf file), size, bold and italic, alignment, text colour, the colour
     when the mouse is over a button, an outline (colour and width), a shadow (colour and distance), and
     opacity. The button box has its own fill, hover fill, border, border opacity and corner rounding.
   - *Help*: the text shown by the Help button.

   To add a CG to the gallery, add the picture to the story, put it in the gallery list, and use it as a
   background step in the scene where the player should see it.

## Player controls

| Action | Input |
| --- | --- |
| Advance / finish typing | Click, Space, Enter |
| Pick a choice | Click, or keys 1-9 |
| Skip (stops at choices) | Hold Ctrl, or press S to toggle |
| Auto mode | A |
| Backlog | L or scroll up |
| Quick save / quick load | F5 / F9 |
| Save / load slots, text speed, fullscreen, config | Right-click or Esc |

The button bar on the game screen (set up in the editor) works with the mouse. Its buttons
are Skip, Auto, Log, Save, Load, Config and Title, shown in whatever order and size the author chose.
Settings, the gallery, help, the backlog and the save and load slots open inside the game window, over the
story, not in separate windows. Press Return or Esc to go back to the story.

The config screen takes its font and colours from the story's Look settings (Story > Game buttons and config
screen > Look). Its window opacity setting fades the dialogue box during play and the sample on the config screen.
The player's settings (display mode, text speed, window opacity, volumes and so on) are saved
in `config.json` next to the save slots.

Saves go to your user data folder (`VNMaker/<story title>/saves`), so a finished
game works even when installed somewhere read-only.

## Project format

A story is a folder holding `story.vnproj` (JSON) and an `assets/` folder. Block types:
`bg`, `show`, `hide`, `say`, `choice` (options can have conditions), `set`, `if`,
`jump`, `music`, `sfx`, `end`. Dialogue can contain `{variable}` placeholders.

## Layout

```
vnmaker/model.py          project data model, JSON load/save, validation
vnmaker/engine.py         story engine: branching, variables, save snapshots (no GUI code)
vnmaker/render.py         drawing shared by the player and the editor stage
vnmaker/player.py         PySide6 player
vnmaker/editor/document.py   editing operations with undo/redo (every change goes through here)
vnmaker/editor/panels.py     scenes, characters, files and variables panels
vnmaker/editor/stage.py      stage preview: drop target, draggable characters
vnmaker/editor/blocks.py     step list
vnmaker/editor/inspector.py  per-step forms
vnmaker/editor/window.py     main window, toolbar, welcome screen, preview play, story check
vnmaker/editor/theme.py      colours and stylesheet (change the look here)
vnmaker/editor/graph.py      story map: scene boxes, arrows, drag to arrange
vnmaker/editor/game_ui.py    dialog for the button bar, config options and look
vnmaker/ui_config.py         button bar, config options and player settings (no Qt)
vnmaker/config_screen.py     the config screen the player sees
vnmaker/editor/title_ui.py   title screen editor (layout, music, buttons, gallery, help)
vnmaker/extras.py            the CG gallery and help screens the player sees
vnmaker/tutorial.py          the tutorial text (plain data, used by the window and the Markdown export)
vnmaker/editor/tutorial_dialog.py  the tutorial window (Help > Tutorial, F1)
docs/TUTORIAL.md             the tutorial as Markdown (generated by tools/make_tutorial.py)
vnmaker/styling.py           draws styled title text, buttons and custom fonts (shared by player and editor)
vnmaker/editor/style_widgets.py  colour buttons, font picker and the style form used in the editor
vnmaker/editor/icons.py      icons drawn in code
vnmaker/editor/widgets.py    flow layout, segmented control, chips
tools/make_sample.py      builds the sample story and its placeholder art
tests/                    engine, player and editor tests (headless)
```

## Known limits

- Save As to a different folder is not supported yet (assets live beside the story file).
- Only images and audio (png, jpg, webp, bmp, gif, wav, ogg, mp3, flac, m4a) can be imported.
- The main target is Windows. The exported game has been run by hand on Windows with the sample story;
  other stories have not been tested on Windows yet.

## Roadmap

Done: one-click export to a Windows `.exe` (PyInstaller), game icon.
Next: templates and themes.

## License

No license has been chosen yet.
