from greeting.names import display_name


def test_display_name_falls_back_to_friend():
    assert display_name("") == "friend"
