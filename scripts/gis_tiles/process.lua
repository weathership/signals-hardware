-- Focus extract only. Oceans and country fill come from the low-zoom world tiles.
-- Colors are not stored here. OpenLayers paints the dark style.

node_keys = { "place" }

local road_zoom = {
  motorway = 5, trunk = 6, primary = 7, secondary = 9,
  tertiary = 11, unclassified = 12, residential = 12,
  motorway_link = 7, trunk_link = 8, primary_link = 9,
  living_street = 13, service = 14, track = 14
}
local place_zoom = {
  city = 4, town = 7, village = 10, hamlet = 12,
  suburb = 11, neighbourhood = 13, locality = 12
}

function init_function() end
function exit_function() end

local function road(kind)
  local zoom = road_zoom[kind]
  if zoom == nil then return end
  Layer("transportation", false)
  Attribute("class", kind)
  local name = Find("name")
  if name ~= "" then Attribute("name", name) end
  MinZoom(zoom)
end

function way_function()
  road(Find("highway"))
  local railway = Find("railway")
  if railway == "rail" then
    Layer("transportation", false)
    Attribute("class", "rail")
    MinZoom(8)
  end
  local waterway = Find("waterway")
  if waterway == "river" or waterway == "canal" then
    Layer("water", false)
    Attribute("class", waterway)
    MinZoom(8)
  elseif waterway == "stream" then
    Layer("water", false)
    Attribute("class", "stream")
    MinZoom(12)
  end
  if Find("natural") == "water" or Find("landuse") == "reservoir" or Find("water") ~= "" then
    Layer("water", true)
    Attribute("class", "water")
    MinZoom(6)
  end
  if Find("building") ~= "" then
    Layer("building", true)
    MinZoom(13)
  end
  if Find("boundary") == "administrative" then
    local level = Find("admin_level")
    if level == "4" or level == "2" then
      Layer("boundary", false)
      Attribute("admin_level", level)
      MinZoom(level == "2" and 4 or 6)
    end
  end
end

function node_function()
  local place = Find("place")
  local zoom = place_zoom[place]
  if zoom == nil then return end
  local name = Find("name")
  if name == "" then return end
  Layer("place", false)
  Attribute("class", place)
  Attribute("name", name)
  MinZoom(zoom)
end
