from datetime import datetime

from lcd_lyrics.cli import render
from lcd_lyrics.display import to_lcd
from lcd_lyrics.lyrics import parse_lrc
from lcd_lyrics.player import PlayerState, Track


def rows(screen):
    """Solo las dos filas de lo que devuelve render (sin el cursor)."""
    return screen[0], screen[1]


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
    assert render(st, lyr, 0, "dos") == ("♪", "Tres", None)
    assert render(st, lyr, -2, "dos") == ("♪ T", "Uno", None)


def test_reloj_cuando_spotify_esta_cerrado():
    from lcd_lyrics.cli import render_clock

    top, bottom, cursor = render_clock(datetime(2026, 11, 30, 17, 5, 9))
    assert (top.strip(), bottom.strip(), cursor) == ("17:05:09", "lun 30 nov 2026", None)
    assert ":" in render(None, None, 0)[0]


def test_run_reloj_aviso_de_cancion_y_reloj_otra_vez(monkeypatch):
    import lcd_lyrics.cli as cli

    track = Track("Cancion", "Artista", "", 10)
    states = [None, PlayerState(track, 1.0, True), None, None]

    class FakePlayer:
        def poll(self):
            if not states:
                raise KeyboardInterrupt
            return states.pop(0)

        def close(self):
            pass

    class FakeDisplay:
        def __init__(self):
            self.screens = []

        def show(self, top, bottom, cursor=None):
            self.screens.append((top, bottom))

        def read_events(self):
            return []

        def close(self):
            pass

    class FakeCache:
        def __init__(self, disk=None):
            pass

        def get(self, t):
            return None

    monkeypatch.setattr(cli, "create_player", lambda name: FakePlayer())
    monkeypatch.setattr(cli, "LyricsCache", FakeCache)
    monkeypatch.setattr(cli, "POLL", 0)
    monkeypatch.setattr(cli, "IDLE_AFTER", -1)
    d = FakeDisplay()
    cli.run("spotify", d, 0)
    clock, song, clock2 = d.screens[0], d.screens[1], d.screens[-1]
    assert ":" in clock[0] and ":" in clock2[0]
    assert song == ("♪ Cancion", "Artista")  # aviso de cancion nueva


def test_modo_una_ajusta_la_linea_a_las_dos_filas():
    from lcd_lyrics.cli import paginate

    assert paginate("Hola amigo") == [("   Hola amigo", "")]
    assert [(a.strip(), b.strip()) for a, b in paginate("But you told a lie")] == [("But you", "told a lie")]
    pages = paginate("Tranquilo, ya sé que estás en un lío")
    assert [(a.strip(), b.strip()) for a, b in pages] == [("Tranquilo, ya se", ""), ("que estas", "en un lio")]

    lyr = parse_lrc("[00:10.00]Hola amigo\n[00:12.00]Tranquilo, ya sé que estás en un lío\n[00:20.00]Fin")
    st = lambda t: PlayerState(Track("T", "A", "", 30), t, True)
    assert rows(render(st(10.5), lyr, 0)) == ("   Hola amigo", "")
    assert rows(render(st(12.1), lyr, 0)) == pages[0]
    assert rows(render(st(19.5), lyr, 0)) == pages[1]
    for t in [x / 10 for x in range(100, 300)]:
        assert all(len(r) <= 16 for r in rows(render(st(t), lyr, 0)))


LYRICSFILE = """
version: '1.0'
lines:
- text: I live in the future
  start_ms: 10000
  end_ms: 12000
  words:
  - text: 'I '
    start_ms: 10000
  - text: 'live '
    start_ms: 10500
  - text: 'in '
    start_ms: 11000
  - text: 'the '
    start_ms: 11200
  - text: future
    start_ms: 11400
- text: Wish I wasn't alone
  start_ms: 14000
  end_ms: 16000
  words: []
"""


def test_karaoke_con_tiempos_por_palabra():
    from lcd_lyrics.lyrics import parse_lyricsfile

    lyr = parse_lyricsfile(LYRICSFILE)
    assert lyr.times == [10.0, 14.0] and lyr.ends == [12.0, 16.0]
    assert lyr.word_synced and lyr.lines[1] == "Wish I wasn't alone"
    st = lambda t: PlayerState(Track("T", "A", "", 30), t, True)
    # "I live in the future" va en dos filas y se subraya la palabra que se canta
    assert rows(render(st(10.0), lyr, 0)) == ("   I live in", "   the future")
    assert render(st(10.0), lyr, 0)[2] == (0, 3, 4)    # "I"
    assert render(st(10.6), lyr, 0)[2] == (0, 5, 9)    # "live" (empieza a los 10,5 s)
    assert render(st(11.5), lyr, 0)[2] == (1, 7, 13)   # "future", fila de abajo
    # Terminada la linea (12 s) ya no se subraya nada
    assert render(st(12.5), lyr, 0)[2] is None
    # Sin karaoke no se subraya
    assert render(st(11.0), lyr, 0, "una", karaoke=False)[2] is None
    # Linea sin palabras: avanza hasta end_ms
    assert 0.4 < lyr.progress(1, 15.0) < 0.6


