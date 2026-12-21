-- Remove simple ordinal prefixes that would duplicate LaTeX section numbers.
function Header(header)
  if header.level == 3 and header.identifier:match('^src%-experiment%-case3%-ui%-') then
    -- Keep the screenshot heading with its figure without forcing a new page.
    return { pandoc.RawBlock('latex', '\\Needspace{.42\\textheight}'), header }
  end

  local first = header.content[1]
  if not first or first.t ~= 'Str' then
    return nil
  end

  if not first.text:match('^%d+[%.、%)]$') then
    return nil
  end

  table.remove(header.content, 1)
  if header.content[1] and header.content[1].t == 'Space' then
    table.remove(header.content, 1)
  end

  return header
end
