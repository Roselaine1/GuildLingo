-- Run from repo root: luajit addon/tests/test_core.lua
dofile("addon/tests/bit_shim.lua")
local realGsub = string.gsub
string.gsub = function(s, ...) if type(s) == "string" and s:find("SECRET", 1, true) then error("attempt to use a secret value") end return realGsub(s, ...) end
local stubs = dofile("addon/tests/wow_stubs.lua")
local ns = {}
assert(loadfile("addon/GuildLingo/Hidden.lua"))("GuildLingo", ns)
assert(loadfile("addon/GuildLingo/Bridge.lua"))("GuildLingo", ns)
assert(loadfile("addon/GuildLingo/Core.lua"))("GuildLingo", ns)
local Core, Bridge = ns.Core, ns.Bridge

local failures = 0
local function check(cond, msg)
  if not cond then failures = failures + 1; print("FAIL: " .. msg) end
end

-- helpers: read what is currently drawn on the strip back into a message
local function drawnLevels()
  local out = {}
  for i, t in ipairs(Core.textures) do
    local c = t.color
    out[i] = { math.floor(c[1] * 15 + 0.5), math.floor(c[2] * 15 + 0.5), math.floor(c[3] * 15 + 0.5) }
  end
  return out
end
local function drawnChunk()
  local levels = drawnLevels()
  local nib = {}
  for i = 3, #levels do for k = 1, 3 do nib[#nib + 1] = levels[i][k] end end
  local bytes = {}
  for i = 1, #nib, 2 do bytes[#bytes + 1] = nib[i] * 16 + nib[i + 1] end
  local n = bytes[6] * 256 + bytes[7]
  local s = {}
  for i = 8, 7 + n do s[#s + 1] = string.char(bytes[i]) end
  return { seq = bytes[1], part = bytes[4], count = bytes[5], payload = table.concat(s), crcOk =
    Bridge.crc16(bytes, 379) == bytes[380] * 256 + bytes[381], levels = levels }
end
local function drainAll()
  for _ = 1, 200 do Core.Tick(stubs.now); stubs.now = stubs.now + 0.1 end
end

-- scale for physical height
check(Core.ScaleForPhysicalHeight(1440) == 768 / 1440, "scale 1440")
check(Core.ScaleForPhysicalHeight(1080) == 768 / 1080, "scale 1080")
check(Core.strip.ignoreParentScale == true, "strip ignores parent scale")
check(Core.strip.scale == 768 / 1440, "strip scaled for 1440p")
check(#Core.textures == 256, "256 cells")
check(Core.strip.parent == WorldFrame, "strip survives Alt+Z (parented to WorldFrame)")

-- channel keys
check(Core.ChannelKey("CHAT_MSG_GUILD") == "GUILD", "GUILD")
check(Core.ChannelKey("CHAT_MSG_PARTY_LEADER") == "PARTY", "PARTY_LEADER")
check(Core.ChannelKey("CHAT_MSG_RAID_LEADER") == "RAID", "RAID_LEADER")
check(Core.ChannelKey("CHAT_MSG_INSTANCE_CHAT_LEADER") == "INSTANCE", "INSTANCE")
check(Core.ChannelKey("CHAT_MSG_CHANNEL", "Trade - City") == "CHANNEL:Trade - City", "CHANNEL")

-- events registered (calibration + rescale triggers, chat)
for _, e in ipairs({ "PLAYER_LOGIN", "DISPLAY_SIZE_CHANGED", "UI_SCALE_CHANGED", "CHAT_MSG_GUILD", "CHAT_MSG_WHISPER", "CHAT_MSG_CHANNEL", "CHAT_MSG_INSTANCE_CHAT" }) do
  check(Core.eventFrame.events[e], "registered " .. e)
end

-- calibration on login, and sync + level colors drawn as L/15
Core.OnEvent("PLAYER_LOGIN")
Core.Tick(stubs.now) -- calibration is queued first
local cal = drawnChunk()
stubs.now = stubs.now + 0.1
drainAll()
check(cal.crcOk, "calibration crc")
check(cal.payload == Bridge.EncodeMessage("K", { "1", Core.CALIBRATION_TEXT }), "calibration payload")
check(cal.levels[1][1] == 15 and cal.levels[1][2] == 0 and cal.levels[1][3] == 15, "sync cell 1")
check(Core.textures[1].color[1] == 15 / 15 and Core.textures[2].color[2] == 1, "sync drawn as L/15")
local c3 = Core.textures[3].color
check(math.abs(c3[1] * 15 - math.floor(c3[1] * 15 + 0.5)) < 1e-9, "data cell drawn as level/15")

-- secret messages skipped
local before = Core.QueueLength()
local ok = pcall(Core.OnEvent, "CHAT_MSG_PARTY", "SECRET", "Lupita Ruiz")
check(ok and Core.QueueLength() == before, "secret text skipped without error")
ok = pcall(Core.OnEvent, "CHAT_MSG_PARTY", "hola", "SECRET")
check(ok and Core.QueueLength() == before, "secret sender skipped without error")
ok = pcall(Core.OnEvent, "CHAT_MSG_CHANNEL", "hola", "Kiko Paz", "", "", "", "", 0, 2, "SECRET")
check(ok and Core.QueueLength() == before, "secret channel name skipped without error")
Core.OnEvent("CHAT_MSG_PARTY", "espérenme tantito", "Lupita Ruiz")
check(Core.QueueLength() == before + 1, "normal message after secret is queued")
drainAll()

-- Forever names kept whole
Core.OnEvent("CHAT_MSG_GUILD", "nmms wey ya llegue alv", "Ana Torres")
drainAll()
check(drawnChunk().payload == Bridge.EncodeMessage("C", { "GUILD", "Ana Torres", "nmms wey ya llegue alv" }), "full name kept")

-- channel name from arg 9
Core.OnEvent("CHAT_MSG_CHANNEL", "vendo guantes", "Kiko Paz", "", "2. Trade - City", "", "", 0, 2, "Trade - City")
drainAll()
check(drawnChunk().payload == Bridge.EncodeMessage("C", { "CHANNEL:Trade - City", "Kiko Paz", "vendo guantes" }), "channel base name")

-- queue keeps order under burst
local seen, lastDrawAt, minGap = {}, nil, math.huge
local sent0 = Core.sentChunks
for i = 1, 30 do Core.Enqueue("C", { "RAID", "P" .. i, "msg " .. i }) end
local t0 = stubs.now
for k = 0, 70 do
  stubs.now = t0 + k * 0.05
  local s = Core.sentChunks
  Core.Tick(stubs.now)
  if Core.sentChunks > s then
    if lastDrawAt then minGap = math.min(minGap, stubs.now - lastDrawAt) end
    lastDrawAt = stubs.now
    seen[#seen + 1] = drawnChunk().payload
  end
end
check(Core.sentChunks - sent0 == 30, "30 chunks drawn, got " .. (Core.sentChunks - sent0))
check(minGap >= Bridge.HOLD - 1e-6, "no two draws closer than HOLD (" .. minGap .. ")")
local inOrder = true
for i = 1, 30 do
  if seen[i] ~= Bridge.EncodeMessage("C", { "RAID", "P" .. i, "msg " .. i }) then inOrder = false end
end
check(inOrder, "burst delivered in order")
check(Core.QueueLength() == 0, "queue empty after burst")

-- seq increments by one per chunk and wraps
local seqs = {}
for i = 1, 3 do
  Core.Enqueue("C", { "SAY", "a", "x" .. i }); drainAll(); seqs[i] = drawnChunk().seq
end
check(seqs[2] == (seqs[1] + 1) % 256 and seqs[3] == (seqs[2] + 1) % 256, "seq increments")

-- resolution change rescales and re-calibrates
stubs.physH = 1080
Core.OnEvent("DISPLAY_SIZE_CHANGED")
check(Core.strip.scale == 768 / 1080, "rescaled on display change")
check(Core.QueueLength() == 1, "calibration queued on display change")
drainAll()

-- identity: login sends UnitName; own chat line (matching GUID) teaches the full Forever name
local function queuedPayloads()
  local out = {}
  for _ = 1, 50 do
    local before = Core.sentChunks
    Core.Tick(stubs.now); stubs.now = stubs.now + 0.1
    if Core.sentChunks > before then out[#out + 1] = drawnChunk().payload end
  end
  return out
end
local function has(list, v) for _, x in ipairs(list) do if x == v then return true end end return false end
Core.ownName = nil -- as after /reload (fresh addon state)
Core.OnEvent("PLAYER_LOGIN")
local p1 = queuedPayloads()
check(has(p1, Bridge.EncodeMessage("I", { "Ana" })), "identity sent at login")
Core.OnEvent("CHAT_MSG_GUILD", "hola", "Ana Torres", "", "", "", "", 0, 0, "", 0, 7, "Player-1-ANA")
local p2 = queuedPayloads()
check(p2[1] == Bridge.EncodeMessage("I", { "Ana Torres" }), "full name learned from own chat line, sent first")
check(p2[2] == Bridge.EncodeMessage("C", { "GUILD", "Ana Torres", "hola" }), "own chat line still sent")
Core.OnEvent("CHAT_MSG_GUILD", "otra", "Ana Torres", "", "", "", "", 0, 0, "", 0, 8, "Player-1-ANA")
check(#queuedPayloads() == 1, "identity not repeated")

-- WoW does not run OnUpdate on hidden frames, so the queue must be driven by a frame that stays shown
check(Core.eventFrame.scripts.OnUpdate ~= nil, "queue driven by the always-shown event frame")
check(Core.strip.scripts.OnUpdate == nil, "strip has no OnUpdate (it hides itself)")
-- strip only visible while sending
drainAll()
check(Core.strip.shown == false, "strip hidden when idle")
Core.Enqueue("C", { "SAY", "a", "hola" })
Core.Tick(stubs.now)
check(Core.strip.shown == true, "strip shown while sending")
check(drawnChunk().payload == Bridge.EncodeMessage("C", { "SAY", "a", "hola" }), "chunk drawn when shown")
drainAll()
check(Core.strip.shown == false, "hidden again after the hold")
for i = 1, 10 do Core.Enqueue("C", { "RAID", "P", "m" .. i }) end
local hiddenMidBurst = false
for _ = 1, 25 do
  Core.Tick(stubs.now)
  if Core.QueueLength() > 0 and not Core.strip.shown then hiddenMidBurst = true end
  stubs.now = stubs.now + 0.05
end
check(not hiddenMidBurst, "burst stays shown")

-- login fires several screen-setup events at once: only one calibration
drainAll()
Core.OnEvent("PLAYER_LOGIN"); Core.OnEvent("UI_SCALE_CHANGED"); Core.OnEvent("DISPLAY_SIZE_CHANGED")
local cals = 0
for _ = 1, 30 do
  local before = Core.sentChunks
  Core.Tick(stubs.now); stubs.now = stubs.now + 0.1
  if Core.sentChunks > before and drawnChunk().payload:sub(1, 1) == "K" then cals = cals + 1 end
end
check(cals == 1, "one calibration for a burst of setup events, got " .. cals)

-- chat frame geometry for the overlay (physical pixels from the client's top-left)
stubs.physH = 1440
drainAll()
local function nextF()
  for _ = 1, 30 do
    local before = Core.sentChunks
    Core.Tick(stubs.now); stubs.now = stubs.now + 0.1
    if Core.sentChunks > before then
      local p = drawnChunk().payload
      if p:sub(1, 1) == "F" then return p end
    end
  end
end
Core.CheckChatFrame(stubs.now, true)
check(nextF() == Bridge.EncodeMessage("F", { "38", "878", "806", "225", "1" }), "frame geometry sent")
Core.CheckChatFrame(stubs.now + 1)
check(Core.QueueLength() == 0, "only on change")
stubs.cf.alpha = 0
Core.CheckChatFrame(stubs.now + 2)
check(nextF() == Bridge.EncodeMessage("F", { "38", "878", "806", "225", "0" }), "faded chat -> shown 0")
stubs.cf.alpha = 1
stubs.cf.left = "SECRET"
local okF = pcall(Core.CheckChatFrame, stubs.now + 3)
check(okF and Core.QueueLength() == 0, "secret geometry skipped")
stubs.cf.left = 20

-- /tr replies
local function lastT()
  local found
  for _ = 1, 40 do
    local before = Core.sentChunks
    Core.Tick(stubs.now); stubs.now = stubs.now + 0.1
    if Core.sentChunks > before then
      local p = drawnChunk().payload
      if p:sub(1, 1) == "T" then found = p end
    end
  end
  return found
end
drainAll()
Core.lastTarget = nil
SlashCmdList.GUILDLINGOTR("yes! what time?")
check(lastT() == Bridge.EncodeMessage("T", { "GUILD", "yes! what time?" }), "default target guild")
Core.OnEvent("CHAT_MSG_PARTY", "esperen tantito", "Luis Vega", "", "", "", "", 0, 0, "", 0, 9, "Player-2-LUIS")
drainAll()
SlashCmdList.GUILDLINGOTR("ok, coming")
check(lastT() == Bridge.EncodeMessage("T", { "PARTY", "ok, coming" }), "tr uses last speaker channel")
Core.OnEvent("CHAT_MSG_GUILD", "mine", "Ana Torres", "", "", "", "", 0, 0, "", 0, 10, "Player-1-ANA")
drainAll()
SlashCmdList.GUILDLINGOTR("still party")
check(lastT() == Bridge.EncodeMessage("T", { "PARTY", "still party" }), "own lines don't change the target")
Core.OnEvent("CHAT_MSG_WHISPER", "oye", "Neto Rivera", "", "", "", "", 0, 0, "", 0, 11, "Player-3-NETO")
drainAll()
SlashCmdList.GUILDLINGOTR("hey")
check(lastT() == Bridge.EncodeMessage("T", { "WHISPER:Neto Rivera", "hey" }), "reply to whisperer")
SlashCmdList.GUILDLINGOTRG("hola guild")
check(lastT() == Bridge.EncodeMessage("T", { "GUILD", "hola guild" }), "channel commands: g")
SlashCmdList.GUILDLINGOTRR("pull in 5")
check(lastT() == Bridge.EncodeMessage("T", { "RAID", "pull in 5" }), "channel commands: r")
SlashCmdList.GUILDLINGOTRW("Luis Vega want to run a dungeon?")
check(lastT() == Bridge.EncodeMessage("T", { "WHISPER:Luis Vega", "want to run a dungeon?" }), "trw parsing")
local chatBefore = #stubs.chat
SlashCmdList.GUILDLINGOTRW("Luis")
check(Core.QueueLength() == 0 and #stubs.chat > chatBefore, "trw without text shows usage")
SlashCmdList.GUILDLINGOTR("")
check(lastT() == Bridge.EncodeMessage("T", { "WHISPER:Luis Vega", "want to run a dungeon?" }), "retry resends last")
stubs.timers, stubs.opened, stubs.editBox.attrs = {}, {}, {}
SlashCmdList.GUILDLINGOTRP("brb")
check(#stubs.opened == 0, "chat not opened inside the command")
stubs.runTimers()
check(#stubs.opened == 1 and stubs.editBox.attrs.chatType == "PARTY" and stubs.editBox.headerUpdated, "open chat called next frame")
stubs.editBox.attrs = {}
SlashCmdList.GUILDLINGOTRW("Luis Vega hi")
stubs.runTimers()
check(stubs.editBox.attrs.chatType == "WHISPER" and stubs.editBox.attrs.tellTarget == "Luis Vega", "whisper chat opened to target")
stubs.openFails = true
SlashCmdList.GUILDLINGOTRG("x y")
local okOpen = pcall(stubs.runTimers)
check(okOpen, "open chat errors are caught")
stubs.openFails = false
drainAll()

-- /gl status
SlashCmdList.GUILDLINGO("")
check(#stubs.chat > 0 and stubs.chat[#stubs.chat]:find("queue=0") ~= nil, "/gl prints status")

if failures > 0 then print(failures .. " failure(s)"); os.exit(1) end
print("OK core")
