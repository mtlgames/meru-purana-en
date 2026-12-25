-- String viewer for Meru Purana (PS1, SLPS-00359): renders any list of RAM string addresses
-- through the game's own BIOS Kanji dialogue box (0x800A16D4), logging "TEXT <hex>" for
-- textcover.py and saving one screenshot per string.
--
-- Requires emu.py --debugger (for L.on_exec at 0x800A16D4).
-- Best driven from item_menu (cold boot via warp.lua SCENE='item_menu', or --state-in work/states/item_menu.sstate),
-- where every d-pad press triggers a fresh 0x800A16D4 redraw in the top dialogue box.
--
-- Usage examples:
--   # Cold-boot warp to item_menu, then display specific hex addresses:
--   emu.py ROM --out work/qa/view --debugger --script tools/debug/warp.lua --script tools/debug/string_viewer.lua \
--       --var "SCENE='item_menu'" --var "ADDRS='80015C68,80019718,8001CA6C,80032498'" --frames 3200 --sheet
--
--   # Fast savestate run from work/states/item_menu.sstate over a slice of build/strings.tsv:
--   emu.py ROM --out work/qa/view_b0 --debugger --state-in work/states/item_menu.sstate \
--       --script tools/debug/string_viewer.lua \
--       --var "STRINGS_FILE='build/strings.tsv'" --var "START=1" --var "STOP=100" --frames 3000
--
-- Optional --var overrides:
--   ADDRS='80015C68,...'  comma-separated hex RAM addresses (each gets id "a1", "a2", ...)
--   STRINGS_FILE='path'   TSV with "id<TAB>hex_addr" per line (skips comments / non-hex / System B-only if filtered)
--   START=1, STOP=N       1-based inclusive slice into STRINGS_FILE
--   COLS=15, ROWS=3       override dialogue box cols/rows (optional)
--   STEP_FRAMES=16        frames between d-pad triggers (default 16)
--   START_FRAME=2420      frame to begin stepping (auto-set to 10 when STATE_IN is set, else 2420 for item_menu warp)
--   SERIF_DIR='path'      optional folder with SERIF0..6.MDF for synthetic 0x900kxxxx addresses
--   VIEW_SHOT_EVERY=1     save 1 screenshot every N strings (0 = no screenshots, fast coverage sweep)

local mem = PCSX.getMemPtr()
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

