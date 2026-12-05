"""A pasted link gives the article, not the site's menus (a Dawn link used to arrive as "Images Dawn Images Search Dawn
Celebrity Comment Editorials..." followed by the story, cut off)."""
import asyncio

from app.services import article_extract

PAGE = """<html><head><title>Dawn Images</title><meta property="og:title" content="Pakistan's first Netflix original arrives"></head>
<body>
<header><nav><ul><li>Images</li><li>Dawn</li><li>Search</li><li>Celebrity</li><li>Comment Editorials Opinion Reaction Her Culture</li></ul></nav></header>
<div class="menu-strip">Latest Culture Art Books Film &amp; TV Music News Parenting Rights Reviews Style Sustainability Theatre Travel</div>
<main><article>
<h1>Pakistan's first Netflix original arrives</h1>
<p>Jo Bachay Hain Sang Samait Lo, adapted by Farhat Ishtiaq from her own novel, is the first Pakistani original series on Netflix.</p>
<p>All seven episodes were released on December 4, giving viewers outside South Asia an easy way to start a Pakistani drama.</p>
<div class="share-buttons"><p>Share this story on Facebook, Twitter, WhatsApp and email with your friends today</p></div>
<p>The cast is led by Fawad Khan, and the story begins in Rome before moving to Pakistan.</p>
</article>
<aside class="related"><p>Related: ten other dramas you should watch this winter season at home with family</p></aside>
</main>
<footer><p>Copyright Dawn Media Group, all rights reserved, terms of use and privacy policy apply here</p></footer>
</body></html>"""


def test_the_article_is_kept_and_the_menus_are_dropped():
    title, body = article_extract.extract(PAGE)
    assert title == "Pakistan's first Netflix original arrives"
    assert "Farhat Ishtiaq" in body and "Fawad Khan" in body and "December 4" in body
    for junk in ("Celebrity", "Parenting", "Share this story", "Related:", "Copyright"):
        assert junk not in body, junk


def test_without_the_language_model_the_brief_is_the_headline_and_the_first_sentences(monkeypatch):
    monkeypatch.setattr(article_extract.llm_provider, "groq_key", lambda: None)
    title, body = article_extract.extract(PAGE)
    brief = asyncio.run(article_extract.brief(title, body))
    assert brief.splitlines()[0] == "Pakistan's first Netflix original arrives"
    assert "Netflix" in brief and "Celebrity" not in brief


def test_the_brief_layout_puts_the_headline_first():
    text = article_extract.format_brief("A headline", "The point.", ["Fact one", "Fact two"])
    assert text.splitlines()[0] == "A headline"
    assert "Main point: The point." in text and "- Fact two" in text
