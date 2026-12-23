"""An answer's language is told by its script or its small words."""

from gorbusha.core.i18n.locales import SUPPORTED_LANGUAGES
from tests.evals.leo.cases_store import STORE_CASES
from tests.evals.leo.core_questions import CORE_QUESTIONS
from tests.evals.leo.languages import SCRIPTS, WORDS, written_in


def test_every_core_question_is_told_from_the_others() -> None:
    assert set(SCRIPTS) | set(WORDS) == set(SUPPORTED_LANGUAGES)
    for spoken in CORE_QUESTIONS.values():
        assert set(spoken) | {"ru", "en"} == set(SUPPORTED_LANGUAGES)
    text = {code: " ".join(each[code] for each in CORE_QUESTIONS.values())
            for code in SUPPORTED_LANGUAGES if code not in ("ru", "en")}  # fmt: skip
    text |= {code: " ".join(c.questions[code] for c in STORE_CASES) for code in ("ru", "en")}
    for code, written in text.items():
        assert written_in(written, code), code
        others = {other for other in text if other != code and written_in(written, other)}
        # Иероглифы общие у китайского и японского: их разделяют только слоговые азбуки.
        assert others <= {"ja", "zh-Hant"}, (code, others)


def test_an_english_answer_to_a_russian_question_is_noticed() -> None:
    assert not written_in("Revenue for the last 30 days is 4 466 600 ₽.", "ru")
    assert written_in("Apple iPhone 17 256GB: продано 10 штук на сумму 900 000 ₽.", "ru")
