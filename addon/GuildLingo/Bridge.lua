-- GuildLingo pixel-bridge encoder.
-- Must stay byte-identical with app/guildlingo/protocol.py and messages.py
-- (checked by addon/tests/test_bridge.lua against tests/vectors).
local _, ns = ...
ns.Bridge = ns.Bridge or {}
local Bridge = ns.Bridge

local band, bxor, lshift, rshift = bit.band, bit.bxor, bit.lshift, bit.rshift
local byte, char, gsub = string.byte, string.char, string.gsub

Bridge.CELLS = 256
Bridge.CELL_PX = 4 -- center must survive WoW being stretched to the screen
Bridge.SYNC = { { 15, 0, 15 }, { 0, 15, 0 } }
Bridge.DATA_BYTES = 381
Bridge.PAYLOAD_MAX = 372
Bridge.HOLD = 0.1 -- seconds each chunk stays on screen
Bridge.SEP = "\31"

-- CRC-16/CCITT-FALSE over an array of byte values.
function Bridge.crc16(bytes, n)
  local crc = 0xFFFF
  for i = 1, (n or #bytes) do
    crc = bxor(crc, lshift(bytes[i], 8))
    for _ = 1, 8 do
      if band(crc, 0x8000) ~= 0 then
        crc = band(bxor(lshift(crc, 1), 0x1021), 0xFFFF)
      else
        crc = band(lshift(crc, 1), 0xFFFF)
      end
    end
  end
  return crc
end

-- kind: "C" or "K"; fields: array of strings. Separator chars become spaces.
function Bridge.EncodeMessage(kind, fields)
  local parts = { kind }
  for i = 1, #fields do
    parts[#parts + 1] = (gsub(fields[i], Bridge.SEP, " "))
  end
  return table.concat(parts, Bridge.SEP)
end

local function packChunk(seq, msgId, part, count, payload, first, last)
  local n = last - first + 1
  local out = {
    band(seq, 0xFF), band(rshift(msgId, 8), 0xFF), band(msgId, 0xFF),
    part, count, band(rshift(n, 8), 0xFF), band(n, 0xFF),
  }
  for i = first, last do
    out[#out + 1] = byte(payload, i)
  end
  for i = #out + 1, Bridge.DATA_BYTES - 2 do
    out[i] = 0
  end
  local crc = Bridge.crc16(out, Bridge.DATA_BYTES - 2)
  out[Bridge.DATA_BYTES - 1] = rshift(crc, 8)
  out[Bridge.DATA_BYTES] = band(crc, 0xFF)
  return out
end

-- Returns an array of 381-byte arrays.
function Bridge.SplitIntoChunks(payload, msgId, firstSeq)
  local len = #payload
  local count = math.max(1, math.ceil(len / Bridge.PAYLOAD_MAX))
  if count > 255 then
    error("GuildLingo: message too long")
  end
  local chunks = {}
  for part = 0, count - 1 do
    local first = part * Bridge.PAYLOAD_MAX + 1
    local last = math.min(len, first + Bridge.PAYLOAD_MAX - 1)
    chunks[#chunks + 1] = packChunk((firstSeq + part) % 256, msgId % 65536, part, count, payload, first, last)
  end
  return chunks
end

-- 381 bytes -> 254 cells of {r, g, b} nibble levels (high nibble first).
function Bridge.BytesToLevels(bytes)
  local nibbles = {}
  for i = 1, #bytes do
    nibbles[#nibbles + 1] = rshift(bytes[i], 4)
    nibbles[#nibbles + 1] = band(bytes[i], 15)
  end
  local cells = {}
  for i = 1, #nibbles, 3 do
    cells[#cells + 1] = { nibbles[i], nibbles[i + 1], nibbles[i + 2] }
  end
  return cells
end
