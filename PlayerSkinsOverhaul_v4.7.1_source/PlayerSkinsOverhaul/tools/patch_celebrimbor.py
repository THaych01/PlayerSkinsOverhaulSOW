#!/usr/bin/env python3
"""
patch_celebrimbor.py - "Player Skins Overhaul" (formerly Celebrimbor Restored) for Middle-earth: Shadow of War.
Also adds the Prologue Talion skin (see prologue_talion()).

Edits database\\game\\game.gamedb:
  * the Combat/Tree record 'PlayerSkin_Celebrimbor_ShadowWar', the combat profile the game uses only
    when the Celebrimbor skin is worn after the Shadow Wars ending (ShadowWarUnlocked);
  * the buff applied by the story item GP_PlayerIsDarkTalion, which every other endgame profile
    also grants itself (verified before writing), so only the Celebrimbor skin loses it.

All edits are in-place 32-bit reference swaps (no size changes). Each edit names the field's
expected current value and the replacement, both resolved by record name. The script aborts
without writing anything if any expected value does not match.

usage: patch_celebrimbor.py <in game.gamedb> <out game.gamedb>
"""
import re, struct, sys

TREE = ('Combat/Tree', 'PlayerSkin_Celebrimbor_ShadowWar')   # used only by the Celebrimbor skin after the ending
STORY_ITEM = ('Inventory/Items', 'GP_PlayerIsDarkTalion')         # endgame story flag item (kept), applies a buff


# (record to edit, field description, (category, expected record), (category, replacement record))
EDITS = [
    (TREE, 'FX lookup key: green Dark Talion FX -> blue Talion/Celebrimbor FX',
     ('Client/FXLookup/Key', 'DarkTalion'), ('Client/FXLookup/Key', 'Talion')),
    (TREE, 'Wraith companion model: dark wraith -> Celebrimbor wraith',
     ('Combat/CompanionModel', 'DarkCelebrimborWraith'), ('Combat/CompanionModel', 'Cele')),
    (TREE, 'Wraith material/glow controller -> pre-endgame player',
     ('Combat/FX/MaterialController/Setup', 'PlayerSkin_Talion_ShadowWar'),
     ('Combat/FX/MaterialController/Setup', 'Player')),
    (TREE, 'Inventory setup: Dark brand + Isildur ring -> normal brand + New Ring',
     ('Combat/InventorySetup', 'Player_DarkTalion'), ('Combat/InventorySetup', 'Player')),
    (TREE, 'Ultimate skill grant: Ringwraith -> Elven Rage',
     ('Inventory/Items', 'ScriptedUnlock_SkillGrant_CBGameChanger_DT'),
     ('Inventory/Items', 'ScriptedUnlock_SkillGrant_CBGameChanger')),
    (TREE, 'Ultimate skill: Ringwraith meter -> Elven Rage meter',
     ('Inventory/Items', 'PS_CBGameChanger_DarkTalion_SKILL'), ('Inventory/Items', 'PS_CBGameChanger_SKILL')),
    (TREE, 'Ultimate unlock: Ringwraith skill row -> Elven Rage skill row',
     ('Inventory/Items', 'PS_CBGameChanger_DarkTalion_UNLOCK'), ('Inventory/Items', 'PS_CBGameChanger_UNLOCK')),
    (TREE, 'Permanent buff PC_IsDarkTalion (gates Ringwraith/green FX/dark voice) -> animation-tag-only buff',
     ('Combat/Buffs', 'PC_IsDarkTalion'), ('Combat/Buffs', 'zOld_Krak_Graug_StaminaMeter_Default_Clear')),
    # The story item also applied PC_IsDarkTalion to whoever holds it, so the buff stayed on for the
    # Celebrimbor skin. Every other endgame profile already grants PC_IsDarkTalion itself, so dropping it
    # from the item only affects the Celebrimbor skin. The item (story flag) itself is kept.
    (STORY_ITEM, 'Story item no longer applies PC_IsDarkTalion (other skins get it from their own profile)',
     ('Combat/Buffs', 'PC_IsDarkTalion'), ('Combat/Buffs', 'DoesNothingBuff')),
]

MODEL_SW =('Character/Models', 'PlayerSkin_Celebrimbor_ShadowWar')   # endgame Celebrimbor model
MODEL_MAIN = ('Character/Models', 'PlayerSkin_Celebrimbor_Main')       # pre-Isildur's-ring Celebrimbor model
TREE_MAIN = ('Combat/Tree', 'PlayerSkin_Celebrimbor_Main')
# model fields NOT copied from the pre-ring model: the combat-profile link (keeps the patched endgame
# profile, which still carries the story flag) and the skin-picker link (must stay empty: no picker loop)
MODEL_KEEP = {'Combat/Tree', 'Character/Models/ModelPicker'}

# --- voice lines -------------------------------------------------------------------------------
# Celebrimbor's companion banter (and Talion's side of it, and the pre-ring dominate/shame lines) is
# gated by the audio condition HasNotCompleted_GP_Finale10; the endgame replacements by
# QuestComplete_GP_Finale10. Both test one game condition, "quest FinalePart10 complete", which is used
# nowhere else. Pointing both at a model test "player wears ANOTHER skin's endgame model" flips them
# together: before the finale nothing changes, other skins in the endgame are unchanged, and the
# Celebrimbor skin in the endgame hears the pre-ring lines again.
VOICE_CONDITIONS = [('AudioHooks/Conditions', 'HasNotCompleted_GP_Finale10'),
                    ('AudioHooks/Conditions', 'QuestComplete_GP_Finale10')]
VOICE_OLD_TEST = ('AudioHooks/GameConditions', 'QuestComplete_GP_FinalePart10')
VOICE_NEW_TEST = ('AudioHooks/GameConditions', 'CharModel_GraugOrCarnan')   # unused in the game; repurposed
ENDGAME_OTHER_MODELS = ['PlayerSkin_DarkTalion_Intro', 'PlayerSkin_Talion_ShadowWar', 'PlayerSkin_DarkTalion_ShadowWar', 'DarkTalion',
                        'PlayerSkin_Baranor_ShadowWar', 'PlayerSkin_Serka_ShadowWar',
                        'PlayerSkin_Eltariel_ShadowWar', 'PlayerSkin_LegendaryEltariel_ShadowWar',
                        'PlayerSkin_DarkEltariel_ShadowWar']

# The "on" hook is disabled outright (a demo-only item nobody owns): at spawn the player's model is
# not yet the skin model, so a model test fires it for the Celebrimbor skin too (in-game log). Other
# endgame skins still get the mix from their PC_IsDarkTalion buff, whose apply/remove keys switch it.
# --- Raise Dead -----------------------------------------------------------------------------------
# The 13 Raise Dead attacks (NecroAoE_Attack_*) require the PC_IsDarkTalion buff AND the Raise Dead
# skill (CSP_RaiseWights). The Celebrimbor skin no longer has the buff (that also keeps the Ringwraith
# ultimate PC_GC_2_Initiate off), so in these 13 attacks only, the buff requirement is replaced by a
# second copy of their own skill requirement. The skill item is granted only by endgame profiles.
NECRO_BUFF_PRED = ('Combat/AttackPredicates/PredicateBuffAttackerIncluded', 'PC_IsDarkTalion')
NECRO_SKILL_PRED = ('Combat/AttackPredicates/PredicateInventoryItemAttackerIncluded', 'CSP_RaiseWights')
NECRO_PREFIX = 'NecroAoE_Attack_'
NECRO_EXPECTED = 13

# The Raise Dead animation also needs the animation tag "PDARKTALION", which only PC_IsDarkTalion sets
# (field 8; fields 5/6 are its visual tags "DarkTalion"/"g_DarkTalion", 19/57 its audio-mix keys).
# An obsolete, unreferenced buff is repurposed to carry that tag alone and is granted by the profile.
TAG_BUFF = ('Combat/Buffs', 'zOld_Krak_Graug_StaminaMeter_Default_Clear')
TAG_FIELD, TAG = 8, 'PDARKTALION'

MIX_HOOKS = [('mix_wra_dark_talion_on_item', 'HasItem_GP_PlayerIsDarkTalion', 'HasItem_DEMO_StormBringer'),
             ('mix_wra_dark_talion_off_item', 'DoesntHaveItem_GP_PlayerIsDarkTalion', 'HasNotCompleted_GP_Finale10')]

# every endgame profile except Celebrimbor's must still grant PC_IsDarkTalion itself (checked before writing)
OTHER_ENDGAME_TREES = ['Player_Character_DarkTalion', 'PlayerSkin_Talion_ShadowWar', 'PlayerSkin_Baranor_ShadowWar',
                       'PlayerSkin_Serka_ShadowWar', 'PlayerGraft_Eltariel_ShadowWar',
                       'PlayerGraft_DarkEltariel_ShadowWar']


# --- Prologue Talion skin -----------------------------------------------------------------------
# A 9th skin: the prologue Talion look with his own wraith (profile Player_Character_NoCelebrimbor),
# never switching to Dark Talion. Built from unused records:
#   * model PlayerSkin_DarkTalion_Intro (unreferenced; already in the audio lists CharModel_PlayerAny /
#     CharModel_PlayerTalion) -> copy of PlayerSkin_Talion_Intro (+ Player_Ranged from PlayerSkin_Talion),
#     no model picker, so it stays the same after the Shadow Wars;
#   * menu entry Skin_TalionDefault (unreferenced) -> that model, always available (Skin_CB's predicates);
#   * the skin menu SkinSelect_OverviewTree switches to the game's existing 9-slot layout and gets the
#     entry after the normal Talion skin. This is the only size-changing edit (+4 bytes, header field
#     count +1) and runs last.
PT_MODEL = ('Character/Models', 'PlayerSkin_DarkTalion_Intro')
PT_SRC_MODEL = ('Character/Models', 'PlayerSkin_Talion_Intro')
PT_RANGED_FROM = ('Character/Models', 'PlayerSkin_Talion')
PT_TREE = ('Combat/Tree', 'Player_Character_NoCelebrimbor')
PT_NODE = ('Interface/Menu/MenuTreeNode/Skin', 'Skin_TalionDefault')
PT_NODE_LIKE = ('Interface/Menu/MenuTreeNode/Skin', 'Skin_CB')
PT_MENU = ('Interface/Menu/MenuTreeBase', 'SkinSelect_OverviewTree')
PT_AFTER = ('Interface/Menu/MenuTreeNode/Skin', 'Skin_TalionBrightLord')   # normal Talion skin
PT_PROFILE = ('Combat/Tree', 'PlayerSkin_DarkTalion_Intro')        # unused profile, grown to the endgame layout
PT_PROFILE_FROM = TREE                                               # patched Celebrimbor endgame profile
PT_PROFILE_SWAPS = [('Combat/CompanionModel', 'Cele', 'TalionWraith'),
                    ('Combat/FX/MaterialController/Setup', 'Player', 'Player_TalionWraith'),
                    ('Inventory/Items', 'GP_PlayerIsDarkTalion', 'PC_IsNOTBladeOfGaladriel'),   # no story flag
                    ('Combat/Buffs', 'zOld_Krak_Graug_StaminaMeter_Default_Clear', 'Flower_Rare_Buff')]
# Prologue Talion's own permanent buff: the Raise Dead animation tag like the Celebrimbor one, plus the
# Dark Talion audio-mix keys (apply -> mix on, remove -> mix off) that mute Celebrimbor's wraith grunts,
# exactly like the buff of the other Talion skins. No visual tags (no green FX), no Ringwraith gate.
PT_BUFF = ('Combat/Buffs', 'Flower_Rare_Buff')     # unused, repurposed
PT_BUFF_MIX_FIELDS = (19, 57)
# At spawn the hook mix_wra_dark_talion_off_item (key CharacterSpawns_Delay) still sees Prologue Talion as a
# non-endgame model and switches the mix off after his buff switched it on (in-game audio log). The disabled
# "on" hook of the same key runs right after it; its test (player has item "DEMO_StormBringer", which does
# not exist) becomes "player has the Prologue Talion buff" (same record layout as the game's buff tests).
# (An item marker was tried first: it stayed in the inventory after a skin change and muted Celebrimbor.)
PT_MIX_ON_TEST = ('AudioHooks/GameConditions', 'CharHasItem_DEMO_StormBringer')
PT_MIX_ON_FIELD = 4
# Prologue Talion's own skin-menu icon: a new texture shipped in the mod archive; its path is a new string
# appended to the end of the string pool (header +0x08 = pool size; the layout table follows the pool directly
# and nothing refers to absolute file offsets, so everything after it just moves).
import os
PT_ICON_PATH = os.environ.get('PSO_ICON_PATH', 'interface\\textures\\hud\\questicons\\new\\kraken\\prologuetalion.tex')
PT_ICON_FIELD = 1
# Prologue Talion's model PlayerID (picks the body type that ring/gear ModelPickers use): '' keeps Talion
PT_PLAYER_ID = os.environ.get('PSO_PT_PLAYER_ID', '')   # 'Celebrimbor' was tried: voice became Celebrimbor's, ring unchanged
# Body type (6 Talion, 8 Baranor/Serka, 9 Eltariel, 10 Celebrimbor) lives in the SimpleModel entry and picks the
# ring (AD ModelPicker). Prologue Talion gets an unused SimpleModel turned into Talion's (head etc.) with body type 10.
PT_BODY_TYPE = int(os.environ.get('PSO_PT_BODY', '0'))   # 10 tried: armour follows body type (he wore Celebrimbor's armour); off
PT_SIMPLEMODEL = ('Model/SimpleModel', 'CelebrimborWraith_noScabbards')   # unused, repurposed
PT_MENU_NODE = ('Interface/Menu/MenuTreeNode/Skin', 'Skin_TalionDefault')

