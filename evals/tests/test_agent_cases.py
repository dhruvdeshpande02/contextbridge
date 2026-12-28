"""Checks on the agent test itself. No API calls."""
import re

import pytest

from evals.agent_cases import NOT_FOUND, on
from evals.run_agent import SETS

OVERVIEW_IDS = ("august", "latest", "meeting-count", "poem")   # about the meetings themselves, not what was said


@pytest.mark.parametrize("text", ["2027-01-05", "5 January 2027", "January 5th", "5th of January", "the fifth of January", "Jan 5"])
def test_date_pattern_accepts_every_way_of_writing_it(text):
    assert re.search(on("2027-01-05"), text, re.I)


@pytest.mark.parametrize("text", ["15 January 2027", "2027-01-15", "January 25", "the fifteenth of January", "5 June"])
def test_date_pattern_rejects_other_dates(text):
    assert not re.search(on("2027-01-05"), text, re.I)


def test_not_found_pattern():
    assert re.search(NOT_FOUND, "The meetings don't mention parking.")
    assert re.search(NOT_FOUND, "There are no decisions recorded about parking.")
    assert not re.search(NOT_FOUND, "You decided to rent ten parking spaces.")


@pytest.mark.parametrize("meetings, questions", SETS.values(), ids=SETS.keys())
def test_every_expected_answer_is_said_in_a_transcript(meetings, questions):
    said = "\n".join(line for m in meetings for line in m.said)
    for q in questions:
        if q.id not in ("not-there", "not-there-2", "not-there-3", "not-there-4", "kavya-count", "banners", "overdue", "most-items", *OVERVIEW_IDS):   # an absence, and a total nobody says aloud
            for pattern in q.need:
                assert re.search(pattern, said, re.I), (q.id, pattern)
