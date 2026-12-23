"""What the docs say about each control, and the control index that uses it (R4)."""

from test_guide import entry

from doclens.core.guide.candidates import candidates
from doclens.core.guide.catalog import Catalog
from doclens.core.guide.said import MAX_CHARS, SENTENCES, bold_mentions, plain

USER = """# Silence

The inspector's **Silence** section (or right-click → **Find silences**) listens to a
take and marks every pause on the timeline. Then **Cut** removes them.

```
**Find silences** in a code block is not a sentence of the docs.
```

The speed of a clip is set elsewhere."""

AGENT = "In the editor: right-click → **Find silences** marks the silences as amber bands."


def test_a_sentence_counts_for_each_name_it_puts_in_bold():
    said = bold_mentions([USER, AGENT])
    first = (
        "The inspector's Silence section (or right-click → Find silences) listens to a take "
        "and marks every pause on the timeline."
    )
    assert said["find silences"] == [first, AGENT.replace("**", "")]
    assert said["silence"] == [first]
    assert said["cut"] == ["Then Cut removes them."]
    assert "speed" not in said  # the word alone is not a name


def test_a_sentence_is_kept_once_and_cut_when_long():
    said = bold_mentions([USER, USER])
    assert len(said["find silences"]) == 1
    long = plain("**Export** " + "word " * 200)
    assert long.startswith("Export word") and long.endswith(" …") and len(long) <= MAX_CHARS + 2
    assert plain("- See [the **Mixer**](mixer.md) `bus`.") == "See the Mixer bus."


def test_the_index_compares_what_the_docs_say_with_the_question():
    entries = [
        entry("ctx:clip:find-silences", "Find silences", menu_path=["Right-click a clip"]),
        entry("btnExport", "Export", selector="#btnExport"),
        entry("cut", "Cu", selector="#cut"),  # too short a name to look up
    ]
    said = bold_mentions([USER])
    seen = []

    def embed(texts):
        seen.extend(texts)
        return [[1.0, 0.0] if "every pause" in t else [0.0, 1.0] for t in texts]

    c = Catalog(entries, {}, None, embed, None, said)
    question = "How do I mark every pause in a recording?"
    found = candidates(c.entries, question, [], limit=1, near=c.nearness(question))
    assert [e.label for e in found] == ["Find silences"]
    about = c.about(entries[0])
    assert about.startswith("Find silences | Right-click a clip | timeline | The inspector's")
    assert about.count("every pause") == 1
    assert c.about(entries[2]) == "Cu | timeline"


def test_at_most_a_few_sentences_go_in():
    e = entry("btnExport", "Export", selector="#btnExport")
    many = {"export": [f"Sentence {n} about Export." for n in range(SENTENCES + 2)]}
    about = Catalog([e], said=many).about(e)
    assert about.count("Sentence") == SENTENCES and "Sentence 0" in about


def test_without_what_the_docs_say_the_index_is_as_before():
    e = entry("btnExport", "Export", selector="#btnExport", area="top bar", description="Render")
    assert Catalog([e]).about(e) == "Export | Render | top bar"
