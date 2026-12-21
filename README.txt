BlazTools for BlazBlue CSE, CPE and CF
=======================================

BlazTools.exe runs on its own. Work on copies and keep original filenames.
See BUILD.txt if you want to build the EXE from source.

Unpack and pack
---------------
1. Drop a file on the window or the EXE. You can also click Unpack file
   and browse for it.
2. Choose an output folder. BlazTools creates a separate folder inside it
   for each input. For example, char_rg_img.pac creates char_rg_img.
3. To rebuild a file, click Pack this folder after unpacking it, or drop
   the whole char_rg_img folder on BlazTools. Keep raw, png and .blaztools
   inside it. Pack folder lets you browse for an input folder instead.
4. Choose where to save the rebuilt file. BlazTools writes char_rg_img.pac
   directly into the folder you select. Open folder shows the result.

Picking the destination is a separate step from choosing the input. Cancel
leaves files untouched. Choose different locations for originals and rebuilt
files. Save packed files outside the folders you are packing. The app remembers
your last output location for each operation until you close it.

For a standalone sprite like rg200_00.hip, drop rg200_00.hip_files to pack it.
New task returns to the browse buttons. You can also drop another file or
folder on the results screen.

Batch reports
-------------
Drop multiple files, folders or both. Select one output folder for the batch.
If inputs would create the same name, run them separately in different
locations. Confirming replacement applies to all existing outputs in the batch.
Choose No to cancel the whole operation.

Click View report for a scrollable list. Select a row for the full path and
any messages. Open folder opens that output location. Copy report copies
the list, including errors, to the clipboard. OK, Enter or Escape closes the
report. For batches with warnings or errors the report opens automatically.

Media folders
-------------
raw          Original entries in their native formats. A nested archive
             appears as a subfolder named after that archive.
png          PNG copies of supported images and palette swatches. A file
             named sprite.hip appears here as sprite.hip.png.
.blaztools   Original archive and file index. Keep these together with raw.

If you use an external program, replace an existing raw file or its PNG,
keeping the same name. Pack rejects conflicting changes and missing
originals. New files are ignored. Unchanged media folders
return the exact original file. Repack old folders by first unpacking the
original archive in this version, then copying in any replacements.

Format notes
------------
* Readable FPAC archives can contain sprites, palettes, sounds, music,
  scripts, hitboxes, textures, models, UI data, and other binary files.
  Names and archive order are preserved. Unsupported entries stay native.
  There is no audio transcoding. OGG and WAV files stay playable as-is.
  Sound banks such as XWB and XSB stay as banks.
* You can also unpack standalone .hip, .hpl and .dds files. PNG export
  covers common indexed, grayscale-alpha and full-color HIP images, HPL
  swatches and single-level DXT1/3/5 DDS textures. Complex textures stay
  native. Recompressing an edited DXT image is lossy.
* Keep PNG dimensions. For indexed sprites, keep the palette order and
  transparency. Embedded colors can differ from in-game character colors.
  For alternate colors, use the matching char_XX_pal.pac. The 16 x 16 HPL
  swatch grid stores 256 colors in row order, starting at the upper left.
* Standalone PNG files lack the game metadata needed for repacking. Keep
  each PNG in its original unpacked folder. Preserve the original raw files.
* Use a fresh folder for each archive. Allow space for the original archive,
  extracted files and PNGs. Never unpack over your only copy of an edit.
  Test rebuilt files offline before using them in the game.

Character move scripts
----------------------
Character _scr.pac files keep the original .bin and .txt workflow below.
The steps below describe bbchar.bat. The EXE asks for an output folder
instead of using the default locations shown below.

STEP 1: Install Python (only once)
----------------------------------
1. Go to https://www.python.org/downloads/ and click the yellow "Download Python" button.
2. Open the file you downloaded.
3. IMPORTANT: on the first screen, tick the box "Add python.exe to PATH" at the bottom.
4. Click "Install Now" and wait until it says it finished.

Use Python 3.12 and install Pillow for PNG conversion per BUILD.txt.


STEP 2: Unzip this tool
-----------------------
Right-click the downloaded ZIP file and choose "Extract All...", then "Extract".
Keep bbchar.bat, the Python modules, and the db folder together.



