from __future__ import annotations

import datetime as dt
import re
from decimal import Decimal

TASHKENT_OFFSET = dt.timedelta(hours=5)

EMPTY_WORDS = {"-", "n/a", "na", "null", "none"}

CURRENCY_TOKENS = ["so'm", "som", "uzs", "usd", "kzt"]

SPACE_CHARS = ["\u00a0", "\u202f", "\u2009", " "]

DATETIME_FORMATS = [
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%d.%m.%Y %H:%M:%S",
    "%d.%m.%Y %H:%M",
    "%m/%d/%Y %H:%M:%S",
    "%m/%d/%Y %H:%M",
]

DATE_FORMATS = [
    "%Y-%m-%d",
    "%d.%m.%Y",
    "%m/%d/%Y",
]


def is_digit_group(text):
    return text.isdigit() and len(text) > 0


def has_valid_grouping(text, sep):
    parts = text.split(sep)
    if not is_digit_group(parts[0]) or len(parts[0]) > 3:
        return False
    for part in parts[1:]:
        if not is_digit_group(part) or len(part) != 3:
            return False
    return True


def parse_amount(value) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("invalid amount")
    if isinstance(value, Decimal):
        number = value
    elif isinstance(value, int):
        number = Decimal(value)
    elif isinstance(value, str):
        number = parse_amount_text(value)
        if number is None:
            return None
    else:
        raise ValueError("invalid amount")
    exponent = number.as_tuple().exponent
    if exponent < -2:
        raise ValueError("invalid amount")
    return number.quantize(Decimal("0.01"))


def parse_amount_text(value):
    text = value.strip()
    if text == "" or text.lower() in EMPTY_WORDS:
        return None

    for space_char in SPACE_CHARS:
        text = text.replace(space_char, "")
    for token in CURRENCY_TOKENS:
        text = re.sub(token, "", text, flags=re.IGNORECASE)
    text = text.replace("$", "")

    negative = False
    if text.startswith("-"):
        negative = True
        text = text[1:]

    if text == "":
        raise ValueError("invalid amount")
    for char in text:
        if char not in "0123456789.,":
            raise ValueError("invalid amount")

    dot_count = text.count(".")
    comma_count = text.count(",")

    if dot_count > 0 and comma_count > 0:
        if text.rfind(".") > text.rfind(","):
            decimal_sep, thousands_sep = ".", ","
        else:
            decimal_sep, thousands_sep = ",", "."
        integer_part, frac_part = text.rsplit(decimal_sep, 1)
        if not frac_part.isdigit() or len(frac_part) not in (1, 2):
            raise ValueError("invalid amount")
        if not has_valid_grouping(integer_part, thousands_sep):
            raise ValueError("invalid amount")
        digits = integer_part.replace(thousands_sep, "")
        result = Decimal(digits + "." + frac_part)

    elif dot_count == 1 or comma_count == 1:
        sep = "." if dot_count == 1 else ","
        integer_part, frac_part = text.rsplit(sep, 1)
        if frac_part.isdigit() and len(frac_part) in (1, 2):
            if not integer_part.isdigit() or integer_part == "":
                raise ValueError("invalid amount")
            result = Decimal(integer_part + "." + frac_part)
        elif frac_part.isdigit() and len(frac_part) == 3:
            if not has_valid_grouping(text, sep):
                raise ValueError("invalid amount")
            result = Decimal(text.replace(sep, ""))
        else:
            raise ValueError("invalid amount")

    elif dot_count > 1 or comma_count > 1:
        sep = "." if dot_count > 1 else ","
        if not has_valid_grouping(text, sep):
            raise ValueError("invalid amount")
        result = Decimal(text.replace(sep, ""))

    else:
        if not text.isdigit():
            raise ValueError("invalid amount")
        result = Decimal(text)

    if negative:
        result = -result
    return result


def parse_plain_datetime(text):
    text = text.strip().replace("T", " ")
    for fmt in DATETIME_FORMATS:
        try:
            return dt.datetime.strptime(text, fmt)
        except ValueError:
            continue
    raise ValueError("invalid datetime")


def parse_datetime(value) -> dt.datetime | None:
    if value is None:
        return None
    text = str(value).strip()
    if text == "":
        return None

    if re.fullmatch(r"\d{9,11}", text):
        epoch_seconds = int(text)
        utc_time = dt.datetime(1970, 1, 1) + dt.timedelta(seconds=epoch_seconds)
        return utc_time + TASHKENT_OFFSET

    tz_match = re.search(r"(Z|[+-]\d{2}:\d{2})$", text)
    if tz_match:
        tz_text = tz_match.group(1)
        body = text[:tz_match.start()]
        if tz_text == "Z":
            offset = dt.timedelta(0)
        else:
            sign = 1 if tz_text[0] == "+" else -1
            hours = int(tz_text[1:3])
            minutes = int(tz_text[4:6])
            offset = sign * dt.timedelta(hours=hours, minutes=minutes)
        naive_local = parse_plain_datetime(body)
        utc_time = naive_local - offset
        return utc_time + TASHKENT_OFFSET

    return parse_plain_datetime(text)


def parse_date(value) -> dt.date | None:
    if value is None:
        return None
    text = str(value).strip()
    if text == "":
        return None
    for fmt in DATE_FORMATS:
        try:
            return dt.datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError("invalid date")


def parse_weight(value) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if text == "":
        return None
    match = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*(kg|g)?", text, flags=re.IGNORECASE)
    if not match:
        raise ValueError("invalid weight")
    number_text = match.group(1).replace(",", ".")
    unit = match.group(2)
    number = float(number_text)
    if unit is not None and unit.lower() == "g":
        number = number / 1000
    return round(number, 3)


def normalize_phone(value) -> str | None:
    if value is None:
        return None
    text = str(value)
    digits = re.sub(r"\D", "", text)
    if len(digits) == 12 and digits.startswith("998"):
        return "+" + digits
    if len(digits) == 9:
        return "+998" + digits
    if len(digits) == 10 and digits.startswith("8"):
        return "+998" + digits[-9:]
    return None
