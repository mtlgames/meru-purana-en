; Meru Purana (SLPS-00359) English Text Engine Hooks
; Assemble with: armips asm/engine.asm -erroronwarning -equ EXE_PATH "<path>" -equ VWF_BIN "<path>"
;
; Memory map (PS-X EXE load 0x80010000 at file offset 0x800 => base 0x8000F800):
;   0x80061400..0x80061A5F : System A VWF font data (96B widths + 1536B 1bpp bitmaps)
;   0x80061A60..0x80061B57 : two-letter codes 0x83..0xFE (tools/dte.py)
;   0x800A16D4..0x800A16DB : System A entry trampoline -> sysa_vwf_render
;   0x800A18A4..0x800A1C97 : System A VWF 4bpp row renderer (replaces Krom2RawAdd expander;
;                            leaves 0x800A182C..0x800A18A3 CLUT uploader untouched!)
;   0x800A1D1C..0x800A208B : System B dual-mode 6x12 ASCII + SJIS fallback sprite renderer
;   0x800C75D8, 0x800C76AC, 0x800C772C : Main dialogue window sprite width fix (always 240px)
;   0x800F4240, 0x800F4288             : Scenario/event dialogue window sprite width fix (always 240px)

.psx

.open EXE_PATH, 0x8000F800

VWF_WIDTHS  equ (0x80061400)
VWF_BITMAPS equ (0x80061460)
DTE_PAIRS   equ (0x80061A60)
LOAD_IMAGE  equ (0x8010084C)
DRAW_SYNC   equ (0x80100624)
FONT_CLUTS  equ (0x80124032)

; ============================================================================
; 1. System A VWF Font Data (1,632 bytes in reclaimed tail of .rdata)
; ============================================================================
.org 0x80061400
.incbin VWF_BIN
.if . > 0x80061BF0
  .error "VWF font data overflowed reserved .rdata tail"
.endif

; ============================================================================
; 2. System A Entry Trampoline (keeps 0x800A16D4 breakpoint for string_viewer)
; ============================================================================
.org 0x800A16D4
    j       sysa_vwf_render
    nop

; ============================================================================
; 3. System A VWF Renderer (0x800A18A4..0x800A1C97, 1,012 bytes available)
;    Struct $a0: +0x00 ptr, +0x04 out_tpage, +0x06 cols, +0x08 rows,
;                +0x0A vram_x, +0x0C vram_y
; ============================================================================
.org 0x800A18A4
sysa_vwf_render:
    addiu   $sp, $sp, -0x840
    sw      $ra, 0x3C($sp)
    sw      $fp, 0x38($sp)
    sw      $s7, 0x34($sp)
    sw      $s6, 0x30($sp)
    sw      $s5, 0x2C($sp)
    sw      $s4, 0x28($sp)
    sw      $s3, 0x24($sp)
    sw      $s2, 0x20($sp)
    sw      $s1, 0x1C($sp)
    sw      $s0, 0x18($sp)

    move    $s5, $a0
    lw      $s2, 0x00($s5)          ; text ptr
    lh      $s6, 0x06($s5)          ; cols (6, 15, or 16)
    lh      $s7, 0x08($s5)          ; rows (2 or 3)
    lh      $v0, 0x0A($s5)          ; vram_x
    lh      $s4, 0x0C($s5)          ; cur_vram_y

    ; Clamp cols <= 16 so row buffer (2048 B) never overflows
    slti    $v1, $s6, 17
    bnez    $v1, @@cols_ok
    sh      $v0, 0x10($sp)          ; RECT.x = vram_x (delay slot)
    ori     $s6, $zero, 16
@@cols_ok:
    blez    $s7, @@tpage_calc
    sll     $v0, $s6, 2             ; RECT.w = cols * 4 halfwords
    sh      $v0, 0x14($sp)
    ori     $v0, $zero, 16
    sh      $v0, 0x16($sp)          ; RECT.h = 16
    sll     $fp, $s6, 3             ; row_stride = cols * 8 bytes/scanline
    sll     $s1, $s6, 4             ; max_x = cols * 16 pixels
    move    $s3, $zero              ; row = 0

@@row_loop:
    ; Zero 2048-byte 4bpp row buffer at 0x40($sp)
    addiu   $t0, $sp, 0x40
    addiu   $t1, $sp, 0x840