def test_subrayado_usa_los_caracteres_propios():
    from lcd_lyrics.display import CharSlots, glyph, to_lcd as lcd
    from lcd_lyrics.font_a00 import GLYPHS

    slots = CharSlots()
    top, bottom = lcd("   Mañana voy"), lcd("   a la playa")
    # Subrayar "Mañana": M, a, ñ, n -> 4 dibujos nuevos; la ñ normal no hace falta
    changes, data = slots.layout([top, bottom], (0, 3, 9))
    drawn = dict(changes)
    assert len(changes) == 4
    assert all(g[7] == 0b11111 for g in drawn.values())            # todos con la raya abajo
    assert GLYPHS[ord("M")][:7] in [g[:7] for g in drawn.values()]  # la M de la ROM
    assert all(b < 8 for b in data[0][3:9]) and data[0][9:] == b" voy"
    assert data[1] == b"   a la playa"
    # La misma palabra otra vez: no hay que redefinir nada
    assert slots.layout([top, bottom], (0, 3, 9))[0] == []
    # Una palabra con mas letras distintas que huecos: se subrayan las que caben
    changes, data = slots.layout([lcd("Supercalifragil"), ""], (0, 0, 15))
    assert len([b for b in data[0] if b < 8]) >= 8 and len(changes) <= 8
    # Sin subrayar, la ñ y la barra siguen funcionando
    changes, data = slots.layout([lcd("Año"), "\xff\x05"], None)
    assert data[0][1] < 8 and slots.cgram[data[0][1]] == glyph("\x01")
    assert data[1][0] == 0xFF and slots.cgram[data[1][1]] == glyph("\x05")


def test_barra_de_progreso():
    from lcd_lyrics.layout import progress_bar

    assert progress_bar(0) == ""
    assert progress_bar(1) == "\xff" * 16
    assert progress_bar(0.5) == "\xff" * 8
    assert progress_bar(0.5 + 2 / 80) == "\xff" * 8 + "\x05"
    st = PlayerState(Track("T", "A", "", 200), 83, True)
    top, bottom, _ = render(st, None, 0, "progreso")
    assert top.strip() == "> 1:23 / 3:20"
    assert len(bottom) <= 16


class FakePlayer:
    def __init__(self):
        self.cmds = []
        self.vol = 0.5

    def command(self, a):
        self.cmds.append(a)
        return True

    def change_volume(self, d):
        self.vol = min(1.0, max(0.0, round(self.vol + d, 2)))
        return self.vol

    def seek(self, d):
        self.cmds.append(("seek", d))
        return True


class FakeDisplay:
    light = None

    def backlight(self, on):
        self.light = on


def test_teclas_cambian_modo_ajuste_y_controlan_spotify(monkeypatch, tmp_path):
    import lcd_lyrics.cli as cli

    monkeypatch.setattr(cli, "_settings_path", lambda: tmp_path / "s.json")
    p, d = FakePlayer(), FakeDisplay()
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


def test_mantener_pulsado(monkeypatch, tmp_path):
    import lcd_lyrics.cli as cli
    from lcd_lyrics import japanese

    monkeypatch.setattr(cli, "_settings_path", lambda: tmp_path / "s.json")
    p = FakePlayer()
    c = cli.Controller(p, FakeDisplay(), "info", 0.0, 0.0)

    # Pulsacion corta de 6: siguiente cancion (al soltar)
    assert c.event("P", "6") is None
    c.event("R", "6")
    assert p.cmds == ["next"]
    # Mantener 6: avanza 10 s, y repite mientras siga pulsada; al soltar no pasa de cancion
    c.event("P", "6"); c.event("H", "6"); c.event("H", "6"); c.event("R", "6")
    assert p.cmds == ["next", ("seek", 10.0), ("seek", 10.0)]
    # Mantener 1: katakana <-> romaji (una sola vez aunque siga pulsada), sin cambiar de modo
    japanese.set_mode("katakana")
    c.event("P", "1"); c.event("H", "1"); c.event("H", "1"); c.event("R", "1")
    assert japanese.MODE == "romaji" and c.mode == "info"
    assert to_lcd("夜に駆ける") == "yoruni kakeru"
    japanese.set_mode("katakana")
    # Mantener 2: cursor karaoke
    c.event("P", "2"); c.event("H", "2"); c.event("R", "2")
    assert c.karaoke is False and c.mode == "info"
    # Volumen: se repite al mantener
    c.event("P", "C"); c.event("H", "C"); c.event("H", "C"); c.event("R", "C")
    assert p.vol == 0.65
    # Tecla normal: actua al pulsar
    assert c.event("P", "3")[1].strip() == "Cancion/artista"


def test_letras_guardadas_en_el_pc(tmp_path, monkeypatch):
    from lcd_lyrics import lyrics as L

    t = Track("Titulo", "Artista", "", 200)
    calls = []

    def fake_online(track, session=None):
        calls.append(track)
        return L.parse_lyricsfile(LYRICSFILE)

    monkeypatch.setattr(L, "fetch_online", fake_online)
    cache = L.DiskCache(tmp_path)
    a = L.fetch(t, cache=cache)
    b = L.fetch(t, cache=cache)  # la segunda vez sale del disco
    assert len(calls) == 1 and a.lines == b.lines and b.words == a.words
    n, size = cache.stats()
    assert n == 1 and size < 2000
    # Cancion sin letra: tambien se recuerda (unos dias)
    monkeypatch.setattr(L, "fetch_online", lambda track, session=None: calls.append(track))
    t2 = Track("Otra", "Artista", "", 100)
    assert L.fetch(t2, cache=cache) is None and L.fetch(t2, cache=cache) is None
    assert len(calls) == 2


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
