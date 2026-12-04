-- GuildLingo core: captures chat and draws it as a pixel strip for the
-- GuildLingo desktop app to read. Draws one chunk every Bridge.HOLD seconds.
local _, ns = ...
ns.Core = ns.Core or {}
local Core, Bridge = ns.Core, ns.Bridge

Core.CALIBRATION_TEXT = "GuildLingo calibración ñ 한국어 € 0123456789"
Core.sentChunks = 0

local queue, head, tail = {}, 1, 0 -- FIFO of 381-byte chunk arrays (explicit indices: # is unreliable with holes)
local nextSeq, nextMsgId = 0, 0
local lastDraw = nil

local REPLYABLE = { GUILD = true, OFFICER = true, PARTY = true, RAID = true, INSTANCE = true,
  WHISPER = true, SAY = true }

local CHANNEL_KEYS = {
  CHAT_MSG_GUILD = "GUILD",
  CHAT_MSG_OFFICER = "OFFICER",
  CHAT_MSG_PARTY = "PARTY",
  CHAT_MSG_PARTY_LEADER = "PARTY",
  CHAT_MSG_RAID = "RAID",
  CHAT_MSG_RAID_LEADER = "RAID",
  CHAT_MSG_RAID_WARNING = "RAID_WARNING",
  CHAT_MSG_INSTANCE_CHAT = "INSTANCE",
  CHAT_MSG_INSTANCE_CHAT_LEADER = "INSTANCE",
  CHAT_MSG_WHISPER = "WHISPER",
  CHAT_MSG_WHISPER_INFORM = "WHISPER_INFORM",
  CHAT_MSG_SAY = "SAY",
  CHAT_MSG_YELL = "YELL",
  CHAT_MSG_EMOTE = "EMOTE",
}

function Core.ScaleForPhysicalHeight(h)
  return 768 / h
end

function Core.ChannelKey(event, channelBaseName)
  if event == "CHAT_MSG_CHANNEL" then
    return "CHANNEL:" .. (channelBaseName or "")
  end
  return CHANNEL_KEYS[event]
end

function Core.QueueLength()
  return tail - head + 1
end

function Core.Enqueue(kind, fields)
  local payload = Bridge.EncodeMessage(kind, fields)
  local chunks = Bridge.SplitIntoChunks(payload, nextMsgId, nextSeq)
  nextMsgId = (nextMsgId + 1) % 65536
  nextSeq = (nextSeq + #chunks) % 256
  for i = 1, #chunks do
    tail = tail + 1
    queue[tail] = chunks[i]
  end
end

-- ---------------------------------------------------------------------------
-- The strip: 256 cells in one row at the top-left, exactly CELL_PX physical
-- pixels each. Parented to WorldFrame so hiding the UI (Alt+Z) keeps it.
-- ---------------------------------------------------------------------------
local strip = CreateFrame("Frame", "GuildLingoStrip", WorldFrame)
Core.strip = strip
strip:SetIgnoreParentScale(true)
strip:SetFrameStrata("TOOLTIP")
strip:SetFrameLevel(10000)
strip:SetPoint("TOPLEFT", WorldFrame, "TOPLEFT", 0, 0)
strip:SetSize(Bridge.CELLS * Bridge.CELL_PX, Bridge.CELL_PX)

Core.textures = {}
for i = 1, Bridge.CELLS do
  local t = strip:CreateTexture(nil, "OVERLAY")
  t:SetSize(Bridge.CELL_PX, Bridge.CELL_PX)
  t:SetPoint("TOPLEFT", strip, "TOPLEFT", (i - 1) * Bridge.CELL_PX, 0)
  if t.SetSnapToPixelGrid then
    t:SetSnapToPixelGrid(false)
    t:SetTexelSnappingBias(0)
  end
  t:SetColorTexture(0, 0, 0, 1)
  Core.textures[i] = t
end

local function rescale()
  local _, physH = GetPhysicalScreenSize()
  strip:SetScale(Core.ScaleForPhysicalHeight(physH))
end
rescale()
strip:Hide() -- only visible while a chunk is being sent

local function setCell(i, r, g, b)
  Core.textures[i]:SetColorTexture(r / 15, g / 15, b / 15, 1)
end

local function draw(bytes)
  setCell(1, Bridge.SYNC[1][1], Bridge.SYNC[1][2], Bridge.SYNC[1][3])
  setCell(2, Bridge.SYNC[2][1], Bridge.SYNC[2][2], Bridge.SYNC[2][3])
  local cells = Bridge.BytesToLevels(bytes)
  for i = 1, #cells do
    local c = cells[i]
    setCell(i + 2, c[1], c[2], c[3])
  end
  Core.sentChunks = Core.sentChunks + 1
end

function Core.Tick(now)
  if head > tail then
    -- nothing left to send: hide once the last chunk has been up long enough to be read
    if strip:IsShown() and (not lastDraw or now - lastDraw >= Bridge.HOLD - 1e-6) then
      strip:Hide()
    end
    return
  end
  if lastDraw and now - lastDraw < Bridge.HOLD - 1e-6 then
    return
  end
  strip:Show()
  draw(queue[head])
  queue[head] = nil
  head = head + 1
  if head > tail then
    queue, head, tail = {}, 1, 0
  end
  lastDraw = now
end


-- ---------------------------------------------------------------------------
-- Events
-- ---------------------------------------------------------------------------
local lastCalibration = nil
local function calibrate()
  -- login fires PLAYER_LOGIN, UI_SCALE_CHANGED and DISPLAY_SIZE_CHANGED together: send one calibration
  local now = GetTime()
  if lastCalibration and now - lastCalibration < 2 then
    return
  end
  lastCalibration = now
  Core.Enqueue("K", { "1", Core.CALIBRATION_TEXT })
end

local function sendIdentity(name)
  if type(name) == "string" and name ~= "" and name ~= Core.ownName then
    Core.ownName = name
    Core.Enqueue("I", { name })
  end
end

function Core.OnEvent(event, text, sender, _, _, _, _, _, _, channelBaseName, _, _, guid)
  if event == "PLAYER_LOGIN" then
    calibrate()
    sendIdentity(UnitName("player"))
    Core.CheckChatFrame(GetTime(), true)
    return
  elseif event == "DISPLAY_SIZE_CHANGED" or event == "UI_SCALE_CHANGED" then
    rescale()
    calibrate()
    return
  end
  -- In dungeons and raids chat payloads are secret values; touching them errors.
  if issecretvalue and (issecretvalue(text) or issecretvalue(sender) or issecretvalue(channelBaseName) or issecretvalue(guid)) then
    return
  end
  local key = Core.ChannelKey(event, channelBaseName)
  if not key or type(text) ~= "string" then
    return
  end
  -- Forever has no realms: names are "First Surname"; keep them whole.
  -- Learn the player's exact chat name from their own lines (matching GUID), so the app can skip them.
  if guid and guid == UnitGUID("player") and sender and sender ~= "" then
    sendIdentity(sender)
  end
  Core.Enqueue("C", { key, sender or "", text })
  if not (guid and guid == UnitGUID("player")) and REPLYABLE[key] then
    Core.lastTarget = (key == "WHISPER") and ("WHISPER:" .. (sender or "")) or key
  end
end

-- ---------------------------------------------------------------------------
-- Chat frame position for the overlay (physical pixels from the client's top-left)
-- ---------------------------------------------------------------------------
local lastFrame, lastFrameCheck = nil, nil

function Core.ChatFrameGeometry()
  local f = DEFAULT_CHAT_FRAME
  if not f then return nil end
  local left, top, w, h = f:GetLeft(), f:GetTop(), f:GetWidth(), f:GetHeight()
  local scale, alpha, visible = f:GetEffectiveScale(), f:GetEffectiveAlpha(), f:IsVisible()
  for _, v in ipairs({ left, top, w, h, scale, alpha }) do
    if v == nil or (issecretvalue and issecretvalue(v)) or type(v) ~= "number" then return nil end
  end
  local _, physH = GetPhysicalScreenSize()
  local k = scale * physH / 768
  local function r(x) return tostring(math.floor(x + 0.5)) end
  return { r(left * k), r(physH - top * k), r(w * k), r(h * k), (visible and alpha > 0.05) and "1" or "0" }
end

function Core.CheckChatFrame(now, force)
  if not force and lastFrameCheck and now - lastFrameCheck < 0.5 then return end
  lastFrameCheck = now
  local ok, geo = pcall(Core.ChatFrameGeometry)
  if not ok or not geo then return end
  local key = table.concat(geo, ",")
  if force or key ~= lastFrame then
    lastFrame = key
    Core.Enqueue("F", geo)
  end
end

local events = CreateFrame("Frame")
Core.eventFrame = events
for _, e in ipairs({ "PLAYER_LOGIN", "DISPLAY_SIZE_CHANGED", "UI_SCALE_CHANGED", "CHAT_MSG_CHANNEL" }) do
  events:RegisterEvent(e)
end
for e in pairs(CHANNEL_KEYS) do
  events:RegisterEvent(e)
end
events:SetScript("OnEvent", function(_, event, ...)
  Core.OnEvent(event, ...)
end)
-- Drives the send queue. Not on the strip: WoW stops OnUpdate on hidden frames.
events:SetScript("OnUpdate", function()
  local now = GetTime()
  Core.CheckChatFrame(now)
  Core.Tick(now)
end)

-- ---------------------------------------------------------------------------
-- /tr: type English, get the translation on the clipboard (the app does the
-- translating), with WoW's chat box opened on the right channel. Nothing is sent
-- automatically: the player presses Ctrl+V and Enter.
-- ---------------------------------------------------------------------------
local CHAT_TYPES = { GUILD = "GUILD", OFFICER = "OFFICER", PARTY = "PARTY", RAID = "RAID",
  INSTANCE = "INSTANCE_CHAT", SAY = "SAY" }

local function say(msg)
  DEFAULT_CHAT_FRAME:AddMessage("|cff5ec8b8GuildLingo|r: " .. msg)
end

local function openChat(target)
  C_Timer.After(0, function()
    pcall(function()
      if ChatFrameUtil and ChatFrameUtil.OpenChat then
        ChatFrameUtil.OpenChat("")
      elseif ChatFrame_OpenChat then
        ChatFrame_OpenChat("")
      end
      local eb = ChatEdit_GetActiveWindow and ChatEdit_GetActiveWindow()
      if not eb then return end
      local whisperTo = target:match("^WHISPER:(.+)$")
      if whisperTo then
        eb:SetAttribute("chatType", "WHISPER")
        eb:SetAttribute("tellTarget", whisperTo)
      else
        eb:SetAttribute("chatType", CHAT_TYPES[target] or "GUILD")
      end
      if ChatEdit_UpdateHeader then ChatEdit_UpdateHeader(eb) end
    end)
  end)
end

function Core.Reply(target, text)
  text = (text or ""):match("^%s*(.-)%s*$")
  if text == "" then
    if not Core.lastRequest then
      say("type /tr followed by your message in English")
      return
    end
    target, text = Core.lastRequest[1], Core.lastRequest[2]
  end
  Core.lastRequest = { target, text }
  Core.Enqueue("T", { target, text })
  openChat(target)
end

SLASH_GUILDLINGOTR1 = "/tr"
SlashCmdList.GUILDLINGOTR = function(msg) Core.Reply(Core.lastTarget or "GUILD", msg) end
for cmd, target in pairs({ G = "GUILD", O = "OFFICER", P = "PARTY", R = "RAID", I = "INSTANCE", S = "SAY" }) do
  _G["SLASH_GUILDLINGOTR" .. cmd .. "1"] = "/tr" .. cmd:lower()
  SlashCmdList["GUILDLINGOTR" .. cmd] = function(msg) Core.Reply(target, msg) end
end
SLASH_GUILDLINGOTRW1 = "/trw"
SlashCmdList.GUILDLINGOTRW = function(msg)
  -- Forever names are "First Surname": the first two words are the name
  local first, last, text = (msg or ""):match("^%s*(%S+)%s+(%S+)%s+(.-)%s*$")
  if not first or text == "" then
    say("usage: /trw First Surname your message")
    return
  end
  Core.Reply("WHISPER:" .. first .. " " .. last, text)
end

-- ---------------------------------------------------------------------------
-- /gl
-- ---------------------------------------------------------------------------
SLASH_GUILDLINGO1 = "/gl"
SlashCmdList.GUILDLINGO = function()
  local _, physH = GetPhysicalScreenSize()
  DEFAULT_CHAT_FRAME:AddMessage(("GuildLingo: queue=%d sent=%d scale ok (%dp)"):format(
    Core.QueueLength(), Core.sentChunks, physH))
end