# --- Pre-Ring Talion skin (10th) ----------------------------------------------------------------
# Talion as he was while bound to Celebrimbor, before he took Isildur's ring: the normal Talion look (model
# PlayerSkin_Talion without its after-the-ending picker) with Celebrimbor's wraith, blue FX, Elven Rage, the
# normal brand, the New Ring and Raise Dead, i.e. the patched Celebrimbor endgame profile on a Talion body.
#   * model: unused PlayerSkin_Eltariel_NoModelPicker (86 fields) = copy of PlayerSkin_Talion, own profile, no picker;
#     it already is in CharModel_PlayerAny; it is added to CharModel_PlayerTalion over a dead slot ('PlayerSkin01',
#     no such model exists) so Talion's own voice lines apply. It is NOT in the "other skin's endgame model" list, so
#     the banter and Celebrimbor grunts are on, like before the ending.
#   * profile: Combat/Tree 'PlayerSkin_Celebrimbor_Intro' (only reached by an unused model and the two "Talion"
#     faction predicates), grown 311 -> 321 fields = the patched Celebrimbor endgame profile, no story flag.
#   * menu node: a NEW record appended to the Skin category. Records are bsearched by name hash and refs are
#     (category << 20 | index), so its name is chosen to hash above every existing one (appended, no renumbering).
#     The skin menu goes to 10 slots (layout appended if the game has none).
PR_MODEL = ('Character/Models', 'PlayerSkin_Eltariel_NoModelPicker')
PR_SRC_MODEL = ('Character/Models', 'PlayerSkin_Talion')
PR_PROFILE = ('Combat/Tree', 'PlayerSkin_Celebrimbor_Intro')
PR_PROFILE_SWAPS = [('Inventory/Items', 'GP_PlayerIsDarkTalion', 'PC_IsNOTBladeOfGaladriel')]   # no story flag, like Prologue
PR_AUDIO = ('AudioHooks/GameConditions', 'CharModel_PlayerTalion')
PR_AUDIO_DEAD = 'PlayerSkin01'
PR_NODE_NAME = 'Skin_TalionPreRing2'
PR_NODE_LIKE = PT_NODE      # copy text keys, flags and predicates from the (patched) Prologue Talion node
PR_ICON_PATH = os.environ.get('PSO_PR_ICON_PATH', 'interface\\textures\\hud\\questicons\\new\\kraken\\pretalion.tex')
# --- Old Nazgul Talion skin (11th) ---------------------------------------------------------------
# The pre-1.18 look: the ranger-leather Talion under the full-body translucent green wraith material. Built like
# Prologue Talion (Intro model + the Prologue profile recipe), but its MaterialController setup is a NEW record, a
# copy of Player_TalionWraith whose transform is _Default_ON instead of _Default_OFF (wraith set always shown).
#   * model: unused PlayerSkin_Baranor_Intro (86 fields, no refs) = copy of PlayerSkin_Talion_Intro + the ranged query
#     profile; its own profile: unused-by-skins Combat/Tree PlayerSkin_Baranor_Intro (311 -> 321 fields);
#   * setup: new Combat/FX/MaterialController/Setup record (name sorts last by hash), appended;
#   * menu node: new Skin record (name sorts last by hash), the 11th slot.
NZ_MODEL = ('Character/Models', 'PlayerSkin_Baranor_Intro')
NZ_PROFILE = ('Combat/Tree', 'PlayerSkin_Baranor_Intro')
NZ_ACT4 = os.environ.get('PSO_NZ_ACT4', '') == '1'     # NZ8: clone the Act IV Dark Talion (model PlayerSkin_DarkTalion_ShadowWar, profile Player_Character_DarkTalion)
NZ_SRC_MODEL = ('Character/Models', 'PlayerSkin_DarkTalion_ShadowWar' if NZ_ACT4 else 'PlayerSkin_Talion_ShadowWar')
NZ_SRC_TREE = ('Combat/Tree', 'Player_Character_DarkTalion' if NZ_ACT4 else 'PlayerSkin_Talion_ShadowWar')   # NZ3: the Ringwraith (Dark Talion) look: its bundle, assets, client FX
NZ_SETUP_CAT = 'Combat/FX/MaterialController/Setup'
NZ_SETUP_LIKE = (NZ_SETUP_CAT, os.environ.get('PSO_NZ_SETUP_LIKE', 'Player_TalionWraith'))
NZ_SETTYPE = os.environ.get('PSO_NZ_SETTYPE', '')
NZ_SETUP_NAME = 'Player_TalionNazgul'
NZ_SETUP_XFORM_FIELD = 2
NZ_XFORM_ON = ('Combat/FX/MaterialController/Transforms', '_Default_ON')
NZ_NODE_NAME = 'Skin_TalionOldNazgul'
NZ_ICON_PATH = os.environ.get('PSO_NZ_ICON_PATH', 'interface\\textures\\hud\\questicons\\new\\kraken\\talionnazgulold.tex')
NZ_REFS = {}
# NZ5: the old Nazgul wraith = the Talion ranger-armour wraith (SimpleModel TalionWraith) in Dark Talion's green colour state
NZ_COMP_LIKE = ('Combat/CompanionModel', 'DarkTalionWraith')
NZ_COMP_NAME = os.environ.get('PSO_NZ_COMP_NAME', 'TalionWraithGreen')
NZ_COMP_MODEL = ('Model/SimpleModel', 'TalionWraith')
NZ_STATE = os.environ.get('PSO_NZ_STATE', '')     # '' = Talion's own wraith state (NZ1, blue-white); 'DarkTalion' = NZ2
N_SLOTS = 11                # skins in the menu
# v3.6: the skin row's frame was built for 8 icons (screenshot 2026-10-21: icons 9 and 10 outside the blue box).
# SkinSelect_OverviewTree fields 2 and 4 are its node step (vec2, heap constant (70, 0) shared with other menus) and
# field 3 the first node's offset (30, 37). 10 icons fit the same frame with the same margins at a step of 55 units
# (stage 1280 wide): the tree gets its own new constant (55, 0); the shared one is left alone.
SKIN_ROW_STEP_OLD = (70.0, 0.0)
SKIN_ROW_STEP = (50.0, 0.0)      # 11 icons (v3.6: 10 icons fitted at 55)
SKIN_ROW_STEP_FIELDS = (2, 4)
# v3.7: own menu descriptions. Both new skins used Skin_TalionDefault's text keys (UI_MainMenu_Skin1_Desc = the ranger
# text). Field 4 of each node -> a new key; the texts are added to the English string table by build_player_skins.py
# (SKIN_DESC_TEXTS there must use the same keys).
SKIN_DESC_FIELD = 4
SKIN_DESC_KEYS = {'Skin_TalionDefault': 'UI_MainMenu_PrologueTalion_Desc',       # "Prologue Talion"
                  PR_NODE_NAME: 'UI_MainMenu_PreRingTalion_Desc'}               # "Celebrimbor Talion"

# --- Prologue Talion: mute Celebrimbor's dash grunts on every dash (v3.1) -----------------------------
# The mute ("Dark Talion" audio mix) is switched on when his buff is applied, but later switched off again by
# things outside our control: the spawn hook at the end of loading (its model test fails while loading) and menu
# preview characters (their copy of the buff is removed -> remove key -> mix off). In-game log 2026-10-20: on at spawn,
# off 6 s later, never on again -> Celebrimbor grunts on dash. Fix: right before the dash sounds play, a hook switches the
# mix on again when the PLAYER wears Prologue Talion's model (a model test, the same kind as CharModel_PlayerTalion,
# which works during play). Built from unused records; the two dash keys grow from 1 to 2 hooks (ours first).
PT_DASH_KEYS = ['wra_swiftness_in', 'wra_gc_wrath_dash']
PT_DASH_GC = ('AudioHooks/GameConditions', 'CharModel_PlayerOrcBerserker')   # unused -> player wears Prologue model
PT_DASH_COND = ('AudioHooks/Conditions', 'HasNotCompleted_GP_Finale20')      # unused -> Normal, player, that test
PT_DASH_HOOK = ('AudioHooks/Hooks', 'fts_ply_step_bamboo')                     # unused -> mix on, if that condition


# --- Fortress conquest speech (v3.2) -------------------------------------------------------------------------
# After a fortress is taken, key PR_Dialog_FA_OutroSpeech_Bundled plays the first passing hook: Talion's
# dx_pr_fo_RecaptureOutro_Talion(_d4) once the Shadow Wars are done (QuestComplete_GP_Finale40), else Celebrimbor's
# dx_pr_fo_BrightLordOutroA-E_CB by owned-fort count. The two Talion hooks get a 3rd condition: the player wears
# ANOTHER skin's endgame model (QuestComplete_GP_Finale10, repurposed above). So the Celebrimbor skin and Pre-Ring
# Talion fall through to Celebrimbor's lines; every other skin is unchanged.
# v3.3: in the endgame none of Celebrimbor's fort-count lines passed (in-game log: no line at all -> the outro waited
# forever). So Celebrimbor's line D no longer tests the fort count (only "not desert"; E already only tests desert),
# and two safety-net hooks = Talion's original lines with their original conditions are appended after them: if no
# Celebrimbor line passes, Talion speaks instead of the game hanging (never worse than the unmodded game).
FORT_TALION_HOOKS = ['dx_pr_fo_RecaptureOutro_Talion', 'dx_pr_fo_RecaptureOutro_Talion_d4']
FORT_EXTRA_COND = ('AudioHooks/Conditions', 'QuestComplete_GP_Finale10')
FORT_KEY = ('AudioHooks/Keys', 'PR_Dialog_FA_OutroSpeech_Bundled')
FORT_CB_LAST = ('AudioHooks/Hooks', 'dx_pr_fo_BrightLordOutroD_CB')
# v3.4: v3.3 test (Pre-Ring Talion): Talion's safety net played (subtitle = dx_pr_fo_RecaptureOutro_Talion_03), so
# even the unconditional Celebrimbor line D did not play. Celebrimbor's outro events hold ONE line each (Talion's holds
# six and cycles them); a line already heard (in the campaign) is apparently not repeated, so nothing was left. v3.4
# keeps the retail Celebrimbor hooks as they are (line D back on its fort-count test) and adds, after them, a hook that
# plays a 6-line Celebrimbor event (lines A, B, C, D, A, B; same layout as Talion's) built from unused records.
FORT_CB_LINES = ['dx_pr_fo_BrightLordOutroA_CB_01', 'dx_pr_fo_BrightLordOutroB_CB_01', 'dx_pr_fo_BrightLordOutroC_CB_01',
                 'dx_pr_fo_BrightLordOutroD_CB_01', 'dx_pr_fo_BrightLordOutroA_CB_01', 'dx_pr_fo_BrightLordOutroB_CB_01']
FORT_CB_EVENT = ('AudioHooks/DialogEvents', 'vx_OlogFlameThrower')        # unused, grown 21 -> 25 fields
FORT_CB_ACTION = ('AudioHooks/Actions', 'SendAnimTag_IntPsFeastRole50_dmb_01')   # unused
FORT_CB_HOOK = ('AudioHooks/Hooks', 'dx_SotPIsland_SC_010_WarchiefShowdown')   # unused
FORT_NET_HOOKS = [('AudioHooks/Hooks', 'vx_OlogReactScared'), ('AudioHooks/Hooks', 'char_troll_vx_fire_chrg_mix')]   # unused
# Fast travel / respawn after the ending: dx_sbx_SW_Respawn (Witch-king / Dark Talion / Shadow Wars lines) plays for
# every skin. It gets the same extra condition, so the Celebrimbor skin and Pre-Ring Talion don't hear it (before the
# ending fast travel had no line either; on respawn they keep the pre-ring Celebrimbor banter b_sbx_RezGenBucket).
SW_RESPAWN_HOOK = ('AudioHooks/Hooks', 'dx_sbx_SW_Respawn')
# v3.3b: Prologue Talion shouldn't hear them either, so this hook uses its own list = the other endgame models WITHOUT
# Prologue Talion's (a positive model test: if it fails while loading, the lines are skipped, never wrongly played).
SW_MODELS_GC = ('AudioHooks/GameConditions', 'CharModel_OlogForVX')        # unused, 8 model slots
SW_MODELS_COND = ('AudioHooks/Conditions', 'HasItem_PS_SuperBrawlC1')       # unused -> Normal, player, that list
# v3.4: model tests with flag 1 look like "name contains" matches (CharModel_PlayerDarkTalion lists just 'DarkTalion'),
# so the legacy entry 'DarkTalion' would also match Prologue Talion's PlayerSkin_DarkTalion_Intro: left out of this list.
SW_MODELS_SKIP = {'DarkTalion'}
# v3.4: no voice lines for the Celebrimbor skin after fast travel. Fast travel runs key b_sbx_Rez_Delay, whose
# b_sbx_RezGenBucket (Talion + Celebrimbor respawn banter) passes for him after the ending. It gets "player does NOT
# wear PlayerSkin_Celebrimbor_ShadowWar" (Pre-Ring Talion keeps the banter; before the ending nothing changes).
REZ_HOOK = ('AudioHooks/Hooks', 'b_sbx_RezGenBucket')
REZ_GC = ('AudioHooks/GameConditions', 'CharModel_PlayerOrcSpearman')        # unused -> Celebrimbor endgame model
REZ_COND = ('AudioHooks/Conditions', 'Quest_PS_TrialGhuls_IsNotActive')      # unused -> InvertPassFail, player, that test
# v3.5: throne room. After the overlord's taunt, its action chains (NextKey) to PR_Dialog_OvTauntResp_Bundled = 31
# hooks of Talion replies (dx_pr_fk_OvTaunt###B_talion_01; each already filtered by camera variant, overlord personality
# etc., and when none passes the showdown simply goes on). There are no Celebrimbor replies in the game, so the
# Celebrimbor skin (endgame model) gets no reply: every reply hook gets REZ_COND ("player is NOT the Celebrimbor skin").
THRONE_KEY = ('AudioHooks/Keys', 'PR_Dialog_OvTauntResp_Bundled')


