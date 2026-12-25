-- Live GPU Ordering Table (DrawOTag) System C UV-label logger for Meru Purana (SLPS-00359).
-- Requires emu.py --debugger.
--
-- Usage:
--   emu.py ROM --out DIR --debugger --script tools/debug/warp.lua --script tools/debug/uv_log.lua \
--       --var "SCENE='diplomacy_trade'" --var "UV_META_FILE='work/qa/uv_meta.tsv'" --frames 2400
--
-- On the final frames (n >= FRAMES - 3), inspects DrawOTag (0x80100B88) live GPU SPRT primitives
-- (12x12 FONT.TIM tiles) and matches them against every System C UV table currently in PS1 RAM,
-- logging:
--   UV_LABEL <box> <id> x=<x> y=<y> cells=<n>
-- Uses exact widget draw-PC hooks on the same frame to disambiguate groups that share text
-- (uv_yesno_3 vs uv_choice_4, uv_options_6 vs uv_battle_opt_6, uv_turnlog_8 vs uv_eventlog_8).

local mem = PCSX.getMemPtr()
local function peek(a) return mem[a % 0x200000] end
local function r16(a) local o = a % 0x200000; return mem[o] + mem[o+1]*256 end
local function s16(a) local v = r16(a); return v >= 32768 and v - 65536 or v end
local function r32(a) local o = a % 0x200000; return mem[o] + mem[o+1]*256 + mem[o+2]*65536 + mem[o+3]*16777216 end

local meta_path = UV_META_FILE or "work/qa/uv_meta.tsv"
if not (meta_path:match("^%a:") or meta_path:match("^/")) then
  meta_path = ROOT .. meta_path
end

local entries = {}
do
  local f = assert(io.open(meta_path, "r"), "uv_log.lua: cannot open " .. meta_path)
  for line in f:lines() do
    line = line:gsub("\r$", "")
    if line ~= "" and not line:match("^#") then
      local id, box, kind, addr_s, chars_s = line:match("^([^\t]+)\t([^\t]+)\t([^\t]+)\t([^\t]+)\t([^\t]+)")
      if id and box and kind and addr_s and chars_s then
        entries[#entries + 1] = {
          id = id,
          box = box,
          kind = kind,
          addr = tonumber(addr_s:gsub("^0[xX]", ""), 16),
          chars = tonumber(chars_s),
        }
      end
    end
  end
  f:close()
end

-- Track live map state struct $s1 (captured on 0x800856F0) so DrawOTag can read persistent visible flags (+0)
local map_s1 = nil
local map_s1_frame = -999
L.on_exec(0x800856F0, function()
  map_s1 = PCSX.getRegisters().GPR.n.a1 % 2^32
  map_s1_frame = L.frame
end)

