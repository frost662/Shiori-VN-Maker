# Shiori VN Maker 0.1.0

A visual novel maker for Windows. Build a story by dragging pictures and sounds into place,
play it in the editor, and export it as a zip that anyone can play by double-clicking one file.
No coding needed.

## What is in this release

- **Editor:** drag-and-drop stage, scenes, characters and sprites, files and variables panels, undo and redo,
  story check (F7), story map, and a built-in tutorial (F1).
- **Player:** dialogue, choices, branching, auto mode, skip, backlog, quick save and load, save and load screens
  with a picture of each save, a CG gallery, help, and settings.
- **Customisation:** the game buttons and config screen, the title screen (music, buttons, gallery), and the
  look of the gallery, save and load screens. Window size from 1280x720 up to 1920x1080, always 16:9.
- **Export:** File > Export game makes a zip with one `.exe` (the whole program in one file) and a `game` folder
  holding the story and every picture and sound. Players need nothing else installed.
- **Game icon:** Story > Game icon sets the icon for the game window and the `.exe`.
- **Docs:** `readme.txt` (start here, written for players and story makers) and the tutorial.

## Getting started

1. Download `Shiori-VN-Maker-v0.1.0.zip` below and unzip the whole folder.
2. Read `readme.txt` in the folder.
3. Double-click `start_editor.bat`. The first run needs internet and takes a few minutes.

You need Windows 10 or 11 and Python 3.9 or newer from python.org (tick "Add python.exe to PATH").

## Known limits

- Assets live beside the story file, so Save As to another folder is not supported yet.
- Only images (png, jpg, webp, bmp, gif) and audio (wav, ogg, mp3, flac, m4a) can be imported.
- The exported game is large (about 90 MB zipped for the sample story), because it includes the window toolkit.
- Windows is the main target. The exported game has been run by hand on Windows with the sample story.

## Checksum

SHA-256 of `Shiori-VN-Maker-v0.1.0.zip`:

```
f7e3aac3e6798ee84b6f57e4f219216f147148a4f0c01c8bebece5ffcb996a2b
```