@@zero_loop:
    sw      $zero, 0($t0)
    addiu   $t0, $t0, 4
    bne     $t0, $t1, @@zero_loop
    nop

    move    $s0, $zero              ; cur_x = 0
    move    $t9, $zero              ; no second letter pending

@@char_loop:
    beqz    $t9, @@fetch
    move    $t0, $t9
    j       @@have_ascii
    move    $t9, $zero

@@fetch:
    lbu     $t0, 0($s2)
    nop
    beqz    $t0, @@row_upload       ; NUL: keep $s2 on NUL so later rows stay blank
    nop
    addiu   $s2, $s2, 1

    ori     $v0, $zero, 0x0A        ; '\n'
    beq     $t0, $v0, @@row_upload
    nop
    ori     $v0, $zero, 0x1F        ; invisible pad from 16-byte name copies
    beq     $t0, $v0, @@char_loop
    nop

    ; Shift-JIS 0x81xx (e.g. 0x8140 fullwidth space)
    ori     $v0, $zero, 0x81
    bne     $t0, $v0, @@chk_sjis82
    nop
    lbu     $t1, 0($s2)
    nop
    beqz    $t1, @@row_upload
    nop
    addiu   $s2, $s2, 1
    j       @@have_ascii
    ori     $t0, $zero, 0x20        ; map to ASCII space

@@chk_sjis82:
    ; Shift-JIS 0x82xx (runtime-inserted fullwidth digits/letters in Save & Event Library)
    ori     $v0, $zero, 0x82
    bne     $t0, $v0, @@chk_ascii
    nop
    lbu     $t1, 0($s2)
    nop
    beqz    $t1, @@row_upload
    nop
    addiu   $s2, $s2, 1
    ; 0x4F..0x58 -> '0'..'9' (-0x1F)
    addiu   $v0, $t1, -0x4F
    sltiu   $v1, $v0, 10
    bnez    $v1, @@have_ascii
    addiu   $t0, $t1, -0x1F
    ; 0x60..0x79 -> 'A'..'Z' (-0x1F)
    addiu   $v0, $t1, -0x60
    sltiu   $v1, $v0, 26
    bnez    $v1, @@have_ascii
    addiu   $t0, $t1, -0x1F
    ; 0x81..0x9A -> 'a'..'z' (-0x20)
    addiu   $v0, $t1, -0x81
    sltiu   $v1, $v0, 26
    bnez    $v1, @@have_ascii
    addiu   $t0, $t1, -0x20
    j       @@have_ascii
    ori     $t0, $zero, 0x3F        ; '?'

@@chk_ascii:
    ; 0x83..0xFE: one byte for two letters (tools/dte.py); the second waits in $t9
    sltiu   $v0, $t0, 0x83
    bnez    $v0, @@plain
    addiu   $t1, $t0, -0x83
    sll     $t1, $t1, 1
    lui     $at, (DTE_PAIRS >> 16)
    ori     $at, $at, (DTE_PAIRS & 0xFFFF)
    addu    $at, $at, $t1
    lbu     $t0, 0($at)
    lbu     $t9, 1($at)
    j       @@have_ascii
    nop

@@plain:
    sltiu   $v0, $t0, 0x20
    bnez    $v0, @@char_loop
    nop
    sltiu   $v0, $t0, 0x7F
    beqz    $v0, @@char_loop
    nop

@@have_ascii:
    addiu   $t1, $t0, -0x20         ; glyph idx (0..94)
    lui     $at, (VWF_WIDTHS >> 16)
    ori     $at, $at, (VWF_WIDTHS & 0xFFFF)
    addu    $at, $at, $t1
    lbu     $t2, 0($at)             ; glyph_w
    nop

    ; Check cur_x + glyph_w > max_x
    addu    $v0, $s0, $t2
    slt     $v1, $s1, $v0           ; max_x < cur_x + glyph_w
    beqz    $v1, @@blit_glyph
    nop
    ; Overflow on this row: drop trailing space, else wrap 1-byte ASCII to next row
    ori     $v0, $zero, 0x20
    beq     $t0, $v0, @@row_upload
    nop
    beqz    $s0, @@row_upload       ; safety: avoid infinite loop if cur_x == 0
    nop
    lbu     $v0, -1($s2)
    nop
    sltiu   $v1, $v0, 0x80
    beqz    $v1, @@row_upload
    nop
    addiu   $s2, $s2, -1
    j       @@row_upload
    nop

