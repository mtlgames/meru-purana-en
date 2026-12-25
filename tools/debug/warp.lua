-- Debug warp for Meru Purana (PS1, SLPS-00359): from a cold boot, wait for a safe screen,
-- write one scene's RAM / inputs and trigger the load. Runs at full speed without --debugger.
--   emu.py ROM --out work/qa/warp --script tools/debug/warp.lua --var "SCENE='pause_menu'" --frames 2400 --sheet
--   options, each --var NAME=1: GOD (keep player alive in battle), NOENC (quiet), FAST (all items & library unlocked)
--   scene_states.py regen passes SCENE_FLAG / SCENE_VAL (single RAM byte proving the scene is reached):
--   logs "SCENE_OK <scene>" / "SCENE_FAIL <scene>" whenever that check flips.

local mem = PCSX.getMemPtr()
local function peek(a) return mem[a % 0x200000] end
local function poke(a, v) mem[a % 0x200000] = v % 256 end
local function r16(a) local o = a % 0x200000; return mem[o] + mem[o+1]*256 end
local function r32(a) local o = a % 0x200000; return mem[o] + mem[o+1]*256 + mem[o+2]*65536 + mem[o+3]*16777216 end
local function w16(a, v) local o = a % 0x200000; v = v % 65536; mem[o] = v % 256; mem[o+1] = math.floor(v / 256) end
local function w32(a, v)
  local o = a % 0x200000
  mem[o] = v % 256
  mem[o+1] = math.floor(v / 256) % 256
  mem[o+2] = math.floor(v / 65536) % 256
  mem[o+3] = math.floor(v / 16777216) % 256
end

-- Key verified RAM addresses (SLPS_003.59):
--   0x80127D20 (u32): global game flags (bit0=opening seen, bit1=map init, bit2/4/5=story flags, bit7=loaded)
--   0x80127D22 (s16): mode (0=No Scenario, 1=Normal Scenario, 2=Ura Scenario)
--   0x80127D24 (s16): scenario index (0..5 Normal, 6..11 Ura)
--   0x80127D2C (s16): scenario script PC (0x80090620)
--   0x80127D3A (s16): active grama count
--   0x80127D4C (s16[8]): active grama IDs (-1 = empty)
--   0x8013D7C4 (u8[527]): Event Library unlock flags (0=locked, 1=hint, 2=seen)
--   0x8014DDF0 (52 B * 26): Grama/clan records (+2..+6 = 5 member char IDs, +0x22 = u32 treasure mask)
--   0x801FEC88 (T): Title Menu struct (T+0x02=state 0..6, T+0x88=mode, T+0x8A=players, T+0x8C..92=gramas,
--                   T+0x94..9A=colors, T+0x9C..A2=controllers, T+0xA4=scenario 0..11, T+0xAA=exit flag)
--   0x801FF888 (ST): Main gameplay loop state (0..9; 4=map turn); 0x801FF88A=map substate
--   0x801D2082: Pause Menu (0x800F4774) substate (2=main, 4=member, 6/7=item, 14=library, ...)
--   0x801FFF50: return address 0x80062988 while Title Menu (0x800D3238) is active

local T = 0x801FEC88
local ST = 0x801FF888

local function title_ready()
  return r32(0x801FFF50) == 0x80062988 and r16(T + 0x02) == 0 and L.frame > 1600
end

local function map_ready()
  return (r32(0x80127D20) % 4) >= 2 and r16(ST) == 4 and L.frame > 2020
end

local function find_battle()
  for a = 0x80170000, 0x801FF000, 4 do
    if r32(a) == 0x800A7EA0 then
      local sp = (a + 4) - 0x55D50
      return sp, sp + 0x50000 - 0x5A2
    end
  end
  return nil, nil
end

local function exit_title(mode, scenario)
  w16(T + 0x88, mode)      -- 1=Scenario, 2=No Scenario
  w16(T + 0x8A, 0)         -- 1 player
  w16(T + 0x8C, 0)         -- Grama 0 (Aditi)
  w16(T + 0x8E, 0xFFFF)
  w16(T + 0x90, 0xFFFF)
  w16(T + 0x92, 0xFFFF)
  w16(T + 0x94, 0); w16(T + 0x96, 0); w16(T + 0x98, 0); w16(T + 0x9A, 0)
  w16(T + 0x9C, 1); w16(T + 0x9E, 0); w16(T + 0xA0, 0); w16(T + 0xA2, 0)
  if scenario ~= nil then w16(T + 0xA4, scenario) end
  w16(T + 0xAA, 1)         -- exit title menu immediately
  L.press("circle", 6)
