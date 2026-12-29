import re


class ClassNameConverter:
    CLASS_MAPPING = {
        "pp3+": "Nursery",
        "pp4+": "KG",
        "pp5+": "Prep",
        "first": "I",
        "second": "II",
        "third": "III",
        "fourth": "IV",
        "fifth": "V",
        "sixth": "VI",
        "seventh": "VII",
        "eight": "VIII",
        "eighth": "VIII",
        "ninth": "IX",
        "tenth": "X",
        "eleventh": "XI",
        "twelth": "XII",
        "twelfth": "XII",
    }

    @classmethod
    def convert(cls, value: str | None, default: str | None = None) -> str:
        if not value:
            return default if default is not None else ""

        # "PP.3+" -> "pp3+", extra spaces/dots clean karein
        cleaned = re.sub(r"\s+", " ", str(value).strip().lower())
        cleaned = cleaned.replace("pp.", "pp")

        if cleaned in cls.CLASS_MAPPING:
            return cls.CLASS_MAPPING[cleaned]

        if default is not None:
            return default
        return str(value).strip()