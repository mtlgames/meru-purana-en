-- System C UV-table variant sweep for Meru Purana (PS1, SLPS-00359).
-- Drives live game widgets through every variant index so cover_hook.lua logs TEXT <addr>
-- directly from DrawOTag GPU SPRT primitives.

local mem = PCSX.getMemPtr()
local function r16(a) local o = a % 0x200000; return mem[o] + mem[o+1]*256 end
local function r32(a) local o = a % 0x200000; return mem[o] + mem[o+1]*256 + mem[o+2]*65536 + mem[o+3]*16777216 end
local function w16(a, v) local o = a % 0x200000; v = v % 65536; mem[o] = v % 256; mem[o+1] = math.floor(v / 256) end

local mode = SWEEP_MODE or ""

if mode == "popups" then
  local idx = 0
  local last_f = -100
  L.on_exec(0x80098DB0, function()
    if L.frame < 2030 then return end
    if L.frame - last_f >= 8 then
      last_f = L.frame
      local a1 = PCSX.getRegisters().GPR.n.a1 % 2^32
      if a1 >= 0x80000000 and a1 < 0x80200000 then
        w16(a1 + 2, 1)           -- force rebuild
        w16(a1 + 0x0C, idx % 13) -- cycle popup 0..12
        idx = idx + 1
      end
    end
  end)
elseif mode == "prompt8" then
  -- 0x80010A68 ($v1=0) = "Who will go?", 0x80010AA8 ($v1=2, +0x40) = "Who will fight?"
  L.on_exec(0x800973D0, function()
    if L.frame >= 2050 then
      PCSX.getRegisters().GPR.n.v1 = 2
    end
  end)
elseif mode == "arrival1" then
  L.on_exec(0x800994C0, function()
    if L.frame < 2050 then return end
    local r = PCSX.getRegisters().GPR.n
    r.s5 = 1; r.s7 = 1
  end)
elseif mode == "arrival2" then
  L.on_exec(0x800994C0, function()
    if L.frame < 2050 then return end
    local r = PCSX.getRegisters().GPR.n
    r.s5 = 2; r.s7 = 2
  end)
elseif mode == "eventlog" then
  -- Run on SCENE='event_log', pulse rebuild (+2) every 8 frames once visible, and cycle $a3 = 0..12
  local idx = 0
  L.on_exec(0x8009EB44, function()
    if L.frame < 2150 then return end
    PCSX.getRegisters().GPR.n.a3 = idx % 13
    idx = idx + 1
  end)
  L.on_frame(function(n)
    if n >= 2250 and n % 8 == 0 then
      local s1 = 0x801FB170
      if r16(s1 + 0x4908) ~= 0 then
        w16(s1 + 0x490A, 1)
      end
    end
  end)
elseif mode == "turnlog" then
  -- Hook 0x8009B94C (ONCE per 2-line build, BEFORE the 8-char loop at 0x8009B960!)
  local idx = 0
  L.on_exec(0x8009B94C, function()
    if L.frame < 2120 then return end
    local r = PCSX.getRegisters().GPR.n
    local a = (idx * 2) % 26
    local b = (a + 1) % 26
    r.a3 = a * 16
    r.t0 = b * 16
    idx = idx + 1
  end)
  L.on_frame(function(n)
    if n >= 2130 and n % 6 == 0 then
      local s1 = 0x801FB170
      w16(s1 + 0x47A4, 1)  -- visible
      w16(s1 + 0x47A6, 1)  -- rebuild (+2)
      w16(s1 + 0x47AC, 20) -- +8 = 0x14 -> 2-line path at 0x8009B930 -> 0x8009B94C!
    end
  end)
elseif mode == "results" then
  -- battle_results runs 0x800C5DDC on every row; only replace the real text row (s4 == 0, never -1/11!)
  L.on_exec(0x800C5DDC, function()
    if L.frame < 3085 then return end
    local r = PCSX.getRegisters().GPR.n
    if r.s4 == 0 then
      r.s4 = math.floor((L.frame - 3085) / 14) % 11
    end
  end)
elseif mode == "items" then
  local step = 0
  L.on_frame(function(n)
    if n >= 2300 and n % 10 == 0 and step < 20 then
      local s1 = 0x801FB170
      if r16(s1 + 0x47FC) ~= 0 then
        w16(s1 + 0x47FC + 8, 1)
        w16(s1 + 0x47FC + 12, step)
        w16(s1 + 0x47FC + 2, 1)
        step = step + 1
      end
    end
  end)
elseif mode == "trade_prompt" then
  local v = 0
  L.on_frame(function(n)
    if n >= 2100 and n % 15 == 0 and v < 2 then
      local s1 = 0x801FB170
      w16(s1 + 0x4860, 1)
      w16(s1 + 0x4862, 1)
      w16(s1 + 0x486A, v)
      v = v + 1
    end
  end)
elseif mode == "cattle" then
  local v = 0
  L.on_frame(function(n)
    if n >= 2100 and n % 15 == 0 and v < 4 then
      local s1 = 0x801FB170
      w16(s1 + 0x48BE, 1)
      w16(s1 + 0x48C0, 1)
      w16(s1 + 0x48C8, 15)
      w16(s1 + 0x48CA, v)
      v = v + 1
    end
  end)
elseif mode == "battle_pause" then
  -- Set real battle pause visibility+rebuild flags at $a2 (s2+0xEAF2) when 0x800D2798 runs
  local set_once = false
  L.on_exec(0x800D2798, function()
    if L.frame >= 2240 and not set_once then
      local a2 = PCSX.getRegisters().GPR.n.a2 % 2^32
      if a2 >= 0x80000000 and a2 < 0x80200000 then
        w16(a2 + 0, 1) -- visible
        w16(a2 + 2, 1) -- rebuild positions & sprites
        set_once = true
      end
    end
  end)
elseif mode == "options_all" then
  local done = false
  L.on_frame(function(n)
    if not done and n >= 2410 then
      L.press("circle", 6); L.press("-", 50)
      L.press("cross", 6); L.press("-", 40)
      L.press("down", 6); L.press("-", 30)
      L.press("circle", 6)
      done = true
    end
  end)
elseif mode == "manual_all" then
  local done = false
  L.on_frame(function(n)
    if not done and n >= 2530 then
      L.press("circle", 6); L.press("-", 50)
      L.press("cross", 6); L.press("-", 40)
      L.press("down", 6); L.press("-", 25)
      L.press("circle", 6); L.press("-", 50)
      L.press("cross", 6); L.press("-", 40)
      L.press("down", 6); L.press("-", 25)
      L.press("circle", 6)
      done = true
    end
  end)
end
