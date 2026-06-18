# Gemini Image Drop Folder

Place all Nano Banana Pro images here before running validation.

## Required layout

```text
gemini_images/
  references/
    character_sheet.png
    expression_sheet.png
    kitchen_reference.png
    prop_sheet.png
  scenes/
    scene_01.png
    scene_02.png
    ...
    scene_18.png
```

Use PNG, 16:9, and at least 1280x720 for story scenes. The recommended Gemini setting is
2K, 16:9. File names must match exactly because the validator and renderer are strict.

`originals/` is a local backup of raw Gemini downloads and is ignored by Git. The working
files under `scenes/` are centered, lossless PNG crops at an exact 16:9 ratio so both LTX and
FFmpeg receive identical framing.

Do not place rejected generations in `scenes/`. Store them outside the repository or under
a separately named review folder.
