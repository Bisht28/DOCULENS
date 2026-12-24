import pytest

from app.routers.query import split_question


@pytest.mark.parametrize(
    "question, parts",
    [
        (
            "How many credits is the master thesis worth, and how long do I have to write it?",
            ["How many credits is the master thesis worth?", "how long do I have to write it?"],
        ),
        (
            "Wie viele Leistungspunkte hat die Masterarbeit und wie lange habe ich dafür Zeit?",
            ["Wie viele Leistungspunkte hat die Masterarbeit?", "wie lange habe ich dafür Zeit?"],
        ),
        ("Who books the venue? When is the offsite?", ["Who books the venue?", "When is the offsite?"]),
    ],
)
def test_multi_part_questions_are_split(question, parts):
    assert split_question(question) == parts


@pytest.mark.parametrize(
    "question",
    [
        "How much is the cold rent?",
        "What are the rules for pets and smoking?",
        "Was kostet die Miete und die Nebenkosten?",
        "and the notice period?",
    ],
)
def test_single_questions_are_left_alone(question):
    assert split_question(question) == []


def test_hyphenated_compounds_match_their_joined_form():
    from app.services.keyword_index import tokenize

    assert "masterarbeit" in tokenize("Modul Master-Arbeit, 30 LP")
    assert "masterarbeit" in tokenize("Wie viele Leistungspunkte hat die Masterarbeit?")


def test_credit_point_abbreviations_match():
    from app.services.keyword_index import tokenize

    assert "creditpoints" in tokenize("Master-Arbeit, 30 LP")
    assert "creditpoints" in tokenize("Wie viele Leistungspunkte?")
    assert "creditpoints" in tokenize("How many credits?")
