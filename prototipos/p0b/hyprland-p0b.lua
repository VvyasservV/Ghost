-- P0b: configuración mínima de Hyprland 0.57.2 anidado (laboratorio en Toolbox).
-- No es la configuración del usuario ni la sustituye. La carga lanzar.sh con `Hyprland -c`.
-- Atajos con ALT para no chocar con los SUPER de la sesión real.

hl.monitor({ output = "", mode = "1600x1000", position = "auto", scale = 1 })

-- Superficies de prueba, igual que en P0a parte 2
hl.window_rule({ name = "ghost-p0b-ventana", match = { class = "^ghost-p0a$" }, float = true, no_screen_share = true })
hl.layer_rule({ name = "ghost-p0b-capa", match = { namespace = "^ghost-p1-qs$" }, no_screen_share = true })

local mod = "ALT"
hl.bind(mod .. " + Return", hl.dsp.exec_cmd("kitty"))
hl.bind(mod .. " + Q", hl.dsp.window.close())
hl.bind(mod .. " + V", hl.dsp.window.float({ action = "toggle" }))
hl.bind(mod .. " + S", hl.dsp.workspace.toggle_special("magic"))
hl.bind(mod .. " + SHIFT + S", hl.dsp.window.move({ workspace = "special:magic" }))
for i = 1, 4 do
    hl.bind(mod .. " + " .. i, hl.dsp.focus({ workspace = i }))
    hl.bind(mod .. " + SHIFT + " .. i, hl.dsp.window.move({ workspace = i }))
end
