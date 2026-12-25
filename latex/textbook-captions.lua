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

-- Print selected, unmodified regions of a screenshot at column width. Values
-- are pixel margins (left, bottom, right, top), in the source PNG's 72 dpi
-- coordinate system. The web edition continues to show the complete image.
local function screenshot_details(block, latex)
  local views
  block:walk({ Image = function(image) views = image.attributes['pdf-details'] end })
  if not views then return latex end
  local options = {}
  for view in views:gmatch('[^;]+') do
    local l, b, r, t = view:match('^(%d+),(%d+),(%d+),(%d+)$')
    assert(l and b and r and t, 'invalid pdf-details screenshot margins')
    table.insert(options, ('trim=%sbp %sbp %sbp %sbp,clip'):format(l, b, r, t))
  end
  assert(#options > 0, 'empty pdf-details screenshot margins')
  return latex:gsub('(\\includegraphics)%[([^%]]*)%](%b{})', function(cmd, opts, path)
    local details = {}
    for _, option in ipairs(options) do
      table.insert(details, cmd .. '[' .. option .. ',' .. opts .. ']' .. path)
    end
    return table.concat(details, '\n\\par\\smallskip\n')
  end, 1)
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
      if use_text_flow(block) then
        local latex = pandoc.write(pandoc.Pandoc({block}), 'latex')
        latex = latex:gsub('\\begin{figure}', '\\begin{figure}[H]', 1)
        latex = screenshot_details(block, latex)
        block = pandoc.RawBlock('latex', latex)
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