def fort_outro_lines(db, plan):
    tmpl = None                                       # header of a hook with an action + 3 conditions
    for kind, n, ents in db.cs:
        if kind == 'C' and n == 'AudioHooks/Hooks':
            for q, nf in ents:
                if nf == 4:
                    f = struct.unpack_from('<4I', db.b, q + 12)
                    if db.block_name(f[0]) == 'AudioHooks/Actions' and all(db.block_name(x) == 'AudioHooks/Conditions' for x in f[1:]):
                        tmpl = bytes(db.b[q + 4:q + 12]); break
            break
    if tmpl is None:
        raise SystemExit('fort speech: no 3-condition hook layout; nothing written')
    fin40 = db.ref('AudioHooks/Conditions', 'QuestComplete_GP_Finale40')
    jobs = []
    for h in FORT_TALION_HOOKS:
        _, _, hq, hnf = db.record('AudioHooks/Hooks', h)
        hf = list(struct.unpack_from(f'<{hnf}I', db.b, hq + 12))
        if hnf != 3 or hf[1] != fin40:
            raise SystemExit(f'fort speech: unexpected hook {h}; nothing written')
        jobs.append((hq, hnf, 'raw', (tmpl, [hf[0], hf[1], db.ref(*FORT_EXTRA_COND), hf[2]]),
                     f'{h}: + "wears another skin\'s endgame model" (Celebrimbor / Pre-Ring Talion get Celebrimbor\'s lines)'))
    def hook_layout(nconds):                          # header of a hook with an action + nconds conditions
        for kind, n, ents in db.cs:
            if kind == 'C' and n == 'AudioHooks/Hooks':
                for q, nf in ents:
                    if nf == nconds + 1:
                        f = struct.unpack_from(f'<{nf}I', db.b, q + 12)
                        if db.block_name(f[0]) == 'AudioHooks/Actions' and all(db.block_name(x) == 'AudioHooks/Conditions' for x in f[1:]):
                            return bytes(db.b[q + 4:q + 12])
        raise SystemExit(f'no hook layout with {nconds} conditions; nothing written')
    def key_layout(nhooks):
        for kind, n, ents in db.cs:
            if kind == 'C' and n == 'AudioHooks/Keys':
                for q, nf in ents:
                    if nf == nhooks:
                        return bytes(db.b[q + 4:q + 12])
        raise SystemExit(f'no key layout with {nhooks} hooks; nothing written')
    notdesert = db.ref('AudioHooks/Conditions', 'CurrentWorld_IsNotDesert')
    _, _, oq2_, _ = db.record('AudioHooks/Hooks', 'mix_wra_dark_talion_on_item')
    desert = db.ref('AudioHooks/Conditions', 'CurrentWorld_IsDesert')
    # Celebrimbor 6-line outro event (Talion's event layout), its action and hook
    _, _, eq, enf = db.record(*FORT_CB_EVENT)
    _, _, tq, tnf = db.record('AudioHooks/DialogEvents', 'dx_pr_fo_RecaptureOutro_Talion')
    _, _, cdq, cdnf = db.record('AudioHooks/DialogEvents', 'dx_pr_fo_BrightLordOutroD_CB')
    if db.users(db.ref(*FORT_CB_EVENT)) or enf != 21 or tnf != 25 or cdnf != 15:
        raise SystemExit('fort speech: unexpected spare dialog event; nothing written')
    tf = list(struct.unpack_from(f'<{tnf}I', db.b, tq + 12))
    cdf = struct.unpack_from(f'<{cdnf}I', db.b, cdq + 12)
    # header: Talion's (field 0 = 0xd, field 5 = 0); the retail Celebrimbor events have 0xf / 2 (the one-off setting, as
    # far as we can tell), the rest of the header and the tail are the same
    if (tf[1:5] != list(cdf[1:5]) or tf[6:8] != list(cdf[6:8]) or tf[20:] != list(cdf[10:]) or (tf[0], tf[5]) != (0xd, 0)
            or db.name(tf[8]) != 'dx_pr_fo_RecaptureOutro_Talion_01'):
        raise SystemExit('fort speech: Talion / Celebrimbor outro events differ; nothing written')
    lines = [db.str_off(x) for x in FORT_CB_LINES]
    jobs.append((eq, enf, 'raw', (bytes(db.b[tq + 4:tq + 12]), tf[:8] + lines + lines + tf[20:]),
                 f'{FORT_CB_EVENT[1]}: -> Celebrimbor fortress outro, 6 lines (A B C D A B), layout of Talion\'s'))
    _, _, aq, anf = db.record(*FORT_CB_ACTION)
    _, _, daq, danf = db.record('AudioHooks/Actions', 'dx_pr_fo_BrightLordOutroD_CB')
    if db.users(db.ref(*FORT_CB_ACTION)) or anf != danf or db.b[aq + 4:aq + 12] != db.b[daq + 4:daq + 12]:
        raise SystemExit('fort speech: unexpected spare action; nothing written')
    af = struct.unpack_from(f'<{anf}I', db.b, aq + 12)
    daf = list(struct.unpack_from(f'<{danf}I', db.b, daq + 12))
    if db.describe(daf[14]) != 'AudioHooks/DialogEvents:dx_pr_fo_BrightLordOutroD_CB':
        raise SystemExit('fort speech: unexpected Celebrimbor action; nothing written')
    daf[14] = db.ref(*FORT_CB_EVENT)
    for i, (o, n_) in enumerate(zip(af, daf)):
        if o != n_:
            plan.append((FORT_CB_ACTION[1], aq + 12 + 4 * i, i, n_, db.describe(o), db.describe(n_), 'repurposed: plays the 6-line Celebrimbor outro'))
    _, _, hq3, hnf3 = db.record(*FORT_CB_HOOK)
    if db.users(db.ref(*FORT_CB_HOOK)) or hnf3 != 3 or db.b[hq3 + 4:hq3 + 12] != db.b[oq2_ + 4:oq2_ + 12]:
        raise SystemExit('fort speech: unexpected spare hook; nothing written')
    hf3 = struct.unpack_from('<3I', db.b, hq3 + 12)
    for i, v in enumerate((db.ref(*FORT_CB_ACTION), notdesert, notdesert)):
        plan.append((FORT_CB_HOOK[1], hq3 + 12 + 4 * i, i, v, db.describe(hf3[i]), db.describe(v), 'repurposed: Celebrimbor 6-line outro, not desert'))
    # safety net: copies of Talion's original hooks after Celebrimbor's
    lay2 = None
    _, _, oq2, _ = db.record('AudioHooks/Hooks', 'mix_wra_dark_talion_on_item')
    for (cat, nm), (act, cond2) in zip(FORT_NET_HOOKS, (('dx_pr_fo_RecaptureOutro_Talion', notdesert), ('dx_pr_fo_RecaptureOutro_Talion_d4', desert))):
        if db.users(db.ref(cat, nm)):
            raise SystemExit(f'{nm} is in use; nothing written')
        _, _, nq_, nnf_ = db.record(cat, nm)
        if nnf_ != 3 or db.b[nq_ + 4:nq_ + 12] != db.b[oq2 + 4:oq2 + 12]:
            raise SystemExit(f'fort speech: unexpected spare hook {nm}; nothing written')
        cur = struct.unpack_from('<3I', db.b, nq_ + 12)
        for i, v in enumerate((db.ref('AudioHooks/Actions', act), fin40, cond2)):
            plan.append((nm, nq_ + 12 + 4 * i, i, v, db.describe(cur[i]), db.describe(v), f'repurposed: safety net = original {act}'))
    _, _, kq, knf = db.record(*FORT_KEY)
    kf = list(struct.unpack_from(f'<{knf}I', db.b, kq + 12))
    if knf != 7 or db.describe(kf[1]) != 'AudioHooks/Hooks:dx_pr_fo_RecaptureOutro_Talion' or db.describe(kf[6]) != 'AudioHooks/Hooks:dx_pr_fo_BrightLordOutroE_CB_01':
        raise SystemExit('fort speech: unexpected outro speech key; nothing written')
    jobs.append((kq, knf, 'raw', (key_layout(10), kf + [db.ref(*FORT_CB_HOOK)] + [db.ref(*h) for h in FORT_NET_HOOKS]),
                 f'{FORT_KEY[1]}: 7 -> 10 hooks (Celebrimbor 6-line outro, then Talion safety net)'))
    # fast travel / respawn Shadow Wars lines: + "wears another skin's endgame model"
    _, _, sq, snf = db.record(*SW_RESPAWN_HOOK)
    sf = list(struct.unpack_from(f'<{snf}I', db.b, sq + 12))
    if snf != 6 or fin40 not in sf or db.ref(*FORT_EXTRA_COND) in sf:
        raise SystemExit('fast travel line: unexpected hook; nothing written')
    _, _, gq, gnf = db.record(*SW_MODELS_GC)
    _, _, xq, xnf = db.record('AudioHooks/GameConditions', 'CharModel_GraugOrCarnan')
    gf = struct.unpack_from(f'<{gnf}I', db.b, gq + 12)
    xf = struct.unpack_from(f'<{xnf}I', db.b, xq + 12)
    want = [m for m in ENDGAME_OTHER_MODELS if m != PT_MODEL[1] and m not in SW_MODELS_SKIP]
    slots = gnf - 6
    want += [want[0]] * (slots - len(want))
    if (db.users(db.ref(*SW_MODELS_GC)) or db.name(gf[-1]) != 'CharacterModel' or slots != len(want) or gf[1:4] != xf[1:4]
            or gf[-2] != xf[-2] or gf[3] != xf[3]):
        raise SystemExit('fast travel line: unexpected spare model list; nothing written')
    if gf[0] != 1:
        plan.append((SW_MODELS_GC[1], gq + 12, 0, 1, hex(gf[0]), '0x1', 'match mode like CharModel_PlayerTalion'))
    for j, m in enumerate(want):
        plan.append((SW_MODELS_GC[1], gq + 12 + 4 * (4 + j), 4 + j, db.str_off(m), db.describe(gf[4 + j]), f'"{m}"',
                     'repurposed: endgame models except Celebrimbor, Pre-Ring and Prologue Talion'))
    _, _, cq, cnf = db.record(*SW_MODELS_COND)
    _, _, kq_, _ = db.record('AudioHooks/Conditions', 'HasNotCompleted_GP_Finale10')
    cf = struct.unpack_from(f'<{cnf}I', db.b, cq + 12)
    if db.users(db.ref(*SW_MODELS_COND)) or cnf != 3 or db.b[cq + 4:cq + 12] != db.b[kq_ + 4:kq_ + 12]:
        raise SystemExit('fast travel line: unexpected spare condition; nothing written')
    for i, v in ((0, db.str_off('Normal')), (1, db.ref('AudioHooks/Characters', 'PlayerCharacter')), (2, db.ref(*SW_MODELS_GC))):
        plan.append((SW_MODELS_COND[1], cq + 12 + 4 * i, i, v, db.describe(cf[i]), db.describe(v) if i else '"Normal"',
                     'repurposed: player wears an endgame model other than Prologue Talion'))
    # respawn / fast-travel banter: not for the Celebrimbor skin after the ending
    _, _, rgq, rgnf = db.record(*REZ_GC)
    rgf = struct.unpack_from(f'<{rgnf}I', db.b, rgq + 12)
    _, _, pdq, pdnf = db.record('AudioHooks/GameConditions', 'CharModel_PlayerDarkTalion')
    if db.users(db.ref(*REZ_GC)) or rgnf != 7 or db.b[rgq + 4:rgq + 12] != db.b[pdq + 4:pdq + 12] or db.name(rgf[-1]) != 'CharacterModel':
        raise SystemExit('respawn banter: unexpected spare model test; nothing written')
    if rgf[0] != 1:
        plan.append((REZ_GC[1], rgq + 12, 0, 1, hex(rgf[0]), '0x1', 'match mode like CharModel_PlayerTalion'))
    plan.append((REZ_GC[1], rgq + 12 + 16, 4, db.str_off('PlayerSkin_Celebrimbor_ShadowWar'), db.describe(rgf[4]),
                 '"PlayerSkin_Celebrimbor_ShadowWar"', 'repurposed: player wears the Celebrimbor skin (endgame)'))
    _, _, rcq, rcnf = db.record(*REZ_COND)
    rcf = struct.unpack_from(f'<{rcnf}I', db.b, rcq + 12)
    if db.users(db.ref(*REZ_COND)) or rcnf != 3 or db.b[rcq + 4:rcq + 12] != db.b[kq_ + 4:kq_ + 12] or db.name(rcf[0]) != 'InvertPassFail':
        raise SystemExit('respawn banter: unexpected spare condition; nothing written')
    plan.append((REZ_COND[1], rcq + 16, 1, db.ref('AudioHooks/Characters', 'PlayerCharacter'), db.describe(rcf[1]), 'PlayerCharacter', 'repurposed'))
    plan.append((REZ_COND[1], rcq + 20, 2, db.ref(*REZ_GC), db.describe(rcf[2]), REZ_GC[1], 'repurposed: NOT the Celebrimbor skin'))
    _, _, rhq, rhnf = db.record(*REZ_HOOK)
    rhf = list(struct.unpack_from(f'<{rhnf}I', db.b, rhq + 12))
    if rhnf != 6 or db.describe(rhf[4]) != 'AudioHooks/Conditions:HasNotCompleted_GP_Finale10':
        raise SystemExit('respawn banter: unexpected hook; nothing written')
    jobs.append((rhq, rhnf, 'raw', (hook_layout(6), rhf + [db.ref(*REZ_COND)]),
                 f'{REZ_HOOK[1]}: + "not the Celebrimbor skin" (no respawn / fast-travel banter for him after the ending)'))
    jobs.append((sq, snf, 'raw', (hook_layout(6), sf + [db.ref(*SW_MODELS_COND)]),
                 f'{SW_RESPAWN_HOOK[1]}: + "wears an endgame model other than Prologue" (no Shadow Wars lines on fast travel/respawn for Celebrimbor, Pre-Ring or Prologue Talion)'))
    return jobs


def throne_room_replies(db, plan):
    lay = None
    for kind, n, ents in db.cs:                        # header of a hook with an action + 5 conditions
        if kind == 'C' and n == 'AudioHooks/Hooks':
            for q, nf in ents:
                if nf == 6:
                    f = struct.unpack_from('<6I', db.b, q + 12)
                    if db.block_name(f[0]) == 'AudioHooks/Actions' and all(db.block_name(x) == 'AudioHooks/Conditions' for x in f[1:]):
                        lay = bytes(db.b[q + 4:q + 12]); break
            break
    if lay is None:
        raise SystemExit('throne room: no 5-condition hook layout; nothing written')
    _, _, kq, knf = db.record(*THRONE_KEY)
    kf = struct.unpack_from(f'<{knf}I', db.b, kq + 12)
    cond = db.ref(*REZ_COND)
    jobs = []
    for v in kf:
        hn = db.describe(v).split(':', 1)[1]
        _, _, hq, hnf = db.record('AudioHooks/Hooks', hn)
        hf = list(struct.unpack_from(f'<{hnf}I', db.b, hq + 12))
        if not re.fullmatch(r'dx_pr_fk_OvTaunt\d{3}B_talion_01', hn) or hnf != 5 or cond in hf:
            raise SystemExit(f'throne room: unexpected reply hook {hn}; nothing written')
        jobs.append((hq, hnf, 'raw', (lay, hf + [cond]), None))
    if len(jobs) != 31:
        raise SystemExit('throne room: expected 31 Talion replies; nothing written')
    jobs[0] = jobs[0][:4] + (f'{THRONE_KEY[1]}: 31 Talion reply hooks + "not the Celebrimbor skin"',)
    return jobs


def prologue_dash_mute(db, plan, pt_model_name):
    lay = lambda q: bytes(db.b[q + 4:q + 12])
    for r in (PT_DASH_GC, PT_DASH_COND, PT_DASH_HOOK):
        if db.users(db.ref(*r)):
            raise SystemExit(f'{r[1]} is in use; nothing written')
    _, _, gq, gnf = db.record(*PT_DASH_GC)
    _, _, tq, tnf = db.record('AudioHooks/GameConditions', 'CharModel_PlayerTalion')
    _, _, xq, xnf = db.record('AudioHooks/GameConditions', 'CharModel_PlayerDarkTalion')
    gf = struct.unpack_from(f'<{gnf}I', db.b, gq + 12)
    tf = struct.unpack_from(f'<{tnf}I', db.b, tq + 12)
    if not (gnf == xnf == 7 and lay(gq) == lay(xq) and db.name(gf[-1]) == 'CharacterModel' and gf[0] in (0, 1)
            and tf[0] == 1 and db.name(gf[4])):
        raise SystemExit('dash mute: unexpected model test record; nothing written')
    if gf[0] != tf[0]:
        plan.append((PT_DASH_GC[1], gq + 12, 0, tf[0], hex(gf[0]), hex(tf[0]), 'match mode like CharModel_PlayerTalion'))
    plan.append((PT_DASH_GC[1], gq + 12 + 4 * 4, 4, db.str_off(pt_model_name), db.describe(gf[4]), f'"{pt_model_name}"',
                 'repurposed: player wears Prologue Talion\'s model'))
    _, _, cq, cnf = db.record(*PT_DASH_COND)
    _, _, kq_, knf_ = db.record('AudioHooks/Conditions', 'HasNotCompleted_GP_Finale10')
    cf = struct.unpack_from(f'<{cnf}I', db.b, cq + 12)
    player = db.ref('AudioHooks/Characters', 'PlayerCharacter')
    if cnf != 3 or lay(cq) != lay(kq_) or cf[1] != player:
        raise SystemExit('dash mute: unexpected condition record; nothing written')
    plan.append((PT_DASH_COND[1], cq + 12, 0, db.str_off('Normal'), db.describe(cf[0]), '"Normal"', 'repurposed: test passes as is'))
    plan.append((PT_DASH_COND[1], cq + 12 + 4 * 2, 2, db.ref(*PT_DASH_GC), db.describe(cf[2]), PT_DASH_GC[1], 'player wears Prologue model'))
    _, _, hq, hnf = db.record(*PT_DASH_HOOK)
    _, _, oq_, onf_ = db.record('AudioHooks/Hooks', 'mix_wra_dark_talion_on_item')
    hf = struct.unpack_from(f'<{hnf}I', db.b, hq + 12)
    if hnf != 3 or lay(hq) != lay(oq_):
        raise SystemExit('dash mute: unexpected hook record; nothing written')
    for i, v in enumerate((db.ref('AudioHooks/Actions', 'mix_wra_dark_talion_on'), db.ref(*PT_DASH_COND), db.ref(*PT_DASH_COND))):
        plan.append((PT_DASH_HOOK[1], hq + 12 + 4 * i, i, v, db.describe(hf[i]), db.describe(v), 'repurposed: Dark Talion mix on for Prologue Talion'))
    tmpl = None                                       # header of a 2-hook key (field count + layout)
    for kind, n, ents in db.cs:
        if kind == 'C' and n == 'AudioHooks/Keys':
            for q, nf in ents:
                if nf == 2:
                    tmpl = bytes(db.b[q + 4:q + 12]); break
    if tmpl is None:
        raise SystemExit('dash mute: no 2-hook key layout; nothing written')
    jobs = []
    for k in PT_DASH_KEYS:
        _, _, kq, knf = db.record('AudioHooks/Keys', k)
        kf = struct.unpack_from(f'<{knf}I', db.b, kq + 12)
        if knf != 1 or db.block_name(kf[0]) != 'AudioHooks/Hooks':
            raise SystemExit(f'dash mute: unexpected key {k}; nothing written')
        jobs.append((kq, knf, 'raw', (tmpl, [db.ref(*PT_DASH_HOOK), kf[0]]), f'{k}: 1 -> 2 hooks (Prologue Talion mute first)'))
    return jobs
# Ring: once any endgame skin was worn, the save keeps Isildur's ring (only the Dark Talion inventory
# setup gives it), and on a Talion body it wins over the New Ring. The Raise Dead tag buff (worn by the
# Celebrimbor and Prologue Talion profiles only) gets an on-apply action that removes Isildur's ring;
# the New Ring comes from their normal inventory setup. Needs a buff layout = PC_IsDarkTalion's with a
# one-entry action list; no such layout exists, so one is appended to the layout table.
# Cut content restored (v4.1): Celebrimbor's 17 "command" lines (event dx_pr_dm_Comm, "Do not fail me." ... "Obey me!",
# subtitled in every string table) sit behind key PR_Dialog_dm_CommCB, which nothing in the game posts. The domination
# release after giving a follower a command ("Domination_Release_After_Command", event Dom_Release_EVT) has no voice
# element, so its despawn elements (orc 5.0 s, olog 4.7 s; each used only there) get the key, spoken by the player like
# the Shun line element (speaker field 22 = Player_ACT, listener 23 = Target_ACT). The key's only hook keeps its retail
# condition HasNotCompleted_GP_Finale10 (= in the mod: not wearing another skin's endgame model), so only Celebrimbor,
# Celebrimbor Talion and the pre-ending game hear them. Fixed element duration (no DialogEnd wait), so a missing line
# can never hold the presentation.
# v4.2: the same for Celebrimbor's 14 cut "defend" orders (PR_Dialog_dm_CommDefendCB, "Fight by my side!" ...): on the
# first element of "Domination_Release_After_Defend" (Dom_Release_Exit_ELM, 1.0 s, used by Dom_Release_EVT and
# Dom_Release_Cancel_EVT), right before the orc's retail reply element (PR_Dialog_dm_CommDefendRe, "I have your back!").
COMM_JOBS = [(('AudioHooks/Keys', 'PR_Dialog_dm_CommCB'),
              [('Presentation/Elements', 'Dom_Release_Despawn_ELM'), ('Presentation/Elements', 'Dom_Release_Despawn_Olog_ELM')]),
            ]
# v4.2-4.4 also put PR_Dialog_dm_CommDefendCB (14 "defend" orders) on Dom_Release_Exit_ELM: never heard, and not even
# when moved to the working command scene (v4.5-TEST) -> their audio is not in the retail files. Removed in v4.5.
COMM_DEFEND_JOB = (('AudioHooks/Keys', 'PR_Dialog_dm_CommDefendCB'), [('Presentation/Elements', 'Dom_Release_Exit_ELM')])
if os.environ.get('PSO_COMM_SWAP'):   # diagnostic build (v4.5-TEST): each key on the other scene
    COMM_JOBS = [(COMM_DEFEND_JOB[0], COMM_JOBS[0][1]), (COMM_JOBS[0][0], COMM_DEFEND_JOB[1])]
COMM_VOICE_LIKE = ('Presentation/Elements', 'Dom_Shun_CB_Far_VO_ELM')
COMM_SPEAKER, COMM_LISTENER, COMM_KEYFIELD = 22, 23, 28
COMM_DURFIELD = 2          # Presentation/Elements field 2 = duration in seconds (float)
COMM_FLAGS = []      # v4.4 tried Dom_Release_Exit_ELM 0x3410411 -> 0x3510411 (no effect)
COMM_DURATIONS = []  # v4.3 tried Dom_Release_Exit_ELM 1.0 -> 2.0 s (no effect)


