-- Lightweight text-coverage logger for Meru Purana (PS1, SLPS-00359).
-- Requires emu.py --debugger.
--
-- Logs "TEXT <8-hex-digits>" once per unique address when drawn by:
--   - System A BIOS Kanji VWF renderer (0x800A16D4, $a0+0 = text ptr)
--   - System B FONT.TIM 6x12 sprite renderer (0x800A1D1C, $a1+0 = text ptr)
--   - PS1 Memory Card save title builder (0x800FE5E0, selects 80134B94 / 80134BD5 / 80134C16)
--   - System C live GPU SPRT labels via DrawOTag (0x80100B88) when UV_META_FILE is set
--     (inspected every 45 frames and on the last 3 frames to keep overhead tiny).

local mem = PCSX.getMemPtr()
local function peek(a) return mem[a % 0x200000] end
local function r16(a) local o = a % 0x200000; return mem[o] + mem[o+1]*256 end
local function s16(a) local v = r16(a); return v >= 32768 and v - 65536 or v end
local function r32(a) local o = a % 0x200000; return mem[o] + mem[o+1]*256 + mem[o+2]*65536 + mem[o+3]*16777216 end

local seen = {}
local function log_addr(a)
  if a < 0x80010000 or a >= 0x80160000 then return end
  if not seen[a] then
    seen[a] = true
    L.log(string.format("TEXT %08X f%d", a, L.frame))
  elseif L.text then
    L.text(a)  -- humanqa: name it on every read, log it once
  end
end

-- System A: 0x800A16D4 ($a0 -> struct { char *ptr, ... })
L.on_exec(0x800A16D4, function()
  local a0 = PCSX.getRegisters().GPR.n.a0 % 2^32
  if a0 >= 0x80000000 and a0 < 0x80200000 then
    log_addr(r32(a0))
  end
end)

-- System B: 0x800A1D1C ($a1 -> struct { char *ptr, ... })
L.on_exec(0x800A1D1C, function()
  local a1 = PCSX.getRegisters().GPR.n.a1 % 2^32
  if a1 >= 0x80000000 and a1 < 0x80200000 then
    log_addr(r32(a1))
  end
end)

-- Memory Card save title builder: 0x800FE5E0
L.on_exec(0x800FE5E0, function()
  local mode = r16(0x80127D22)
  if mode == 0 then
    log_addr(0x80134B94)
  elseif mode == 1 then
    log_addr(0x80134BD5)
  elseif mode == 2 then
    log_addr(0x80134C16)
  end
end)

-- Optional System C live DrawOTag matcher (enabled when UV_META_FILE is provided)
if UV_META_FILE and UV_META_FILE ~= "" then
  local meta_path = (UV_META_FILE:match("^%a:") or UV_META_FILE:match("^/")) and UV_META_FILE or (ROOT .. UV_META_FILE)
  local uv_entries = {}
  local f = io.open(meta_path, "r")
  if f then
    for line in f:lines() do
      line = line:gsub("\r$", "")
      if line ~= "" and not line:match("^#") then
        local id, box, kind, addr_s, chars_s = line:match("^([^\t]+)\t([^\t]+)\t([^\t]+)\t([^\t]+)\t([^\t]+)")
        if id and box and kind and addr_s and chars_s then
          uv_entries[#uv_entries + 1] = {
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

  local map_s1 = nil
  local map_s1_frame = -999
  local bpause_frame = -999
  L.on_exec(0x800856F0, function()
    map_s1 = PCSX.getRegisters().GPR.n.a1 % 2^32
    map_s1_frame = L.frame
  end)
  L.on_exec(0x800D27C4, function()
    if PCSX.getRegisters().GPR.n.v1 == 1 then
      bpause_frame = L.frame
    end
  end)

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

  local last_check = -100
  local uv_interval = UV_FAST and 4 or 45
  L.on_exec(0x80100B88, function()
    local fno = L.frame
    local near_end = FRAMES and fno >= FRAMES - 3
    if not UV_LOG_NOW and not near_end and (fno - last_check) < uv_interval then return end
    last_check = fno

    local ot = PCSX.getRegisters().GPR.n.a0 % 2^32
    local grid = {}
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
        if (code - (code % 4)) == 0x64 then
          if r16(cur + 16) == 12 and r16(cur + 18) == 12 then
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
    if #sprts == 0 then return end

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

    local function map_vis(off)
      return map_s1 ~= nil and (fno - map_s1_frame) <= 2 and s16(map_s1 + off) ~= 0
    end
    local function group_allowed(box)
      if box == "uv_choice_4" then return map_vis(0x4860) end
      if box == "uv_yesno_3" then return not map_vis(0x4860) end
      if box == "uv_turnlog_8" then return map_vis(0x47A4) end
      if box == "uv_eventlog_8" then return map_vis(0x4908) end
      if box == "uv_battle_opt_6" then
        return (fno - bpause_frame) <= 2 or map_vis(0x4870) or (r16(0x801D2082) == 0 and r16(0x801FF888) ~= 4)
      end
      if box == "uv_options_6" then
        return (fno - bpause_frame) > 2 and r16(0x801D2082) ~= 0 and not map_vis(0x4870)
      end
      return true
    end

    for idx = 1, #uv_entries do
      local e = uv_entries[idx]
      if (L.text or not seen[e.addr]) and group_allowed(e.box) then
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
                local dy_ok = false
                for dy = 12, 16 do
                  local all_ok = true
                  for ui = 2, #uvs do
                    local c = uvs[ui]
                    local cx = base_x + (c.i % 8) * 12
                    local cy = base_y + (c.i >= 8 and dy or 0)
                    if not has_uv(cx, cy, c.u * 256 + c.v) then all_ok = false; break end
                  end
                  if all_ok then dy_ok = true; break end
                end
                ok = dy_ok
              else
                for ui = 2, #uvs do
                  local c = uvs[ui]
                  if not has_uv(base_x + c.i * 12, base_y, c.u * 256 + c.v) then ok = false; break end
                end
              end
              if ok then
                log_addr(e.addr)
                break
              end
            end
          end
        end
      end
    end
  end)
end
