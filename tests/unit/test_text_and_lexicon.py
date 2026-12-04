from tests.helpers import policy
from voxassure.propositions.text import FuzzyVocabulary, deletions, fold, fold_phrase, tokenize


def test_fold_unifies_romanisation_variants() -> None:
    assert fold("Nahiii") == fold("nahi")
    assert fold("baaki") == fold("baki")
    assert fold("Whatsapp") == fold("vhatsap")
    assert fold("Zaroor") == fold("jaroor")


def test_tokenize_keeps_offsets_and_drops_punctuation() -> None:
    text = "EMI of ₹12,540 - pay-now!"
    tokens = tokenize(text)
    assert [t.text for t in tokens] == ["EMI", "of", "12", "540", "pay", "now"]
    for token in tokens:
        assert text[token.start : token.end] == token.text


def test_fold_phrase_handles_hyphenated_tanglish() -> None:
    assert fold_phrase("hospital-la") == ("hospital", "la")


def test_deletions() -> None:
    assert deletions("abc") == {"bc", "ac", "ab"}


def test_fuzzy_vocabulary_corrects_one_edit_only_when_unambiguous() -> None:
    vocab = FuzzyVocabulary({"recorded", "grievance", "payment"})
    assert vocab.correct("recordd") == "recorded"  # deletion
    assert vocab.correct("grievence") == "grievance"  # substitution
    assert vocab.correct("paymentt") == "payment"  # insertion
    assert vocab.correct("paymnet") == "payment"  # adjacent transposition
    assert vocab.correct("pymnt") is None  # two deletions
    assert vocab.correct("pay") is None  # too short to correct
    assert vocab.correct("payment") == "payment"


def test_fuzzy_vocabulary_refuses_ambiguous_corrections() -> None:
    vocab = FuzzyVocabulary({"lakhs", "lacks"})
    assert vocab.correct("lakks") is None


def _props(text: str, speaker: str) -> set[str]:
    lexicon = policy().lexicon
    return {m.prop for m in lexicon.match(tokenize(text), speaker)}


def test_lexicon_matches_each_language() -> None:
    assert "distress_mention" in _props("My father passed away", "customer")
    assert "distress_mention" in _props("Mere papa guzar gaye", "customer")
    assert "distress_mention" in _props("Appa iranthutaanga", "customer")


def test_lexicon_respects_speaker() -> None:
    assert "distress_mention" not in _props("My father passed away", "agent")
    assert "payment_ask" not in _props("please pay today", "customer")


def test_lexicon_tolerates_one_asr_error() -> None:
    lexicon = policy().lexicon
    matches = lexicon.match(tokenize("this call is being recoded"), "agent")
    notice = [m for m in matches if m.prop == "recording_notice"]
    assert notice
    assert notice[0].confidence < 1.0


def test_negated_payment_ask_is_dropped() -> None:
    assert "payment_ask" not in _props("you do not need to pay today", "agent")
    assert "payment_ask" in _props("please pay today", "agent")


def test_text_only_verification_is_capped_below_certainty() -> None:
    lexicon = policy().lexicon
    matches = lexicon.match(tokenize("Thank you for verifying"), "agent")
    verified = [m for m in matches if m.prop == "identity_verified"]
    assert verified
    assert verified[0].confidence < policy().pack.defaults.certainty
