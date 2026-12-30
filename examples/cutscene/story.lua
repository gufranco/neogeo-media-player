local function number_from(name)
    return assert(tonumber(os.getenv(name)), name .. " must be a number")
end

local BOOT = number_from("STORY_BOOT_FIELDS")
local FILM = number_from("STORY_FILM_FIELDS")
local HELD = 6
local SETTLED = 90
local MIDWAY = math.floor(FILM / 2)

local ports = manager.machine.ioport.ports
local screen = manager.machine.screens[":screen"]

local function button(name)
    for _, port in pairs(ports) do
        for label, field in pairs(port.fields) do
            if label == name then
                return field
            end
        end
    end
    error("this machine has no " .. name)
end

local START = button("P1 Start")
local SKIP = button("P1 A")

local skipped = BOOT + HELD + MIDWAY
local replayed = skipped + SETTLED
local ended = replayed + HELD + FILM + SETTLED

local shots = {
    [BOOT] = "title",
    [skipped] = "playing",
    [replayed] = "skipped",
    [replayed + HELD + MIDWAY] = "replaying",
    [ended] = "finished",
    [ended + SETTLED] = "still",
}
local presses = { [BOOT + 1] = START, [skipped + 1] = SKIP, [replayed + 1] = START }
local field = 0

story_notifier = emu.add_machine_frame_notifier(function()
    field = field + 1
    if shots[field] then
        screen:snapshot(shots[field] .. ".png")
    end
    if presses[field] then
        presses[field]:set_value(1)
    end
    if presses[field - HELD] then
        presses[field - HELD]:clear_value()
    end
end)
