# Shiori VN Maker tutorial

Contents:
- [Welcome and setup](#start)
- [Your first story in ten minutes](#first_story)
- [The editor window at a glance](#window)
- [Every menu item](#menus)
- [The Files panel: pictures, sounds and fonts](#files)
- [The Characters panel](#characters)
- [The Scenes panel](#scenes)
- [The Variables panel](#variables)
- [The stage](#stage)
- [Working with steps](#steps)
- [Every step type, field by field](#step_types)
- [Checking the story for problems](#problems)
- [The story map](#story_map)
- [The button bar on the game screen](#button_bar)
- [The config screen: options and look](#config_screen)
- [The title screen](#title_screen)
- [The CG gallery](#gallery)
- [Playing and testing your story](#testing)
- [Controls in the player](#player)
- [Settings and where files are kept](#player_settings)
- [The story file](#file_format)
- [Keyboard shortcuts in the editor](#shortcuts)
- [Troubleshooting and known limits](#troubleshooting)

<a id="start"></a>
## Welcome and setup

Shiori VN Maker lets you build a visual novel by dragging pictures and sounds into place and writing dialogue. You do not need to write code. A finished story can be played straight from the editor or from the command line.

### Starting the editor on Windows

- **start_editor.bat**: Opens the editor. The first run sets up its own Python environment; this takes a few minutes and needs internet. After that it opens straight away.
- **edit_sample.bat**: Opens the Rainy Station example story in the editor, so you can see a finished story.
- **play_sample.bat**: Plays the example story without the editor.
- **story.vnproj on start_editor.bat**: Drag a story file onto start_editor.bat to open that story.

### Starting the editor from a terminal

Install the requirements once with pip, then use the commands below from the project folder.

- **pip install -r requirements.txt**: Installs PySide6 (the window toolkit) and pytest (the tests).
- **python -m vnmaker edit**: Opens the editor on the welcome screen.
- **python -m vnmaker edit <story.vnproj>**: Opens the editor on a particular story.
- **python -m vnmaker play <story.vnproj>**: Plays a story in the player only.
- **python -m vnmaker check <story.vnproj>**: Lists every mistake in a story and exits with an error code if there are any. Good for checking before sharing.
- **python -m pytest**: Runs the automatic tests.

> **Tip:** The sample story is in samples/rainy_station. Open it once and click through it; every feature in this tutorial appears there in some form.

<a id="first_story"></a>
## Your first story in ten minutes

This walk-through builds a tiny story with one character and one choice. Follow it once and the rest of the editor will make sense.

1. Choose New story on the first screen (or File > New story…). Type a story name and a version, such as 1.0, then press Create story. Your story is made in the Story folder next to Shiori VN Maker, with its story.vnproj file and an assets folder.
2. Open the Files panel (the picture icon on the far left). Drag a picture from Windows Explorer onto the list. It is copied into the story's assets folder. Do this for a background, for example a room, and for a character picture.
3. Open the Characters panel (the person icon). Click Add, type a name, then drag a character picture onto the Sprites box. A file named mira_smile.png becomes an expression called smile. A Photoshop file (.psd) can also be added: every picture layer comes in, so one file can hold many expressions. The Characters panel is split into three boxes: People, Pictures (the sprites of the person you picked) and PSD presets. To save a look of a .psd, click Add PSD preset, choose the picture, name the look (for example sad, happy or neutral) and tick its layers. The preview on the right shows the picture on the story's stage: drag the character to place it, or set Size, Across, Height and Mirror. Then pick the look by name in the Show character step, and it takes its saved place and size. Pick the layers to show in the Show character step. Layer opacity, blend modes, clipping masks, layer masks and invert and solid colour layers are kept. Other adjustment layers (curves, levels, hue and saturation and so on) are left out, and the editor lists them when the file is added.
4. Open the Scenes panel. Select the scene the story should begin in and press Start here. Double-click its name to rename it, for example Intro.
5. In the step list, click Background in the quick-add row. Pick the room picture in the Picture box of the step on the right.
6. Click Character in the quick-add row. Choose the character and an expression, and choose where they stand (left, centre or right).
7. Click Dialogue. Choose who speaks and type a line of text.
8. Click Choice. Type a question, then edit the two options: give each a text and say where it leads. Leads to can be the next step, another step of this scene, or the start of any scene. Several options can lead to different steps of the same scene, the way most visual novels branch.
9. Press F5 to play the story. Click to move on. Press F7 at any time to check the story for mistakes.
10. Press Ctrl+S to save. Everything you do can be undone with Ctrl+Z.

> **Tip:** Each scene is a chapter made of steps. Steps run from top to bottom, one after another, until a choice, a jump or the end of the story.

<a id="window"></a>
## The editor window at a glance

The window is split into four areas.

- **Top bar**: New, Open and Save on the left; Undo and Redo; the health pill in the middle; and the blue Play button on the right. The Play button has a small arrow: its menu plays from the start or from the current scene.
- **Icons on the far left**: Switch between the side panels: Scenes, Characters, Files and Variables.
- **Centre**: The stage at the top shows what the current scene looks like at the selected step. Below it is the list of steps in the scene.
- **Right**: The inspector shows the form for the selected step, so you can change what it does.

### The health pill

The pill tells you whether the story is ready to play. Green says Ready to play. Otherwise it lists how many problems there are. Click it to open the list; double-click a problem to jump to the step that has it.

### The status bar

The bottom edge shows which scene and step are selected, and whether everything is saved. Messages such as Title screen updated appear there for a few seconds.

<a id="menus"></a>
## Every menu item

### File

- **New story…**: Asks for a story name and version, then makes the story in the Story folder. Shortcut Ctrl+N.
- **Open story…**: Opens a story.vnproj file. Shortcut Ctrl+O.
- **Export game…**: Makes a zip of the finished game, laid out like Ren'Py's: one folder with <Name>.exe to double-click (it holds the whole program in one file), and a game folder with the story file and every picture and sound. Players need nothing else. The setup installs PyInstaller, which builds the .exe. Export works on the story as it is now. Saves go to a saves folder next to the exe, so they stay with the game.
- **Save**: Saves the story. Shortcut Ctrl+S. Saving writes the whole story file atomically, so a crash cannot leave a half-written file.
- **Exit**: Closes the editor.

### Edit

- **Undo / Redo**: Step backwards and forwards through every change. Shortcuts Ctrl+Z and Ctrl+Shift+Z. Typing in one field is merged into a single undo step.
- **Duplicate step**: Copies the selected step directly below it. Shortcut Ctrl+D.
- **Move step up / down**: Moves the selected step one place up or down in its scene. Shortcuts Alt+Up and Alt+Down.
- **Delete step**: Removes the selected step. Shortcut Ctrl+Backspace. You can also press Delete in the step list.

### Story

- **Add step**: Submenu with every step type. Each one is added after the selected step.
- **Add dialogue**: Adds a dialogue line after the selected step. Shortcut Ctrl+Return.
- **Story title…**: Changes the title shown on the title screen and in the window title.
- **Story version…**: Changes the story's version, such as 1.0. It shows in the window title and in your stories list. Undo works on it. The first screen can change it too, see Rename story.
- **Rename story… and Change version… (first screen)**: Select a story on the first screen, then click one of these buttons. Renaming also renames the story's folder in the Story folder and keeps the story working. A story kept outside the Story folder only changes its name and version.
- **Check story for problems**: Looks through the whole story and lists every mistake. Shortcut F7.
- **Play from the start**: Plays the story from its first scene, including unsaved edits. Shortcut F5.
- **Play from this scene**: Plays starting at the scene you have selected. Shortcut F6.
- **Story map…**: Opens the picture of how the scenes connect. Shortcut Ctrl+M. See the Story map section.
- **Game buttons and config screen…**: Sets up the button bar on the game screen, the options on the config screen, and the look of the config screen. The Dialogue box tab sets the box the story's text appears in: its colour and opacity, its border, corner rounding, height, distance from the bottom and sides, the space around the text, and the text sizes. A live preview shows it.
- **Game icon…**: Chooses the picture used as the game's icon: it shows on the player window, and on the program (.exe) when you export. Pictures are copied into assets. Remove game icon goes back to the default. A square picture works best.
- **Title screen…**: Sets up the title screen: its picture, music, buttons, look, gallery and help. See the Title screen section.

### Help

- **Tutorial…**: Opens this tutorial. Shortcut F1.

<a id="files"></a>
## The Files panel: pictures, sounds and fonts

The Files panel lists every picture and sound the story uses. Everything in it is copied into the story's assets folder, so a story folder can be moved or zipped and still work.

- **Import files…**: Opens a file picker and copies the chosen pictures or sounds into assets. Files that are already in assets are not copied again.
- **Drag and drop**: Drag pictures and sounds from Windows Explorer straight onto the list.
- **Remove**: Deletes the selected file from the assets folder. The editor refuses if a step still uses it, and names the step, so you know what to change first.
- **Supported files**: Pictures: png, jpg, webp, bmp and gif. Sounds: wav, ogg, mp3, flac and m4a. Fonts (for the title and config screens) are added from those screens, as .ttf or .otf files.

> **Tip:** Name pictures for the Characters panel carefully. A file called mira_smile.png is read as the smile expression of Mira. Use the same name pattern for every expression.

<a id="characters"></a>
## The Characters panel

A character is a person who appears on the stage. Each character has a name, a colour (used for their name tag in dialogue) and any number of sprites. A sprite is a picture of the character in one expression.

- **Add**: Creates a new character. Type a name; the editor makes a safe id from it.
- **Delete**: Removes the character. Steps that use them will then show a problem.
- **Colour…**: Changes the colour used for the character's name tag.
- **Double-click a name**: Renames the character.
- **Sprites box**: Drop picture files onto it to add sprites. The part of the file name after the underscore is the expression: mira_smile.png becomes the smile expression of Mira.
- **Add sprite… / Remove sprite**: Adds a sprite from a file picker, or removes the selected one.

> **Tip:** A character needs at least one sprite before a Show character step can pick an expression. Expression names are whatever the file names say, such as smile, worried or default.

<a id="scenes"></a>
## The Scenes panel

A scene is a chapter. The story starts in the scene marked as the start, and it moves to another scene with a Jump, a Choice or an If step.

- **Add**: Creates a new empty scene.
- **Delete**: Removes the scene. The editor refuses if other steps still lead to it.
- **Up / Down**: Changes the order of scenes. The order is only for your own tidiness, and for the Tidy layout of the story map.
- **Start here**: Marks the selected scene as the one the story begins in.
- **Double-click a name**: Opens a box to type the new name. Press Enter or OK to save it, or Cancel to keep the old one. Names are shown in the story map and in problem messages.

<a id="variables"></a>
## The Variables panel

A variable is a named value the story remembers as the player makes choices: trust, money, whether a door is open. Variables are how a story can branch: a choice can change a variable, and an If step can send the story somewhere different depending on it.

### The three types

- **Number**: Whole or decimal numbers, such as 0, 3 or 2.5. A Change variable step can add to it or take from it.
- **Yes / no**: On or off, such as door_open. Type yes, no, true, false, on, off, 1 or 0.
- **Text**: Any words, such as the name of a city. A Change variable step can set text, or add words to the end of it with Increase by. Decrease by is not allowed for text.

### The columns

| Column | What it shows |
| --- | --- |
| Name | The variable's name. Double-click to rename it; the name is changed in every step that uses it. |
| Type | Number, Yes / no or Text. Changing the type converts the starting value where it can, and falls back to 0, no or empty text where it cannot. |
| Starts at | The value the variable has at the start of the story. Double-click to change it. A value that does not match the type is refused with a message. |
| Status | Unused (no step uses it), Only read (checked or shown, but nothing changes it, so it always starts at its value), or In use (steps change it and check it). |
| Used in | How many steps use it. Hover to see each one. Double-click to jump to the first one. |

### Working with variables

- **Add…**: Opens a dialog to type the name, choose the type and set the starting value. The name is checked for spaces, punctuation and clashes before it is accepted.
- **Search variables**: Type part of a name to show only matching variables.
- **Select a row**: A plain summary appears underneath: its type, its starting value, how many steps change it, check it and show it, and advice on what is missing.
- **Delete**: Removes the selected variable. The editor refuses while steps use it, and lists those steps, so you can remove them or rename the variable first.

### Showing a value in dialogue

Put the name in braces anywhere in a line of dialogue, a choice question or a choice option, for example "You have {money} coins." The player sees the current value when the line is shown. Renaming the variable also updates these placeholders.

> **Tip:** Use names that say what they mean: trust_mira is clearer than v1. Names may use letters, numbers and underscores, and must start with a letter.

<a id="stage"></a>
## The stage

The stage shows the current scene as it will look at the selected step. It is built from the steps from the start of the scene up to the selected one, so it always matches what the player will see at that point.

- **Background**: Drag a picture from the Files panel onto the stage. It becomes the background of the scene.
- **Show a character**: Drag a character from the Characters panel onto the stage. Where you drop them sets where they stand. They snap to left, centre or right.
- **Move a character**: Drag a character already on the stage to move them. This changes the Where setting of their Show character step.
- **Selected step**: Click a step in the step list and the stage updates to that point in the scene.

> **Tip:** Because the stage is built from the start of the scene, start each scene with its own background and characters. Otherwise the stage will show what was on screen in the previous scene.

<a id="steps"></a>
## Working with steps

The step list shows the steps of the current scene from top to bottom. Each step is a card with a coloured badge for its type, a title, a short description and its number.

- **Add a step**: Use the quick-add row above the list (Dialogue, Choice, Character, Background, Music, More), or the More menu, or Story > Add step. A new step goes after the selected one.
- **Select a step**: Click it. The inspector on the right shows its form.
- **Reorder**: Drag a step up or down in the list, or use Alt+Up and Alt+Down.
- **Duplicate**: Right-click a step and choose Duplicate, or press Ctrl+D.
- **Delete**: Press Delete in the step list, use right-click > Delete, or press Ctrl+Backspace.
- **Colours**: A step with a problem is tinted red (error) or yellow (warning), so you can see it at a glance.

Every change goes through the undo history, so Ctrl+Z reverses any mistake.

<a id="step_types"></a>
## Every step type, field by field

Each step type does one thing. The inspector shows the fields for the selected step. Here is what each field means.

### Dialogue (say)

- **Who speaks**: A character, or Narrator (no name tag). The name is shown in the character's colour.
- **Text**: What is said. Long lines wrap. Use {variable} to show a variable's value; see the Variables section.
- **Speaker effect**: Optional. A short effect (shake, pop, bounce or jump) on the speaker's picture as the line starts. Only happens if the speaker is on the stage.

### Background (bg)

- **Picture**: The picture behind the characters. Choose it from the list of pictures in the story.
- **Fade**: When ticked, the new background fades in over the old one instead of cutting straight to it. Screen effects in the player's settings can turn fading off.

### Show character (show)

- **Character**: Who appears. A character only stays on stage within the scene that shows them: each scene starts with an empty stage, so show them again in every scene they appear in. Hide character removes them from the stage.
- **Expression**: Which sprite of the character to show. The list also has the character's PSD presets, marked (preset); picking one sets the picture, the layers saved in it, and the place and size saved with it.
- **Layers**: Only for a sprite made from a .psd file: the Photoshop layers as a tree. Click the arrow on a group to fold or open it, and type in Find a layer to search. Tick a layer to show it, or untick it to hide it; ticking or unticking a group switches all of its layers. All on, All off and Reset change every layer at once. Changing the Expression resets the ticks to the file's own visibility.
- **Where**: Left, centre or right on the stage, or a far-left and far-right position.
- **Across**: The exact left-to-right position, 0% (left edge) to 100% (right edge). Changing it moves the character away from the named position.
- **Height**: How far the character is lifted off the bottom of the screen, as a percentage of the screen height. Negative values move the character down past the bottom edge, which is useful with a large Size to show only the upper half of a body. Range: -300% to 100%.
- **Size**: The picture's size, 20% to 350%. 100% is the picture as drawn.
- **Mirror sideways**: Flips the picture left to right.
- **Effect when it appears**: Optional. A short effect (shake, pop, bounce or jump) played once as the character appears. See the Effect step for what each one does.

### Hide character (hide)

- **Character**: Who leaves the stage.

### Effect (effect)

- **Character**: Who the effect is played on. They must be on the stage when the step runs.
- **Effect**: Shake (the picture trembles side to side), Pop (grows a little and springs back), Bounce (hops twice on the spot) or Jump (one higher hop).
- **Length**: How long the effect lasts, 100 to 3000 milliseconds. Effects are not shown while the player is skipping, and they are not replayed when a saved game is loaded.

### Choice

- **Question**: Shown above the options. Can be left empty.
- **Options**: Each option has text and a Leads to target, and optionally a condition and a variable change. Leads to can be the next step in this scene, any step of this scene (so several choices can share one scene and carry on from different steps), or the start of another scene. Add and remove options with the buttons under the list.
- **Change a variable**: Optional. When the option is picked, the variable changes: set to, increase by or decrease by the amount you type. Nothing changes until the reader picks that option.
- **Condition**: A variable, a comparison (is, is not, is less than, is at most, is more than, is at least) and a value. The option is hidden when the condition is false.

### Change variable (set)

- **Variable**: The variable to change.
- **Do this**: Set to, increase by, or decrease by. Increase and decrease work on numbers; set works on every type.
- **Value**: The new value, or the amount to add or take away. Type yes or no for a yes / no variable.

### If

- **If variable**: The variable to check.
- **Comparison**: is, is not, is less than, is at most, is more than or is at least.
- **Value**: What to compare with.
- **Then go to**: The scene the story continues in when the check is true. When it is false, the story simply carries on to the next step.

### Jump to scene (jump)

- **Go to scene**: Moves the story to that scene straight away.

### Music

- **Track**: A sound from the Files panel. It keeps playing, looping, until another Music step changes it.

### Sound effect (sfx)

- **Sound**: A short sound played once when the step is reached.

### Voice

- **Clip**: A voice recording from the Files panel. It plays once when the step is reached, and a new voice clip cuts off the one before it. Put it just before the dialogue it belongs to. Voice is not heard while the player is skipping. Voice clips are packed into voice.pak when the game is exported.

### The End (end)

Ends the story. The player sees The End, then the title screen.

<a id="problems"></a>
## Checking the story for problems

The editor checks the story as you work. Two levels are shown: errors stop a story from playing properly, and warnings point to something that may not be what you meant.

- **Errors**: A missing picture or sound file, a step that goes to a scene that does not exist, a character that is shown but not defined, a choice with no options, a background with no picture.
- **Warnings**: A dialogue line with no text, a variable with no starting value (it starts at 0), a sprite name that the character does not have.
- **Where to see them**: The health pill, the step tints, the Story > Check story for problems command (F7), and the command line check.

Double-click a problem in the list to go to its step. The F5 play command still works when there are errors, after you confirm; the editor warns you first.

<a id="story_map"></a>
## The story map

The story map (Story > Story map, or Ctrl+M) draws every scene as a box and every link as an arrow. Use it to see the shape of the story and find dead ends.

- **Boxes**: One per scene. The green box is the start scene. A red box has an error.
- **Arrows**: Grey arrows are jumps, blue arrows are choices and amber arrows are If steps. The label on each arrow is the choice text, or the condition.
- **Drag a box**: Moves it. The positions are saved in the story file, and can be undone.
- **Double-click a box**: Opens that scene in the editor, so you can work on it straight away.
- **Refresh**: Redraws the map from the story as it is now.
- **Tidy layout**: Forgets your positions and arranges the boxes again in columns, by how many links away each scene is from the start. Scenes that nothing leads to are put in a column of their own.
- **Fit**: Zooms so that the whole map is visible.
- **Select several**: Drag on empty space to draw a box around several scenes and select them together.

> **Tip:** A scene box that is not connected to the start is usually a mistake. Either link to it, or delete it.

<a id="button_bar"></a>
## The button bar on the game screen

The button bar is a column or row of buttons shown during play. Set it up in Story > Game buttons and config screen, on the Button bar tab. A preview on the right shows the bar as it will look.

- **Show the button bar during play**: Switches the whole bar on or off.
- **Position: Top, Bottom, Left, Right**: Which edge of the screen the bar sits against. The bar is centred along that edge.
- **Distance from that edge**: How far from the edge, in pixels.
- **Size: Small, Medium, Large**: Quick sizes (75%, 100% and 150%).
- **Fine size (scale)**: Any size from 50% to 200%.
- **Orientation**: Stacked (one button under another) or In a row. Top and Bottom suggest a row, Left and Right suggest a column; you can change either.
- **Button width and height**: The size of each button, in pixels, before the scale is applied.
- **Gap between buttons**: The space between buttons, in pixels.
- **Background opacity**: How see-through the dark box behind the bar is. 0% is invisible, 100% is solid.
- **Buttons list**: Tick a button to show it, select it to change its label in the Label box, and use Move up and Move down to change the order.

### The buttons

| Button | What it does during play |
| --- | --- |
| Skip | Turns skipping on or off: text is passed quickly until a choice. |
| Auto | Turns auto mode on or off: each line moves on by itself after a short wait. |
| Log | Opens the backlog of everything said so far. |
| Save | Opens the save slots so you can save the game. |
| Load | Opens the save slots so you can load a game. |
| Config | Opens the config screen (the player's settings). |
| Title | Returns to the title screen. The current game is not saved. |

<a id="config_screen"></a>
## The config screen: options and look

The config screen is where the player changes how the game works. You choose which options appear, their names and their starting values, in Story > Game buttons and config screen, on the Config screen tab.

### The options

- **Display mode**: Windowed or Full screen. The F key in the player also switches.
- **Window size**: The size of the game window when it is windowed: 1280 x 720, 1600 x 900 or 1920 x 1080. Pictures and buttons keep their places at any size. If the screen is smaller than the size chosen, the window is made to fit it. Full screen ignores this option.
- **Screen effects**: On or off. When on, backgrounds and characters fade in and out.
- **Resume skipping after choices**: When on, skip mode carries on past a choice that the player makes while skipping.
- **Text speed**: How quickly letters appear, in characters per second (10 to 100).
- **Auto mode extra pause**: An extra pause after each line in auto mode (0 to 10, each step half a second).
- **Window opacity**: How see-through the dialogue box is (30% to 100%). The sample on the config screen shows it.
- **Music volume**: How loud the music is (0 to 100).
- **Sound effects volume**: How loud sound effects are (0 to 100).

Each option has a type. Choices and on/off toggles are buttons, and numbers are sliders. You can remove an option, change its label, or change its starting value for players.

### The Look tab

- **Screen title**: The heading at the top of the config screen.
- **Font**: A font file from the story (Add font… imports a .ttf or .otf file). Default font uses the system font.
- **Accent colour**: Used for buttons, headings and the markers on the bar.
- **Background colour**: The colour of the screen behind the cards.
- **Title colour and title size**: The heading's colour and size in pixels.
- **Heading colour**: The colour of each option's name.
- **Text colour and text size**: The colour and size of the words on buttons and labels.
- **Card colour and card opacity**: The white (or chosen) panel behind each option, and how see-through it is.
- **Card border colour and width**: The outline around each card.
- **Corner rounding**: How round the corners of cards and buttons are.
- **Option button colour and chosen option colour**: The colour of an unselected button and of the one chosen.

> **Tip:** Outlines and shadows are not available on the config screen, because the screen is drawn with the standard interface style. They are available on the title screen.

<a id="title_screen"></a>
## The title screen

The title screen is the first thing the player sees. Set it up in Story > Title screen. It has four tabs: Layout, music and buttons; Look; Gallery; and Help.

### Layout, music and buttons

- **Background**: A picture from the story behind the title, or no picture for a plain colour.
- **Music**: A sound that plays while the title screen is open. It stops when a game starts and starts again when the player returns to the title.
- **Show the story title**: Shows or hides the story's name on the title screen.
- **Title position**: Top, Centre, Bottom, Left or Right.
- **Title distance from edge**: How far from that edge, in pixels.
- **Button position**: Top, Centre, Bottom, Left or Right for the whole block of buttons.
- **Buttons distance from edge**: How far from that edge, in pixels.
- **Button size, Fine size, Orientation, width, height, gap**: The same as the button bar: quick sizes, a scale, stacked or in a row, and each button's size.
- **Buttons list**: Six buttons, in order: Start, Load, Extra, Config, Help and Quit. Tick a button to show it, select it to change its text, and use Move up and Move down to change the order.
- **Preview**: The title screen as the player will see it. It updates as you change things.

### What each button does

| Button | What it does |
| --- | --- |
| Start | Starts a new game from the first scene. |
| Load | Opens the save slots so the player can load a game. |
| Extra | Opens the CG gallery. See the Gallery section. |
| Config | Opens the config screen. |
| Help | Shows the help text from the Help tab. |
| Quit | Closes the game. |

### The Look tab

Three groups of settings: the story title, the button text and the button box. Each has a font, a size, bold and italic, the alignment, a text colour, an outline (colour and width), a shadow (colour and distance), and opacity. The button text also has a colour for when the mouse is over the button. The button box has its own fill colour and opacity, a hover fill, a border (colour, width and opacity) and corner rounding. The preview updates as you change them.

> **Tip:** Opacity controls how see-through something is: 100% is solid, 0% is invisible. The button box opacity and the text opacity each have their own setting.

### Gallery and Help

The Gallery tab lists the pictures for the CG gallery; see the next section. The Help tab edits the text shown by the Help button. Each line of text becomes a line on the help screen.

<a id="gallery"></a>
## The CG gallery

The Extra button on the title screen opens a gallery of pictures from the story. Each entry is a picture with a name.

- **Adding a picture**: Title screen > Gallery > Add picture, then choose the picture, give it a name and tick Unlocked from the start if the player should see it without reaching it in the story.
- **How pictures unlock**: A picture unlocks the first time a background step in the story shows it during play. So to reward the player with a picture, show it as a background in the scene where it belongs.
- **Locked pictures**: Shown with a question mark and the name Locked, so the player knows there is something to find.
- **Viewing**: Double-click an unlocked picture to see it full size.
- **Keeping unlocks**: Unlocks are saved next to the player's saves, so they survive closing the game.
- **Look**: Title screen > Gallery > Look sets the heading, the pictures per row, the card size (50 to 100 percent of each card's share of the row), the corner rounding and the card frame colour. It also sets the background, a colour or a picture, and the heading, text and button colours. Standard look puts the defaults back. An empty heading colour follows the story's accent colour. The Look and preview page shows the gallery as the player sees it, and it updates as you change things.
- **Save and load**: Title screen > Save and load sets the save and load screens: their headings, the slots across, down and per page, the slot size, corners, colours and border, which parts of a save show (picture, number, date, story line), the empty-slot text, text and heading size, the page buttons, the background, and whether the bar of links shows. The Look and preview page shows either screen as the player sees it. Each save keeps a small picture of the game at the time.

> **Tip:** Put each CG on a background step in the scene where it happens. To test it, play the story and reach that scene, then open Extra on the title screen.

<a id="testing"></a>
## Playing and testing your story

- **F5**: Plays the whole story from the start, including any edits you have not saved yet.
- **F6**: Plays from the scene you have selected.
- **Play button**: The blue button in the top bar. Its arrow opens a menu with the same two choices.
- **F7**: Checks the story and lists any problems. Double-click a problem to go to it.
- **Check from the command line**: python -m vnmaker check story.vnproj gives the same list without opening the editor.

Testing with F6 is the quickest way to try one scene. The player starts with the same title screen as the finished game, so you can also test the buttons and the gallery.

<a id="player"></a>
## Controls in the player

The player is what the people you share the story with will use. Everything here works the same in an editor test and in the finished game.

### Mouse

- **Click the picture or text**: Shows the rest of the line at once, then moves on at the next click.
- **Click a choice**: Picks that option.
- **Click a button on the bar**: Does what the button says (see the table in the button bar section).
- **Scroll up**: Opens the backlog.
- **Right-click**: In the story, opens the menu: Resume, Save, Load, Backlog, Auto mode, Skip mode, Text speed, Config, Fullscreen, Return to title and Quit. On a panel (Config, Backlog, Save, Load, Help, Gallery), goes back, the same as its Return button. In the gallery, it goes from a picture back to the thumbnails.

### Keyboard

| Key | What it does |
| --- | --- |
| Space or Enter | Shows the rest of the line, then moves on. On the title screen, starts a new game. |
| Ctrl (held down) | Skips text while it is held down. |
| S | Turns skip mode on or off. |
| A | Turns auto mode on or off. |
| L | Opens the backlog. |
| 1 to 9 | Picks that numbered choice. |
| F5 | Quick saves to the quick slot. |
| F9 | Quick loads from the quick slot. |
| F or F11 | Switches between windowed and full screen. |
| Esc | Leaves full screen; otherwise opens the menu. |

### Saving and loading

The save screen has eight slots. Each shows when it was saved and the words that were on screen. Empty slots can only be saved to, and a slot with a save can be loaded. The quick save (F5) and quick load (F9) use one separate slot. A save cannot be made on the title screen or at the end of the story.

### Backlog

The backlog lists the most recent lines with the speaker's name. Use it to re-read something missed.

### Auto mode and skip mode

Auto mode moves on by itself once the line has been read, with a wait that depends on the length of the line and the Auto mode extra pause setting. Skip mode moves quickly through text you have already seen and stops at each choice.

<a id="player_settings"></a>
## Settings and where files are kept

The player keeps its settings and saves in the user's data folder, under VNMaker and then the story's title. This means a finished game still works when it is installed somewhere that cannot be written to.

- **saves/slot_1.json to slot_8.json**: The eight save slots.
- **saves/slot_quick.json**: The quick save.
- **saves/config.json**: The player's own choices from the config screen: display mode, text speed and so on.
- **saves/unlocked.json**: Which gallery pictures the player has unlocked.

<a id="file_format"></a>
## The story file

A story is a folder with a file called story.vnproj and an assets folder beside it. The .vnproj file is plain text in JSON format, so you can open it in any text editor. It is best to edit it through the editor, though.

- **format**: The version of the file format. Newer versions are refused by older editors.
- **title**: The story's title.
- **resolution**: The logical screen size, for example [1280, 720]. Everything is drawn at this size and scaled to fit the window.
- **start**: The id of the scene the story starts in.
- **variables**: Each variable and its starting value.
- **characters**: Each character, with a name, a colour and its sprites.
- **scenes**: Each scene, with a name and a list of steps. Each step has a type and its fields.
- **ui**: Settings for the editor and the player: the button bar (shortcuts), the config screen (settings and config_style), the title screen (title_screen) and the story map positions (graph).

### The step types in the file

bg, show, hide, effect, say, choice, set, if, jump, music, sfx, voice and end. Each has the fields shown in the step types section, using the same names.

<a id="shortcuts"></a>
## Keyboard shortcuts in the editor

| Shortcut | Action |
| --- | --- |
| Ctrl+N | New story |
| Ctrl+O | Open story |
| Ctrl+S | Save |
| Ctrl+Z | Undo |
| Ctrl+Shift+Z | Redo |
| Ctrl+Return | Add dialogue after the selected step |
| Ctrl+D | Duplicate the selected step |
| Ctrl+Backspace | Delete the selected step |
| Delete (in the step list) | Delete the selected step |
| Alt+Up / Alt+Down | Move the selected step up or down |
| F1 | Open this tutorial |
| F5 | Play from the start |
| F6 | Play from this scene |
| F7 | Check the story for problems |
| Ctrl+M | Open the story map |

<a id="troubleshooting"></a>
## Troubleshooting and known limits

- **A picture shows as missing**: The file was moved or deleted outside the editor. Put it back in assets, or choose the picture again in the step.
- **A font does not change**: Make sure the font file is .ttf or .otf and was added with Add font…. Fonts only apply to the title screen and the config screen.
- **A variable shows an error**: The step uses a variable that is not in the Variables panel. Add it, or choose a variable that exists.
- **The story will not play**: Open the health pill or press F7 to see the problems. Errors stop the story; warnings do not.
- **Save As to another folder**: Not supported yet. Assets live beside the story file.
- **Only pictures and sounds can be imported directly**: Fonts are added from the title and config screens.
- **Testing on Windows**: The editor was developed and tested on Linux. Please report any problem seen on Windows.
