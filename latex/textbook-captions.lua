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

-- A row of inline panels can share the next figure caption.
local function panel_row(block)
  if block.t ~= 'Para' or #block.content < 3 then return false end
  local first = block.content[1]
  if first.t ~= 'Image' or not first.classes:includes('figure-group') then return false end
  for _, inline in ipairs(block.content) do
    if inline.t ~= 'Image' and inline.t ~= 'Space' and inline.t ~= 'SoftBreak' then return false end
  end
  return true
end

local function cover_brand_names(latex, panels)
  local index = 0
  return latex:gsub('(\\includegraphics%[[^%]]+%]%b{})', function(graphic)
    index = index + 1
    local cover = panels[index].attributes['data-brand-cover']
    if not cover then return graphic end
    local fills = {}
    for polygon in cover:gmatch('[^;]+') do
      local color, coordinates = polygon:match('^(%x%x%x%x%x%x):([%d,%s]+)$')
      assert(color and coordinates, 'invalid brand cover')
      local points = {}
      for x, y in coordinates:gmatch('(%d+),(%d+)') do
        assert(tonumber(x) <= 100 and tonumber(y) <= 100, 'brand cover outside the photograph')
        points[#points + 1] = ('(%.2f,%.2f)'):format(tonumber(x) / 100, 1 - tonumber(y) / 100)
      end
      assert(#points >= 3, 'brand cover needs at least three points')
      fills[#fills + 1] = '\\definecolor{photoCover}{HTML}{' .. color .. '}' ..
        '\\fill[photoCover] ' .. table.concat(points, ' -- ') .. ' -- cycle;'
    end
    return '\\begin{tikzpicture}[baseline=(photo.south)]\n' ..
      '\\node[anchor=south west,inner sep=0,outer sep=0] (photo) at (0,0) {' .. graphic .. '};\n' ..
      '\\begin{scope}[x={(photo.south east)},y={(photo.north west)}]\n' ..
      table.concat(fills, '\n') .. '\n\\end{scope}\n\\end{tikzpicture}'
  end)
end

local function panel_column(image, index, compact)
  local width = tonumber((image.attributes.width or ''):match('^(%d+)%%$'))
  assert(width and width > 0 and width < 100, 'grouped image requires a percentage width')
  local panel = image:clone()
  panel.attributes.width = '100%'
  local picture = pandoc.write(pandoc.Pandoc({pandoc.Plain({panel})}), 'latex'):gsub('%s+$', '')
  local name = pandoc.write(pandoc.Pandoc({pandoc.Plain(image.caption)}), 'latex'):gsub('%s+$', '')
  local label = string.char(string.byte('a') + index - 1)
  return table.concat({
    ('\\begin{minipage}[t]{%.2f\\linewidth}'):format(width / 100),
    '\\vspace{0pt}',
    compact and '' or '\\noindent{\\normalsize\\bfseries (' .. label .. ')}\\par\\smallskip',
    '\\centering',
    picture,
    '\\par\\smallskip',
    '{\\normalsize ' .. (compact and '(' .. label .. ') ' or '') .. name .. '\\par}',
    '\\end{minipage}',
  }, '\n')
end

function Blocks(blocks)
  local result = pandoc.List()
  local index = 1
  while index <= #blocks do
    local block = blocks[index]
    local next_block = blocks[index + 1]
    if panel_row(block) then
      local caption = assert(title(next_block, 'Emph', '图'), 'grouped figure requires a numbered caption')
      local labels = {}
      local panels = {}
      local columns = {}
      for _, inline in ipairs(block.content) do
        if inline.t == 'Image' then
          panels[#panels + 1] = inline
          columns[#columns + 1] = panel_column(inline, #panels, panels[1].classes:includes('view-grid'))
          if inline.identifier ~= '' then
            assert(inline.identifier:match('^[%w:_.%-]+$'), 'invalid grouped figure identifier')
            labels[#labels + 1] = '\\label{' .. inline.identifier .. '}'
          end
        end
      end
      if panels[1].classes:includes('view-grid') then
        assert(#columns == 8, 'view grid requires four rows of two')
        local rows = {}
        for i = 1, 8, 2 do
          rows[#rows + 1] = columns[i] .. '\\hspace{4mm}' .. columns[i + 1]
        end
        columns = {'\\centering\n' .. table.concat(rows, '\n\\par\\smallskip\n')}
      elseif panels[1].classes:includes('map-grid') then
        assert(#columns == 8, 'map grid requires two rows of four')
        columns = {table.concat(columns, '\n\\hfill\n', 1, 4) .. '\n\\par\\medskip\n'
          .. table.concat(columns, '\n\\hfill\n', 5, 8)}
      end
      local row = pandoc.RawBlock('latex', table.concat(columns, '\n\\hfill\n') ..
        '\n\\captionsetup{justification=centering}')
      local latex = format_figure(pandoc.Figure({row}, pandoc.Caption(caption)), 'H')
      latex = cover_brand_names(latex, panels)
      latex = latex:gsub('\\end{figure}', table.concat(labels) .. '\n\\end{figure}', 1)
      block = pandoc.RawBlock('latex', latex)
      index = index + 1
    elseif block.t == 'Figure' then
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