-- Read live (u, v) pairs for entry e from PS1 RAM
local function read_entry_uvs(e)
  local uvs = {}
  local step = (e.kind == "uv8" or e.kind == "uv8_len") and 2 or 4
  for i = 0, e.chars - 1 do
    local p = e.addr + i * step
    local u, v
    if step == 2 then
      u, v = peek(p), peek(p + 1)
    else
      u, v = r16(p), r16(p + 2)
    end
    if u ~= 0 or v ~= 0 then
      uvs[#uvs + 1] = { i = i, u = u, v = v }
    end
  end
  return uvs
end

local logged = {}
local inspected = false

L.on_exec(0x80100B88, function() -- DrawOTag($a0)
  if not UV_LOG_NOW and FRAMES and L.frame < FRAMES - 2 then return end
  if inspected and not UV_LOG_NOW and L.frame < (FRAMES or 0) then return end
  inspected = true

  -- Walk live Ordering Table linked list and index every 12x12 SPRT by (y, x)
  local ot = PCSX.getRegisters().GPR.n.a0 % 2^32
  local grid = {} -- grid[y][x] = { {u,v}, ... }
  local sprts = {}
  local cur = ot
  local steps = 0
  while steps < 12000 do
    steps = steps + 1
    local hdr = r32(cur)
    local cnt = math.floor(hdr / 16777216) % 256
    local nxt = hdr % 16777216
    if cnt == 4 then
      local code = peek(cur + 7)
      local base_code = code - (code % 4)
      if base_code == 0x64 then
        local w = r16(cur + 16)
        local h = r16(cur + 18)
        if w == 12 and h == 12 then
          local x0 = s16(cur + 8)
          local y0 = s16(cur + 10)
          local u0 = peek(cur + 12)
          local v0 = peek(cur + 13)
          if u0 ~= 0 or v0 ~= 0 then
            local row = grid[y0]
            if not row then row = {}; grid[y0] = row end
            local cell = row[x0]
            if not cell then cell = {}; row[x0] = cell end
            cell[#cell + 1] = u0 * 256 + v0
            sprts[#sprts + 1] = { x = x0, y = y0, uv = u0 * 256 + v0 }
          end
        end
      end
    end
    if nxt == 0xFFFFFF or nxt == 0 or nxt >= 0x200000 then break end
    cur = 0x80000000 + nxt
  end

  local function has_uv(x, y, uv)
    local row = grid[y]
    if not row then return false end
    local cell = row[x]
    if not cell then return false end
    for k = 1, #cell do
      if cell[k] == uv then return true end
    end
    return false
  end

  -- Disambiguation filter for groups that share identical English tile sequences
  local function map_vis(off)
    return map_s1 ~= nil and (L.frame - map_s1_frame) <= 2 and s16(map_s1 + off) ~= 0
  end
  local function group_allowed(box)
    if box == "uv_choice_4" then return map_vis(0x4860) end
    if box == "uv_yesno_3" then return not map_vis(0x4860) end
    if box == "uv_turnlog_8" then return map_vis(0x47A4) end
    if box == "uv_eventlog_8" then return map_vis(0x4908) end
    if box == "uv_battle_opt_6" then
      return map_vis(0x4870) or (r16(0x801D2082) == 0 and r16(0x801FF888) ~= 4)
    end
    if box == "uv_options_6" then
      return r16(0x801D2082) ~= 0 and not map_vis(0x4870)
    end
    return true
  end

  -- Match every System C entry against the live GPU SPRT grid
  for idx = 1, #entries do
    local e = entries[idx]
    if group_allowed(e.box) then
      local uvs = read_entry_uvs(e)
      if #uvs > 0 then
        local first = uvs[1]
        local first_uv = first.u * 256 + first.v
        for si = 1, #sprts do
          local sp = sprts[si]
          if sp.uv == first_uv then
            local base_x = sp.x - first.i * 12
            local base_y = sp.y
            local ok = true
            if e.chars == 16 then
              -- 2-row x 8-cell wrapped prompt (uv_prompt_16): cells 0..7 on row 0, 8..15 on row 1 (+12..+16)
              local dy_ok = false
              for dy = 12, 16 do
                local all_ok = true
                for ui = 2, #uvs do
                  local c = uvs[ui]
                  local cx = base_x + (c.i % 8) * 12
                  local cy = base_y + (c.i >= 8 and dy or 0)
                  if not has_uv(cx, cy, c.u * 256 + c.v) then
                    all_ok = false
                    break
                  end
                end
                if all_ok then dy_ok = true; break end
              end
              ok = dy_ok
            else
              for ui = 2, #uvs do
                local c = uvs[ui]
                if not has_uv(base_x + c.i * 12, base_y, c.u * 256 + c.v) then
                  ok = false
                  break
                end
              end
            end
            if ok then
              local key = e.box .. "|" .. e.id
              if not logged[key] then
                logged[key] = true
                L.log(string.format("UV_LABEL %s %s x=%d y=%d cells=%d", e.box, e.id, base_x, base_y, #uvs))
              end
              break
            end
          end
        end
      end
    end
  end
end)
