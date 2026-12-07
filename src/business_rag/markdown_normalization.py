"""Normalize Markdown source without rendering or fetching linked resources."""

from markdown_it import MarkdownIt

from business_rag.normalization import Block, Location, NormalizationError

MARKDOWN_REVISION = 2


def markdown_blocks(raw: bytes) -> tuple[Block, ...]:
    try:
        text = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError:
        raise NormalizationError("invalid_markdown_encoding") from None
    # Source maps count LF lines; str.splitlines() also splits Unicode separators.
    lines = text.split("\n")
    tokens = MarkdownIt("commonmark").enable("table").parse(text)
    blocks = []
    headings = []
    section = "root"
    ordinal = 0
    table = 0
    index = 0
    consumed_until = 0

    def source(token):
        return "\n".join(lines[token.map[0]:token.map[1]]).strip("\n")

    def with_targets(value, inline):
        # Reference definitions do not emit block tokens. Preserve resolved
        # destinations with their use even when they are outside the source slice.
        for child in inline.children or ():
            target = child.attrGet("href") if child.type == "link_open" else child.attrGet("src") if child.type == "image" else None
            if target and target not in value:
                value += f"\n<{target}>"
        return value

    while index < len(tokens):
        token = tokens[index]
        if token.type == "table_open":
            ordinal += 1
            table += 1
            row = 0
            header = ""
            cells = []
            is_header = False
            consumed_until = token.map[1]
            index += 1
            while tokens[index].type != "table_close":
                item = tokens[index]
                if item.type == "tr_open":
                    cells = []
                    row += 1
                    is_header = False
                elif item.type == "th_open":
                    is_header = True
                elif item.type == "inline":
                    cells.append(with_targets(item.content, item))
                elif item.type == "tr_close":
                    value = " | ".join(cells)
                    if is_header:
                        header = value
                    if value.strip():
                        blocks.append(Block(value, Location(ordinal, table=table, row=row),
                                            tuple(label for _, label in headings), section,
                                            "" if is_header else header))
                index += 1
        elif token.map and token.map[0] >= consumed_until:
            # Container maps overlap their children. Let paragraphs/code/headings
            # carry source slices, preserving list and quote markers without duplication.
            if token.type in {"heading_open", "paragraph_open", "fence", "code_block", "html_block", "hr"}:
                ordinal += 1
                if token.type == "heading_open":
                    level = int(token.tag[1:])
                    label = tokens[index + 1].content
                    while headings and headings[-1][0] >= level:
                        headings.pop()
                    headings.append((level, label))
                    section = f"section-{ordinal}"
                value = source(token)
                if token.type in {"heading_open", "paragraph_open"}:
                    value = with_targets(value, tokens[index + 1])
                if value.strip():
                    blocks.append(Block(value, Location(ordinal),
                                        tuple(label for _, label in headings), section))
                consumed_until = token.map[1]
        index += 1
    return tuple(blocks)
