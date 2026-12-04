-- Run from repo root: luajit addon/tests/test_bridge.lua
dofile("addon/tests/bit_shim.lua")
local ns = {}
assert(loadfile("addon/GuildLingo/Bridge.lua"))("GuildLingo", ns)
local Bridge = ns.Bridge
local vectors = dofile("tests/vectors/bridge_vectors.lua")

local failures = 0
local function check(cond, msg)
  if not cond then failures = failures + 1; print("FAIL: " .. msg) end
end

local digits = { string.byte("123456789", 1, -1) }
check(Bridge.crc16(digits) == 0x29B1, "crc16 known vector")

for _, v in ipairs(vectors) do
  local payload = Bridge.EncodeMessage(v.kind, v.fields)
  local chunks = Bridge.SplitIntoChunks(payload, v.msg_id, v.first_seq)
  check(#chunks == #v.chunks, v.name .. ": chunk count " .. #chunks .. " vs " .. #v.chunks)
  for ci, expected in ipairs(v.chunks) do
    local got = chunks[ci] or {}
    check(#got == #expected, v.name .. ": chunk " .. ci .. " length " .. #got)
    for i = 1, #expected do
      if got[i] ~= expected[i] then
        check(false, ("%s: chunk %d byte %d got %s want %d"):format(v.name, ci, i, tostring(got[i]), expected[i]))
        break
      end
    end
  end
  local levels = Bridge.BytesToLevels(chunks[1])
  check(#levels == 254, v.name .. ": 254 cells")
  for i, cell in ipairs(v.levels_first_chunk) do
    local g = levels[i]
    if not g or g[1] ~= cell[1] or g[2] ~= cell[2] or g[3] ~= cell[3] then
      check(false, v.name .. ": level cell " .. i); break
    end
  end
end

-- separator in a field becomes a space
local p = Bridge.EncodeMessage("C", { "SAY", "Ana Torres", "a\31b" })
check(p == "C\31SAY\31Ana Torres\31a b", "separator replaced")

if failures > 0 then print(failures .. " failure(s)"); os.exit(1) end
print("OK " .. #vectors .. " vectors")