def command_lines(db, plan):
    NULL = 0xFFFFFFFF
    _, _, lq, lnf = db.record(*COMM_VOICE_LIKE)
    lf = struct.unpack_from(f'<{lnf}I', db.b, lq + 12)
    if db.describe(lf[COMM_KEYFIELD]) != 'AudioHooks/Keys:PR_Dialog_dm_ShunCB':
        raise SystemExit('command lines: unexpected voice element; nothing written')
    for COMM_KEY, COMM_ELEMENTS in COMM_JOBS:
        if db.users(db.ref(*COMM_KEY)):
            raise SystemExit(f'command lines: {COMM_KEY[1]} is already used; nothing written')
        for el in COMM_ELEMENTS:
            _, _, eq, enf = db.record(*el)
            if db.b[eq + 4:eq + 12] != db.b[lq + 4:lq + 12]:
                raise SystemExit(f'command lines: {el[1]} has another layout; nothing written')
            ef = struct.unpack_from(f'<{enf}I', db.b, eq + 12)
            if any(ef[i] != NULL for i in (COMM_SPEAKER, COMM_LISTENER, COMM_KEYFIELD)):
                raise SystemExit(f'command lines: {el[1]} already has voice fields; nothing written')
            for i, v, d in ((COMM_SPEAKER, lf[COMM_SPEAKER], 'speaker'), (COMM_LISTENER, lf[COMM_LISTENER], 'listener'),
                            (COMM_KEYFIELD, db.ref(*COMM_KEY), 'voice key')):
                plan.append((el[1], eq + 12 + 4 * i, i, v, 'null', db.describe(v),
                             f'cut Celebrimbor lines {COMM_KEY[1]} ({d})'))
    # an element that is followed by the orc's reply needs time for Celebrimbor's line first: the retail Shun scene gives
    # its Celebrimbor element 2.0 s before the orc answers; Dom_Release_Exit_ELM is only 1.0 s (v4.2: line not heard)
    for el, old_s, new_s in COMM_DURATIONS:
        _, _, eq, enf = db.record(*el)
        cur = struct.unpack_from('<f', db.b, eq + 12 + 4 * COMM_DURFIELD)[0]
        if abs(cur - old_s) > 1e-4:
            raise SystemExit(f'command lines: {el[1]} duration is {cur}, expected {old_s}; nothing written')
        v = struct.unpack('<I', struct.pack('<f', new_s))[0]
        plan.append((el[1], eq + 12 + 4 * COMM_DURFIELD, COMM_DURFIELD, v, f'{old_s} s', f'{new_s} s',
                     'room for Celebrimbor\'s cut line before the orc replies'))
    # element flag word (field 0): every element where an added Celebrimbor line plays has bit 0x100000 set
    # (Dom_Release_Despawn_ELM, the Shun element, the orc's reply element); Dom_Release_Exit_ELM is the only one without
    for el, old_f, new_f in COMM_FLAGS:
        _, _, eq, enf = db.record(*el)
        cur = struct.unpack_from('<I', db.b, eq + 12)[0]
        if cur != old_f:
            raise SystemExit(f'command lines: {el[1]} flags are {cur:#x}, expected {old_f:#x}; nothing written')
        plan.append((el[1], eq + 12, 0, new_f, hex(old_f), hex(new_f), 'flags like the orc reply element (voice plays)'))


# --- v4.6: Celebrimbor's cut "defend" orders, as a dialog exchange in the orc's reply element -----------------------
# "Stay and Fight for Me" (sequence Domination_Release_After_Defend) = Dom_Release_Exit_ELM, then the orc's reply
# element Dom_Release_Exit_Defend_VO_ELM (key PR_Dialog_dm_CommDefendRe). v4.2-4.5-TEST: a line added to Exit_ELM
# never plays (even the working command lines), but the defend lines play fine elsewhere (their audio ships).
# So the reply element now runs key PR_Dialog_dm_CommDefendCB, grown 1 -> 4 hooks:
#   1. Celebrimbor's order (dx_pr_dm_CommDefend; its action speaks as PlayerCharacter instead of the element's
#      speaker = the orc), whose dialog event gets ResponseAudioHookKey = PR_Dialog_dm_CommDefendRe (the orc answers,
#      the game's own call-and-response, like dx_sbx_MarkMission_RaS03A_Talion -> ..._RaS03B_CB);
#   2-4. the orc reply key's own three hooks (damaged buckets, reply) as the safety net for skins where Celebrimbor
#      is silent (first passing hook plays): those skins hear exactly the retail reply.
DEF_ELEMENT = ('Presentation/Elements', 'Dom_Release_Exit_Defend_VO_ELM')
DEF_KEY_CB = ('AudioHooks/Keys', 'PR_Dialog_dm_CommDefendCB')
DEF_KEY_RE = ('AudioHooks/Keys', 'PR_Dialog_dm_CommDefendRe')
DEF_ACTION = ('AudioHooks/Actions', 'dx_pr_dm_CommDefend')
DEF_EVENT = ('AudioHooks/DialogEvents', 'dx_pr_dm_CommDefend')
DEF_CHAR_FIELD, DEF_RESP_FIELD = 11, 25
DEF_PLAYER_SPEAKER = True    # v4.10: element speaker = player, orc reply by explicit orc speakers
DEF_USE_RESPONSE = False     # v4.6-4.8 ResponseAudioHookKey route (orc never answered)
DEF_CHAIN_ENTRY = ('_StructuresAudioHookNextKey', 6533)   # {0, PR_Dialog_AmbFollowerCheatDeath_Bundled}, owner action unused
DEF_CHAIN_KEY = ('AudioHooks/Keys', 'PR_Dialog_AmbFollowerCheatDeath_Bundled')
DEF_DROP_LINE = 'dx_pr_dm_CommDefend_cb_08'      # "Be my sword!" (also a retail activate line)
DEF_REPLY_SPARES = [('Intro_SendAnimTag_com2_mann01', 'SendAnimTag_GenericRole49_dmb_03', 'IsTargetedAllyToPlayer'),
                    ('Intro_SendAnimTag_com2_mann02', 'SendAnimTag_GenericRole49_dmb_04', 'OrcTargetedBySourceCharacter'),
                    ('Intro_SendAnimTag_com2_mann03', 'SendAnimTag_GenericRole49_dmb_05', 'DestinationCharacter')]   # unused records


def defend_lines(db, plan):
    NULL = 0xFFFFFFFF
    _, _, eq, enf = db.record(*DEF_ELEMENT)
    ef = struct.unpack_from(f'<{enf}I', db.b, eq + 12)
    if ef[COMM_KEYFIELD] != db.ref(*DEF_KEY_RE) or ef[COMM_SPEAKER] != db.ref('Presentation/ActorID', 'Target_ACT'):
        raise SystemExit('defend lines: unexpected reply element; nothing written')
    if db.users(db.ref(*DEF_KEY_CB)):
        raise SystemExit('defend lines: PR_Dialog_dm_CommDefendCB already used; nothing written')
    _, _, kq, knf = db.record(*DEF_KEY_CB)
    kf = list(struct.unpack_from(f'<{knf}I', db.b, kq + 12))
    _, _, rq, rnf = db.record(*DEF_KEY_RE)
    rf = list(struct.unpack_from(f'<{rnf}I', db.b, rq + 12))
    if knf != 1 or db.describe(kf[0]) != 'AudioHooks/Hooks:dx_pr_dm_CommDefend' or rnf != 3 \
            or db.describe(rf[2]) != 'AudioHooks/Hooks:dx_pr_dm_CommDefendRe':
        raise SystemExit('defend lines: unexpected keys; nothing written')
    _, _, aq, anf = db.record(*DEF_ACTION)
    af = struct.unpack_from(f'<{anf}I', db.b, aq + 12)
    if db.describe(af[DEF_CHAR_FIELD]) != 'AudioHooks/Characters:SourceCharacter' or db.describe(af[14]) != 'AudioHooks/DialogEvents:dx_pr_dm_CommDefend':
        raise SystemExit('defend lines: unexpected action; nothing written')
    _, _, dq, dnf = db.record(*DEF_EVENT)
    df = struct.unpack_from(f'<{dnf}I', db.b, dq + 12)
    if dnf != 27 or df[DEF_RESP_FIELD] != NULL or not db.describe(df[26]).startswith('Character/FacialBlend:'):
        raise SystemExit('defend lines: unexpected dialog event; nothing written')
    pc = db.ref('AudioHooks/Characters', 'PlayerCharacter')
    if DEF_FIELD46:
        return defend_lines_46(db, plan, eq, ef, kq, knf, kf, aq, af, dq, dnf, df, pc)
    plan.append((DEF_ELEMENT[1], eq + 12 + 4 * COMM_KEYFIELD, COMM_KEYFIELD, db.ref(*DEF_KEY_CB), DEF_KEY_RE[1], DEF_KEY_CB[1],
                 'orc reply element runs the Celebrimbor order key (falls back to the reply)'))
    if DEF_PLAYER_SPEAKER:
        # v4.10: the element's speaker becomes the player (like the retail Shun element Dom_Shun_CB_Far_VO_ELM), so the
        # orc is not the element's speaker (v4.6-4.9: nothing else said by the orc was ever heard in this element)
        pa, ta = db.ref('Presentation/ActorID', 'Player_ACT'), db.ref('Presentation/ActorID', 'Target_ACT')
        plan.append((DEF_ELEMENT[1], eq + 12 + 4 * COMM_SPEAKER, COMM_SPEAKER, pa, 'Target_ACT', 'Player_ACT', 'speaker = player (Celebrimbor)'))
        plan.append((DEF_ELEMENT[1], eq + 12 + 4 * COMM_LISTENER, COMM_LISTENER, ta, 'Player_ACT', 'Target_ACT', 'listener = the orc'))
    else:
        plan.append((DEF_ACTION[1], aq + 12 + 4 * DEF_CHAR_FIELD, DEF_CHAR_FIELD, pc, 'SourceCharacter', 'PlayerCharacter',
                     'Celebrimbor speaks, not the element speaker (the orc)'))
    # v4.8: the event loses line DEF_DROP_LINE ("Be my sword!" is also Celebrimbor's retail activate line
    # dx_sbx_CeleActivate_cele_02; user: don't use it here): 14 -> 13 lines, layout of another 13-line event of the
    # same shape; ResponseAudioHookKey set in the same rewrite
    lines = list(df[8:22])
    if [db.name(x) for x in lines].count(DEF_DROP_LINE) != 1 or df[22:25] != (0x4c, 0x4c, 0x4c):
        raise SystemExit('defend lines: unexpected line list; nothing written')
    keep = [x for x in lines if db.name(x) != DEF_DROP_LINE]
    lay13 = None
    for kind, n, ents in db.cs:
        if kind == 'C' and n == 'AudioHooks/DialogEvents':
            for q, nf in ents:
                if nf == 26:
                    f = struct.unpack_from('<26I', db.b, q + 12)
                    if all((db.name(x) or '').startswith('dx_') for x in f[8:21]) and f[21:24] == (0x4c, 0x4c, 0x4c) \
                            and (f[24] == NULL or db.block_name(f[24]) == 'AudioHooks/Keys') and db.block_name(f[25]) == 'Character/FacialBlend':
                        lay13 = bytes(db.b[q + 4:q + 12]); break
            break
    if lay13 is None:
        raise SystemExit('defend lines: no 13-line dialog event layout; nothing written')
    new_ev = list(df[:8]) + keep + [0x4c, 0x4c, 0x4c, NULL, df[26]]      # v4.9: no ResponseAudioHookKey (orc never answered)
    lay = None
    for kind, n, ents in db.cs:
        if kind == 'C' and n == 'AudioHooks/Keys':
            for q, nf in ents:
                if nf == 4:
                    lay = bytes(db.b[q + 4:q + 12]); break
            break
    if lay is None:
        raise SystemExit('defend lines: no 4-hook key layout; nothing written')
    jobs = [] if DEF_PLAYER_SPEAKER else [(kq, knf, 'raw', (lay, kf + rf), f'{DEF_KEY_CB[1]}: 1 -> 4 hooks (Celebrimbor order, then the retail orc reply hooks)')]
    jobs.append((dq, dnf, 'raw', (lay13, new_ev), f'{DEF_EVENT[1]}: 14 -> 13 lines (without {DEF_DROP_LINE})'))
    # v4.7: v4.6 test: Celebrimbor's order plays, the orc's answer doesn't. In the response the retail reply hook's
    # condition (SourceIsAllyToPlayerCharacter) and speaker (SourceCharacter) most likely see Celebrimbor/the player.
    # The response key (now used only as the response) gets 3 extra hooks first, each playing the retail reply event
    # with an explicit orc speaker and no condition; the retail hooks stay after them as the last resort.
    _, _, raq, ranf = db.record('AudioHooks/Actions', 'dx_pr_dm_CommDefendRe')
    raf = list(struct.unpack_from(f'<{ranf}I', db.b, raq + 12))
    if db.describe(raf[DEF_CHAR_FIELD]) != 'AudioHooks/Characters:SourceCharacter' or db.describe(raf[14]) != 'AudioHooks/DialogEvents:dx_pr_dm_CommDefendRe':
        raise SystemExit('defend reply: unexpected reply action; nothing written')
    new_hooks = []
    for (hn, an, ch) in (DEF_REPLY_SPARES if (DEF_USE_RESPONSE or DEF_PLAYER_SPEAKER) else []):
        _, _, sq, snf = db.record('AudioHooks/Actions', an)
        if db.users(db.ref('AudioHooks/Actions', an)) or snf != ranf or db.b[sq + 4:sq + 12] != db.b[raq + 4:raq + 12]:
            raise SystemExit(f'defend reply: spare action {an} not usable; nothing written')
        sf = struct.unpack_from(f'<{snf}I', db.b, sq + 12)
        want = list(raf); want[DEF_CHAR_FIELD] = db.ref('AudioHooks/Characters', ch)
        for i, (o, n_) in enumerate(zip(sf, want)):
            if o != n_:
                plan.append((an, sq + 12 + 4 * i, i, n_, db.describe(o), db.describe(n_), f'repurposed: orc reply spoken by {ch}'))
        _, _, hq_, hnf_ = db.record('AudioHooks/Hooks', hn)
        if db.users(db.ref('AudioHooks/Hooks', hn)) or hnf_ != 1:
            raise SystemExit(f'defend reply: spare hook {hn} not usable; nothing written')
        o = struct.unpack_from('<I', db.b, hq_ + 12)[0]
        plan.append((hn, hq_ + 12, 0, db.ref('AudioHooks/Actions', an), db.describe(o), an, 'repurposed: orc reply hook (no condition)'))
        new_hooks.append(db.ref('AudioHooks/Hooks', hn))
    lay6 = None
    for kind, n, ents in db.cs:
        if kind == 'C' and n == 'AudioHooks/Keys':
            for q, nf in ents:
                if nf == rnf + len(new_hooks):
                    lay6 = bytes(db.b[q + 4:q + 12]); break
            break
    if lay6 is None:
        raise SystemExit('defend reply: no key layout; nothing written')
    if DEF_USE_RESPONSE:
        jobs.append((rq, rnf, 'raw', (lay6, new_hooks + rf), f'{DEF_KEY_RE[1]}: {rnf} -> {rnf + len(new_hooks)} hooks (orc reply with explicit orc speakers first)'))
    # v4.9: chain instead of response. Celebrimbor's action gets a NextKey entry {delay 0, key} (the throne room's
    # taunt -> Talion reply chain uses delay 0 too); the chain keeps the hook's source (the orc, element speaker),
    # so the retail reply hooks' SourceIsAllyToPlayerCharacter / SourceCharacter work. PSOP can only re-point a
    # struct ref, so we borrow the NextKey entry of an unused action whose key is referenced only by that entry:
    # PR_Dialog_AmbFollowerCheatDeath_Bundled (a presentation key no element uses), and give that key the reply's hooks.
    sname, sidx = DEF_CHAIN_ENTRY
    ents = None
    for kind, n, e in db.blocks:
        if kind == 'S' and n == sname:
            ents = e
    q_, nf_ = ents[sidx]
    ent = struct.unpack_from(f'<{nf_}I', db.b, q_ + 8)
    if nf_ != 2 or ent[0] != 0 or ent[1] != db.ref(*DEF_CHAIN_KEY) or len(db.users(ent[1])) != 1:
        raise SystemExit('defend chain: unexpected NextKey entry; nothing written')
    cur17 = af[17]
    new17 = (cur17 & 0xFFF00000) | sidx
    if (cur17 & 0xFFFFF) == sidx or db.users(new17) != [db.users(new17)[0]] or len(db.users(new17)) != 1:
        raise SystemExit('defend chain: NextKey entry in use elsewhere; nothing written')
    plan.append((DEF_ACTION[1], aq + 12 + 4 * 17, 17, new17, db.describe(cur17), f'{sname}#{sidx}', 'NextKey -> orc reply key (borrowed entry)'))
    _, _, cq, cnf = db.record(*DEF_CHAIN_KEY)
    cf = struct.unpack_from(f'<{cnf}I', db.b, cq + 12)
    if cnf != len(rf):
        raise SystemExit('defend chain: borrowed key has another size; nothing written')
    if not DEF_PLAYER_SPEAKER:
        for i, (o, n_) in enumerate(zip(cf, rf)):
            plan.append((DEF_CHAIN_KEY[1], cq + 12 + 4 * i, i, n_, db.describe(o), db.describe(n_), 'repurposed: the orc reply hooks (chained after the order)'))
        return jobs
    # v4.10: the source is now the player, so the reply needs explicit orc speakers (the 3 spare hooks, first one that
    # finds the orc plays); retail hooks last. Chain key: 3 -> 6 hooks. Order key (also the fallback for skins where
    # Celebrimbor is silent): 1 -> 7 hooks = [Celebrimbor order, orc reply x3 speakers, retail reply hooks].
    def key_lay(n_):
        for kind, n, ents in db.cs:
            if kind == 'C' and n == 'AudioHooks/Keys':
                for q, nf in ents:
                    if nf == n_:
                        return bytes(db.b[q + 4:q + 12])
        raise SystemExit(f'defend: no {n_}-hook key layout; nothing written')
    jobs.append((cq, cnf, 'raw', (key_lay(len(new_hooks) + len(rf)), new_hooks + rf), f'{DEF_CHAIN_KEY[1]}: -> orc reply ({len(new_hooks)} orc-speaker hooks + retail hooks), chained after the order'))
    jobs.append((kq, knf, 'raw', (key_lay(1 + len(new_hooks) + len(rf)), kf + new_hooks + rf), f'{DEF_KEY_CB[1]}: 1 -> {1 + len(new_hooks) + len(rf)} hooks (order, then orc reply for skins where Celebrimbor is silent)'))
    return jobs


