# Shadow of War — reverse-engineering notes

Tools here: `arch06.py` (archives: list/extract/pack, `-c` = Kraken compression), `extract_gamedb.ps1`,
`extract_files.ps1`, `looselist.py` + `hashtable.bin` (archive file list), `bndl.py` (bundles),
`patch_celebrimbor.py` (the Player Skins Overhaul patcher, a worked example of GADB edits incl. size changes).
See also the community knowledge base (Community Findings).
Last updated 2026-10-20.

Verified against the Steam version of the game.
Everything below was confirmed by extracting real archives; "?" marks guesses.

## 1. Load order — how to inject a mod

`x64\default.archcfg` lists every archive. **Search order is bottom-up**, so the last
line wins. To override any game file, pack your changed files into an `.arch06` and add
one line at the very end:

    ..\MyMod.Arch06

Keep the in-archive path identical to the original (e.g. `database\game\game.gamedb`).
Back up `default.archcfg` first; Steam "verify files" will restore it.

**Overriding anything other than the database needs a file list (verified 2026-10-20).**
`database\game\game.gamedb` from a mod archive is always used, but any other file (texture, bundle, model…)
is ignored, or a new path shows the magenta "missing" texture, unless the archive also contains
`archivepatchloosefiles.txt` listing every file in it (retail patch archives all carry one):

    u32 1, u32 stringTableSize, NUL-terminated paths (in hash order),
    u32 n, n × [u32 hash, u32 stringOffset]  (sorted by hash)

Hash = the engine name hash: `h = h*0x397 + FOLD[c]` over the lowercase path with backslashes
(signed 256-byte FOLD table at VA 0x141DB50D0; routine 0x140423E70). `looselist.py DIR` writes the list;
it rebuilds retail lists byte-for-byte. Include the list file itself.
Plain loose files in the game folder are ignored; folders mounted by a line in `default.archcfg`
reportedly serve loose files (community notes, not tested here).

**UI textures must also be in a UI bundle.** Interface icons are preloaded from
`interface\bundles\ingame_tex.bndl` (type `Bundles/Types:UI_Textures`, ~320 textures; newest copy in
`Patch_13_LC`). A texture path missing from it renders magenta even when the file exists. Ship a copy of the
bundle with your entry appended (path + uncompressed size).

## 2. `.arch06` container (LTAR v4) — fully mapped

| Offset | Type | Field |
|---|---|---|
| 0x00 | char[4] | `LTAR` |
| 0x04 | u32 | version = 4 |
| 0x08 | u32 | name table size |
| 0x0C | u32 | folder count |
| 0x10 | u32 | file count |
| 0x14 | u32 | always 1 (?) |
| 0x18 | 24 bytes | zero |
| 0x30 | — | name table (NUL-terminated strings, referenced by offset; offset 0 = "") |

Then:
- **File table**, 30 bytes each: `u32 nameOff, u64 dataOffset, u64 storedSize, u64 size, u8 compressed(=1), u8 (=9)`.
- **Folder table**, 16 bytes each: `u32 nameOff (full path), i32 firstChild, i32 nextSibling, u32 fileCount`.
  Folders are a depth-first tree with children sorted alphabetically. Files are assigned to
  folders in folder order, sorted alphabetically within each folder.
- **Reserved**: 6 zero bytes per file.
- **Data**: each file is a run of blocks: `u32 compSize, u32 rawSize, bytes`, padded with `'X'`
  to 4-byte alignment. A block holds at most 64 KiB raw. If compSize == rawSize the block is
  stored raw; otherwise it is Oodle-compressed.
  - `8C 06` = Kraken (most data)
  - `8C 02` = a legacy Oodle codec used by `.bndl` and some text files. Open-source ooz
    can't decode it, so the tool calls the game's own `oo2core_5_win64.dll`.

## 3. File types found so far