STEP 3: Copy a character file
-----------------------------
Character files are in the game folder. To find it: Steam > right-click the game >
Manage > Browse local files. Then open:
   CSE:  data\char
   CPE:  data\char_e
   CF:   data\Char

Each character has files named like char_rg_scr.pac:
   rg = the character (rg Ragna, jn Jin, no Noel, ...)
   scr = their moves. This is the one that turns into readable text.

Copy (do not move) the file you want, for example char_rg_scr.pac, and paste it into
the folder containing bbchar.bat from step 2.

Do NOT rename the file. It only opens with its original name.


STEP 4: Open it
---------------
Drag char_rg_scr.pac onto bbchar.bat and let go.
A black window opens, shows a few lines, and says "Done". Press any key to close it.

A new folder called char_rg_scr appears next to the file. Inside:
   scr_rg.txt    the moves, as text (open with Notepad)
   scr_rgea.txt  the effects, as text
   scr_rg.bin and scr_rgea.bin are the same files in the game's own format.
   Leave them in the folder. Packing (step 5) needs them.

You can drag several files onto bbchar.bat at once.


WHAT THE TEXT LOOKS LIKE
------------------------
Each move is a list of steps the game follows, top to bottom. Example, Ragna's 5A:

   startState(NmlAtk5A)                 <- the move 5A starts here
       upon(0)                          <- settings for the whole move:
           AttackLevel(1)                  how strong the hit is
           HitOrBlockCancel(NmlAtk5B)      5A can be cancelled into 5B
           HitOrBlockJumpCancel(1)         5A can be jump cancelled
       endUpon
       Sprite(rg200_00, 2)              <- show picture rg200_00 for 2 frames
       Sprite(rg200_01, 1)              <- then rg200_01 for 1 frame
       CommonSE(hit_m_fast)             <- play a sound
       ...
   endState                             <- the move ends here

Numbers that start with 0x are colors (0xFF0000FF = solid blue).
A few rare steps have no known name yet. They show as a number, like op9238.


STEP 5 (optional): Put your changes back into the game
------------------------------------------------------
1. Open the text file (for example scr_rg.txt) in Notepad, change something, save.
   Try this: under startState(NmlAtk5A), change  Sprite(rg200_00, 2)  to
   Sprite(rg200_00, 60)  and Ragna's 5A freezes on its first picture for 1 second.
2. Drag the FOLDER (char_rg_scr, not the .pac file) onto bbchar.bat.
3. A new folder called ready_for_game appears. Inside is a new char_rg_scr.pac
   with your changes.
4. Go to the game's folder (data\char for CSE, data\char_e for CPE, data\Char for CF).
   Rename the original char_rg_scr.pac to char_rg_scr.pac.backup. KEEP IT.
   Then copy the new char_rg_scr.pac from ready_for_game into that folder.
5. Start the game and try it.

To undo: delete the new char_rg_scr.pac and rename the .backup back to char_rg_scr.pac.

- If you made a typo, the window tells you which line is wrong and nothing gets packed.
  Fix that line, save, and drag the folder again.
- Don't play online with changed files. The other player's game won't match yours.
- Leave the first line of each text file alone (# game: ...). It tells the tool which
  game the file is for.
- CF's boss versions (char_boss_...) can be opened, but most can't be packed back yet.
  The tool tells you when a file can't be packed.


IF SOMETHING GOES WRONG
-----------------------
- The window closes at once, or says "python is not recognized":
  Python isn't installed, or the "Add python.exe to PATH" box wasn't ticked.
  Run the Python installer again, choose "Modify", and make sure it's added to PATH.
- "not a BlazBlue .pac, or the file was renamed":
  Check the original filename. Some archive layouts are unsupported.


For people who prefer typing commands:
   python bbchar.py char_rg_scr.pac     (open)
   python bbchar.py char_rg_scr         (pack the folder back)

The step names come from BBTools: dantarion's original bbtools (CPE) and the
newer BBTools for BBCF (github.com/MorphRed/BBTools-py3), which names almost every
step and uses the same numbers.
