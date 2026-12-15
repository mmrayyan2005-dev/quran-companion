"""Typo correction for search questions (app/services/spelling.py)."""
import pytest

from app.services.spelling import correct_question, known_words
from app.services.verse_search import VerseIndex

CORPUS = [
    (1, "Allah instructs you concerning your children: for the male, the share of two females."),
    (2, "Be patient, and be kind to your parents; kindness is righteousness and forgiveness is mercy."),
    (3, "Those who give charity to the poor and the needy will be rewarded for fasting and prayer."),
    (4, "Husband and wife find tranquility, affection and mercy; punishment awaits the thief who steals."),
]


@pytest.fixture(scope="module")
def known():
    return known_words(VerseIndex(CORPUS))


@pytest.mark.parametrize(
    "typo, fixed",
    [
        ("how to be pateint", "how to be patient"),
        ("kindnes to parnts", "kindness to parents"),
        ("mercey for the poor", "mercy for the poor"),
        ("charty for the poor", "charity for the poor"),
        ("rukings of inheritenc ein islam", "rulings of inheritance islam"),
        ("benefts of fastng", "benefits of fasting"),
    ],
)
def test_typos_are_fixed(known, typo, fixed):
    assert correct_question(typo, known) == fixed


@pytest.mark.parametrize(
    "fine",
    [
        "how to be patient",
        "hadith of bukhari and muslim",
        "abu hurairah narrated about honesty",
        "what is riba",
        "jannah and jahannam",
        "rulings of inheritance in islam",
        "how to be patiently kind",  # other forms of known words are not typos
    ],
)
def test_correct_questions_are_left_alone(known, fine):
    assert correct_question(fine, known) == fine


def test_tiny_unknown_words_are_dropped_as_noise(known):
    assert correct_question("inheritance ein", known) == "inheritance"


def test_unknown_word_with_no_close_match_is_kept(known):
    assert correct_question("zzxqplm", known) == "zzxqplm"


def test_first_letter_change_needs_stronger_evidence(known):
    # "zatience" is one letter off "patience" but starts differently: leave it, don't guess
    assert correct_question("zatience", known) == "zatience"


def test_known_words_are_cached_on_the_index():
    idx = VerseIndex(CORPUS)
    assert known_words(idx) is known_words(idx)