# v4.11: the audio log (v4.10-AUDIOLOG, 2026-10-21 22:14) showed that after Celebrimbor's order nothing else is posted:
# a presentation element plays ONE line; follow-ups (response key, NextKey chain) never fire from it. Retail never
# puts two speakers in one element either (the throne room's Talion reply is its own element). Dom_Release_Exit_ELM
# (the only other element of the scene) never voices. So: the orc reply element keeps its retail line (field 28,
# speaker = orc) and Celebrimbor's order goes in its field 46, the element's second audio-key slot (retail: the
# "Loaded"/fallback key PR_Dialog_Showdown_Loaded = generic grunt; some elements carry their only line there).
DEF_FIELD46 = True
DEF_SLOT2 = 46
DEF_EXIT_TEST = True
DEF_EXIT = ('Presentation/Elements', 'Dom_Release_Exit_ELM')


def defend_lines_46(db, plan, eq, ef, kq, knf, kf, aq, af, dq, dnf, df, pc):
    NULL = 0xFFFFFFFF
    if DEF_EXIT_TEST:
        # v4.12-TEST: v4.11 log: field 46 never fires (it is only a fallback). Back to Dom_Release_Exit_ELM (the step
        # before the reply), this time with the audio log, to see whether its line is posted (and rejected) or never posted
        _, _, xq, xnf = db.record(*DEF_EXIT)
        xf = struct.unpack_from(f'<{xnf}I', db.b, xq + 12)
        if any(xf[i] != NULL for i in (COMM_SPEAKER, COMM_LISTENER, COMM_KEYFIELD)):
            raise SystemExit('defend lines: exit element already has voice fields; nothing written')
        for i, v, d in ((COMM_SPEAKER, db.ref('Presentation/ActorID', 'Player_ACT'), 'speaker'), (COMM_LISTENER, db.ref('Presentation/ActorID', 'Target_ACT'), 'listener'),
                        (COMM_KEYFIELD, db.ref(*DEF_KEY_CB), 'voice key')):
            plan.append((DEF_EXIT[1], xq + 12 + 4 * i, i, v, 'null', db.describe(v), f'test: Celebrimbor order on the exit step ({d})'))
    else:
        if db.describe(ef[DEF_SLOT2]) != 'AudioHooks/Keys:PR_Dialog_Showdown_Loaded':
            raise SystemExit('defend lines: unexpected second audio key in the reply element; nothing written')
        plan.append((DEF_ELEMENT[1], eq + 12 + 4 * DEF_SLOT2, DEF_SLOT2, db.ref(*DEF_KEY_CB), 'PR_Dialog_Showdown_Loaded', DEF_KEY_CB[1],
                     'second audio key = Celebrimbor\'s order (the orc\'s reply stays in field 28)'))
        plan.append((DEF_ACTION[1], aq + 12 + 4 * DEF_CHAR_FIELD, DEF_CHAR_FIELD, pc, 'SourceCharacter', 'PlayerCharacter',
                     'Celebrimbor speaks, not the element speaker (the orc)'))
    lines = list(df[8:22])
    if [db.name(x) for x in lines].count(DEF_DROP_LINE) != 1 or df[22:25] != (0x4c, 0x4c, 0x4c):
        raise SystemExit('defend lines: unexpected line list; nothing written')
    keep = [x for x in lines if db.name(x) != DEF_DROP_LINE]
    lay13 = None
    for kind, n, ents in db.cs:
        if kind == 'C' and n == 'AudioHooks/DialogEvents':
            for q, nf in ents:
                if nf == 26:
                    f = struct.unpack_from('<26I', db.b, q + 12)
                    if all((db.name(x) or '').startswith('dx_') for x in f[8:21]) and f[21:24] == (0x4c, 0x4c, 0x4c) \
                            and (f[24] == NULL or db.block_name(f[24]) == 'AudioHooks/Keys') and db.block_name(f[25]) == 'Character/FacialBlend':
                        lay13 = bytes(db.b[q + 4:q + 12]); break
            break
    if lay13 is None:
        raise SystemExit('defend lines: no 13-line dialog event layout; nothing written')
    new_ev = list(df[:8]) + keep + [0x4c, 0x4c, 0x4c, NULL, df[26]]
    return [(dq, dnf, 'raw', (lay13, new_ev), f'{DEF_EVENT[1]}: 14 -> 13 lines (without {DEF_DROP_LINE})')]


RING_ACTION = ('Combat/Actions/InventoryItemRemove', 'REMITEM_Torvin_SitStool')   # unused, repurposed
RING_ITEM = ('Inventory/Items', 'Talion_Isildur_Ring')
import os
# ring action on the skin buff (Celebrimbor / Prologue Talion endgame buff, run when it is applied):
#   ''       none (release)
#   'remove' deletes Isildur's ring from the inventory  -> rings vanished on every skin. Never ship.
#   'give'   adds Isildur's ring back: one-off REPAIR build for saves the 'remove' build emptied
RING_MODE = os.environ.get('PSO_RING_MODE', '')
RING_REMOVE = RING_MODE in ('remove', 'give')
if RING_MODE == 'give':
    RING_ACTION = ('Combat/Actions/InventoryItemAdd', 'ADD_Blinded_Dissolve')   # unused, repurposed
    RING_ACTION_FIELD, RING_ACTION_NF = 1, 3
else:
    RING_ACTION_FIELD, RING_ACTION_NF = 0, 1
ACTION_LIST_HASH = 0x7AE959BA      # Combat/Buffs field: actions run when the buff is applied
HDR_TOTAL_FIELDS = 0x18
HDR_LAYOUT_COUNT = 0x1C          # u32: total field count of all records (+1 per inserted field)


