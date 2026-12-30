# Changelog

## v1.1.0

### Added

- Check the version in the title bar, in Windows file properties, or with `BlazTools.exe --version`.
- Preview BBCF_IM palettes in Community and PalMod layouts for all 36 Centralfiction characters. Export a single character sheet or a batch of transparent indexed PNGs.
- Unpack and rebuild `.cfpl` files. Each palette includes one base HPL and seven effect HPLs with matching PNG grids.
- Preview standalone 256-color HPLs and inspect the base or individual effects in a CFPL.
- Unpack and rebuild readable Persona 4 Arena Ultimax FPAC archives and standalone HIP files. Character sprites can use a matching `char_XX_pal.pac` for their display colors.

### Changed

- **Unpack** and **Save PNG...** export 256-color palettes as 16 × 16, 8-bit indexed PNGs. Each slot keeps its own index, color and alpha value, even when colors repeat. Existing RGBA swatches still pack.
- Pack preserves extra data after the declared end of FPAC archives and HIP images.

### Fixed

- Pack reports a missing script binary before writing an archive. Script verification runs in memory and leaves existing temporary files alone.
- Unpack only converts scripts from the current archive, so it leaves unrelated script text in the destination alone.
- Preview and Pack report damaged media indexes and explain how to recover.

### Compatibility

- P4U2 `.bbsbin` scripts remain binary. TXAC archives and `.paccs` files are unsupported.
- Character preview templates are included in the Windows release and can be supplied separately for source builds.

## [v1.0.0](https://github.com/ENVYFGC/BlazTools/releases/tag/v1.0.0) — 2026-12-21

- Initial Windows release for BlazBlue Continuum Shift Extend, Chronophantasma Extend and Centralfiction.
- PAC unpacking and repacking, HIP, HPL and DDS conversion, and character move script support.
- Drag-and-drop batches, output folder selection and a scrollable report.