end

local function queue_map_attack()
  L.press("right", 6); L.press("-", 30)
  L.press("circle", 6); L.press("-", 60) -- Attack -> 相手は？
  L.press("circle", 6); L.press("-", 60) -- Pick target
  L.press("circle", 6); L.press("-", 60) -- Enter 誰がでますか？
  L.press("circle", 6); L.press("-", 30) -- Select Aditi
  L.press("down", 6); L.press("-", 20)
  L.press("down", 6); L.press("-", 20)
  L.press("down", 6); L.press("-", 20)
  L.press("circle", 6); L.press("-", 60) -- 決定
  L.press("circle", 6); L.press("-", 60)
  L.press("circle", 6)
end

-- PROJECT 2: Scene definitions. Each entry is a table:
--   early = true: triggers before Title Menu (once EXE is loaded: peek(0x80127D21) == 0xFF)
--   start(st): called once when safe state is reached
--   tick(st, n): optional per-frame follow-up (e.g. set script PC, press submenu buttons, force battle end)
local SCENES = {
  -- Boot & Title flow
  boot_logo = { early = true, start = function() end },
  disc_loading = { early = true, start = function() end },
  title_mode = { start = function() end },
  title_players = {
    start = function()
      w16(T + 0x88, 1)
      L.press("circle", 6)
    end,
  },
  title_party = {
    start = function()
      w16(T + 0x88, 1)
      L.press("circle", 6); L.press("-", 45) -- -> Players (1P)
      L.press("circle", 6)                   -- -> Party / Character Bio!
    end,
  },
  title_controller = {
    start = function()
      w16(T + 0x88, 1)
      L.press("circle", 6); L.press("-", 45) -- -> Players (1P)
      L.press("circle", 6); L.press("-", 45) -- -> Party (Aditi)
      L.press("circle", 6)                   -- -> Controller!
    end,
  },
  title_scenario = {
    start = function()
      -- Built-in L1+L2+R1+R2 cheat on Final Confirm unlocks Scenario Select (State 6: Scenarios 1..6 + Ura)!
      w16(T + 0x88, 1)
      L.press("circle", 6); L.press("-", 45) -- -> Players (1P)
      L.press("circle", 6); L.press("-", 45) -- -> Party (Aditi)
      L.press("circle", 6); L.press("-", 45) -- -> Controller
      L.press("circle", 6); L.press("-", 45) -- -> Final Confirm
      L.press("l1+l2+r1+r2+circle", 8)       -- -> Scenario Select (State 6)!
    end,
  },
  title_confirm = {
    start = function()
      w16(T + 0x88, 1)
      L.press("circle", 6); L.press("-", 45) -- -> Players
      L.press("circle", 6); L.press("-", 45) -- -> Party
      L.press("circle", 6); L.press("-", 45) -- -> Controller
      L.press("circle", 6)                   -- -> Final Confirm!
    end,
  },

  -- Opening movie & Opening credits (OPE0..7 + OPE8.TIM)
  opening_logo = {
    start = function() exit_title(1, 1) end,
    tick = function(st)
      if not st.done and (r32(0x80127D20) % 2) == 1 then
        w32(0x80127D20, r32(0x80127D20) - 1) -- clear bit 0 so main() plays 0x800A09CC!
        st.done = true
      end
    end,
  },
  opening_credits = {
    start = function() exit_title(1, 1) end,
    tick = function(st)
      if not st.done and (r32(0x80127D20) % 2) == 1 then
        w32(0x80127D20, r32(0x80127D20) - 1)
        st.done = true
      end
    end,
  },

  -- All Scenarios (Prologue, Scenarios 1..6, Ura 1 & 6, No Scenario)
  scenario_1_prologue = {
    start = function() exit_title(1, 0) end, -- T+0xA4==0 plays 0x800D56B0 Aditi winter prologue!
  },
  scenario_1_card = {
    start = function() exit_title(1, 1) end,
    tick = function(st)
      if not st.done and r16(0x80127D24) == 1 then
        w16(0x80127D24, 0) -- switch to Scenario 0 (Chapter 1 card + spring season intro!)
        st.done = true
      end
    end,
  },
  scenario_2 = { start = function() exit_title(1, 1) end },
  scenario_3 = { start = function() exit_title(1, 2) end },
  scenario_4 = { start = function() exit_title(1, 3) end },
  scenario_5 = { start = function() exit_title(1, 4) end },
  scenario_6 = { start = function() exit_title(1, 5) end },
  ura_1      = { start = function() exit_title(1, 6) end },
  ura_6      = { start = function() exit_title(1, 11) end },
  no_scenario_map = { start = function() exit_title(2) end },

  -- Map actions & Pause submenus (all entered cleanly from No Scenario map)
  map_search = {
    start = function() exit_title(2) end,
    tick = function(st)
      if not st.done and map_ready() then
        L.press("triangle", 6)
        st.done = true
      end
    end,
  },
  action_attack = {
    start = function() exit_title(2) end,
    tick = function(st)
      if not st.done and map_ready() then
        L.press("right", 6); L.press("-", 30)
        L.press("circle", 6); L.press("-", 60) -- 相手は？
        L.press("circle", 6); L.press("-", 60) -- Target
        L.press("circle", 6)                   -- 誰がでますか？ + 戦力比 + スコア!
        st.done = true
      end
    end,
  },
  pause_menu = {
    start = function() exit_title(2) end,
    tick = function(st)
      if not st.done and map_ready() then
        L.press("cross", 6)
        st.done = true
      end
    end,
  },
  member_list = {
    start = function() exit_title(2) end,
    tick = function(st)
      if not st.done and map_ready() then
        L.press("cross", 6); L.press("-", 60)
        L.press("down", 6); L.press("-", 20)
        L.press("circle", 6)
        st.done = true
      end
    end,
  },
  item_menu = {
    start = function() exit_title(2) end,
    tick = function(st)
      if not st.done and map_ready() then
        w16(0x8014DE12, 0xFFFF) -- unlock all 16+ treasures for Clan 0 so descriptions display
        L.press("cross", 6); L.press("-", 60)
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("circle", 6)
        st.done = true
      end
    end,
  },
  options_menu = {
    start = function() exit_title(2) end,
    tick = function(st)
      if not st.done and map_ready() then
        L.press("cross", 6); L.press("-", 60)
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("circle", 6)
        st.done = true
      end
    end,
  },
  manual_screen = {
    start = function() exit_title(2) end,
    tick = function(st)
      if not st.done and map_ready() then
        L.press("cross", 6); L.press("-", 60)
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("circle", 6); L.press("-", 60) -- Other
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("circle", 6); L.press("-", 80) -- Manual
        L.press("circle", 6); L.press("-", 60) -- Rule tab
        L.press("circle", 6)                   -- Open first entry!
        st.done = true
      end
    end,
  },
  event_library = {
    start = function() exit_title(2) end,
    tick = function(st)
      if not st.done and map_ready() then
        for i = 0, 526 do poke(0x8013D7C4 + i, 2) end -- unlock all 527 books!
        L.press("cross", 6); L.press("-", 60)
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("circle", 6); L.press("-", 60) -- Other
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("circle", 6)                   -- Library (Event 0 description displayed!)
        st.done = true
      end
    end,
  },
  save_load_menu = {
    start = function() exit_title(2) end,
    tick = function(st)
      if not st.done and map_ready() then
        L.press("cross", 6); L.press("-", 60)
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("circle", 6)                   -- Memory (Save/Load)!
        st.done = true
      end
    end,
  },
  -- Helper (not in scenes.tsv): saves a real game-written base memory card to OUT/memcard1.mcd
  save_fixture = {
    start = function() exit_title(2) end,
    tick = function(st)
      if not st.done and map_ready() then
        L.press("cross", 6); L.press("-", 60)
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("circle", 6); L.press("-", 80)  -- Memory
        L.press("circle", 6); L.press("-", 120) -- Save
        L.press("circle", 6); L.press("-", 120) -- Slot 0
        L.press("circle", 6); L.press("-", 120) -- Confirm
        L.press("circle", 6)
        st.done = true
      end
    end,
  },

  -- Battles & Battle Results
  battle_cmd = {
    start = function() exit_title(1, 1) end,
    tick = function(st)
      if not st.done and r16(0x80127D24) == 1 and r16(0x80127D2C) == 0 then
        w16(0x80127D2C, 25) -- Scenario 1 PC 25: scripted battle (Saumiya vs Ruruja)
        st.done = true
      end
    end,
  },
  battle_boss = {
    start = function() exit_title(1, 6) end,
    tick = function(st)
      if not st.done and r16(0x80127D24) == 6 and r16(0x80127D2C) == 0 then
        w16(0x80127D2C, 11) -- Ura Scenario 1 PC 11: boss battle (op19)
        st.done = true
      end
    end,
  },
  battle_results = {
    start = function() exit_title(2) end,
    tick = function(st, n)
      if not st.s and map_ready() then
        queue_map_attack()
        st.s = 1
      elseif st.s == 1 and n > 2350 then
        local sp, bst_a = find_battle()
        if sp and r16(bst_a) == 2 then
          L.press("down", 6); L.press("-", 20); L.press("circle", 6)
          st.s = 2
        end
      elseif st.s == 2 then
        local sp, bst_a = find_battle()
        if sp then
          local bst = r16(bst_a)
          if bst == 2 then return end -- wait for battle command ring (ATTACK/OK) to close cleanly!
          if bst ~= 17 and bst ~= 18 and bst ~= 19 then
            w16(sp + 0x4FDB4, 2) -- Team 1 leader KO -> Player victory!
            w16(bst_a, 12)       -- Victory calculation -> Results (bst=17)!
          else
            st.s = 3
          end
        end
      end
    end,
  },

  -- Pair event, Conquest Victory (EV4.TIM), Game Over (OVER.TIM), Endings & Credits (ED00..12.TIM)
  pair_event = {
    start = function() exit_title(2) end,
    tick = function(st)
      if not st.done and map_ready() then
        w32(0x80127D20, r32(0x80127D20) + 4)
        for i = 1, 7 do
          local g = r16(0x80127D4C + i*2)
          if g < 26 then poke(0x8014DDF0 + g*52 + 2, 0x5B) end
        end
        queue_map_attack()
        st.done = true
      end
    end,
  },
  conquest_victory = {
    start = function() exit_title(2) end,
    tick = function(st)
      if not st.done and map_ready() then
        for i = 1, 7 do w16(0x80127D4C + i*2, 0xFFFF) end
        w16(0x80127D3A, 1)
        for c = 1, 25 do
          local base = 0x8014DDF0 + c * 52
          poke(base + 0, 0xFF)
          for k = 2, 6 do poke(base + k, 0xFF) end
        end
        w16(0x80127E40, 26)
        L.press("cross", 6); L.press("-", 60)
        L.press("circle", 6); L.press("-", 40)
        L.press("circle", 6) -- End Turn -> 0x8008FCE8 -> EV4.TIM (征服！)
        st.done = true
      end
    end,
  },
  game_over = {
    start = function() exit_title(2) end,
    tick = function(st, n)
      if not st.s and map_ready() then
        queue_map_attack()
        st.s = 1
      elseif st.s == 1 and n > 2350 then
        local sp, bst_a = find_battle()
        if sp and r16(bst_a) == 2 then
          L.press("down", 6); L.press("-", 20); L.press("circle", 6)
          st.s = 2
        end
      elseif st.s == 2 then
        local sp, bst_a = find_battle()
        if sp then
          local bst = r16(bst_a)
          if bst ~= 17 and bst ~= 18 and bst ~= 19 and bst ~= 21 then
            w16(sp + 0x4FD14, 2) -- Team 0 KO -> Player defeat!
            for k = 2, 6 do poke(0x8014DDF0 + k, 0xFF) end -- 0 members left!
            w16(bst_a, 12)
          else
            w16(bst_a, 21) -- Exit battle -> Game Over (OVER.TIM)!
            st.s = 3
          end
        end
      end
    end,
  },
  ending_art = {
    start = function() exit_title(1, 5) end,
    tick = function(st)
      if not st.done and r16(0x80127D24) == 5 and r16(0x80127D2C) == 0 then
        w16(0x80127D2C, 33) -- Scenario 5 PC 33: op 37 (Ending & Credits!)
        st.done = true
      end
    end,
  },
  ending_credits = {
    start = function() exit_title(1, 5) end,
    tick = function(st)
      if not st.done and r16(0x80127D24) == 5 and r16(0x80127D2C) == 0 then
        w16(0x80127D2C, 33)
        st.done = true
      end
    end,
  },

  -- Additional UI / box-gate proof scenes (Phase 7: all 34 System C UV label groups)
  sub_options_toggles = {
    start = function() exit_title(2) end,
    tick = function(st)
      if not st.done and map_ready() then
        L.press("cross", 6); L.press("-", 60)
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("circle", 6); L.press("-", 60) -- Other
        L.press("circle", 6)                   -- Cursor Speed / Battle Scene toggles
        st.done = true
      end
    end,
  },
  sub_manual_tabs = {
    start = function() exit_title(2) end,
    tick = function(st)
      if not st.done and map_ready() then
        L.press("cross", 6); L.press("-", 60)
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("circle", 6); L.press("-", 60) -- Other
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("circle", 6)                   -- Manual category tabs
        st.done = true
      end
    end,
  },
  sub_manual_items = {
    start = function() exit_title(2) end,
    tick = function(st)
      if not st.done and map_ready() then
        L.press("cross", 6); L.press("-", 60)
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("circle", 6); L.press("-", 60) -- Other
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("down", 6); L.press("-", 20)
        L.press("circle", 6); L.press("-", 80) -- Manual
        L.press("circle", 6)                   -- Rule topic list
        st.done = true
      end
    end,
  },
  member_action = {
    start = function() exit_title(2) end,
    tick = function(st)
      if not st.done and map_ready() then
        poke(0x8014DDF0 + 0x1B, 5)             -- add prisoner Pururavas so Recruit/Dismiss opens
        L.press("cross", 6); L.press("-", 60)
        L.press("down", 6); L.press("-", 20)
        L.press("circle", 6); L.press("-", 60) -- Members
        L.press("down", 6); L.press("-", 15)
        L.press("down", 6); L.press("-", 15)
        L.press("down", 6); L.press("-", 15)
        L.press("circle", 6)                   -- Select prisoner -> Recruit / Dismiss menu (uv_member_5)
        st.done = true
      end
    end,
  },
  trade_item = {
    start = function() exit_title(2) end,
    tick = function(st, n)
      if not st.s and map_ready() then
        L.press("right", 6); L.press("-", 20)
        L.press("right", 6); L.press("-", 20)
        L.press("circle", 6); L.press("-", 60) -- Target?
        L.press("circle", 6)                   -- Open Diplomacy/Trade window
        st.s = 1
      elseif st.s == 1 and n >= 2300 then
        local s1 = 0x801FB170
        if r16(s1 + 0x47FC) ~= 0 then
          w16(s1 + 0x47FC + 8, 1)              -- mode 1 = Treasure Trade (draws uv_item_8 via 0x800A24FC)
          w16(s1 + 0x47FC + 12, 0)             -- item 0 = Flame Gem Ring
          w16(s1 + 0x47FC + 2, 1)              -- rebuild sprites
        end
      end
    end,
  },
  target_select = {
    start = function() exit_title(2) end,
    tick = function(st)
      if not st.done and map_ready() then
        L.press("right", 6); L.press("-", 20)
        L.press("right", 6); L.press("-", 20)
        L.press("circle", 6)                   -- Target? (uv_label_4)
        st.done = true
      end
    end,
  },
  diplomacy_trade = {
    start = function() exit_title(2) end,
    tick = function(st)
      if not st.done and map_ready() then
        L.press("right", 6); L.press("-", 20)
        L.press("right", 6); L.press("-", 20)
        L.press("circle", 6); L.press("-", 60) -- Target?
        L.press("circle", 6)                   -- Want / Value / Herd / Join forces
        st.done = true
      end
    end,
  },
  scheme_select = {
    start = function() exit_title(2) end,
    tick = function(st)
      if not st.done and map_ready() then
        L.press("right", 6); L.press("-", 20)
        L.press("right", 6); L.press("-", 20)
        L.press("right", 6); L.press("-", 20)
        L.press("circle", 6); L.press("-", 60) -- Target?
        L.press("circle", 6)                   -- Strategies: (uv_label_7)
        st.done = true
      end
    end,
  },
  gramani_select = {
    start = function() exit_title(2) end,
    tick = function(st, n)
      if not st.s and map_ready() then
        queue_map_attack()
        st.s = 1
      elseif st.s == 1 and n > 2350 then
        local sp, bst_a = find_battle()
        if sp and r16(bst_a) == 2 then
          L.press("down", 6); L.press("-", 20); L.press("circle", 6)
          st.s = 2
        end
      elseif st.s == 2 then
        local sp, bst_a = find_battle()
        if sp then
          local bst = r16(bst_a)
          if bst ~= 17 and bst ~= 18 and bst ~= 19 and bst ~= 21 then
            w16(sp + 0x4FD14, 2)               -- Team 0 KO -> defeat
            poke(0x8014DDF2, 0xFF)             -- Leader lost, Pauli & Gald remain -> Choose your new Gramani!
            w16(bst_a, 12)
          else
            w16(bst_a, 21)
            st.s = 3
          end
        end
      end
    end,
  },
  turn_log = {
    start = function() exit_title(2) end,
    tick = function(st, n)
      if not st.s and map_ready() and n >= 2160 then
        for i = 2, 7 do w16(0x80127D4C + i*2, 0xFFFF) end
        w16(0x80127D3A, 2)
        L.press("cross", 6); L.press("-", 40)
        L.press("circle", 6); L.press("-", 40)
        L.press("circle", 6)                   -- End Turn -> replacement Grama "appeared!" (uv_turnlog_8)
        st.s = 1
      elseif st.s == 1 and n >= 2300 then
        if r16(0x801FB170 + 0x47A4) ~= 0 then
          st.hit = (st.hit or 0) + 1
          if st.hit == 42 then UV_LOG_NOW = true end
          if st.hit >= 45 then L.stop() end
        else
          st.hit = 0
        end
      end
    end,
  },
  event_log = {
    start = function() exit_title(2) end,
    tick = function(st)
      if not st.done and map_ready() then
        L.press("cross", 6); L.press("-", 40)
        L.press("circle", 6); L.press("-", 40)
        L.press("circle", 6)                   -- End Turn -> CPU turn event log (uv_eventlog_8)
        st.done = true
      end
    end,
  },
  turn_arrival = {
    start = function() exit_title(2) end,
    tick = function(st)
      if not st.done and map_ready() then
        for i = 2, 7 do w16(0x80127D3C + i*2, 1) end -- Kagriva (1) stays CPU and attacks a Pad-1 Grama!
        L.press("cross", 6); L.press("-", 75)
        L.press("circle", 6); L.press("-", 60)
        L.press("circle", 6)
        st.done = true
      end
    end,
  },
  trade_confirm = {
    start = function() exit_title(2) end,
    tick = function(st)
      if map_ready() then
        local s1 = 0x801FB170
        w16(s1 + 0x39C0, 0); w16(s1 + 0x39C2, 0)
        if not st.done then
          w16(s1 + 0x4860, 1); w16(s1 + 0x4862, 1)
          w16(s1 + 0x4864, 0x0C); w16(s1 + 0x4866, 0x30)
          w16(s1 + 0x4868, 0); w16(s1 + 0x486A, 0); w16(s1 + 0x486C, 0); w16(s1 + 0x486E, 0)
          st.done = true
        end
      end
    end,
  },
  search_encounter = {
    start = function() exit_title(2) end,
    tick = function(st)
      if map_ready() then
        local s1 = 0x801FB170
        w16(s1 + 0x39C0, 0); w16(s1 + 0x39C2, 0)
        if not st.done then
          w16(s1 + 0x4B46, 1); w16(s1 + 0x4B48, 1)
          w16(s1 + 0x4B4A, 0x0C); w16(s1 + 0x4B4C, 0x30)
          w16(s1 + 0x4B4E, 0); w16(s1 + 0x4B50, 0); w16(s1 + 0x4B52, 0)
          st.done = true
        end
      end
    end,
  },
  cattle_result = {
    start = function() exit_title(2) end,
    tick = function(st)
      if map_ready() then
        local s1 = 0x801FB170
        w16(s1 + 0x39C0, 0); w16(s1 + 0x39C2, 0)
        if not st.done then
          w16(s1 + 0x48BE, 1); w16(s1 + 0x48C0, 1)
          w16(s1 + 0x48C2, 0x6C); w16(s1 + 0x48C4, 0x28)
          w16(s1 + 0x48C6, 0); w16(s1 + 0x48C8, 15); w16(s1 + 0x48CA, 0)
          st.done = true
        end
      end
    end,
  },
  fame_up = {
    start = function() exit_title(2) end,
    tick = function(st)
      if map_ready() then
        local s1 = 0x801FB170
        w16(s1 + 0x39C0, 0); w16(s1 + 0x39C2, 0)
        if not st.done then
          w16(s1 + 0x48FC, 1); w16(s1 + 0x48FE, 1)
          w16(s1 + 0x4900, 0x6C); w16(s1 + 0x4902, 0x28); w16(s1 + 0x4904, 0)
          st.done = true
        end
      end
    end,
  },
  next_challenge = {
    start = function() exit_title(2) end,
    tick = function(st)
      if map_ready() then
        local s1 = 0x801FB170
        w16(s1 + 0x39C0, 0); w16(s1 + 0x39C2, 0)
        if not st.done then
          w16(s1 + 0x4870, 1); w16(s1 + 0x4872, 1)
          w16(s1 + 0x4874, 0x6C); w16(s1 + 0x4876, 0x28)
          w16(s1 + 0x4878, 0); w16(s1 + 0x487A, 1)
          w16(s1 + 0x487C, 0); w16(s1 + 0x487E, 8); w16(s1 + 0x4880, 6)
          st.done = true
        end
      end
    end,
  },
}