def prologue_talion(db, plan):
    T = db.POOL_END
    ndesc = struct.unpack_from('<I', db.b, 0x1C)[0]
    def hdr(q):
        h = db.b[q:q + 12]
        return h[6], int.from_bytes(h[7:10], 'little')
    def desc(i):
        d = db.b[T + 15 * i:T + 15 * i + 15]
        return struct.unpack_from('<II', d) + tuple(d[8:13]) + (struct.unpack_from('<H', d, 13)[0],)
    # model
    for r in (PT_MODEL, PT_NODE):
        if db.users(db.ref(*r)):
            raise SystemExit(f'{r[1]} is in use; nothing written')
    _, _, mq, mnf = db.record(*PT_MODEL)
    _, _, sq, snf = db.record(*PT_SRC_MODEL)
    _, _, tq, tnf = db.record(*PT_RANGED_FROM)
    if not (mnf == snf == tnf and db.b[mq + 4:mq + 12] == db.b[sq + 4:sq + 12] == db.b[tq + 4:tq + 12]):
        raise SystemExit('Prologue Talion: model layouts differ; nothing written')
    mf = struct.unpack_from(f'<{mnf}I', db.b, mq + 12)
    sf = list(struct.unpack_from(f'<{snf}I', db.b, sq + 12))
    tf = struct.unpack_from(f'<{tnf}I', db.b, tq + 12)
    tree = db.ref(*PT_TREE)
    if tree not in sf or db.ref('Combat/Tree', 'Player_Character') not in tf:
        raise SystemExit('Prologue Talion: unexpected source models; nothing written')
    picker_tag = db.cat_tag('Character/Models/ModelPicker')
    for i, v in enumerate(sf):
        if v == 0xFFFFFFFF and tf[i] != 0xFFFFFFFF and db.block_name(tf[i]) == 'PathSystem/QueryProfiles':
            sf[i] = tf[i]                                    # ranged query profile (missing on the intro model)
        if (sf[i] >> 16) == picker_tag:
            raise SystemExit('Prologue Talion: source model has a picker; nothing written')
    sf[sf.index(tree)] = db.ref(*PT_PROFILE)                 # its own profile (built below)
    if PT_BODY_TYPE:
        _, _, smq, smnf = db.record(*PT_SIMPLEMODEL)
        _, _, spq, spnf = db.record('Model/SimpleModel', 'Player')
        if db.users(db.ref(*PT_SIMPLEMODEL)) or smnf != spnf or db.b[smq + 4:smq + 12] != db.b[spq + 4:spq + 12]:
            raise SystemExit('Prologue Talion: unexpected spare SimpleModel; nothing written')
        smf = struct.unpack_from(f'<{smnf}I', db.b, smq + 12); spf = struct.unpack_from(f'<{spnf}I', db.b, spq + 12)
        ent_ci = spf[19] >> 20
        if smf[19] >> 20 != ent_ci or len(db.users(smf[19])) != 1:
            raise SystemExit('Prologue Talion: unexpected SimpleModel entry; nothing written')
        eq_ = db.cs[ent_ci][2][smf[19] & 0xfffff]; pq_ = db.cs[ent_ci][2][spf[19] & 0xfffff]
        if eq_[1] != 5 or pq_[1] != 5 or db.b[eq_[0]:eq_[0] + 8] != db.b[pq_[0]:pq_[0] + 8]:
            raise SystemExit('Prologue Talion: SimpleModel entry layouts differ; nothing written')
        pe = list(struct.unpack_from('<5I', db.b, pq_[0] + 8)); ee = struct.unpack_from('<5I', db.b, eq_[0] + 8)
        if pe[1] != 6:
            raise SystemExit('Prologue Talion: Talion body type is not 6; nothing written')
        pe[1] = PT_BODY_TYPE
        for i in range(5):
            if pe[i] != ee[i]:
                plan.append((PT_SIMPLEMODEL[1] + ' entry', eq_[0] + 8 + 4 * i, i, pe[i], db.describe(ee[i]), db.describe(pe[i]), 'Talion body entry, body type changed'))
        for i in range(smnf):
            if i != 19 and smf[i] != spf[i]:
                plan.append((PT_SIMPLEMODEL[1], smq + 12 + 4 * i, i, spf[i], db.describe(smf[i]), db.describe(spf[i]), 'copy of SimpleModel Player'))
        if sf.count(db.ref('Model/SimpleModel', 'Player')) != 1:
            raise SystemExit('Prologue Talion: expected one SimpleModel Player in the model; nothing written')
        sf[sf.index(db.ref('Model/SimpleModel', 'Player'))] = db.ref(*PT_SIMPLEMODEL)
    if PT_PLAYER_ID:                                         # body type -> ring picker (Celebrimbor = New Ring)
        pid = db.ref('Character/Models/PlayerID', 'Talion')
        if sf.count(pid) != 1:
            raise SystemExit('Prologue Talion: expected one PlayerID:Talion in the model; nothing written')
        sf[sf.index(pid)] = db.ref('Character/Models/PlayerID', PT_PLAYER_ID)
    for i, (a, c) in enumerate(zip(mf, sf)):
        if a != c:
            plan.append((PT_MODEL[1], mq + 12 + 4 * i, i, c, db.describe(a), db.describe(c), 'Prologue Talion model'))
    # menu entry
    _, _, nq, nnf = db.record(*PT_NODE)
    _, _, lq, lnf = db.record(*PT_NODE_LIKE)
    if nnf != lnf or db.b[nq + 4:nq + 12] != db.b[lq + 4:lq + 12]:
        raise SystemExit('Prologue Talion: menu entry layout differs; nothing written')
    nf_ = struct.unpack_from(f'<{nnf}I', db.b, nq + 12)
    lf = struct.unpack_from(f'<{lnf}I', db.b, lq + 12)
    mi = [i for i, v in enumerate(nf_) if v == db.ref('Character/Models', 'PlayerSkin00')]
    if len(mi) != 1:
        raise SystemExit('Prologue Talion: menu entry model not found; nothing written')
    plan.append((PT_NODE[1], nq + 12 + 4 * mi[0], mi[0], db.ref(*PT_MODEL), 'PlayerSkin00', PT_MODEL[1], 'menu entry -> Prologue Talion model'))
    # every visible skin has its "new"/"viewed" profile flags; the entry has none, so share Skin_CB's
    for i in range(5, mi[0]):
        if nf_[i] == 0xFFFFFFFF and lf[i] != 0xFFFFFFFF:
            if db.block_name(lf[i]) != 'Profile/GlobalOptions':
                raise SystemExit('Prologue Talion: unexpected menu flags; nothing written')
            plan.append((PT_NODE[1], nq + 12 + 4 * i, i, lf[i], 'null', db.describe(lf[i]), 'menu flags (shared with Skin_CB)'))
    for i in (nnf - 2, nnf - 1):
        if db.block_name(nf_[i]) != '_StructuresUICommonPredicates' or db.block_name(lf[i]) != '_StructuresUICommonPredicates':
            raise SystemExit('Prologue Talion: unexpected menu predicates; nothing written')
        if nf_[i] != lf[i]:
            plan.append((PT_NODE[1], nq + 12 + 4 * i, i, lf[i], db.describe(nf_[i]), db.describe(lf[i]), 'always available (like Skin_CB)'))
    # skin menu: find the matching 9-slot layout and prepare the insert (applied last)
    _, _, oq, onf = db.record(*PT_MENU)
    nd, lay = hdr(oq)
    old = [desc(lay + i) for i in range(nd)]
    arr = [i for i, d in enumerate(old) if d[4] == 0x0A and d[5] == 8]
    if onf != 22 or len(arr) != 1:
        raise SystemExit('Prologue Talion: unexpected skin menu layout; nothing written')
    ai = arr[0]; apos = old[ai][7]
    extra = N_SLOTS - 8                                      # slots added to the original 8
    want = []
    for i, d in enumerate(old):
        cnt = N_SLOTS if i == ai else d[5]
        pos = d[7] + extra if (d[4] == 0x0A and d[7] > apos) else d[7]
        want.append(d[:5] + (cnt, d[6], pos))
    new_lay = None
    for start in range(0, ndesc - nd + 1):
        if desc(start)[:2] == want[0][:2] and all(desc(start + i) == want[i] for i in range(nd)):
            new_lay = start; break
    menu_desc = None
    if new_lay is None:                                      # no such layout in the game: append one (like the buff layout)
        if RING_REMOVE:
            raise SystemExit('menu layout + ring fix layout cannot both be appended; nothing written')
        new_lay = ndesc
        menu_desc = bytearray()
        for i, d in enumerate(old):
            raw = bytearray(db.b[T + 15 * (lay + i):T + 15 * (lay + i) + 15])
            raw[11] = want[i][5]
            struct.pack_into('<H', raw, 13, want[i][7])
            menu_desc += raw
    of = list(struct.unpack_from(f'<{onf}I', db.b, oq + 12))
    nodes = of[apos:apos + 8]
    after = db.ref(*PT_AFTER)
    if after not in nodes or db.ref(*PT_NODE) in nodes:
        raise SystemExit('Prologue Talion: unexpected skin list; nothing written')
    skin_ci = db.record(*PT_NODE)[0]
    pr_node_ref = (skin_ci << 20) | len(db.cs[skin_ci][2])  # the Pre-Ring node is appended after the last Skin record
    k = nodes.index(after) + 1
    nz_node_ref = pr_node_ref + 1                            # the Old Nazgul node is appended after the Pre-Ring one
    newf = of[:apos] + nodes[:k] + [db.ref(*PT_NODE), pr_node_ref, nz_node_ref] + nodes[k:] + of[apos + 8:]
    setup_ci = db.record(NZ_SETUP_CAT, 'Player')[0]
    nz_setup_ref = (setup_ci << 20) | len(db.cs[setup_ci][2])   # the new setup is appended after the last Setup record
    NZ_REFS['setup'] = nz_setup_ref
    comp_ci = db.record(*NZ_COMP_LIKE)[0]
    nz_comp_ref = (comp_ci << 20) | len(db.cs[comp_ci][2])      # the new companion is appended after the last CompanionModel record
    NZ_REFS['comp'] = nz_comp_ref
    # profile: copy of the patched Celebrimbor endgame profile (read after the plan is applied)
    pusers = {db.block_name(u) for u in []}
    for u in db.users(db.ref(*PT_PROFILE)):
        pass
    _, _, pq, pnf = db.record(*PT_PROFILE)
    _, _, cq, cnf = db.record(*PT_PROFILE_FROM)
    _, _, nq2, nnf2 = db.record(*PT_TREE)
    if pnf != nnf2 or db.b[pq + 4:pq + 12] != db.b[nq2 + 4:nq2 + 12]:
        raise SystemExit('Prologue Talion: unexpected spare profile layout; nothing written')
    nocb = struct.unpack_from(f'<{nnf2}I', db.b, nq2 + 12)
    swaps = [(db.ref(c, a), db.ref(c, n)) for c, a, n in PT_PROFILE_SWAPS]
    def build_profile():
        cf = list(struct.unpack_from(f'<{cnf}I', db.b, cq + 12))
        for a, n in swaps:
            if cf.count(a) != 1:
                raise SystemExit(f'Prologue Talion: expected one {db.describe(a)} in the endgame profile')
            cf[cf.index(a)] = n
        if db.block_name(cf[-1]) != '_StructuresCombatStealthNativePredicates':
            raise SystemExit('Prologue Talion: unexpected stealth field')
        cf[-1] = nocb[-1]                                    # prologue stealth predicates
        return bytes(db.b[cq + 4:cq + 12]), cf

    # --- Pre-Ring Talion: profile (spare Combat/Tree record), model (spare model), audio list slot -------------
    _, _, rq, rnf = db.record(*PR_PROFILE)
    if rnf != nnf2 or db.b[rq + 4:rq + 12] != db.b[nq2 + 4:nq2 + 12]:
        raise SystemExit('Pre-Ring Talion: unexpected spare profile layout; nothing written')
    pr_swaps = [(db.ref(c, a), db.ref(c, n)) for c, a, n in PR_PROFILE_SWAPS]
    def build_profile_pr():
        cf = list(struct.unpack_from(f'<{cnf}I', db.b, cq + 12))      # patched Celebrimbor endgame profile as is
        for a, n in pr_swaps:
            if cf.count(a) != 1:
                raise SystemExit(f'Pre-Ring Talion: expected one {db.describe(a)} in the endgame profile')
            cf[cf.index(a)] = n
        return bytes(db.b[cq + 4:cq + 12]), cf
    # --- Old Nazgul Talion: profile (spare Combat/Tree record) and model (spare model) --------------------------------
    _, _, zq, znf = db.record(*NZ_PROFILE)
    if znf != nnf2 or db.b[zq + 4:zq + 12] != db.b[nq2 + 4:nq2 + 12]:
        raise SystemExit('Old Nazgul Talion: unexpected spare profile layout; nothing written')
    # NZ5: the profile is a copy of the regular Dark Talion profile; only its wraith companion is replaced
    _, _, dtq, dtnf = db.record(*NZ_SRC_TREE)
    if dtnf != znf + 10 or db.b[dtq + 4:dtq + 12] != db.b[cq + 4:cq + 12]:
        raise SystemExit('Old Nazgul Talion: unexpected Dark Talion profile layout; nothing written')
    def build_profile_nz():
        cf = list(struct.unpack_from(f'<{dtnf}I', db.b, dtq + 12))
        a = db.ref('Combat/CompanionModel', 'DarkTalionWraith')
        if cf.count(a) != 1:
            raise SystemExit('Old Nazgul Talion: expected one DarkTalionWraith in the Dark Talion profile')
        cf[cf.index(a)] = nz_comp_ref
        return bytes(db.b[dtq + 4:dtq + 12]), cf
    if db.users(db.ref(*NZ_MODEL)):
        raise SystemExit(f'{NZ_MODEL[1]} is in use; nothing written')
    _, _, wq, wnf = db.record(*NZ_MODEL)
    _, _, zsq, zsnf = db.record(*NZ_SRC_MODEL)
    if not (wnf == zsnf and db.b[wq + 4:wq + 12] == db.b[zsq + 4:zsq + 12]):
        raise SystemExit('Old Nazgul Talion: model layouts differ; nothing written')
    wf = struct.unpack_from(f'<{wnf}I', db.b, wq + 12)
    zf = list(struct.unpack_from(f'<{zsnf}I', db.b, zsq + 12))
    own = db.ref(*NZ_SRC_TREE)
    if zf.count(own) != 1 or any((v >> 16) == picker_tag for v in zf):
        raise SystemExit('Old Nazgul Talion: unexpected source model; nothing written')
    zf[zf.index(own)] = db.ref(*NZ_PROFILE)
    for i, v in enumerate(zf):
        if v == 0xFFFFFFFF and tf[i] != 0xFFFFFFFF and db.block_name(tf[i]) == 'PathSystem/QueryProfiles':
            zf[i] = tf[i]
    for i, (a, c) in enumerate(zip(wf, zf)):
        if a != c:
            plan.append((NZ_MODEL[1], wq + 12 + 4 * i, i, c, db.describe(a), db.describe(c), 'Old Nazgul Talion model'))
    if db.users(db.ref(*PR_MODEL)):
        raise SystemExit(f'{PR_MODEL[1]} is in use; nothing written')
    _, _, xq, xnf = db.record(*PR_MODEL)
    _, _, yq, ynf = db.record(*PR_SRC_MODEL)
    if not (xnf == ynf and db.b[xq + 4:xq + 12] == db.b[yq + 4:yq + 12]):
        raise SystemExit('Pre-Ring Talion: model layouts differ; nothing written')
    xf = struct.unpack_from(f'<{xnf}I', db.b, xq + 12)
    yf = list(struct.unpack_from(f'<{ynf}I', db.b, yq + 12))
    t0 = db.ref('Combat/Tree', 'Player_Character')
    pk = [i for i, v in enumerate(yf) if (v >> 16) == picker_tag]
    if yf.count(t0) != 1 or len(pk) != 1:
        raise SystemExit('Pre-Ring Talion: unexpected source model; nothing written')
    yf[yf.index(t0)] = db.ref(*PR_PROFILE)                   # its own profile (built below)
    yf[pk[0]] = 0xFFFFFFFF                                   # no after-the-ending picker: stays pre-ring
    for i, (a, c) in enumerate(zip(xf, yf)):
        if a != c:
            plan.append((PR_MODEL[1], xq + 12 + 4 * i, i, c, db.describe(a), db.describe(c), 'Pre-Ring Talion model'))
    _, _, aq, anf = db.record(*PR_AUDIO)
    af = struct.unpack_from(f'<{anf}I', db.b, aq + 12)
    dead = [i for i, v in enumerate(af) if db.name(v) == PR_AUDIO_DEAD]
    try:
        db.record('Character/Models', PR_AUDIO_DEAD)
        raise SystemExit(f'{PR_AUDIO_DEAD} is a real model; nothing written')
    except KeyError:
        pass
    if db.name(af[-1]) != 'CharacterModel' or len(dead) != 1 or any(db.name(v) == PR_MODEL[1] for v in af):
        raise SystemExit('Pre-Ring Talion: unexpected Talion model list; nothing written')
    plan.append((PR_AUDIO[1], aq + 12 + 4 * dead[0], dead[0], db.str_off(PR_MODEL[1]), f'"{PR_AUDIO_DEAD}"', f'"{PR_MODEL[1]}"',
                 'Pre-Ring Talion counts as a Talion model (his voice lines)'))
    if RING_REMOVE:
        # ring fix: repurpose an unused remove-item action
        if db.users(db.ref(*RING_ACTION)):
            raise SystemExit(f'{RING_ACTION[1]} is in use; nothing written')
        _, _, rq, rnf = db.record(*RING_ACTION)
        if rnf != RING_ACTION_NF:
            raise SystemExit('ring action: unexpected layout; nothing written')
        fo = rq + 12 + 4 * RING_ACTION_FIELD
        plan.append((RING_ACTION[1], fo, RING_ACTION_FIELD, db.ref(*RING_ITEM), db.describe(struct.unpack_from('<I', db.b, fo)[0]),
                     RING_ITEM[1], 'repurposed: ' + RING_MODE + 's Isildur\'s ring'))
        # new buff layout: PC_IsDarkTalion's with the action list count 0 -> 1
        _, _, dq, dnf = db.record('Combat/Buffs', 'PC_IsDarkTalion')
        dnd, dlay = hdr(dq)
        dold = [desc(dlay + i) for i in range(dnd)]
        act = [i for i, d in enumerate(dold) if d[0] == ACTION_LIST_HASH]
        if len(act) != 1 or dold[act[0]][5] != 0 or dold[act[0]][4] != 0x0A:
            raise SystemExit('ring fix: unexpected buff layout; nothing written')
        apos = dold[act[0]][7]
        new_desc = bytearray()
        for i, d in enumerate(dold):
            raw = bytearray(db.b[T + 15 * (dlay + i):T + 15 * (dlay + i) + 15])
            if i == act[0]:
                raw[11] = 1
            elif d[4] == 0x0A and d[0] > ACTION_LIST_HASH:
                if d[7] < apos:
                    raise SystemExit('ring fix: unexpected field order; nothing written')
                struct.pack_into('<H', raw, 13, d[7] + 1)
            new_desc += raw
    _, _, tbq, tbnf = db.record(*TAG_BUFF)
    dash_jobs = prologue_dash_mute(db, plan, PT_MODEL[1]) + fort_outro_lines(db, plan) + throne_room_replies(db, plan)
    # defend lines: v4.6-4.12 experiments (see PROJECT.md); not shipped -> opt-in only (PSO_DEFEND=1)
    if os.environ.get('PSO_DEFEND'):
        dash_jobs += defend_lines(db, plan)
    grows = [(oq, onf, None, newf, f'{PT_MENU[1]}: 8 -> {N_SLOTS} skins (layout {lay:#x} -> {new_lay:#x}' + (', appended' if menu_desc else '') + ')'),
             (pq, pnf, 'profile', None, f'{PT_PROFILE[1]}: {pnf} -> {cnf} fields (Prologue Talion profile)'),
             (rq, rnf, 'profile2', None, f'{PR_PROFILE[1]}: {rnf} -> {cnf} fields (Pre-Ring Talion profile)'),
             (zq, znf, 'profile3', None, f'{NZ_PROFILE[1]}: {znf} -> {cnf} fields (Old Nazgul Talion profile)')] + dash_jobs
    if RING_REMOVE:
        grows.append((tbq, tbnf, 'tagbuff', None, f'{TAG_BUFF[1]}: + on-apply action ({RING_MODE} Isildur\'s ring), layout -> new #{ndesc:#x}'))
    if RING_MODE == 'give':      # repair: also on the Dark Talion buff every endgame Talion/Serka/Baranor profile applies
        grows.append((dq, dnf, 'tagbuff', None, f'PC_IsDarkTalion: + on-apply action (give Isildur\'s ring), layout -> new #{ndesc:#x}'))
    def apply():
        prof_hdr, prof_f = build_profile()
        prof2_hdr, prof2_f = build_profile_pr()
        prof3_hdr, prof3_f = build_profile_nz()
        jobs = []
        for q, nf0, kind, fl, msg in grows:
            if kind == 'profile':
                h = bytearray(db.b[q:q + 12]); h[4:12] = prof_hdr; fl = prof_f
            elif kind == 'raw':
                h = bytearray(db.b[q:q + 12]); h[4:12] = fl[0]; fl = fl[1]
            elif kind == 'profile2':
                h = bytearray(db.b[q:q + 12]); h[4:12] = prof2_hdr; fl = prof2_f
            elif kind == 'profile3':
                h = bytearray(db.b[q:q + 12]); h[4:12] = prof3_hdr; fl = prof3_f
            elif kind == 'tagbuff':
                h = bytearray(db.b[q:q + 12])
                if int.from_bytes(h[7:10], 'little') != dlay or nf0 != dnf:
                    raise SystemExit('ring fix: tag buff not on the Dark Talion layout')
                struct.pack_into('<H', h, 4, nf0 + 1); h[7:10] = ndesc.to_bytes(3, 'little')
                cur = list(struct.unpack_from(f'<{nf0}I', db.b, q + 12))
                fl = cur[:apos] + [db.ref(*RING_ACTION)] + cur[apos:]
            else:
                h = bytearray(db.b[q:q + 12]); struct.pack_into('<H', h, 4, nf0 + extra); h[7:10] = new_lay.to_bytes(3, 'little')
            jobs.append((q, nf0, bytes(h), fl, msg))
        tot = struct.unpack_from('<I', db.b, HDR_TOTAL_FIELDS)[0]
        added = 0
        for q, nf0, h, fl, msg in sorted(jobs, reverse=True):   # highest offset first keeps the others valid
            db.b = db.b[:q] + h + struct.pack(f'<{len(fl)}I', *fl) + db.b[q + 12 + 4 * nf0:]
            added += len(fl) - nf0
            if msg:
                print('  ' + msg)
        struct.pack_into('<I', db.b, HDR_TOTAL_FIELDS, tot + added)
        print(f'  header field count {tot} -> {tot + added}')
        if menu_desc:        # the 10-slot skin menu layout, appended at the end of the layout table
            # the data after the table starts 4-byte aligned in the original; keep that: pad the pool with NULs
            # (unused bytes after its last string) so that pool + table grow by a multiple of 4
            pad = (-len(menu_desc)) & 3
            psz = struct.unpack_from('<I', db.b, 8)[0]
            db.b = db.b[:0x47 + psz] + b'\0' * pad + db.b[0x47 + psz:]
            struct.pack_into('<I', db.b, 8, psz + pad)
            end = T + pad + 15 * ndesc
            db.b = db.b[:end] + menu_desc + db.b[end:]
            struct.pack_into('<I', db.b, HDR_LAYOUT_COUNT, ndesc + nd)
            print(f'  layout table {ndesc} -> {ndesc + nd} descriptors (+1 skin menu layout; pool padded {pad})')
        if not RING_REMOVE:
            return
        # append the new buff layout at the end of the layout table (before every record, so last)
        end = T + 15 * ndesc
        db.b = db.b[:end] + new_desc + db.b[end:]
        struct.pack_into('<I', db.b, HDR_LAYOUT_COUNT, ndesc + dnd)
        print(f'  layout table {ndesc} -> {ndesc + dnd} descriptors (+1 buff layout)')
    return apply


