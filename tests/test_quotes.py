import pytest

from ytlearn.quotes import (
    Claim,
    find_quote,
    normalize,
    parse_claims,
    quote_problem,
    quotes_hash,
)

PAGE = normalize(
    "As the Government of the United States of America is not, in any sense, "
    "founded on the Christian religion; as it has in itself no character of enmity "
    "against the laws, religion, or tranquility, of Mussulmen."
)


def test_parse_claims_reads_claims_and_their_quotes():
    body = (
        "## Claims used\n"
        "- First claim (topics/a.md)\n"
        "  > First quote here, word for word.\n"
        "  > A second quote for the same claim.\n"
        "- Second claim\n"
        "  continues on this line (topics/b.md)\n"
        "  > “Curly quoted text goes here.”\n"
        "## Notes\n"
        "- Not a claim\n"
    )
    assert parse_claims(body) == (
        Claim("First claim (topics/a.md)",
              ("First quote here, word for word.", "A second quote for the same claim.")),
        Claim("Second claim continues on this line (topics/b.md)", ("Curly quoted text goes here.",)),
    )


def test_parse_claims_without_section_or_quotes():
    assert parse_claims("## Other\n- x\n") == ()
    assert parse_claims("## Claims used\n- Bare claim\n") == (Claim("Bare claim", ()),)


def test_normalize_ignores_case_punctuation_and_typography():
    assert normalize("“Don’t” — Stop,\n  NOW!") == normalize('"don\'t" - stop, now')
    assert normalize("ﬁne") == "fine"


def test_exact_quote_is_found():
    assert find_quote("is not, in any sense, founded on the Christian religion", PAGE)


def test_typography_differences_are_tolerated():
    assert find_quote("is not – in any sense – founded on the CHRISTIAN religion", PAGE)


def test_paraphrase_is_not_found():
    assert not find_quote("is not in any way founded on the Christian religion", PAGE)


def test_partial_words_do_not_match():
    assert not find_quote("overnment of the United States", PAGE)


@pytest.mark.parametrize("gap", ["...", "…", "[...]", "[…]"])
def test_ellipsis_skips_words_in_order(gap):
    assert find_quote(f"the Government of the United States {gap} founded on the Christian religion", PAGE)


def test_ellipsis_fragments_must_keep_page_order():
    assert not find_quote("founded on the Christian religion ... the Government of the United States", PAGE)


def test_ellipsis_gap_is_limited():
    far = normalize("alpha beta gamma " + "filler " * 200 + "delta epsilon zeta")
    near = normalize("alpha beta gamma one two delta epsilon zeta")
    assert find_quote("alpha beta gamma ... delta epsilon zeta", near)
    assert not find_quote("alpha beta gamma ... delta epsilon zeta", far)


def test_gap_search_tries_later_occurrences():
    page = normalize("alpha beta gamma " + "filler " * 200 + "alpha beta gamma x delta epsilon zeta")
    assert find_quote("alpha beta gamma ... delta epsilon zeta", page)


def test_quote_problem_flags_short_quotes_and_fragments():
    assert quote_problem("too short here") == "quote is too short (needs at least 4 words)"
    assert quote_problem("the government of ... is not ... founded on religion") == \
        "each part around '...' needs at least 3 words"
    assert quote_problem("a b ... c d e f") == "each part around '...' needs at least 3 words"
    assert quote_problem("four words are enough") is None


def test_short_quote_is_never_found():
    assert not find_quote("the Christian religion", PAGE)


def test_quotes_hash_depends_on_url_and_quotes_only():
    claims = (Claim("x", ("Quote one, here.",)),)
    same = (Claim("reworded claim", ("quote ONE here",)),)
    assert quotes_hash("https://a.org", claims) == quotes_hash("https://a.org", same)
    assert quotes_hash("https://a.org", claims) != quotes_hash("https://b.org", claims)
    assert quotes_hash("https://a.org", claims) != quotes_hash("https://a.org", (Claim("x", ("other",)),))
    assert len(quotes_hash("https://a.org", claims)) == 16


def test_text_before_the_first_claim_is_ignored():
    body = "## Claims used\nIntro text.\n> stray quote\n\n- Claim\n  > the quote is right here\n"
    assert parse_claims(body) == (Claim("Claim", ("the quote is right here",)),)


def test_plain_lines_after_a_claims_quotes_are_ignored():
    body = "## Claims used\n- Claim\n  > the quote is right here\n  a stray note\n"
    assert parse_claims(body) == (Claim("Claim", ("the quote is right here",)),)


def test_bracketed_editorial_letters_in_quotes_match_the_page():
    page = normalize("The court held that the statute applies here. So I said it was done.")
    assert find_quote("[t]he court held that the statute applies", page)
    assert find_quote("[I] said it was done", page)


def test_quotes_hash_changes_when_ellipsis_is_added_or_removed():
    plain = (Claim("x", ("one two three four five six",)),)
    elided = (Claim("x", ("one two three ... four five six",)),)
    assert quotes_hash("https://a.org", plain) != quotes_hash("https://a.org", elided)


def test_page_with_bracketed_letters_matches_quote_copied_from_it():
    from ytlearn.pagefetch import html_to_text
    page = normalize(html_to_text("<p>The judge wrote that [t]he court held that the statute applies. "
                                  "Then [I] said it was done, as noted[a].</p>"))
    assert find_quote("[t]he court held that the statute applies", page)
    assert find_quote("the court held that the statute applies", page)
    assert find_quote("[I] said it was done, as noted", page)