| Ext | Magic | What it is | Moddability |
|---|---|---|---|
| `.scripts` | `SCRI` u32 ver, u8, u32 len, then text | **Havok Script (Lua dialect) source**, readable: quest, prop and fort-assault logic (`hstructure`, `hmake`, `0x…hi` hash literals) | Edit the text, fix the length field, repack |
| `.gamedb` | `GADB` v17 | **Main gameplay database** (`database\game\game.gamedb`, about 58 MB). Factions, difficulty bands, FactionMemberBuilder (orc templates), Markers, gear, etc. | Same-size value edits work now; a full schema decode is the next step |
| `.bndl` | `BNDL` v6 | Asset dependency bundle (lists textures, shaders and materials to stream in) | `bndl.py` reads/writes it; needed to add UI textures (see §1, §6) |
| `.tex` | `TEXR` v8 + embedded `DDS ` | Textures | Pull out the DDS, edit, put it back (see §5) |
| `.mat` | `LTMI` v8 | Material (shader path + parameters) | |
| `.embb` | `EMBB` v5 | World-section embed bundle (paths to `.terrain`, `.veggrid`…) | |
| `.cred` | UTF-16LE BOM | Credits text | |
| `.fxo` | — | Compiled shaders | |
| `.rcv` | — | Behaviour/animation curves | |
| `.vib`/`.pck` | loose in `game\` | Audio (Wwise), loose files, not archived | |

## 4. GADB (game.gamedb), decoded

Active copy: `HotChunk.Arch06` → `database\game\game.gamedb` (56.8 MB). Header u32s after the magic: `ver=17, poolSize, …`.

- **Pool**: starts at `0x47`, ends at `0x47 + poolSize`. Strings (and some small values) are stored once.
  Every string field is a u32 offset relative to `0x47`. `0x4C` is the empty string.
- **Layout (type) table**: starts exactly at the pool end. 15-byte descriptors
  `[u32 nameHash][u32][u8][u8][u8 type][u8 count][u8][u16 pos]`; header +0x18 = total field count,
  +0x1C = descriptor count. New layouts can be appended at its end.
- **Nothing uses absolute file offsets**, so records can grow (insert bytes, update +0x18) and strings can be
  appended to the pool (update header +0x08 = pool size). Verified in game.
- **Blocks**: contiguous until EOF, in three kinds:
  - **Category** (24-byte header): `[pathStr][typeStr][…\gdb.category06][0][count][hash]`, then `count` records.
  - **Struct array** (24-byte header): `[_StructuresName][Name][0x4C][count][1][hash]`, then `count` entries.
  - **Default record**: `DEFAULT_RECORD_NAME<Type>`, a single record.
- **Record**: `[nameStr][u16 fieldCount][u8 descCount][24-bit layout id][u8 0x08]` + `fieldCount × u32`
  (12 + 4n bytes). The layout id picks the field types; swapping it to another layout with the same field
  count (e.g. a buff → PC_IsDarkTalion's layout) changes what the fields mean.
  Struct entry: `[u16 fieldCount][u16][u32]` + `fieldCount × u32` (8 + 4n bytes).
- **Reference** (u32): high 16 bits = `blockIndex << 4`, low 16 bits = record/entry index.
  `blockIndex` counts category and struct blocks only (not default records), starting at the
  first block (offset 0 in the current file; +1 in the old Patch_04 file). `0xFFFFFFFF` = null.
- Lists are stored inline. Records of the same type can differ in field count.

### How the player character is assembled
`Character/Models/ModelPicker` (one per skin) → rule `ShadowWarUnlocked ⇒ PlayerSkin_<Skin>_ShadowWar`
→ `Character/Models` record field 49 → `Combat/Tree` record (the combat profile). The combat profile holds:
`FXLookupKey` (Talion / DarkTalion / Celebrimbor …), `CompanionModel`, `MaterialController`,
`InventorySetup`, `PermanentItems` (skills incl. the ultimate), and `PermanentBuffs`.

### Skins, body type and player ID
- Skin menu: `Interface/Menu/MenuTreeBase:SkinSelect_OverviewTree` lists `Interface/Menu/MenuTreeNode/Skin`
  nodes (field 1 = icon texture path, 5/8 = GlobalOptions flags (without them the slot is hidden),
  9 = model, 11/12 = availability predicates).
- Model field 41 = `Model/SimpleModel` → its entry struct `[?, bodyType, ?, pieces, head]`.
  **Body type** (6 Talion, 8 Baranor/Serka, 9/11 Eltariel, 10 Celebrimbor) selects every gear
  `Inventory/ArmorData` ModelPicker entry: armour, weapons and the hand ring.
- Model field 48 = `Character/Models/PlayerID` (Talion, Celebrimbor, …): drives the voice set, not gear.
- Hand ring = item `Talion_Isildur_Ring` / `Talion_Celebrimbor_Ring` → `IB_…` → `AD_…` (pickers for body types
  6 and 8 only). When both are owned, Isildur's wins. Never remove the ring with an InventoryItemRemove action:
  it is deleted from the save for good.

### Audio hooks
`AudioHooks/Keys` → `Hooks` `[action, conditions…]` → `Conditions` `[mode, ?, character, GameCondition]`.
GameCondition types include `CharacterModel` (model-name list; flag 1 = like the game's player tests),
`CharacterHasInventoryItem` and `CharacterCombatBuff` (name string), same 7-field layout. Spawn hooks run on key
`CharacterSpawns_Delay` (~6 s after spawn, in list order); the model test can still fail then. Buff fields
19/57 = audio keys on remove/apply. The Dark Talion mix (`mix_wra_dark_talion_on/off`) mutes Celebrimbor's grunts.

### Wraith VFX
`Client/FXLookup/Table` (383 effects) → `FXLookupTableEntry {fxPath, Key}`. Keys: 0 Fellbeast,
1 Talion, 2 Eltariel, … 6 Nazgul, 12 DarkTalion, 14 Celebrimbor. The player's key comes from the combat profile.

### Ultimate
Elven Rage = `PC_GC_Initiate`, which requires the buff `PC_IsDarkTalion` to be ABSENT plus the item `PS_CBGameChanger_SKILL`.
Ringwraith = `PC_GC_2_Initiate`, which requires `PC_IsDarkTalion` PRESENT. Story logic uses the item `GP_PlayerIsDarkTalion` instead.

## 5. TEXR textures (`.tex`)
`TEXR`, u32 8, format bytes, u16 path length + the file's own VFS path, size/flag bytes (width/height),
then a complete DDS. Skin-menu icons: 128×128 DXT5, 1 mip, white/silver art with a soft dark shadow.
To make one, copy a working icon's TEXR header, swap the path, append your DDS (Pillow can write DXT5).

## 6. BNDL v6 (`.bndl`)
`BNDL`, u32 6, u32 A, u32 B, u32 n, u32 sizes[n] (uncompressed file sizes), NUL-terminated names padded to 4,
type string (e.g. `Bundles/Types:UI_Textures`), u32 offsets[n]. A (type string), B (offset table) and offsets are
relative to `0x14 + 4n`. `bndl.py` round-trips retail bundles.

## 7. Runtime anchors (from an existing mod menu's log, same exe build)

Image base 0x140000000. These are where that menu hooks; useful for Cheat Engine or x64dbg
work on the same exe build:

| What | Address |
|---|---|
| LocalPlayer access | 0x14051CAE6 |
| Entity access | 0x140145569 |
| Camera | 0x1406E1FA0 |
| Health write | 0x1402E4D29 |
| Summoning | 0x14060B2D4 |
| DebugMenu_Open / Close | 0x141890924 / 0x14188B120 |
| NPC spawn context | 0x141015560 |
| Captain world-spawn preload | 0x140F6B7A0 |

The game also has a built-in **DebugMenu** (the menu above re-enables it), plus GameDB lookups
by record name at runtime.

More anchors (this project): archive file-list load 0x140C28A5E (merge 0x141182428), ring build read
exe+0x27877F (generic record-field reader 0x140278758), spawn-time ring read exe+0x4D6AAD, Wwise PostEvent
0x1403AD54C. Plugins load from `x64\plugins` through a DLL loader.
