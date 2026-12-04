from guildlingo.overlay_view import place_window, strip_cover_rect


def test_place_above_chat_frame():
    # client area starts at screen (100, 50); overlay bottom 874, width 806, content 90px tall
    assert place_window((38, 874, 806), (100, 50), content_height=90, client_height=1440) == (138, 50 + 874 - 90, 806, 90)


def test_place_fallback_bottom_left():
    x, y, w, h = place_window(None, (0, 0), content_height=60, client_height=1440)
    assert (x, w, h) == (20, 480, 60) and y == 1440 - 300 - 60


def test_place_never_above_screen_top():
    assert place_window((38, 40, 806), (0, 0), content_height=90, client_height=1440)[1] == 0


def test_strip_cover_rect():
    assert strip_cover_rect((100, 50), pitch=16 / 3) == (100, 50, 1366, 6)
