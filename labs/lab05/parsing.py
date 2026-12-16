"""Розбір HTML-сторінок лабораторної роботи №5."""

from bs4 import BeautifulSoup


class ParseError(ValueError):
    """Помилка структури HTML-документа."""


def parse_page(html: str, source_file: str) -> list[dict[str, str | int]]:
    """Виділяє картки спостережень із контейнера main#measurements."""
    soup = BeautifulSoup(html, "html.parser")
    container = soup.select_one("main#measurements")
    if container is None:
        raise ParseError(
            f"У файлі '{source_file}' відсутній контейнер main#measurements."
        )

    cards = container.select("article.measurement")
    if not cards:
        raise ParseError(
            f"У файлі '{source_file}' не знайдено карток article.measurement."
        )

    records: list[dict[str, str | int]] = []
    for index, card in enumerate(cards, start=1):
        time_el = card.select_one("time")
        group_el = card.select_one(".group")
        x_el = card.select_one(".x")
        y_el = card.select_one(".y")

        raw_id = card.get("data-id")
        record_id = raw_id.strip() if isinstance(raw_id, str) else ""

        raw_date = time_el.get("datetime") if time_el is not None else ""
        observed_at = raw_date.strip() if isinstance(raw_date, str) else ""

        group = group_el.get_text(" ", strip=True) if group_el is not None else ""
        x_val = x_el.get_text(" ", strip=True) if x_el is not None else ""
        y_val = y_el.get_text(" ", strip=True) if y_el is not None else ""

        records.append(
            {
                "source_file": source_file,
                "card_index": index,
                "record_id": record_id,
                "observed_at": observed_at,
                "group": group,
                "x": x_val,
                "y": y_val,
            }
        )

    return records