-- Build queue of { id = string, addr = number }
local items = {}
if ADDRS and ADDRS ~= "" then
  local idx = 0
  for tok in ADDRS:gmatch("[^,]+") do
    tok = tok:match("^%s*(.-)%s*$")
    if tok ~= "" then
      local val = tonumber(tok:gsub("^0[xX]", ""), 16)
      if val then
        idx = idx + 1
        items[#items + 1] = { id = string.format("a%04d", idx), addr = val }
      end
    end
  end
elseif STRINGS_FILE and STRINGS_FILE ~= "" then
  local path = (STRINGS_FILE:match("^%a:") or STRINGS_FILE:match("^/")) and STRINGS_FILE or (ROOT .. STRINGS_FILE)
  local f = io.open(path, "r")
  if not f then error("string_viewer.lua: cannot open " .. path) end
  local lo = START or 1
  local hi = STOP or 1000000
  local row = 0
  for line in f:lines() do
    line = line:gsub("\r$", "")
    if line ~= "" and not line:match("^#") then
      local id, hex = line:match("^([^\t]+)\t+([^\t]+)")
      if id and hex then
        local val = tonumber(hex:gsub("^0[xX]", ""), 16)
        local in_ram = val and val >= 0x80010000 and val < 0x80150000
        local in_serif = val and val >= 0x90000000 and val < 0x90070000
        if in_ram or in_serif then
          row = row + 1
          if row >= lo and row <= hi then
            items[#items + 1] = { id = id, addr = val }
          end
        end
      end
    end
  end
  f:close()
else
  error("string_viewer.lua: set --var \"ADDRS='80015C68,...'\" or --var \"STRINGS_FILE='path'\"")
end

if #items == 0 then error("string_viewer.lua: empty string list") end

local active = false
local cur = 0
local pending_shot = nil
local done_at = nil
local step_frames = STEP_FRAMES or 16
local start_frame = START_FRAME or (STATE_IN and 10 or 2420)
local shot_every = VIEW_SHOT_EVERY == nil and 1 or VIEW_SHOT_EVERY
local dirs = { "right", "right", "down", "left", "left", "up" }
local dir_idx = 0
local next_step = start_frame

-- Optional SERIF0..6.MDF cache for synthetic 0x900kxxxx addresses
local serif_cache = {}
local function load_serif(k)
  if serif_cache[k] ~= nil then return serif_cache[k] end
  if not SERIF_DIR or SERIF_DIR == "" then return nil end
  local base = (SERIF_DIR:match("^%a:") or SERIF_DIR:match("^/")) and SERIF_DIR or (ROOT .. SERIF_DIR)
  local f = io.open(base .. "/SERIF" .. tostring(k) .. ".MDF", "rb")
  if not f then error("string_viewer.lua: cannot open SERIF" .. tostring(k) .. ".MDF in " .. base) end
  local data = f:read("*a")
  f:close()
  serif_cache[k] = data
  return data
end

-- Hook 0x800A16D4 (System A BIOS Kanji box renderer: $a0 = struct { char *text, ..., s16 cols, s16 rows, ... })
-- Note: original JP 0x800A16D4 stops at NUL without clearing trailing VRAM cells (JP strings relied on 81 40 padding).
-- For Shift-JIS strings (byte0 >= 0x80), copy into unused save buffer 0x80151474 and pad with 81 40 so shots are clean.
local SCRATCH = 0x80151474
L.on_exec(0x800A16D4, function()
  if not active or cur >= #items then return end
  cur = cur + 1
  local it = items[cur]
  local a0 = PCSX.getRegisters().GPR.n.a0 % 2^32
  if COLS then w16(a0 + 0x06, COLS) end
  if ROWS then w16(a0 + 0x08, ROWS) end
  local cols, rows = r16(a0 + 0x06), r16(a0 + 0x08)
  local ptr = it.addr
  if it.addr >= 0x90000000 and it.addr < 0x90070000 then
    local k = math.floor((it.addr - 0x90000000) / 65536)
    local off = (it.addr - 0x90000000) % 65536
    local raw = load_serif(k)
    local d = SCRATCH % 0x200000
    local i = 0
    while i < 90 and (off + i + 1) <= #raw do
      local b = raw:byte(off + i + 1)
      mem[d + i] = b
      if b == 0 then break end
      i = i + 1
    end
    mem[d + i] = 0
    ptr = SCRATCH
  else
    local b0 = mem[it.addr % 0x200000]
    if b0 >= 0x80 and not EN_BUILD then
      local maxb = cols * rows * 2
      local s, d = it.addr % 0x200000, SCRATCH % 0x200000
      local i = 0
      while i < maxb and mem[s + i] ~= 0 do
        mem[d + i] = mem[s + i]
        i = i + 1
      end
      while i + 1 < maxb do
        mem[d + i] = 0x81
        mem[d + i + 1] = 0x40
        i = i + 2
      end
      mem[d + i] = 0
      ptr = SCRATCH
    end
  end
  w32(a0 + 0x00, ptr)
  L.log(string.format("TEXT %08X", it.addr))
  L.log(string.format("VIEW %d/%d id=%s addr=%08X frame=%d", cur, #items, it.id, it.addr, L.frame))
  if shot_every > 0 and ((cur - 1) % shot_every == 0 or cur == #items) then
    pending_shot = { frame = L.frame + 3, name = string.format("f%06d.png", cur) }
  end
  if cur >= #items then
    done_at = L.frame + 8
  end
end)

L.on_frame(function(n)
  if pending_shot and n >= pending_shot.frame then
    L.shot(pending_shot.name)
    pending_shot = nil
  end
  if done_at and n >= done_at then
    L.log(string.format("VIEW_DONE %d/%d frame=%d", cur, #items, n))
    L.stop()
    return
  end
  if n >= start_frame and cur < #items then
    active = true
    if n >= next_step and L.route_done() then
      dir_idx = (dir_idx % #dirs) + 1
      L.press(dirs[dir_idx], 4)
      next_step = n + step_frames
    end
  end
end)
