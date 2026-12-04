-- Minimal fakes of the WoW API used by Core.lua.
local stubs = { now = 0, chat = {}, frames = {}, physW = 2560, physH = 1440 }

local function newTexture()
  local t = { color = nil }
  function t:SetColorTexture(r, g, b, a) self.color = { r, g, b, a } end
  function t:SetPoint() end
  function t:SetSize() end
  function t:SetSnapToPixelGrid() end
  function t:SetTexelSnappingBias() end
  function t:Show() end
  return t
end

function CreateFrame(kind, name, parent)
  local f = { scripts = {}, events = {}, textures = {}, scale = 1, parent = parent }
  function f:SetIgnoreParentScale(v) self.ignoreParentScale = v end
  function f:SetScale(s) self.scale = s end
  function f:SetPoint(...) self.point = { ... } end
  function f:SetSize(w, h) self.w, self.h = w, h end
  function f:SetFrameStrata(s) self.strata = s end
  function f:SetFrameLevel() end
  function f:Show() self.shown = true end
  function f:Hide() self.shown = false end
  function f:IsShown() return self.shown == true end
  function f:SetScript(n, fn) self.scripts[n] = fn end
  function f:RegisterEvent(e) self.events[e] = true end
  function f:CreateTexture() local t = newTexture(); table.insert(self.textures, t); return t end
  table.insert(stubs.frames, f)
  return f
end

UIParent = CreateFrame("Frame")
WorldFrame = CreateFrame("Frame")
function GetPhysicalScreenSize() return stubs.physW, stubs.physH end
function GetTime() return stubs.now end
SlashCmdList = {}
stubs.cf = { left = 20, top = 300, width = 430, height = 120, scale = 1, alpha = 1, visible = true }
DEFAULT_CHAT_FRAME = {
  AddMessage = function(_, msg) table.insert(stubs.chat, msg) end,
  GetLeft = function() return stubs.cf.left end,
  GetTop = function() return stubs.cf.top end,
  GetWidth = function() return stubs.cf.width end,
  GetHeight = function() return stubs.cf.height end,
  GetEffectiveScale = function() return stubs.cf.scale end,
  GetEffectiveAlpha = function() return stubs.cf.alpha end,
  IsVisible = function() return stubs.cf.visible end,
}
function issecretvalue(v) return v == "SECRET" end
function UnitName() return "Ana" end
stubs.timers, stubs.opened = {}, {}
C_Timer = { After = function(_, fn) table.insert(stubs.timers, fn) end }
stubs.editBox = { attrs = {} }
function stubs.editBox:SetAttribute(k, v) self.attrs[k] = v end
function ChatFrame_OpenChat(text) table.insert(stubs.opened, text); if stubs.openFails then error("boom") end end
function ChatEdit_GetActiveWindow() return stubs.editBox end
function ChatEdit_UpdateHeader(eb) eb.headerUpdated = true end
function stubs.runTimers() local t = stubs.timers; stubs.timers = {}; for _, f in ipairs(t) do f() end end
function UnitGUID() return "Player-1-ANA" end

return stubs
