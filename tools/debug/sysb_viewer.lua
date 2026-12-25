-- System B string viewer for Meru Purana (PS1, SLPS-00359): renders every System B entry
-- (108 char names, 20 item names, menus, battle combos) through the real 0x800A1D1C renderer.
--
-- Requires emu.py --debugger. Run from member_list.sstate (which calls 0x800A1D1C on every d-pad
-- press or redraw) or title_controller.sstate.
--
-- Usage:
--   emu.py ROM --out work/qa/cover/sysb --debugger --state-in work/states_en/member_list.sstate \
--       --script tools/debug/sysb_viewer.lua --var "STRINGS_FILE='work/qa/sysb_strings.tsv'" --frames 1200

local mem = PCSX.getMemPtr()
local function w32(a, v)
  local o = a % 0x200000
  mem[o] = v % 256
  mem[o+1] = math.floor(v / 256) % 256
  mem[o+2] = math.floor(v / 65536) % 256
  mem[o+3] = math.floor(v / 16777216) % 256
end

local items = {}
if STRINGS_FILE and STRINGS_FILE ~= "" then
  local path = (STRINGS_FILE:match("^%a:") or STRINGS_FILE:match("^/")) and STRINGS_FILE or (ROOT .. STRINGS_FILE)
  local f = assert(io.open(path, "r"), "sysb_viewer.lua: cannot open " .. path)
  for line in f:lines() do
    line = line:gsub("\r$", "")
    if line ~= "" and not line:match("^#") then
      local id, hex = line:match("^([^\t]+)\t+([^\t]+)")
      if id and hex then
        local val = tonumber(hex:gsub("^0[xX]", ""), 16)
        if val and val >= 0x80010000 and val < 0x80150000 then
          items[#items + 1] = { id = id, addr = val }
        end
      end
    end
  end
  f:close()
else
  error("sysb_viewer.lua: set --var \"STRINGS_FILE='path'\"")
end

local cur = 0
local done_at = nil
local shot_idx = 0
local last_shot_frame = -100

-- member_list calls 0x800A1D1C once per visible party member row (~5 calls per redraw).
-- On each call after frame 8, swap $a1+0 to the next System B string and log TEXT <addr>.
L.on_exec(0x800A1D1C, function()
  if L.frame < 8 or cur >= #items then return end
  cur = cur + 1
  local it = items[cur]
  local a1 = PCSX.getRegisters().GPR.n.a1 % 2^32
  if a1 >= 0x80000000 and a1 < 0x80200000 then
    w32(a1 + 0x00, it.addr)
    L.log(string.format("TEXT %08X", it.addr))
    if cur >= #items then
      done_at = L.frame + 10
    end
  end
end)

local next_press = 10
L.on_frame(function(n)
  if done_at and n >= done_at then
    L.shot(string.format("f%06d.png", shot_idx + 1))
    L.log(string.format("SYSB_DONE %d/%d frame=%d", cur, #items, n))
    L.stop()
    return
  end
  if n >= 12 and (n - last_shot_frame) >= 24 and cur > 0 then
    shot_idx = shot_idx + 1
    L.shot(string.format("f%06d.png", shot_idx))
    last_shot_frame = n
  end
  if n >= next_press and cur < #items and L.route_done() then
    L.press((n % 2 == 0) and "down" or "up", 4)
    next_press = n + 10
  end
end)
