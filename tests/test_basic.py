from lcd_lyrics.display import to_lcd
from lcd_lyrics.lyrics import parse_lrc
from lcd_lyrics.cli import render
from lcd_lyrics.player import PlayerState, Track


def test_parse_lrc_orders_and_handles_multiple_stamps():
    lyr = parse_lrc("[ar:X]\n[00:10.50]Hola\n[00:05.00][00:20.00]Coro\n[00:30.00]")
    assert lyr.times == [5.0, 10.5, 20.0, 30.0]
    assert lyr.lines == ["Coro", "Hola", "Coro", ""]
    assert lyr.index_at(4.9) == -1
    assert lyr.index_at(10.5) == 1


def test_to_lcd_transliterates():
    assert to_lcd("¿Mañana canción?") == "Ma\x01ana cancion?"
    assert to_lcd("ÑANDÚ  ♪") == "\x03ANDU \x02"


def test_render_current_and_next_line():
    lyr = parse_lrc("[00:01.00]Uno\n[00:02.00]\n[00:03.00]Tres")
    st = PlayerState(Track("T", "A", "", 10), 2.5, True)
    assert render(st, lyr, 0) == ("♪", "Tres")
    assert render(st, lyr, -2) == ("♪ T", "Uno")
    assert render(None, None, 0)[0] == "Spotify no esta"
