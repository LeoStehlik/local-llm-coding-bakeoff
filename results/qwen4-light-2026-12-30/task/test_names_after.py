"""Extra examples added after inspecting both SQL statements. Outside the 20."""
import pytest

from sqlite_utils import Database


@pytest.mark.parametrize("name", ["normal", "_k", "__input"])
def test_name_matches_query_alias(name):
    db = Database(memory=True)
    table = db[name]
    table.insert({"id": 4, "value": "test"}, pk="id")
    expected = table.get(4)
    assert expected == {"id": 4, "value": "test"}
    assert list(table.get_many([4, 9, 4])) == [expected, None, expected]
