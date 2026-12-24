import pytest

from app.documents import UnreadableDocument, chunk_document, load_pages

GUIDE = """Company handbook

3.0 CABINS
We have two cabins.

3.1 The Pine Suite

Pricing: $250/night.

3.2 The Lookout

Pricing: $350/night.

4.0 PETS
Dogs are welcome.
"""


def sections(text, name="guide.txt"):
    return {c.section: c.text for c in chunk_document([(None, text)], name)}


def test_numbered_headings_become_nested_sections():
    result = sections(GUIDE)
    assert result["CABINS > The Lookout"] == "Pricing: $350/night."
    assert result["PETS"] == "Dogs are welcome."


def test_text_before_the_first_heading_is_kept():
    assert sections(GUIDE)[""] == "Company handbook"


def test_search_text_carries_the_section_title():
    chunk = next(c for c in chunk_document([(None, GUIDE)], "guide.txt") if "$350" in c.text)
    assert "The Lookout" in chunk.search_text


def test_markdown_headings():
    result = sections("# Rooms\n\n## Loft\n\nCosts $90.\n\n# Food\n\nBreakfast is free.")
    assert result == {"Rooms > Loft": "Costs $90.", "Food": "Breakfast is free."}


def test_hash_comments_in_code_blocks_are_not_headings():
    result = sections("# Setup\n\n```\n# install\nrun me\n```\n")
    assert list(result) == ["Setup"]


def test_ordered_list_items_are_not_headings():
    text = "How to arrive\n\n1. Take the main road.\n2. Turn left at the lake.\n3. Park.\n"
    assert list(sections(text)) == [""]


def test_long_sections_are_split_and_each_part_keeps_the_title():
    chunks = chunk_document([(None, "# Rules\n\n" + "Be kind to others. " * 200)], "rules.md")
    assert len(chunks) > 1
    assert {c.section for c in chunks} == {"Rules"}


def test_chunk_ids_are_stable_and_unique():
    text = "# A\n\nsame\n\n# A\n\nsame"
    first = [c.id for c in chunk_document([(None, text)], "x.md")]
    assert first == [c.id for c in chunk_document([(None, text)], "x.md")]
    assert len(set(first)) == 2


def test_pdf_pages_are_recorded():
    chunks = chunk_document([(1, "First page."), (2, "Second page.")], "x.pdf")
    assert [c.page for c in chunks] == [1, 2]


def test_text_files_are_read(tmp_path):
    path = tmp_path / "a.txt"
    path.write_text("café", encoding="utf-8")
    assert load_pages(path) == [(None, "café")]


@pytest.mark.parametrize(
    ("name", "content"),
    [("bad.pdf", b"not a pdf"), ("bad.txt", b"\xff\xfe\x00\xd8"), ("empty.txt", b"  \n"), ("nul.txt", b"a\x00b")],
)
def test_unreadable_files_are_rejected(tmp_path, name, content):
    path = tmp_path / name
    path.write_bytes(content)
    with pytest.raises(UnreadableDocument):
        load_pages(path)
