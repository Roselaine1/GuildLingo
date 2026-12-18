-- Hidden values: in fights and some instances WoW hands addons "secret" values, which can be
-- passed along but not read, compared or joined (doing so errors). These helpers tell them apart,
-- so an addon treats a hidden value as "not known yet" instead of breaking.
-- One copy is shared by several addons: StealthCombatUI/shared/kit/Hidden.lua is the original,
-- and StealthCombatUI/shared/sync.py copies it into the others. Edit it there.
local _, ns = ...
local pcall, rawget, type = pcall, rawget, type

local H = {}
ns.Hidden = H

-- true when v is a value the game hides from addons right now
function H.Is(v)
    if v == nil then return false end
    local can = rawget(_G, "canaccessvalue")       -- the newer check, where the client has it
    if can then
        local ok, res = pcall(can, v)
        if ok then return not res end
    end
    local is = rawget(_G, "issecretvalue")
    if is then
        local ok, res = pcall(is, v)
        if ok then return res == true end
    end
    return false
end

-- the value itself, or nil when it's hidden
function H.Value(v)
    if H.Is(v) then return nil end
    return v
end

-- a readable number, else nil
function H.Num(v)
    if H.Is(v) or type(v) ~= "number" then return nil end
    return v
end

-- a readable, non-empty string, else nil
function H.Str(v)
    if H.Is(v) or type(v) ~= "string" or v == "" then return nil end
    return v
end

-- calls a game function safely: nil if it errors, and hidden results come back as nil
function H.Call(fn, ...)
    if type(fn) ~= "function" then return nil end
    local ok, a, b, c, d, e, f, g, h = pcall(fn, ...)
    if not ok then return nil end
    return H.Value(a), H.Value(b), H.Value(c), H.Value(d), H.Value(e), H.Value(f), H.Value(g), H.Value(h)
end