@@blit_glyph:
    ; Skip blit for space (0x20)
    ori     $v0, $zero, 0x20
    beq     $t0, $v0, @@advance_x
    nop

    sll     $t3, $t1, 4             ; idx * 16
    lui     $at, (VWF_BITMAPS >> 16)
    ori     $at, $at, (VWF_BITMAPS & 0xFFFF)
    addu    $t3, $t3, $at           ; glyph bitmap ptr
    move    $t4, $zero              ; y = 0..15
    addiu   $t5, $sp, 0x40          ; scanline ptr in row_buf

@@y_loop:
    lbu     $t6, 0($t3)             ; 8-bit 1bpp scanline (MSB first)
    addiu   $t3, $t3, 1
    beqz    $t6, @@y_next
    srl     $t7, $t4, 2             ; delay slot: gradient 1..4 (bright top -> shaded bottom)
    addiu   $t7, $t7, 1
    move    $a0, $zero              ; px = 0..glyph_w-1
    ori     $a1, $zero, 0x80        ; bit mask

@@px_loop:
    and     $v0, $t6, $a1
    beqz    $v0, @@px_next
    addu    $a2, $s0, $a0           ; delay slot: x = cur_x + px
    srl     $v1, $a2, 1             ; x >> 1
    addu    $a3, $t5, $v1           ; dst byte addr
    lbu     $v0, 0($a3)
    andi    $v1, $a2, 1             ; delay slot: odd/even nibble
    bnez    $v1, @@px_odd
    nop
    andi    $v0, $v0, 0xF0
    or      $v0, $v0, $t7
    j       @@px_store
    nop
@@px_odd:
    sll     $v1, $t7, 4
    andi    $v0, $v0, 0x0F
    or      $v0, $v0, $v1
@@px_store:
    sb      $v0, 0($a3)
@@px_next:
    addiu   $a0, $a0, 1
    slt     $v0, $a0, $t2
    bnez    $v0, @@px_loop
    srl     $a1, $a1, 1             ; delay slot: next bit mask

@@y_next:
    addu    $t5, $t5, $fp           ; next scanline in row_buf
    addiu   $t4, $t4, 1
    slti    $v0, $t4, 16
    bnez    $v0, @@y_loop
    nop

@@advance_x:
    j       @@char_loop
    addu    $s0, $s0, $t2           ; delay slot: cur_x += glyph_w

@@row_upload:
    sh      $s4, 0x12($sp)          ; RECT.y = cur_vram_y
    addiu   $a0, $sp, 0x10          ; &RECT
    jal     LOAD_IMAGE
    addiu   $a1, $sp, 0x40          ; row_buf (delay slot)
    jal     DRAW_SYNC
    move    $a0, $zero
    addiu   $s3, $s3, 1
    slt     $v0, $s3, $s7
    bnez    $v0, @@row_loop
    addiu   $s4, $s4, 16            ; delay slot: cur_vram_y += 16

@@tpage_calc:
    ; Exact original tpage calculation -> 4($s5)
    lh      $v0, 0x0C($s5)
    nop
    bgez    $v0, @@tp_y_ok
    nop
    addiu   $v0, $v0, 0xFF
@@tp_y_ok:
    lh      $v1, 0x0A($s5)
    sra     $v0, $v0, 8
    bgez    $v1, @@tp_x_ok
    sll     $a0, $v0, 4             ; delay slot
    addiu   $v1, $v1, 0x3F
@@tp_x_ok:
    sra     $v0, $v1, 6
    addu    $v0, $a0, $v0
    sh      $v0, 0x04($s5)

    lw      $ra, 0x3C($sp)
    lw      $fp, 0x38($sp)
    lw      $s7, 0x34($sp)
    lw      $s6, 0x30($sp)
    lw      $s5, 0x2C($sp)
    lw      $s4, 0x28($sp)
    lw      $s3, 0x24($sp)
    lw      $s2, 0x20($sp)
    lw      $s1, 0x1C($sp)
    lw      $s0, 0x18($sp)
    addiu   $sp, $sp, 0x840
    jr      $ra
    nop

