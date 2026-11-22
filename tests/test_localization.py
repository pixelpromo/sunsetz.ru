from app.localization.catalog import normalize_language


def test_normalizes_regional_language_codes() -> None:
    assert normalize_language("ru-RU") == "ru"
    assert normalize_language("en-US") == "en"
    assert normalize_language("pt-BR") == "pt"
    assert normalize_language("zh-CN") == "zh"
    assert normalize_language("ja-JP") == "ja"


def test_falls_back_to_russian_for_unsupported_languages() -> None:
    assert normalize_language("ar") == "ru"
    assert normalize_language(None) == "ru"
