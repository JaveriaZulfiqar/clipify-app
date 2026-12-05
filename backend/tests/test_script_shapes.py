"""Plain topics get the same kind of layout instructions a template gives, which is why template videos came out better."""
from app.routers.script import get_styles
from app.services import script_shapes


def test_every_style_has_a_shape():
    assert set(get_styles()["styles"]) == set(script_shapes.SHAPES)


def test_the_persons_own_instructions_win():
    out = script_shapes.instructions("listicle", "  Count down five facts  ")
    assert out == "Additional instructions from user: Count down five facts"


def test_no_instructions_means_the_styles_shape_and_picturable_sentences():
    out = script_shapes.instructions("Listicle", "")
    assert out.startswith("Structure: A numbered list.") and script_shapes.VISUAL_RULE in out
    assert script_shapes.instructions("something-new", "") == script_shapes.VISUAL_RULE