.if . > 0x800A1C98
  .error "sysa_vwf_render overflowed 0x800A18A4..0x800A1C97"
.endif

; ============================================================================
; 4. System A Sprite Width Fixes (remove odd-length strlen/2 bug, always 240px)
; ============================================================================
.org 0x800C75D8
    j       0x800C75FC
    lh      $s4, 0x10($s3)

.org 0x800C76AC
    nop

.org 0x800C772C
    nop

.org 0x800F4240
    j       0x800F4264
    lh      $t1, 0x12($a1)

.org 0x800F4288
    nop

; ============================================================================
; 4b. Disable 3 hardcoded (u=0x60, v=0) Japanese '？' drop-shadow sprites
;     (0x80097A70 target prompt, 0x800A05C4 search prompt, 0x800D7840 players)
; ============================================================================
.org 0x80097A70
    move    $v0, $zero

.org 0x800A05C4
    move    $v0, $zero

.org 0x800D7840
    move    $v0, $zero

; ============================================================================
; 4b2. Add 6px gap between Grama emblem and leader name on title_controller
;      (0x800D71EC: addiu $v0, $t7, 0x20 -> 0x26; avoids "AAditi", leaves 90px
;      for max 12-char / 72px names before ": Controller 1" at $t7+0x80).
; ============================================================================
.org 0x800D71EC
    addiu   $v0, $t7, 0x26

; ============================================================================
; 4b3. Add 5px gap between "Herd" and livestock value on diplomacy_trade / trade_item
;      (0x8009C87C: $s1+0x40 -> 0x45, shadow 0x8009C8A0: $s1+0x41 -> 0x46).
; ============================================================================
.org 0x8009C87C
    addiu   $v0, $s1, 0x45

.org 0x8009C8A0
    addiu   $v0, $s1, 0x46

; ============================================================================
; 4b4. Centre Game Over Grama banner (banner_6x2 + round Grama emblem) under
;      OVER.TIM picture (0x800D95C8: x=0x70->0x7E, emblem letter 0x800D964C: 0x72->0x80).
; ============================================================================
.org 0x800D95C8
    ori     $s3, $zero, 0x7E

.org 0x800D964C
    ori     $v0, $zero, 0x80

; ============================================================================
; 4c. PS1 Memory Card BIOS title runtime writes (0x800FE5E0 save builder):
;     Nothing reads the SC title header back on load (0x800FEAC4 reads +0x200).
;     - Normal / Extra Scenario: write fullwidth chapter digit '1'..'6' at char 31
;       (bytes 0x3E..0x3F) and skip the 8-Grama suffix so the 32-char title holds
;       "Meru Purana Normal Scenario Ch.?" / "Meru Purana Extra Scenario  Ch.?".
;     - No Scenario (mode 0): write the 8 active Grama letters at chars 24..31
;       (bytes 0x30..0x3F) after "Meru Purana No Scenario " (24 + 8 = 32 chars).
; ============================================================================
.org 0x800FE61C
    sb      $v0, 0x3E($a1)          ; fullwidth 0x82 lead byte at char 31
    lui     $v0, 0x8012
    lh      $a0, 0x7D24($v0)        ; scenario index 0..11 (replaces lhu+sll+sra)
    ori     $v1, $v1, 0xAAAB        ; fills load delay for $a0
    mult    $a0, $v1
    sra     $v0, $a0, 0x1F
    mfhi    $v1
    subu    $v1, $v1, $v0
    sll     $v0, $v1, 1
    addu    $v0, $v0, $v1
    sll     $v0, $v0, 1
    subu    $a0, $a0, $v0
    addiu   $a0, $a0, 0x50          ; fullwidth '1'..'6' low byte
    j       0x800FE6BC              ; Normal/Extra: skip 8-Grama write loop
    sb      $a0, 0x3F($a1)          ; delay slot: char 31 low byte
    nop

.if . != 0x800FE65C
  .error "memcard chapter patch size mismatch"
.endif

.org 0x800FE688
    sb      $t1, 0x30($v1)          ; No Scenario Grama letter high byte (0x82)

.org 0x800FE69C
    sb      $v0, 0x31($v1)          ; No Scenario Grama letter low byte ('A'..'Z')

