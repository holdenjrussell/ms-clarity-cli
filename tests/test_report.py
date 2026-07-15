from ms_clarity_cli.report import markdown_table


def test_markdown_table_escapes_pipes_and_newlines() -> None:
    table = markdown_table(["Name", "Value"], [["A | B", "line one\nline two"]])
    assert "A \\| B" in table
    assert "line one line two" in table
