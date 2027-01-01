function Link(el)
  local target = el.target

  if target:match('^%a[%w+.-]*:') then
    return nil
  end

  local fragment = target:match('^[^#]+%.md#(.+)$')
  if fragment then
    el.target = '#' .. fragment
    return el
  end
end

local force_next_figure_here = false

function RawBlock(el)
  if el.format == 'html' then
    local lines = el.text:match('^%s*<!%-%-%s*pdf%-needspace:%s*(%d+)%s*%-%->%s*$')
    if lines then
      return pandoc.RawBlock('latex', '\\Needspace{' .. lines .. '\\baselineskip}')
    end
  end
  if el.format == 'html' and el.text:match('^%s*<!%-%-%s*pdf%-page%-break%s*%-%->%s*$') then
    return pandoc.RawBlock('latex', '\\clearpage')
  end

  if el.format == 'html' and el.text:match('^%s*<!%-%-%s*pdf%-figure%-here%s*%-%->%s*$') then
    force_next_figure_here = true
    return {}
  end
end

function Figure(el)
  if not force_next_figure_here then
    return nil
  end

  force_next_figure_here = false
  local latex = pandoc.write(pandoc.Pandoc({ el }), 'latex')
  latex = latex:gsub('\\begin{figure}', '\\begin{figure}[H]', 1)
  -- Raw figures bypass --extract-media. Keep their original relative paths
  -- for the part-specific graphicspath in book.tex.
  return pandoc.RawBlock('latex', latex)
end

local function is_manual_heading_number(text)
  local part_count = 0

  for part in text:gmatch('[^.]+') do
    if not part:match('^%d+$') then
      return false
    end

    part_count = part_count + 1
  end

  return part_count >= 2
end

-- Plugin appendices contain long tool names and narrow comparison tables.
-- Keep these settings local to each inline span or the next longtable.
function Pandoc(doc)
  if FORMAT ~= 'latex' then return nil end
  if doc.meta.pdfCompactListings == true then
    doc = doc:walk({ CodeBlock = function(el)
      local _, newline_count = el.text:gsub('\n', '')
      local lines = newline_count + 1
      local reserve = lines <= 14 and math.ceil(lines * 0.65) + 1 or 5
      return {
        pandoc.RawBlock('latex', '\\Needspace{' .. reserve .. '\\baselineskip}\n' .. [[\begingroup
\lstset{basicstyle=\ttfamily\footnotesize\setstretch{1.05},
  aboveskip=0.4\baselineskip,belowskip=0.4\baselineskip}]]),
        el,
        pandoc.RawBlock('latex', '\\endgroup')
      }
    end })
  end
  if doc.meta.pdfPluginLayout ~= true then return doc end
  doc.blocks:insert(1, pandoc.RawBlock('latex',
    [[\providecommand{\printcode}[1]{{\small\ttfamily #1}}]]))
  return doc:walk({
    Code = function(el)
      local text = pandoc.write(pandoc.Pandoc({pandoc.Plain({pandoc.Str(el.text)})}), 'latex')
      text = text:gsub('([/_%.%-])', '%1\\allowbreak{}')
      return pandoc.RawInline('latex', '\\printcode{' .. text .. '}')
    end,
    Table = function(el)
      return {pandoc.RawBlock('latex', [[\AddToHookNext{env/longtable/begin}{%
  \setlength{\LTleft}{\fill}\setlength{\LTright}{\fill}%
  \setlength{\tabcolsep}{8pt}}]]), el}
    end
  })
end

function Header(el)
  local first = el.content[1]

  if first and first.t == 'Str' then
    local manual_number = first.text:match('^(%d[%d.]*)%s+')

    if manual_number and is_manual_heading_number(manual_number) then
      first.text = first.text:gsub('^%d[%d.]*%s+', '', 1)
      el.content[1] = first
      return el
    end

    if is_manual_heading_number(first.text) then
      table.remove(el.content, 1)

      local next = el.content[1]
      if next and (next.t == 'Space' or next.t == 'SoftBreak') then
        table.remove(el.content, 1)
      end

      return el
    end
  end
end
