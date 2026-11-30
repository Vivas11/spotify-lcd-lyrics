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
    assert to_lcd("ÑANDÚ ♪  ") == "\x03ANDU \x02"


def test_modo_dos_linea_actual_y_siguiente():
    lyr = parse_lrc("[00:01.00]Uno\n[00:02.00]\n[00:03.00]Tres")
    st = PlayerState(Track("T", "A", "", 10), 2.5, True)
    assert render(st, lyr, 0, "dos") == ("♪", "Tres")
    assert render(st, lyr, -2, "dos") == ("♪ T", "Uno")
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

        def read_keys(self):
            return []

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


def test_modo_una_ajusta_la_linea_a_las_dos_filas():
    from lcd_lyrics.cli import paginate

    assert paginate("Hola amigo") == [("   Hola amigo", "")]
    assert [(a.strip(), b.strip()) for a, b in paginate("But you told a lie")] == [("But you", "told a lie")]
    pages = paginate("Tranquilo, ya sé que estás en un lío")
    assert [(a.strip(), b.strip()) for a, b in pages] == [("Tranquilo, ya se", ""), ("que estas", "en un lio")]

    lyr = parse_lrc("[00:10.00]Hola amigo\n[00:12.00]Tranquilo, ya sé que estás en un lío\n[00:20.00]Fin")
    st = lambda t: PlayerState(Track("T", "A", "", 30), t, True)
    assert render(st(10.5), lyr, 0) == ("   Hola amigo", "")
    assert render(st(12.1), lyr, 0) == pages[0]
    assert render(st(19.5), lyr, 0) == pages[1]
    for t in [x / 10 for x in range(100, 300)]:
        assert all(len(r) <= 16 for r in render(st(t), lyr, 0))


def test_barra_de_progreso():
    from lcd_lyrics.layout import progress_bar

    assert progress_bar(0) == ""
    assert progress_bar(1) == "\xff" * 16
    assert progress_bar(0.5) == "\xff" * 8
    assert progress_bar(0.5 + 2 / 80) == "\xff" * 8 + "\x05"
    st = PlayerState(Track("T", "A", "", 200), 83, True)
    top, bottom = render(st, None, 0, "progreso")
    assert top.strip() == "> 1:23 / 3:20"
    assert len(bottom) <= 16


def test_teclas_cambian_modo_ajuste_y_controlan_spotify(monkeypatch, tmp_path):
    import lcd_lyrics.cli as cli

    monkeypatch.setattr(cli, "_settings_path", lambda: tmp_path / "s.json")

    class P:
        def __init__(self):
            self.cmds = []

        def command(self, a):
            self.cmds.append(a)
            return True

        vol = 0.5

        def change_volume(self, d):
            self.vol = min(1.0, max(0.0, round(self.vol + d, 2)))
            return self.vol

    class D:
        light = None

        def backlight(self, on):
            self.light = on

    p, d = P(), D()
    c = cli.Controller(p, d, "una", 0.0, 0.0)
    assert c.handle("3")[1].strip() == "Cancion/artista" and c.mode == "info"
    c.handle("A")
    assert c.mode == "progreso"
    c.handle("9"); c.handle("9"); c.handle("7")
    assert c.offset == 0.25
    c.handle("8")
    assert c.offset == 0.0
    c.handle("5"); c.handle("6"); c.handle("4")
    assert p.cmds == ["toggle", "next", "previous"]
    assert c.handle("B") is None and d.light is False
    assert c.handle("B")[0].strip() == "Luz encendida" and d.light is True
    top, bar = c.handle("C")
    assert top.strip() == "Vol Spotify 55%" and p.vol == 0.55
    c.handle("D"); c.handle("*")
    assert p.vol == 0.3
    c.handle("#"); c.handle("#"); c.handle("#")
    assert p.vol == 0.9
    # El modo y el ajuste se guardan para la proxima vez
    assert cli.load_settings() == {"mode": "progreso", "offset": 0.0}


def test_japones_a_katakana_de_media_anchura():
    from lcd_lyrics.display import encode_lcd
    from lcd_lyrics.layout import paginate

    assert to_lcd("夜に駆ける") == "ﾖﾙﾆ ｶｹﾙ"
    assert to_lcd("二人だけの空が広がる夜に") == "ﾌﾀﾘﾀﾞｹﾉ ｿﾗｶﾞ ﾋﾛｶﾞﾙ ﾖﾙﾆ"
    assert to_lcd("ハローハロー 東京") == "ﾊﾛｰﾊﾛｰ ﾄｳｷｮｳ"
    assert to_lcd("「さよなら」、パン。") == "｢ｻﾖﾅﾗ｣､ﾊﾟﾝ｡"
    # Una segunda pasada no cambia nada (el texto ya convertido se respeta)
    assert to_lcd(to_lcd("夜に駆ける")) == "ﾖﾙﾆ ｶｹﾙ"
    # Bytes de la ROM A00: ﾖ=0xD6, ﾙ=0xD9, ﾆ=0xC6, ﾞ=0xDE
    assert encode_lcd("ﾖﾙﾆ ｶﾞ") == bytes([0xD6, 0xD9, 0xC6, 0x20, 0xB6, 0xDE])
    # Sigue funcionando con el espanol
    assert encode_lcd(to_lcd("Mañana")) == b"Ma\x01ana"
    for a, b in paginate("沈むように溶けてゆくように 二人だけの空が広がる夜に"):
        assert len(a) <= 16 and len(b) <= 16
    assert to_lcd("君が好き") == "ｷﾐｶﾞ ｽｷ"
    assert to_lcd("笑えない君に") == "ﾜﾗｴﾅｲ ｷﾐﾆ"
    assert to_lcd("あの人") == "ｱﾉ ﾋﾄ"
    assert to_lcd("日が沈み出した") == "ﾋｶﾞ ｼｽﾞﾐ ﾀﾞｼﾀ"
