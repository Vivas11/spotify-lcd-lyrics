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


def test_run_sleeps_display_when_spotify_closes(monkeypatch):
    import lcd_lyrics.cli as cli

    track = Track("T", "A", "", 10)
    states = [None, None, PlayerState(track, 1.0, True), None, None, None]

    class FakePlayer:
        def poll(self):
            if not states:
                raise KeyboardInterrupt
            return states.pop(0)

        def close(self):
            pass

    class FakeDisplay:
        def __init__(self):
            self.calls = []

        def show(self, top, bottom):
            self.calls.append("show")

        def sleep(self):
            self.calls.append("sleep")

        def close(self):
            pass

    class FakeCache:
        def get(self, t):
            return None

    monkeypatch.setattr(cli, "create_player", lambda name: FakePlayer())
    monkeypatch.setattr(cli, "LyricsCache", FakeCache)
    monkeypatch.setattr(cli, "POLL", 0)
    monkeypatch.setattr(cli, "IDLE_POLL", 0)
    monkeypatch.setattr(cli, "IDLE_AFTER", -1)
    d = FakeDisplay()
    cli.run("spotify", d, 0)
    # Sin Spotify al principio no se toca la pantalla; al cerrarse se apaga una sola vez
    assert d.calls == ["show", "sleep"]