.org 0x800FE6A0
    sb      $t0, 0x30($v1)          ; No Scenario empty Grama high byte (0x81)
    sb      $a3, 0x31($v1)          ; No Scenario empty Grama low byte (0x40)

; ============================================================================
; 5. System B Dual-Mode 6x12 ASCII + SJIS Sprite Renderer (0x800A1D1C..0x800A208B)
;    Leaf function: $a0 = SPRT[21], $a1 = TextDesc*
;      +0x00 ptr, +0x04 x, +0x06 y, +0x08 cols, +0x0A rows,
;      +0x0C x_kern, +0x0E y_space, +0x10..12 rgb, +0x14 clut_idx, +0x16 out_cnt
; ============================================================================
.org 0x800A1D1C
sysb_render:
    move    $t3, $zero              ; row = 0
    move    $t5, $zero              ; col_hw = 0 (6px half-width units)
    move    $t6, $zero              ; sprite_count = 0
    move    $t2, $a0                ; SPRT* out
    lh      $t4, 0x04($a1)          ; cur_x
    lh      $a0, 0x06($a1)          ; cur_y
    lw      $t1, 0x00($a1)          ; text ptr
    nop

@@loop:
    slti    $v0, $t6, 21            ; hard cap at 21 SPRTs (0x800A1C98 buffer size)
    beqz    $v0, @@done
    nop
    lbu     $t0, 0($t1)
    nop
    beqz    $t0, @@done             ; NUL terminator
    nop
    ori     $v0, $zero, 0x1F        ; invisible pad byte
    beq     $t0, $v0, @@skip1
    nop
    ori     $v0, $zero, 0x0A        ; '\n'
    beq     $t0, $v0, @@nl1
    nop

    sltiu   $v0, $t0, 0x80
    beqz    $v0, @@sjis
    nop
    sltiu   $v0, $t0, 0x20
    bnez    $v0, @@skip1
    nop

    ; --- 1-byte ASCII (0x20..0x7E) ---
    addiu   $t1, $t1, 1
@@emit_ascii_ch:
    ori     $v0, $zero, 0x20
    beq     $t0, $v0, @@adv_hw      ; space: no sprite, advance 6px
    nop

    ; Compute UV in 32x3 half-width atlas at (0..191, 36..71)
    addiu   $v1, $t0, -0x20
    andi    $a3, $v1, 31            ; col = idx & 31
    sll     $v0, $a3, 1
    addu    $a3, $a3, $v0
    sll     $a3, $a3, 1             ; u = col * 6
    srl     $a2, $v1, 5             ; row = idx >> 5
    sll     $v0, $a2, 1
    addu    $a2, $a2, $v0
    sll     $a2, $a2, 2
    addiu   $a2, $a2, 36            ; v = 36 + row * 12

    ; Emit 6x12 SPRT
    sh      $t4, 0x08($t2)          ; x0
    sh      $a0, 0x0A($t2)          ; y0
    sb      $a3, 0x0C($t2)          ; u0
    sb      $a2, 0x0D($t2)          ; v0
    ori     $v0, $zero, 6
    sh      $v0, 0x10($t2)          ; w = 6
    ori     $v0, $zero, 12
    sh      $v0, 0x12($t2)          ; h = 12
    lbu     $v0, 0x10($a1)
    lbu     $v1, 0x11($a1)
    sb      $v0, 0x04($t2)          ; r
    lbu     $v0, 0x12($a1)
    sb      $v1, 0x05($t2)          ; g
    lh      $v1, 0x14($a1)          ; clut_idx
    sb      $v0, 0x06($t2)          ; b
    sll     $v1, $v1, 1
    lui     $at, (FONT_CLUTS >> 16)
    ori     $at, $at, (FONT_CLUTS & 0xFFFF)
    addu    $at, $at, $v1
    lhu     $v0, 0($at)
    addiu   $t6, $t6, 1             ; sprite_count++ (fills load delay)
    sh      $v0, 0x0E($t2)          ; clut
    addiu   $t2, $t2, 0x14          ; next SPRT

@@adv_hw:
    addiu   $t5, $t5, 1             ; col_hw++
    lh      $v0, 0x08($a1)          ; cols
    nop
    sll     $v0, $v0, 1             ; max_hw = cols * 2
    slt     $v0, $t5, $v0
    beqz    $v0, @@next_row
    nop
    j       @@loop
    addiu   $t4, $t4, 6             ; cur_x += 6

