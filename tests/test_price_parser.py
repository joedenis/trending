from trending.price_parser import PriceParser


def test_parse_float_and_str_to_fixed_point_int():
    assert PriceParser.parse(1.5) == 15000000
    assert PriceParser.parse("0.10") == 1000000


def test_parse_int_is_passthrough():
    assert PriceParser.parse(12345) == 12345


def test_display_round_trips_to_two_decimal_places():
    assert PriceParser.display(PriceParser.parse(101.237)) == 101.24
    assert PriceParser.display(PriceParser.parse(101.23456), 4) == 101.2346
