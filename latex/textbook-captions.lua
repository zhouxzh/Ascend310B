local function title(block, wrapper, prefix)
  if not block or block.t ~= 'Para' or #block.content ~= 1 then return nil end
  local styled = block.content[1]
  if styled.t ~= wrapper then return nil end
  local inlines = styled.content
  if #inlines == 0 or inlines[1].t ~= 'Str' then return nil end
  local text, count = inlines[1].text:gsub('^' .. prefix .. '%d+　', '', 1)
  if count == 0 then return nil end
  if text == '' then inlines:remove(1) else inlines[1].text = text end
  return { pandoc.Plain(inlines) }
end

-- A manuscript can keep a figure at its source position when it needs to
-- remain with the surrounding explanation rather than float between blocks.
local function use_text_flow(block)
  local selected = false
  block:walk({ Image = function(image)
    if image.classes:includes('text-flow') then selected = true end
  end })
  return selected
end

-- The book's printable width is 143 mm. Explicit Markdown image widths
-- otherwise override graphicx's default width limit and can enter the margin.
function Image(image)
  local width = image.attributes.width
  if not width then return image end
  local value, unit = width:match('^([%d.]+)([%a]+)$')
  local factors = { mm = 1, cm = 10, ['in'] = 25.4, pt = 25.4 / 72, px = 25.4 / 96 }
  if value and factors[unit] and tonumber(value) * factors[unit] > 143 then
    image.attributes.width = '143mm'
  end
  return image
end

-- Print selected regions at column width. Margins are left, bottom, right,
-- top in PDF points (equal to source pixels for a 72 dpi image). The web
-- edition shows the original image. Large panels get separate float pages.
local function print_views(block)
  local regions, panels, width
  block:walk({ Image = function(image)
    regions = image.attributes['pdf-details']
    panels = image.attributes['pdf-panels']
    width = image.attributes['pdf-width']
  end })
  local views = panels or regions
  if not views then return nil, false end
  local options = {}
  for view in views:gmatch('[^;]+') do
    local l, b, r, t = view:match('^(%d+),(%d+),(%d+),(%d+)$')
    assert(l and b and r and t, 'invalid PDF crop margins')
    table.insert(options, ('trim=%sbp %sbp %sbp %sbp,clip'):format(l, b, r, t))
  end
  assert(#options > 0, 'empty PDF crop margins')
  if width then
    local mm = width:match('^(%d+%.?%d*)mm$')
    assert(mm and tonumber(mm) > 0 and tonumber(mm) <= 143, 'PDF crop width must fit the text column')
  end
  return options, panels ~= nil, width
end

local function format_figure(block, placement, options, panels, width)
  local latex = pandoc.write(pandoc.Pandoc({block}), 'latex')
  if placement then
    latex = latex:gsub('\\begin{figure}', '\\begin{figure}[' .. placement .. ']', 1)
  end
  if not options then return latex end

  local continued = {}
  local count
  latex, count = latex:gsub('(\\includegraphics)%[([^%]]*)%](%b{})', function(cmd, opts, path)
    if width then
      opts = 'width=' .. width .. ',' .. opts:gsub('width=[^,]+,?', '', 1)
    end
    local details = {}
    for _, option in ipairs(options) do
      table.insert(details, cmd .. '[' .. option .. ',' .. opts .. ']' .. path)
    end
    if panels then
      for i = 2, #details do
        table.insert(continued, table.concat({
          '\\begin{figure}[p]', '\\ContinuedFloat', '\\centering', details[i],
          '\\caption[]{续}', '\\end{figure}',
        }, '\n'))
      end
      return details[1]
    end
    return table.concat(details, '\n\\par\\smallskip\n')
  end, 1)
  assert(count == 1, 'PDF crop has no image to trim')
  if #continued > 0 then
    latex = latex .. '\n' .. table.concat(continued, '\n')
  end
  return latex
end

function Blocks(blocks)
  local result = pandoc.List()
  local index = 1
  while index <= #blocks do
    local block = blocks[index]
    local next_block = blocks[index + 1]
    if block.t == 'Figure' then
      local caption = title(next_block, 'Emph', '图')
      if caption then
        block.caption.long = caption
        index = index + 1
      end
      local options, panels, width = print_views(block)
      local placement = panels and 'p' or (use_text_flow(block) and 'H' or nil)
      if placement or options then
        block = pandoc.RawBlock('latex', format_figure(block, placement, options, panels, width))
      end
    elseif next_block and next_block.t == 'Table' then
      local caption = title(block, 'Strong', '表')
      if caption then
        next_block.caption.long = caption
        block = next_block
        index = index + 1
      end
    elseif block.t == 'CodeBlock' and block.classes:includes('mermaid') then
      local caption = title(next_block, 'Emph', '图')
      if caption then
        result:insert(block)
        local contents = pandoc.write(pandoc.Pandoc(caption), 'latex'):gsub('%s+$', '')
        block = pandoc.RawBlock('latex', '\\captionof{figure}{' .. contents .. '}')
        index = index + 1
      end
    end
    if block.t == 'Table' and #block.caption.long == 0 and not block.caption.short then
      result:insert(pandoc.RawBlock('latex', '\\begingroup\\def\\LTcaptype{unnumberedtable}'))
      result:insert(block)
      result:insert(pandoc.RawBlock('latex', '\\endgroup'))
    else
      result:insert(block)
    end
    index = index + 1
  end
  return result
end