class GameDB:
    """Minimal GADB v17 reader: walks every block so records can be found by name and refs encoded."""

    def __init__(self, data):
        self.b = bytearray(data)
        magic, ver = struct.unpack_from('<4sI', self.b)
        if magic != b'GADB' or ver != 17:
            raise ValueError(f'not a GADB v17 database ({magic!r} v{ver})')
        self.BASE = 0x47
        self.POOL_END = self.BASE + struct.unpack_from('<I', self.b, 8)[0]
        self._find_blocks()

    def name(self, off):
        a = self.BASE + off
        if not (0 <= a < self.POOL_END):
            return None
        e = self.b.find(b'\0', a)
        s = bytes(self.b[a:e])
        return s.decode('latin1') if s and all(32 <= c < 127 for c in s) else None

    def _walk(self, p):
        b, out = self.b, []
        while p < len(b) - 12:
            w = struct.unpack_from('<6I', b, p)
            n0 = self.name(w[0]) or ''
            if n0 and w[2] == 0x4c and self.name(w[1]) and w[4] in (0, 1):      # struct array
                q = p + 24; ents = []
                for _ in range(w[3]):
                    nf = struct.unpack_from('<H', b, q)[0]; ents.append((q, nf)); q += 8 + 4 * nf
                out.append(('S', n0, ents))
            elif n0.startswith('DEFAULT_RECORD_NAME'):                           # default record
                nf = struct.unpack_from('<H', b, p + 4)[0]; q = p + 12 + 4 * nf
                out.append(('D', n0, [(p, nf)]))
            elif n0 and (self.name(w[2]) or '').endswith('gdb.category06'):     # category
                q = p + 24; ents = []
                for _ in range(w[4]):
                    nf = struct.unpack_from('<H', b, q + 4)[0]; ents.append((q, nf)); q += 12 + 4 * nf
                out.append(('C', n0, ents))
            else:
                return out, p
            p = q
        return out, p

    def _find_blocks(self):
        import re
        b = self.b
        offs = set()
        for m in re.finditer(rb'(?<=\0)(_Structures[\x20-\x7e]+|[\x20-\x7e]+gdb\.category06)\0', b[:self.POOL_END]):
            offs.add(m.start() - self.BASE)
        start = (self.POOL_END + 3) & ~3
        for p in range(start, len(b) - 4, 4):
            v = struct.unpack_from('<I', b, p)[0]
            if v in offs:
                for s in (p, p - 8):
                    blocks, end = self._walk(s)
                    if end >= len(b) - 16:
                        self.blocks = blocks
                        self.cs = [x for x in blocks if x[0] != 'D']
                        return
        raise ValueError('could not walk database blocks')

    def record(self, cat, name):
        hits = []
        for ci, (kind, n, ents) in enumerate(self.cs):
            if kind == 'C' and n == cat:
                for ri, (q, nf) in enumerate(ents):
                    if self.name(struct.unpack_from('<I', self.b, q)[0]) == name:
                        hits.append((ci, ri, q, nf))
        if len(hits) != 1:
            raise KeyError(f'{cat}:{name} found {len(hits)} times')
        return hits[0]

    def str_off(self, s):
        p = self.b.find(b'\0' + s.encode() + b'\0', 0, self.POOL_END)
        if p < 0:
            raise KeyError(f'string {s!r} not in pool')
        return p + 1 - self.BASE

    def users(self, ref):
        import array
        a = array.array('I'); a.frombytes(bytes(self.b[:len(self.b) // 4 * 4]))
        return [i for i, v in enumerate(a) if v == ref]

    def picker_endgame_models(self):
        out = []
        for kind, n, ents in self.cs:
            if kind == 'C' and n == 'Character/Models/ModelPicker':
                for q, nf in ents:
                    v = struct.unpack_from('<I', self.b, q + 12)[0]
                    kind2, n2, ents2 = self.cs[v >> 20]
                    eq, enf = ents2[v & 0xffff]
                    ef = struct.unpack_from(f'<{enf}I', self.b, eq + 8)
                    mk, mn, ments = self.cs[ef[1] >> 20]
                    out.append(self.name(struct.unpack_from('<I', self.b, ments[ef[1] & 0xffff][0])[0]))
        return out

    def cat_tag(self, cat):
        idx = [ci for ci, (k, n, _) in enumerate(self.cs) if n == cat]
        if len(idx) != 1:
            raise KeyError(cat)
        return idx[0] << 4

    def block_name(self, v):
        hi = v >> 16
        if v == 0xffffffff or hi & 0xf or (hi >> 4) >= len(self.cs):
            return None
        return self.cs[hi >> 4][1]

    def describe(self, v):
        if v == 0xffffffff:
            return 'null'
        bn = self.block_name(v)
        if bn and (v & 0xffff) < len(self.cs[v >> 20][2]):
            kind, n, ents = self.cs[v >> 20]
            if kind == 'C':
                return f'{bn}:{self.name(struct.unpack_from("<I", self.b, ents[v & 0xffff][0])[0])}'
            return f'{bn}#{v & 0xffff}'
        s = self.name(v)
        return f'"{s}"' if s else hex(v)

    def ref(self, cat, name):
        ci, ri, _, _ = self.record(cat, name)
        if ri > 0xffff or ci > 0xfff:
            raise ValueError('ref out of range')
        return (ci << 20) | ri          # tag (blockIndex << 4) in the high 16 bits, record index in the low 16


def main():
    if len(sys.argv) != 3:
        print(__doc__); sys.exit(2)
    db = GameDB(open(sys.argv[1], 'rb').read())
    global VERIFY_FIELD_SLACK       # header field count minus the fields the walk finds; every edit must keep it
    VERIFY_FIELD_SLACK = struct.unpack_from('<I', db.b, HDR_TOTAL_FIELDS)[0] - sum(nf for x in db.blocks for _, nf in x[2])

    # sanity check of the reference encoding on a known field (skin model -> combat tree)
    _, _, mq, mnf = db.record('Character/Models', 'PlayerSkin_Celebrimbor_ShadowWar')
    if db.ref(*TREE) not in struct.unpack_from(f'<{mnf}I', db.b, mq + 12):
        raise SystemExit('reference encoding check failed - database layout differs; nothing written')

    buff = db.ref('Combat/Buffs', 'PC_IsDarkTalion')
    for t in OTHER_ENDGAME_TREES:
        _, _, q, nf = db.record('Combat/Tree', t)
        if buff not in struct.unpack_from(f'<{nf}I', db.b, q + 12):
            raise SystemExit(f'{t} does not grant PC_IsDarkTalion itself; editing the story item would affect it. '
                             'nothing written')

    plan = []
    # animation-tag buff: must be unused and empty; it gets PC_IsDarkTalion's record layout (same field
    # count) so that field 8 is the string-typed animation tag, then only that tag is set
    if db.users(db.ref(*TAG_BUFF)):
        raise SystemExit(f'{TAG_BUFF[1]} is in use; nothing written')
    _, _, dq, dnf = db.record('Combat/Buffs', 'PC_IsDarkTalion')
    _, _, tq, tnf = db.record(*TAG_BUFF)
    df = struct.unpack_from(f'<{dnf}I', db.b, dq + 12)
    tf = struct.unpack_from(f'<{tnf}I', db.b, tq + 12)
    dlay, tlay = struct.unpack_from('<I', db.b, dq + 7)[0], struct.unpack_from('<I', db.b, tq + 7)[0]   # 24-bit layout id + 0x08 tag
    NULL = 0xFFFFFFFF
    ok = (dnf == tnf and df[TAG_FIELD] == db.str_off(TAG) and tf[0] in (0x124, 0x100) and tf[1:5] == df[1:5]
          and all(tf[i] == 0x4C for i in (5, 6, 7)) and all(tf[i] == NULL for i in range(TAG_FIELD, tnf - 2))
          and all(df[i] == NULL for i in range(TAG_FIELD + 1, dnf - 2) if i not in (19, 57))
          and db.block_name(tf[-1]) == db.block_name(df[-1]) and db.block_name(tf[-2]) == db.block_name(df[-2]))
    if not ok:
        raise SystemExit(f'unexpected layout of {TAG_BUFF[1]}; nothing written')
    if tlay != dlay:
        plan.append((TAG_BUFF[1], tq + 7, 'layout', dlay, hex(tlay), hex(dlay), 'record layout of PC_IsDarkTalion'))
    if tf[0] != df[0]:
        plan.append((TAG_BUFF[1], tq + 12, 0, df[0], hex(tf[0]), hex(df[0]), 'flags like PC_IsDarkTalion'))
    plan.append((TAG_BUFF[1], tq + 12 + 4 * TAG_FIELD, TAG_FIELD, db.str_off(TAG), '(none)', f'"{TAG}"',
                 'repurposed: carries only the Dark Talion animation tag (Raise Dead animation)'))
    # Prologue Talion: spawn-time Dark Talion mix via the (disabled) "on" hook -> buff test
    _, _, mq, mnf = db.record(*PT_MIX_ON_TEST)
    mf = struct.unpack_from(f'<{mnf}I', db.b, mq + 12)
    if (mnf != 7 or db.name(mf[PT_MIX_ON_FIELD]) != 'DEMO_StormBringer' or db.name(mf[-1]) != 'CharacterHasInventoryItem'
            or mf[0] not in (0, 1)):
        raise SystemExit('unexpected spawn mix test; nothing written')
    _, _, bq_, bnf_ = db.record('AudioHooks/GameConditions', 'CharCombatBuff_PoisonWeapon')
    if db.b[bq_ + 4:bq_ + 12] != db.b[mq + 4:mq + 12]:
        raise SystemExit('buff test layout differs; nothing written')
    if mf[0] != 0:
        plan.append((PT_MIX_ON_TEST[1], mq + 12, 0, 0, hex(mf[0]), '0x0', 'exact match (like the game\'s buff tests)'))
    plan.append((PT_MIX_ON_TEST[1], mq + 12 + 4 * PT_MIX_ON_FIELD, PT_MIX_ON_FIELD, db.str_off(PT_BUFF[1]),
                 '"DEMO_StormBringer"', f'"{PT_BUFF[1]}"', 'Dark Talion mix on at spawn for Prologue Talion'))
    plan.append((PT_MIX_ON_TEST[1], mq + 12 + 4 * (mnf - 1), mnf - 1, db.str_off('CharacterCombatBuff'),
                 '"CharacterHasInventoryItem"', '"CharacterCombatBuff"', 'test the Prologue Talion buff'))
    # Prologue Talion buff: same treatment + the Dark Talion audio-mix keys
    if db.users(db.ref(*PT_BUFF)):
        raise SystemExit(f'{PT_BUFF[1]} is in use; nothing written')
    _, _, pbq, pbnf = db.record(*PT_BUFF)
    pbf = struct.unpack_from(f'<{pbnf}I', db.b, pbq + 12)
    pblay = struct.unpack_from('<I', db.b, pbq + 7)[0]
    if not (pbnf == dnf and pbf[0] in (0x124, 0x100) and pbf[1:5] == df[1:5] and all(pbf[i] == 0x4C for i in (5, 6, 7))
            and all(pbf[i] == NULL for i in range(TAG_FIELD, pbnf - 2))
            and db.block_name(pbf[-1]) == db.block_name(df[-1]) and db.block_name(pbf[-2]) == db.block_name(df[-2])):
        raise SystemExit(f'unexpected layout of {PT_BUFF[1]}; nothing written')
    if pblay != dlay:
        plan.append((PT_BUFF[1], pbq + 7, 'layout', dlay, hex(pblay), hex(dlay), 'record layout of PC_IsDarkTalion'))
    if pbf[0] != df[0]:
        plan.append((PT_BUFF[1], pbq + 12, 0, df[0], hex(pbf[0]), hex(df[0]), 'flags like PC_IsDarkTalion'))
    plan.append((PT_BUFF[1], pbq + 12 + 4 * TAG_FIELD, TAG_FIELD, db.str_off(TAG), '(none)', f'"{TAG}"',
                 'Prologue Talion buff: Raise Dead animation tag'))
    for i in PT_BUFF_MIX_FIELDS:
        plan.append((PT_BUFF[1], pbq + 12 + 4 * i, i, df[i], 'null', db.describe(df[i]),
                     'Prologue Talion buff: Dark Talion audio mix (mutes Celebrimbor\'s wraith grunts)'))
    for target, desc, old, new in EDITS:
        _, _, q, nf = db.record(*target)
        fields = struct.unpack_from(f'<{nf}I', db.b, q + 12)
        ov, nv = db.ref(*old), db.ref(*new)
        idx = [i for i, v in enumerate(fields) if v == ov]
        if len(idx) != 1:
            raise SystemExit(f'expected exactly one {old[1]} in {target[1]}, found {len(idx)}; nothing written')
        plan.append((target[1], q + 12 + 4 * idx[0], idx[0], nv, old[1], new[1], desc))
    # v4.6.2 skills screen: the Elven Rage / Ringwraith menu nodes switch on the predicate Is_Dark_Talion (the endgame
    # story item every skin owns); the DLL flips that predicate's item at runtime by worn skin (ringswap_pso.c). The Raise
    # Dead node used the same predicate and must keep showing for Celebrimbor, so it gets an existing entry that tests
    # the Raise Dead unlock instead.
    UCP = '_StructuresUICommonPredicates'
    ucp_ci = [ci for ci, (k, n, _) in enumerate(db.cs) if n == UCP][0]
    RAISE_NODE = ('Interface/Menu/MenuTreeNode/Skills', 'SkillRow7_Node_Parent_Raise')
    RAISE_OLD, RAISE_NEW = 82, 1068
    _, _, rq, rnf = db.record(*RAISE_NODE)
    rfields = struct.unpack_from(f'<{rnf}I', db.b, rq + 12)
    old_ref, new_ref = (ucp_ci << 20) | RAISE_OLD, (ucp_ci << 20) | RAISE_NEW
    ridx = [i for i, v in enumerate(rfields) if v == old_ref]
    uq, unf = db.cs[ucp_ci][2][RAISE_NEW]
    uf = struct.unpack_from(f'<{unf}I', db.b, uq + 8)
    if (len(ridx) != 1 or unf != 4 or uf[3] != db.ref('Interface/Predicates/Player', 'HasSkill_RaiseDeadUnlock')
            or any(v != 0xFFFFFFFF for v in uf[:3])):
        raise SystemExit('unexpected Raise Dead menu node / predicate entry; nothing written')
    plan.append((RAISE_NODE[1], rq + 12 + 4 * ridx[0], ridx[0], new_ref, f'{UCP}#{RAISE_OLD}', f'{UCP}#{RAISE_NEW}',
                 'Raise Dead skill node: visible with the Raise Dead unlock, not the story item'))
    # mirror the pre-ring Celebrimbor model into the endgame one (appearance bundle, client FX, preloads, ...)
    _, _, qm, nm_ = db.record(*MODEL_MAIN)
    _, _, qs, ns = db.record(*MODEL_SW)
    if nm_ != ns:
        raise SystemExit('Celebrimbor models have different layouts; nothing written')
    fm = struct.unpack_from(f'<{nm_}I', db.b, qm + 12)
    fs = struct.unpack_from(f'<{ns}I', db.b, qs + 12)
    tree_main_ref = db.ref(*TREE_MAIN)
    picker_tag = db.cat_tag('Character/Models/ModelPicker')
    for i, (a, c) in enumerate(zip(fm, fs)):
        if a == c:
            continue
        if a == tree_main_ref or (a >> 16) == picker_tag:     # combat-profile link / picker link
            continue
        plan.append((MODEL_SW[1], qs + 12 + 4 * i, i, a, db.describe(c), db.describe(a),
                     'mirror pre-ring Celebrimbor model'))

    # last profile field: stealth predicates struct, copy from the pre-ring profile
    _, _, qt, nt = db.record(*TREE_MAIN)
    _, _, qq, nq = db.record(*TREE)
    a, c = struct.unpack_from('<I', db.b, qt + 12 + 4 * (nt - 1))[0], struct.unpack_from('<I', db.b, qq + 12 + 4 * (nq - 1))[0]
    if db.block_name(a) != '_StructuresCombatStealthNativePredicates' or db.block_name(c) != db.block_name(a):
        raise SystemExit('unexpected last profile field; nothing written')
    if a != c:
        plan.append((TREE[1], qq + 12 + 4 * (nq - 1), nq - 1, a, db.describe(c), db.describe(a),
                     'stealth predicates from pre-ring profile'))

    # voice lines: repurpose an unused model-list condition, then point both finale conditions at it
    gc_cat = VOICE_NEW_TEST[0]
    gc_ci = [ci for ci, (k, n, _) in enumerate(db.cs) if n == gc_cat][0]
    _, gc_idx, gq, gnf = db.record(*VOICE_NEW_TEST)
    if db.users(db.ref(*VOICE_NEW_TEST)):
        raise SystemExit(f'{VOICE_NEW_TEST[1]} is in use; nothing written')
    gf = struct.unpack_from(f'<{gnf}I', db.b, gq + 12)
    slots = gnf - 6
    if db.name(gf[-1]) != 'CharacterModel' or slots < len(ENDGAME_OTHER_MODELS):
        raise SystemExit('unexpected layout of the repurposed condition; nothing written')
    # endgame models must be exactly those the skin pickers switch to (plus legacy DarkTalion), minus Celebrimbor's
    picked = db.picker_endgame_models()
    want = set(picked) - {'PlayerSkin_Celebrimbor_ShadowWar'}
    if not want <= set(ENDGAME_OTHER_MODELS):
        raise SystemExit(f'unexpected endgame models {sorted(want - set(ENDGAME_OTHER_MODELS))}; nothing written')
    names = ENDGAME_OTHER_MODELS + [ENDGAME_OTHER_MODELS[0]] * (slots - len(ENDGAME_OTHER_MODELS))
    for j, nm_ in enumerate(names):
        plan.append((VOICE_NEW_TEST[1], gq + 12 + 4 * (4 + j), 4 + j, db.str_off(nm_), db.describe(gf[4 + j]),
                     f'"{nm_}"', 'repurposed: other skins\' endgame models'))
    # flag 0 matched the Celebrimbor player too (in-game log); the game's own player-model tests that
    # behave correctly (CharModel_PlayerTalion / _PlayerDarkTalion) use flag 1, so use 1 as well
    if gf[0] not in (0, 1):
        raise SystemExit('unexpected flags on repurposed condition; nothing written')
    if gf[0] != 1:
        plan.append((VOICE_NEW_TEST[1], gq + 12, 0, 1, hex(gf[0]), '0x1', 'match mode like CharModel_PlayerTalion'))
    for c in VOICE_CONDITIONS:
        _, _, cq, cnf = db.record(*c)
        cf = struct.unpack_from(f'<{cnf}I', db.b, cq + 12)
        ov, nv = db.ref(*VOICE_OLD_TEST), db.ref(*VOICE_NEW_TEST)
        idx = [i for i, v in enumerate(cf) if v == ov]
        if len(idx) != 1:
            raise SystemExit(f'{c[1]}: expected one {VOICE_OLD_TEST[1]}; nothing written')
        plan.append((c[1], cq + 12 + 4 * idx[0], idx[0], nv, VOICE_OLD_TEST[1], VOICE_NEW_TEST[1],
                     'finale test -> "wears another skin\'s endgame model"'))

    # Dark Talion audio mix: on player spawn it is switched on when the player HAS the story item and
    # off when not. That mutes Celebrimbor's voice for the Celebrimbor skin (in-game log: on, never off).
    # Use the same "wears another skin's endgame model" test instead.
    for hook_name, old_c, new_c in MIX_HOOKS:
        _, _, hq, hnf = db.record('AudioHooks/Hooks', hook_name)
        hf = struct.unpack_from(f'<{hnf}I', db.b, hq + 12)
        ov, nv = db.ref('AudioHooks/Conditions', old_c), db.ref('AudioHooks/Conditions', new_c)
        idx = [i for i, v in enumerate(hf) if v == ov]
        if len(idx) != 1:
            raise SystemExit(f'{hook_name}: expected one {old_c}; nothing written')
        plan.append((hook_name, hq + 12 + 4 * idx[0], idx[0], nv, old_c, new_c, 'Dark Talion mix follows the endgame-model test'))

    # Raise Dead: drop the buff requirement from the NecroAoE attacks only (not from PC_GC_2_Initiate)
    bv, sv = db.ref(*NECRO_BUFF_PRED), db.ref(*NECRO_SKILL_PRED)
    necro = 0
    for kind, n, ents in db.cs:
        if kind != 'C' or n != 'Combat/Attack':
            continue
        for q, nf in ents:
            an = db.name(struct.unpack_from('<I', db.b, q)[0]) or ''
            if not an.startswith(NECRO_PREFIX):
                continue
            af = struct.unpack_from(f'<{nf}I', db.b, q + 12)
            bi = [i for i, v in enumerate(af) if v == bv]
            if len(bi) != 1 or sv not in af:
                raise SystemExit(f'{an}: unexpected predicates; nothing written')
            plan.append((an, q + 12 + 4 * bi[0], bi[0], sv, NECRO_BUFF_PRED[1], NECRO_SKILL_PRED[1],
                         'Raise Dead no longer needs the Dark Talion buff'))
            necro += 1
    if necro != NECRO_EXPECTED:
        raise SystemExit(f'found {necro} Raise Dead attacks, expected {NECRO_EXPECTED}; nothing written')

    grow_menu = prologue_talion(db, plan)
    command_lines(db, plan)

    for rec, addr, i, nv, on, nn, desc in plan:
        struct.pack_into('<I', db.b, addr, nv)
        print(f'  {rec}[{i}]: {on} -> {nn}   [{desc}]')
    grow_menu()                      # size-changing edit, must be last
    # strings appended to the pool (the icon paths and the new node's name). Each is padded with NULs to a multiple
    # of 4 so that everything after the pool keeps the alignment it has in the original.
    def pool_add(s):
        psize = struct.unpack_from('<I', db.b, 8)[0]
        if db.b[0x47 + psize - 1] != 0:
            raise SystemExit('string pool does not end with a NUL; nothing written')
        raw = s.encode() + b'\0'
        at = db.b.find(b'\0' + raw, 0x47, 0x47 + psize)
        if at >= 0:                                  # already in the pool: reuse it
            return at + 1 - 0x47, 0
        raw += b'\0' * ((-len(raw)) & 3)
        db.b = db.b[:0x47 + psize] + raw + db.b[0x47 + psize:]
        struct.pack_into('<I', db.b, 8, psize + len(raw))
        return psize, len(raw)
    off_icon, g1 = pool_add(PT_ICON_PATH)
    off_icon2, g2 = pool_add(PR_ICON_PATH)
    off_name, g3 = pool_add(PR_NODE_NAME)
    fresh = GameDB(bytes(db.b))                                      # fresh walk: the grows moved records
    _, _, mq_, mnf_ = fresh.record(*PT_MENU_NODE)
    if db.name(struct.unpack_from('<I', db.b, mq_ + 12 + 4 * PT_ICON_FIELD)[0]) != 'interface\\textures\\hud\\skillscrest.tex':
        raise SystemExit('menu entry icon: unexpected value; nothing written')
    struct.pack_into('<I', db.b, mq_ + 12 + 4 * PT_ICON_FIELD, off_icon)
    print(f'  {PT_MENU_NODE[1]}[{PT_ICON_FIELD}]: skillscrest.tex -> {PT_ICON_PATH}   [own icon; pool +{g1} bytes]')
    # the Pre-Ring Talion menu node: a new record, appended to the Skin category (see PR_ comment block)
    skin_ci = fresh.record(*PT_MENU_NODE)[0]
    ents = fresh.cs[skin_ci][2]
    cnt_at = ents[0][0] - 8
    if struct.unpack_from('<I', db.b, cnt_at)[0] != len(ents):
        raise SystemExit('Skin category header: unexpected record count; nothing written')
    skin_names = [fresh.name(struct.unpack_from('<I', db.b, q)[0]) for q, nf in ents]
    if PR_NODE_NAME in skin_names:
        raise SystemExit(f'{PR_NODE_NAME} already exists; nothing written')
    T_ = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'hashtable.bin'), 'rb').read()
    def name_hash(s):
        x = 0
        for c in s.encode():
            v = T_[c]; v = v - 256 if v > 127 else v
            x = (x * 0x397 + v) & 0xffffffff
        return x
    if not all(name_hash(skin_names[i]) < name_hash(skin_names[i + 1]) for i in range(len(skin_names) - 1)) \
            or name_hash(PR_NODE_NAME) <= name_hash(skin_names[-1]):
        raise SystemExit('Skin category is not name-hash sorted or the new name does not sort last; nothing written')
    nq3, nnf3 = fresh.record(*PR_NODE_LIKE)[2:]
    if nnf3 != 13:
        raise SystemExit('Pre-Ring Talion: unexpected menu node layout; nothing written')
    nf3 = list(struct.unpack_from(f'<{nnf3}I', db.b, nq3 + 12))
    mi3 = [i for i, v in enumerate(nf3) if v == fresh.ref(*PT_MODEL)]
    if len(mi3) != 1 or fresh.name(nf3[1]) != PT_ICON_PATH:
        raise SystemExit('Pre-Ring Talion: unexpected Prologue Talion menu node; nothing written')
    nf3[mi3[0]] = fresh.ref(*PR_MODEL)                               # -> Pre-Ring Talion model
    nf3[PT_ICON_FIELD] = off_icon2                                   # -> its own icon
    rec = struct.pack('<I', off_name) + bytes(db.b[nq3 + 4:nq3 + 12]) + struct.pack(f'<{nnf3}I', *nf3)
    ins = ents[-1][0] + 12 + 4 * ents[-1][1]
    db.b = db.b[:ins] + rec + db.b[ins:]
    struct.pack_into('<I', db.b, cnt_at, len(ents) + 1)
    for at_, d_ in ((0x10, 1), (HDR_TOTAL_FIELDS, nnf3)):            # header: named records, total fields
        struct.pack_into('<I', db.b, at_, struct.unpack_from('<I', db.b, at_)[0] + d_)
    print(f'  {PR_NODE_NAME}: new Skin record #{len(ents)} (hash {name_hash(PR_NODE_NAME):#x} sorts last), model {PR_MODEL[1]}, '
          f'icon {PR_ICON_PATH}   [pool +{g2 + g3} bytes]')
    # --- Old Nazgul Talion: the always-on wraith material setup (new Setup record) and its menu node (new Skin record)
    off_zsetup, _ = pool_add(NZ_COMP_NAME)
    off_zicon, _ = pool_add(NZ_ICON_PATH)
    off_znode, _ = pool_add(NZ_NODE_NAME)
    fresh = GameDB(bytes(db.b))
    st_ci = fresh.record(*NZ_COMP_LIKE)[0]
    st_ents = fresh.cs[st_ci][2]
    st_cnt_at = st_ents[0][0] - 8
    if struct.unpack_from('<I', db.b, st_cnt_at)[0] != len(st_ents) or ((st_ci << 20) | len(st_ents)) != NZ_REFS['comp']:
        raise SystemExit('CompanionModel category: unexpected record count/index; nothing written')
    st_names = [fresh.name(struct.unpack_from('<I', db.b, q)[0]) for q, nf in st_ents]
    if NZ_COMP_NAME in st_names:
        raise SystemExit(f'{NZ_COMP_NAME} already exists; nothing written')
    if not all(name_hash(st_names[i]) < name_hash(st_names[i + 1]) for i in range(len(st_names) - 1)) \
            or name_hash(NZ_COMP_NAME) <= name_hash(st_names[-1]):
        raise SystemExit('CompanionModel category is not name-hash sorted or the new name does not sort last; nothing written')
    sq4, snf4 = fresh.record(*NZ_COMP_LIKE)[2:]
    sf4 = list(struct.unpack_from(f'<{snf4}I', db.b, sq4 + 12))
    if fresh.describe(sf4[1]) != 'Model/SimpleModel:DarkTalionWraith' or fresh.describe(sf4[3]) != 'Combat/FX/MaterialController/States:DarkTalion':
        raise SystemExit('DarkTalionWraith companion: unexpected fields; nothing written')
    sf4[1] = fresh.ref(*NZ_COMP_MODEL)                       # Talion's own (ranger armour) wraith, in Dark Talion's green state
    srec = struct.pack('<I', off_zsetup) + bytes(db.b[sq4 + 4:sq4 + 12]) + struct.pack(f'<{snf4}I', *sf4)
    sins = st_ents[-1][0] + 12 + 4 * st_ents[-1][1]
    db.b = db.b[:sins] + srec + db.b[sins:]
    struct.pack_into('<I', db.b, st_cnt_at, len(st_ents) + 1)
    for at_, d_ in ((0x10, 1), (HDR_TOTAL_FIELDS, snf4)):
        struct.pack_into('<I', db.b, at_, struct.unpack_from('<I', db.b, at_)[0] + d_)
    print(f'  {NZ_COMP_NAME}: new CompanionModel record #{len(st_ents)} (Talion wraith model, Dark Talion colour state)')
    fresh = GameDB(bytes(db.b))
    skin_ci = fresh.record(*PT_MENU_NODE)[0]
    ents = fresh.cs[skin_ci][2]
    cnt_at = ents[0][0] - 8
    skin_names = [fresh.name(struct.unpack_from('<I', db.b, q)[0]) for q, nf in ents]
    if NZ_NODE_NAME in skin_names or len(skin_names) != 10 or name_hash(NZ_NODE_NAME) <= name_hash(skin_names[-1]):
        raise SystemExit('Old Nazgul node: unexpected Skin category or name does not sort last; nothing written')
    nq5, nnf5 = fresh.record(*PR_NODE_LIKE)[2:]
    nf5 = list(struct.unpack_from(f'<{nnf5}I', db.b, nq5 + 12))
    mi5 = [i for i, v in enumerate(nf5) if v == fresh.ref(*PT_MODEL)]
    if len(mi5) != 1:
        raise SystemExit('Old Nazgul node: unexpected Prologue Talion menu node; nothing written')
    nf5[mi5[0]] = fresh.ref(*NZ_MODEL)
    nf5[PT_ICON_FIELD] = off_zicon
    rec5 = struct.pack('<I', off_znode) + bytes(db.b[nq5 + 4:nq5 + 12]) + struct.pack(f'<{nnf5}I', *nf5)
    ins5 = ents[-1][0] + 12 + 4 * ents[-1][1]
    db.b = db.b[:ins5] + rec5 + db.b[ins5:]
    struct.pack_into('<I', db.b, cnt_at, len(ents) + 1)
    for at_, d_ in ((0x10, 1), (HDR_TOTAL_FIELDS, nnf5)):
        struct.pack_into('<I', db.b, at_, struct.unpack_from('<I', db.b, at_)[0] + d_)
    print(f'  {NZ_NODE_NAME}: new Skin record #{len(ents)}, model {NZ_MODEL[1]}, icon {NZ_ICON_PATH}')
    # own descriptions for the two new skins
    offs = {n: pool_add(k)[0] for n, k in SKIN_DESC_KEYS.items()}
    fresh = GameDB(bytes(db.b))
    for n, k in SKIN_DESC_KEYS.items():
        _, _, sq_, snf_ = fresh.record('Interface/Menu/MenuTreeNode/Skin', n)
        at = sq_ + 12 + 4 * SKIN_DESC_FIELD
        if fresh.name(struct.unpack_from('<I', db.b, at)[0]) != 'UI_MainMenu_Skin1_Desc':
            raise SystemExit(f'{n}: unexpected description key; nothing written')
        struct.pack_into('<I', db.b, at, offs[n])
        print(f'  {n}[{SKIN_DESC_FIELD}]: UI_MainMenu_Skin1_Desc -> {k}   [own description]')
    # skin row spacing: a new (55, 0) constant at the end of the pool for this tree only
    psize = struct.unpack_from('<I', db.b, 8)[0]
    vec = struct.pack('<2f', *SKIN_ROW_STEP)
    db.b = db.b[:0x47 + psize] + vec + db.b[0x47 + psize:]
    struct.pack_into('<I', db.b, 8, psize + len(vec))
    fresh = GameDB(bytes(db.b))
    _, _, tq_, tnf_ = fresh.record(*PT_MENU)
    for i in SKIN_ROW_STEP_FIELDS:
        cur = struct.unpack_from('<I', db.b, tq_ + 12 + 4 * i)[0]
        if struct.unpack_from('<2f', db.b, 0x47 + cur) != SKIN_ROW_STEP_OLD:
            raise SystemExit('skin row: unexpected step value; nothing written')
        struct.pack_into('<I', db.b, tq_ + 12 + 4 * i, psize)
    print(f'  {PT_MENU[1]}[{SKIN_ROW_STEP_FIELDS}]: node step {SKIN_ROW_STEP_OLD} -> {SKIN_ROW_STEP} (10 icons inside the frame)   [pool +8 bytes]')
    verify(bytes(db.b))
    open(sys.argv[2], 'wb').write(db.b)
    print(f'patched {len(plan)} fields + 2 grown profiles + 1 inserted record -> {sys.argv[2]}')


def verify(data):
    """Re-reads the finished database and checks the invariants the edits rely on."""
    v = GameDB(data)
    b = v.b
    hw = struct.unpack_from('<12I', b, 0)
    C = [x for x in v.blocks if x[0] == 'C']; S = [x for x in v.blocks if x[0] == 'S']; D = [x for x in v.blocks if x[0] == 'D']
    if hw[3] != len(C) + len(S) or hw[4] != sum(len(x[2]) for x in C) + len(D) or hw[5] != sum(len(x[2]) for x in S):
        raise SystemExit('verify: header block/record counts do not match the data')
    fields = sum(nf for x in C + S + D for _, nf in x[2])
    if hw[6] - fields != VERIFY_FIELD_SLACK:
        raise SystemExit(f'verify: header field count off by {hw[6] - fields - VERIFY_FIELD_SLACK}')
    skin = [x for x in v.cs if x[1] == 'Interface/Menu/MenuTreeNode/Skin'][0]
    hs = [struct.unpack_from('<I', b, q)[0] for q, _ in skin[2]]
    nm = [v.name(o) for o in hs]
    if None in nm or len(nm) != 11:
        raise SystemExit('verify: Skin category should hold 11 named records')
    _, _, oq, onf = v.record(*PT_MENU)
    of = struct.unpack_from(f'<{onf}I', b, oq + 12)
    refs = [x for x in of if v.block_name(x) == 'Interface/Menu/MenuTreeNode/Skin']
    if len(refs) != N_SLOTS or len(set(refs)) != N_SLOTS or onf != 22 + N_SLOTS - 8:
        raise SystemExit('verify: skin menu does not list 10 distinct Skin nodes')
    ndesc = struct.unpack_from('<I', b, 0x1C)[0]
    T = v.POOL_END
    if (T + 15 * ndesc) % 4:
        raise SystemExit('verify: data after the layout table lost its 4-byte alignment')
    print(f'verify ok: {len(C)} categories, {len(S)} struct arrays, {hw[4]} named records, {ndesc} layouts, '
          f'skin menu {len(refs)} slots, Skin records {nm}')


if __name__ == '__main__':
    main()
