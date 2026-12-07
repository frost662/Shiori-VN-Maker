SHIORI VN MAKER - START HERE
============================

Shiori VN Maker lets you make a visual novel with drag and drop. You do not
need to write any code. When your story is finished, it exports as a zip that
anyone on Windows can play by double-clicking one file.


WHAT YOU NEED
-------------

- Windows 10 or Windows 11.
- An internet connection for the first start (it downloads the parts the
  editor needs, which is a few hundred MB).
- Python 3.9 or newer, from https://www.python.org/downloads/
  Python 3.12 is a safe choice. During the install, tick
  "Add python.exe to PATH" on the first screen.

Do not run the program from inside the zip file. Unzip the whole folder first
(right-click the zip > Extract All).


STARTING THE EDITOR
-------------------

1. Double-click start_editor.bat.
2. The first time, it sets itself up. This takes a few minutes. After that it
   opens straight away.
3. The projects window opens. It lists your stories, which are kept in the
   Story folder next to Shiori VN Maker. Double-click a story to open it.

Tip: you can drag a story.vnproj file onto start_editor.bat to open that story.


SEE AN EXAMPLE FIRST
--------------------

- edit_sample.bat opens the example story, Rainy Station, in the editor.
  Look around to see how a story is built.
- play_sample.bat plays Rainy Station without the editor.


MAKE YOUR FIRST STORY
---------------------

The tutorial inside the editor is the full guide. Press F1 to open it.
These steps give you a quick start:

1. Choose New story. Type a story name and a version, such as 1.0, then press
   Create story. Your story is made in the Story folder, as Story\<your name>,
   with its story.vnproj file and an assets folder. On the first screen, select
   a story and click Rename story… or Change version… to change it later.
2. Open the Files panel (the picture icon on the far left). Drag a background
   picture from Windows Explorer onto the list. Do the same for a character.
   To rename a picture or sound, double-click it. Every step that uses it is
   updated to the new name.
3. Open the Characters panel (the person icon). Click Add, type a name, then
   drag a character picture onto the Sprites box.
4. Open the Scenes panel. Select the scene the story starts in and press
   Start here. Double-click its name to rename it.
5. In the step list, click Background and pick your picture. Click Character
   and choose the character, its expression and where it stands.
6. Click Dialogue, choose who speaks, and type a line.
7. Click Choice to give the reader a decision. Type the question and the two
   options. Each option leads to the next step, to another step of the same
   scene, or to the start of another scene, and can change a variable.
8. Press F5 to play your story. Press F7 at any time to check it for mistakes.
9. Press Ctrl+S to save. Ctrl+Z undoes your last change.

Each scene is a chapter made of steps. The steps run from top to bottom until
a choice, a jump or the end of the story.


GIVE YOUR GAME AWAY
-------------------

The game you make can be played without the editor:

1. In the editor, choose File > Export game.
2. Choose where to save the zip file.
3. Send the zip to anyone. They unzip it and double-click the game's .exe file.

The zip opens to one folder. It holds the game's .exe, which is the whole
program in one file, and a game folder with the story and every picture and
sound, packed into archives (.pak files) by kind:
  script.pak   the story
  visual.pak   pictures
  bgm.pak      music
  se.pak       sound effects
  voice.pak    voice files (from the assets\voice folder)
  system.pak   fonts and other files
The player does not need Python or the editor.

TRANSLATING A GAME
The archives are not encrypted, so a translator can work on them:
1. Open a command window in the Shiori VN Maker folder.
2. Unpack the game folder, for example:
   python -m vnmaker unpack "C:\Games\Rainy\game" "my translation"
   The folder it makes is a normal story. Open its story.vnproj in the editor,
   or edit the text in story.vnproj with any text editor.
3. Pack it again into a game folder, for example:
   python -m vnmaker pack "my translation" "C:\Games\Rainy\game"
   Then export or send that game folder. Packing replaces the old .pak files in it.

Export needs PyInstaller, which the setup installs. If the editor says it is
missing, double-click _setup.bat and try again.

To give the game an icon, choose Story > Game icon and pick a square picture.
It shows on the game window and on the .exe.


PLAYING A GAME
--------------

Mouse: click to move on, click a choice to pick it, right-click to go back.

Keys:
  Space or Enter ........ move on, or finish the text being typed
  1 to 9 ................ pick a choice
  Ctrl (hold) or S ...... skip read text (S turns skipping on and off)
  A ..................... auto mode
  L or mouse wheel up ... backlog (what was said before)
  F5 / F9 ............... quick save / quick load
  Esc or right-click .... save and load screens, settings, and back

The game's button bar, the settings, the gallery and the help open inside the
game window, over the story.

Saves are kept in your Windows user data folder (AppData\Local\VNMaker), in a
folder named after the story. This means the game still works when it is
installed somewhere that cannot be written to.


WHAT IS IN THIS FOLDER
----------------------

start_editor.bat    opens the editor
edit_sample.bat     opens the example story in the editor
play_sample.bat     plays the example story
_setup.bat          sets up the editor (run automatically by the launchers above)
requirements.txt    the Python parts the editor needs
samples\            the example story, Rainy Station
Story\              your stories, made with New story (one folder each)
vnmaker\            the program's source code
tools\              helper scripts for the sample and the tutorial
docs\               the tutorial as a Markdown file
README.md           notes for developers


TROUBLESHOOTING
---------------

"Python is missing" or setup fails
  Check your internet connection and run start_editor.bat again. If Python is
  missing, install it from python.org and tick "Add python.exe to PATH". If the
  setup keeps failing, delete the .venv folder inside this folder and try again.

Windows says the game is from an unknown publisher
  This is normal for a game that is not signed. Click "More info", then
  "Run anyway".

Antivirus quarantines the game's .exe
  Some antivirus programs flag new programs made this way. Add an exception for
  the game's folder in your antivirus settings.

The game takes a few seconds to open
  The exe unpacks the game's archives when it starts. Wait a moment.

Export says PyInstaller is not installed
  Double-click _setup.bat, wait for it to finish, then export again.
