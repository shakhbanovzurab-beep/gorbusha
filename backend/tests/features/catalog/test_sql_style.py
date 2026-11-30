"""The catalogue SQL's house style: PostgreSQL keywords, one clause per line, literals kept."""

from gorbusha.features.catalog.domain.sql_style import format_sql


def test_format_uppercases_keywords_and_breaks_major_clauses() -> None:
    formatted = format_sql(
        "select p.name, o.price from catalog_products p "
        "join product_offers o on o.product_id = p.id "
        "where o.price > 100 order by o.price desc limit 10"
    )

    assert formatted == (
        "SELECT p.name, o.price\n"
        "FROM catalog_products p\n"
        "JOIN product_offers o ON o.product_id = p.id\n"
        "WHERE o.price > 100\n"
        "ORDER BY o.price DESC\n"
        "LIMIT 10"
    )


def test_format_never_touches_a_string_literal_or_an_identifier() -> None:
    formatted = format_sql("select name from vendors where name = 'select from where'")

    assert formatted == "SELECT name\nFROM vendors\nWHERE name = 'select from where'"


def test_a_fragment_keeps_its_text_apart_from_trimming() -> None:
    assert format_sql("  p.name, o.price  ") == "p.name, o.price"
