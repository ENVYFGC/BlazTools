# BlazTools

[![BlazTools version](docs/version.svg)](CHANGELOG.md)

Unpack and rebuild BlazBlue and Persona 4 Arena Ultimax files on Windows. Preview character palettes, export indexed PNGs, and convert BlazBlue move scripts to text.

**[Download BlazTools.exe](https://github.com/ENVYFGC/BlazTools/releases/latest/download/BlazTools.exe)** · [Release history](https://github.com/ENVYFGC/BlazTools/releases) · [Changelog](CHANGELOG.md) · [Build from source](BUILD.txt)

Run the EXE directly. It includes Python and the BlazBlue command databases. Check the title bar or run `BlazTools.exe --version` to see which build you have.

![BlazTools window with Unpack file, Pack folder and Preview palette buttons](docs/BlazTools.png)

## Unpack and pack

1. Drop a file on the window or choose **Unpack file...** (Ctrl+U).
2. Choose where to put the extracted files. BlazTools creates a folder for each input.
3. Make any changes in your usual image or text editor. Keep the filenames and folder structure intact.
4. Click **Pack this folder** after a single unpack, or drop the **whole unpacked folder** on the window. **Pack folder...** (Ctrl+P) lets you browse for it.
5. Choose where to save the rebuilt file. Use a separate folder so you keep the original.

**Already dropped a folder?** The next dialog asks for the **destination**. Pick the folder where you want the finished file to appear.

| Original file | Folder to drop for packing | Rebuilt file |
| --- | --- | --- |
| `char_rg_img.pac` | `char_rg_img` | `char_rg_img.pac` |
| `rg200_00.hip` | `rg200_00.hip_files` | `rg200_00.hip` |
| `Jin.cfpl` | `Jin.cfpl_files` | `Jin.cfpl` |

### What's in a media folder?

- `raw` contains the original entries. Nested archives appear as subfolders.
- `png` contains converted images and palette grids. For example, `sprite.hip` becomes `sprite.hip.png`.
- `.blaztools` holds the original file and the index used to rebuild it.

For each entry, replace either the native file or its matching PNG. Keep the original dimensions and filenames. Pack rejects conflicting edits and missing native files. It ignores extra files. An unchanged media folder rebuilds byte for byte.

### Batches

Drop multiple files, unpacked folders, or a mix of both. Choose one destination for the batch. Process inputs with identical output names separately. An overwrite confirmation applies to the whole batch.

**View report** lists each result. Select a row for its full path and any warnings. Use **Open folder** to find the result or **Copy report** to share the details.

## Palettes and previews

Click **Preview palette...** to view `.cfpl` or 256-color `.hpl` files without unpacking. You can also drop palettes or their unpacked folders onto the preview window. Choose a file on the left and a view on the right.

| View | What Save PNG exports |
| --- | --- |
| Community | A 1200 × 1000 character sheet with swatches in the corner |
| PalMod | The character's main sheet at its original dimensions |
| Base colors | A 16 × 16 indexed palette grid |
| Effect 01–07 | A 16 × 16 indexed grid for the selected effect |

Character sheets use the character ID in a CFPL file. A standalone HPL opens as a color grid. To check edits before packing, reopen the unpacked folder in the preview window. **Save all...** exports the selected character layout for a batch of CFPL files. PalMod filenames end in `_PalMod.png` so both layouts can share a folder.

The preview enlarges color grids on screen. **Save PNG...** and **Unpack** both write one pixel per palette slot, starting at the top left. The PNG keeps all 256 indices, including duplicate colors and transparency. Older RGBA grids still pack.

**Templates** lets you supply a different Community images folder or PalMod `img2020.dat`. The Windows release includes both layouts for all 36 BBCF characters. [Source builds](BUILD.txt) can load templates separately.

### Rebuilding a BBCF_IM palette

Unpack `Jin.cfpl` to get `Jin.hpl` and `Jin_effect01.hpl` through `Jin_effect07.hpl` in `raw`, plus matching swatches in `png`. Replace the HPL or PNG for each palette you want to change. Drop `Jin.cfpl_files` to rebuild. The character, name, author, description, bloom setting and unchanged colors stay intact.

## Supported files

| File | Support |
| --- | --- |
| PAC | Readable FPAC archives, including nested entries. Other media such as sounds, models and hitboxes stay in their native formats. |
| HIP | Common indexed, grayscale with alpha, and full-color sprites. Keep the original dimensions and index order. |
| HPL | Palette swatches, including 256-color indexed PNG export. |
| CFPL | 8,344-byte BBCF Improvement Mod palettes with a base and seven effects. |
| DDS | Single-level DXT1, DXT3 and DXT5 textures. Recompression is lossy. Textures with mipmaps stay in `raw`. |

### BlazBlue move scripts

| Game | Character folder |
| --- | --- |
| Continuum Shift Extend (CSE) | `data\char` |
| Chronophantasma Extend (CPE) | `data\char_e` |
| Centralfiction (CF) | `data\Char` |

Unpack a character script archive such as `char_rg_scr.pac` into a fresh folder. Edit `scr_rg.txt` for moves or `scr_rgea.txt` for effects. Keep the first `# game` line and the matching `.bin` files. Pack the whole `char_rg_scr` folder. Keep backups outside this folder because Pack includes other binary files it finds there.

For example, `Sprite(rg200_00, 2)` displays a sprite for two frames. The second number controls its duration. Pack checks that the original script can be rebuilt exactly before applying text edits. Some boss scripts cannot pass this check. Test changes offline and keep backups.

### Persona 4 Arena Ultimax (P4U2)

Open readable FPAC archives or HIP files under `asset\data`. For example, unpack `etc\mainmenuv_eng.pac` and drop `mainmenuv_eng` to rebuild it. Use separate output folders for `char` and `char_e` because filenames can overlap.

Keep `char_XX_pal.pac` beside the matching `_img`, `_mgn` or `_vri` archive. Sprites without embedded colors use the first base palette for display and appear in grayscale if it is missing. Keep these PNGs indexed. Pack reads their pixel indices. To change the colors, edit the palette archive.

P4U2 `.bbsbin` scripts stay binary. TXAC archives and `.paccs` files are unsupported. BlazTools preserves trailing data in FPAC and HIP files. Test rebuilt files on copies before using them in-game.

## Troubleshooting

| Problem | What to check |
| --- | --- |
| Pack asks for the original files | Choose the parent folder containing `raw` and `.blaztools`. If the index is missing, unpack a fresh copy and transfer your edits. |
| Both the native file and PNG changed | Restore one of them from a fresh extract, then pack again. |
| A file has no PNG | Check `raw`. BlazTools keeps unsupported image layouts in their original format. |
| A script won't pack | Check the line reported in the error, the matching `.bin` and the game tag. To keep a script that fails verification unchanged, restore its original `.bin` and move its `.txt` outside the folder. |

## Command line

Run these commands in a folder containing the EXE and a copy of the input file.

```bat
BlazTools.exe --cli char_rg_img.pac
BlazTools.exe --cli char_rg_img
```

The first command unpacks beside the original. The second writes `ready_for_game\char_rg_img.pac`. Wait for each command to finish. See [BUILD.txt](BUILD.txt) for more examples and the Python build instructions.

If you use the Python source, keep `bbchar.bat`, the Python modules and `db` together. After installing the dependencies, drop a file or unpacked folder onto `bbchar.bat`. It uses the same output locations as `--cli`.

## Credits

BlazBlue command names and databases draw on [dantarion's bbtools](https://github.com/dantarion/bbtools) and [BBTools for BBCF](https://github.com/MorphRed/BBTools-py3). The preview layouts use the community `cfpl2basepalconverter` sheets and [PalMod](https://github.com/Preppy/PalMod) data.