-- PROJECT 4: Opt-in cheats, applied every frame
local function cheats()
  if GOD then
    local sp = find_battle()
    if sp then
      -- Keep Team 0 units alive (status = 0)
      for u = 0, 4 do
        if r16(sp + 0x4FD14 + u * 0x20) >= 2 then w16(sp + 0x4FD14 + u * 0x20, 0) end
      end
    end
  end
  if FAST then
    w16(0x8014DE12, 0xFFFF)
    for i = 0, 526 do
      if peek(0x8013D7C4 + i) < 2 then poke(0x8013D7C4 + i, 2) end
    end
  end
end

local warped = SCENE == nil or SCENE == "" -- no SCENE: only cheats and SCENE_FLAG check (--sav-cases)
local spec = not warped and SCENES[SCENE] or nil
if not warped and not spec then error("warp.lua: no scene " .. tostring(SCENE)) end
local st = {}
local last

L.on_frame(function(n)
  cheats()
  if not warped then
    local ready = spec.early and (peek(0x80127D21) == 0xFF) or title_ready()
    if ready then
      spec.start(st)
      warped = true
      L.log("WARP " .. SCENE .. " frame " .. n)
    end
  elseif spec and spec.tick then
    spec.tick(st, n)
  end
  if POST_DIR and POST_START and n >= POST_START and (st.post_done or 0) < (POST_COUNT or 2) then
    local step_gap = POST_GAP or 65
    if not st.post_next or n >= st.post_next then
      if L.route_done() then
        L.press(POST_DIR, 6)
        st.post_done = (st.post_done or 0) + 1
        st.post_next = n + step_gap
      end
    end
  end
  if SCENE_FLAG then
    local ok = warped and peek(SCENE_FLAG) == SCENE_VAL
    if ok ~= last then
      L.log((ok and "SCENE_OK " or "SCENE_FAIL ") .. (SCENE or "-") .. " frame " .. n)
      last = ok
    end
    if FRAMES and n == FRAMES and not ok then
      L.log(string.format("FLAG_AT_END 0x%08X=0x%02X (want 0x%02X)", SCENE_FLAG, peek(SCENE_FLAG), SCENE_VAL))
    end
  end
end)