@@skip1:
    j       @@loop
    addiu   $t1, $t1, 1

@@nl1:
    addiu   $t1, $t1, 1
    j       @@next_row
    nop

    ; --- Shift-JIS fallback (>= 0x80) ---
@@sjis:
    lbu     $v1, 1($t1)
    sll     $v0, $t0, 8
    or      $v1, $v1, $v0           ; 16-bit Shift-JIS code
    ori     $v0, $zero, 0x8197      ; '＠' terminator
    beq     $v1, $v0, @@done
    nop
    ori     $v0, $zero, 0x81AB      ; '↓' newline
    bne     $v1, $v0, @@sjis_char
    nop
    addiu   $t1, $t1, 2
    j       @@next_row
    nop

@@sjis_char:
    addiu   $t1, $t1, 2
    ; 0x8140 fullwidth space -> advance 12px
    ori     $v0, $zero, 0x8140
    beq     $v1, $v0, @@adv_fw
    nop
    ; 0x824F..0x8258 fullwidth digits 0..9 -> native 12x12 digits at (120 + d*12, 0)
    addiu   $v0, $v1, -0x824F
    andi    $v0, $v0, 0xFFFF
    sltiu   $a2, $v0, 10
    beqz    $a2, @@sjis_alpha
    nop
    addiu   $a3, $v0, 10
    sll     $v0, $a3, 1
    addu    $a3, $a3, $v0
    sll     $a3, $a3, 2             ; u = (d + 10) * 12
    sh      $t4, 0x08($t2)
    sh      $a0, 0x0A($t2)
    sb      $a3, 0x0C($t2)
    sb      $zero, 0x0D($t2)        ; v = 0
    ori     $v0, $zero, 12
    sh      $v0, 0x10($t2)          ; w = 12
    sh      $v0, 0x12($t2)          ; h = 12
    lbu     $v0, 0x10($a1)
    lbu     $v1, 0x11($a1)
    sb      $v0, 0x04($t2)
    lbu     $v0, 0x12($a1)
    sb      $v1, 0x05($t2)
    lh      $v1, 0x14($a1)
    sb      $v0, 0x06($t2)
    sll     $v1, $v1, 1
    lui     $at, (FONT_CLUTS >> 16)
    ori     $at, $at, (FONT_CLUTS & 0xFFFF)
    addu    $at, $at, $v1
    lhu     $v0, 0($at)
    addiu   $t6, $t6, 1
    sh      $v0, 0x0E($t2)
    addiu   $t2, $t2, 0x14
@@adv_fw:
    addiu   $t5, $t5, 2
    lh      $v0, 0x08($a1)
    nop
    sll     $v0, $v0, 1
    slt     $v0, $t5, $v0
    beqz    $v0, @@next_row
    nop
    lh      $v1, 0x0C($a1)          ; x_kerning
    addiu   $t4, $t4, 12
    j       @@loop
    addu    $t4, $t4, $v1

@@sjis_alpha:
    ; 0x8260..0x8279 fullwidth A..Z -> emit 6x12 ASCII 'A'..'Z'
    addiu   $v0, $v1, -0x8260
    andi    $v0, $v0, 0xFFFF
    sltiu   $a2, $v0, 26
    beqz    $a2, @@adv_hw           ; unknown SJIS: skip 6px safely
    nop
    j       @@emit_ascii_ch
    addiu   $t0, $v0, 0x41          ; 'A' + idx

@@next_row:
    move    $t5, $zero
    addiu   $t3, $t3, 1             ; row++
    addiu   $a0, $a0, 12            ; cur_y += 12
    lh      $t4, 0x04($a1)          ; reset cur_x
    lh      $v1, 0x0E($a1)          ; y_spacing
    lh      $v0, 0x0A($a1)          ; rows
    nop
    slt     $v0, $t3, $v0           ; row < rows
    beqz    $v0, @@done
    addu    $a0, $a0, $v1           ; delay slot: cur_y += y_spacing
    j       @@loop
    nop

@@done:
    jr      $ra
    sh      $t6, 0x16($a1)          ; output sprite count

.if . > 0x800A208C
  .error "sysb_render overflowed 0x800A1D1C..0x800A208B"
.endif

.close
