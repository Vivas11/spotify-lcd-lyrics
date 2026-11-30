"""Fuente de la ROM A00 (japonesa) del HD44780, 5x8, en el formato de la CGRAM
(bit 4 = columna de la izquierda). Sirve para dibujar letras subrayadas.

Tomada de wokwi-elements (src/lcd1602-font-a00.ts), rasterizada del datasheet del HD44780.
Copyright (c) 2020 Uri Shaked. Licencia MIT: https://github.com/wokwi/wokwi-elements/blob/main/LICENSE
"""

GLYPHS: list[bytes] = [
    bytes.fromhex('0000000000000000'),  # 0
    bytes.fromhex('0000000000000000'),  # 1
    bytes.fromhex('0000000000000000'),  # 2
    bytes.fromhex('0000000000000000'),  # 3
    bytes.fromhex('0000000000000000'),  # 4
    bytes.fromhex('0000000000000000'),  # 5
    bytes.fromhex('0000000000000000'),  # 6
    bytes.fromhex('0000000000000000'),  # 7
    bytes.fromhex('0000000000000000'),  # 8
    bytes.fromhex('0000000000000000'),  # 9
    bytes.fromhex('0000000000000000'),  # 10
    bytes.fromhex('0000000000000000'),  # 11
    bytes.fromhex('0000000000000000'),  # 12
    bytes.fromhex('0000000000000000'),  # 13
    bytes.fromhex('0000000000000000'),  # 14
    bytes.fromhex('0000000000000000'),  # 15
    bytes.fromhex('0000000000000000'),  # 16
    bytes.fromhex('0000000000000000'),  # 17
    bytes.fromhex('0000000000000000'),  # 18
    bytes.fromhex('0000000000000000'),  # 19
    bytes.fromhex('0000000000000000'),  # 20
    bytes.fromhex('0000000000000000'),  # 21
    bytes.fromhex('0000000000000000'),  # 22
    bytes.fromhex('0000000000000000'),  # 23
    bytes.fromhex('0000000000000000'),  # 24
    bytes.fromhex('0000000000000000'),  # 25
    bytes.fromhex('0000000000000000'),  # 26
    bytes.fromhex('0000000000000000'),  # 27
    bytes.fromhex('0000000000000000'),  # 28
    bytes.fromhex('0000000000000000'),  # 29
    bytes.fromhex('0000000000000000'),  # 30
    bytes.fromhex('0000000000000000'),  # 31
    bytes.fromhex('0000000000000000'),  # 32 ' '
    bytes.fromhex('0404040400000400'),  # 33 '!'
    bytes.fromhex('0a0a0a0000000000'),  # 34 '"'
    bytes.fromhex('0a0a1f0a1f0a0a00'),  # 35 '#'
    bytes.fromhex('040f140e051e0400'),  # 36 '$'
    bytes.fromhex('1819020408130300'),  # 37 '%'
    bytes.fromhex('0c12140815120d00'),  # 38 '&'
    bytes.fromhex('0c04080000000000'),  # 39 "'"
    bytes.fromhex('0204080808040200'),  # 40 '('
    bytes.fromhex('0804020202040800'),  # 41 ')'
    bytes.fromhex('0004150e15040000'),  # 42 '*'
    bytes.fromhex('0004041f04040000'),  # 43 '+'
    bytes.fromhex('000000000c040800'),  # 44 ','
    bytes.fromhex('0000001f00000000'),  # 45 '-'
    bytes.fromhex('00000000000c0c00'),  # 46 '.'
    bytes.fromhex('0001020408100000'),  # 47 '/'
    bytes.fromhex('0e11131519110e00'),  # 48 '0'
    bytes.fromhex('040c040404040e00'),  # 49 '1'
    bytes.fromhex('0e11010204081f00'),  # 50 '2'
    bytes.fromhex('1f02040201110e00'),  # 51 '3'
    bytes.fromhex('02060a121f020200'),  # 52 '4'
    bytes.fromhex('1f101e0101110e00'),  # 53 '5'
    bytes.fromhex('0608101e11110e00'),  # 54 '6'
    bytes.fromhex('1f11010204040400'),  # 55 '7'
    bytes.fromhex('0e11110e11110e00'),  # 56 '8'
    bytes.fromhex('0e11110f01020c00'),  # 57 '9'
    bytes.fromhex('000c0c000c0c0000'),  # 58 ':'
    bytes.fromhex('000c0c000c040800'),  # 59 ';'
    bytes.fromhex('0204081008040200'),  # 60 '<'
    bytes.fromhex('00001f001f000000'),  # 61 '='
    bytes.fromhex('0804020102040800'),  # 62 '>'
    bytes.fromhex('0e11010204000400'),  # 63 '?'
    bytes.fromhex('0e11010d15150e00'),  # 64 '@'
    bytes.fromhex('0e1111111f111100'),  # 65 'A'
    bytes.fromhex('1e11111e11111e00'),  # 66 'B'
    bytes.fromhex('0e11101010110e00'),  # 67 'C'
    bytes.fromhex('1c12111111121c00'),  # 68 'D'
    bytes.fromhex('1f10101e10101f00'),  # 69 'E'
    bytes.fromhex('1f10101e10101000'),  # 70 'F'
    bytes.fromhex('0e11101711110f00'),  # 71 'G'
    bytes.fromhex('1111111f11111100'),  # 72 'H'
    bytes.fromhex('0e04040404040e00'),  # 73 'I'
    bytes.fromhex('0702020202120c00'),  # 74 'J'
    bytes.fromhex('1112141814121100'),  # 75 'K'
    bytes.fromhex('1010101010101f00'),  # 76 'L'
    bytes.fromhex('111b151511111100'),  # 77 'M'
    bytes.fromhex('1111191513111100'),  # 78 'N'
    bytes.fromhex('0e11111111110e00'),  # 79 'O'
    bytes.fromhex('1e11111e10101000'),  # 80 'P'
    bytes.fromhex('0e11111115120d00'),  # 81 'Q'
    bytes.fromhex('1e11111e14121100'),  # 82 'R'
    bytes.fromhex('0f10100e01011e00'),  # 83 'S'
    bytes.fromhex('1f04040404040400'),  # 84 'T'
    bytes.fromhex('1111111111110e00'),  # 85 'U'
    bytes.fromhex('11111111110a0400'),  # 86 'V'
    bytes.fromhex('1111111515150a00'),  # 87 'W'
    bytes.fromhex('11110a040a111100'),  # 88 'X'
    bytes.fromhex('1111110a04040400'),  # 89 'Y'
    bytes.fromhex('1f01020408101f00'),  # 90 'Z'
    bytes.fromhex('1c10101010101c00'),  # 91 '['
    bytes.fromhex('110a1f041f040400'),  # 92 '\\'
    bytes.fromhex('0e02020202020e00'),  # 93 ']'
    bytes.fromhex('040a110000000000'),  # 94 '^'
    bytes.fromhex('0000000000001f00'),  # 95 '_'
    bytes.fromhex('0804020000000000'),  # 96 '`'
    bytes.fromhex('00000e010f110f00'),  # 97 'a'
    bytes.fromhex('1010161911111e00'),  # 98 'b'
    bytes.fromhex('00000e1010110e00'),  # 99 'c'
    bytes.fromhex('01010d1311110f00'),  # 100 'd'
    bytes.fromhex('00000e111f100e00'),  # 101 'e'
    bytes.fromhex('0609081c08080800'),  # 102 'f'
    bytes.fromhex('000f11110f010e00'),  # 103 'g'
    bytes.fromhex('1010161911111100'),  # 104 'h'
    bytes.fromhex('04000c0404040e00'),  # 105 'i'
    bytes.fromhex('0200060202120c00'),  # 106 'j'
    bytes.fromhex('1010121418141200'),  # 107 'k'
    bytes.fromhex('0c04040404040e00'),  # 108 'l'
    bytes.fromhex('00001a1515111100'),  # 109 'm'
    bytes.fromhex('0000161911111100'),  # 110 'n'
    bytes.fromhex('00000e1111110e00'),  # 111 'o'
    bytes.fromhex('00001e111e101000'),  # 112 'p'
    bytes.fromhex('00000d130f010100'),  # 113 'q'
    bytes.fromhex('0000161910101000'),  # 114 'r'
    bytes.fromhex('00000e100e011e00'),  # 115 's'
    bytes.fromhex('08081c0808090600'),  # 116 't'
    bytes.fromhex('0000111111130d00'),  # 117 'u'
    bytes.fromhex('00001111110a0400'),  # 118 'v'
    bytes.fromhex('0000111515150a00'),  # 119 'w'
    bytes.fromhex('0000110a040a1100'),  # 120 'x'
    bytes.fromhex('000011110f010e00'),  # 121 'y'
    bytes.fromhex('00001f0204081f00'),  # 122 'z'
    bytes.fromhex('0204040804040200'),  # 123 '{'
    bytes.fromhex('0404040404040400'),  # 124 '|'
    bytes.fromhex('0804040204040800'),  # 125 '}'
    bytes.fromhex('0004021f02040000'),  # 126 '~'
    bytes.fromhex('0004081f08040000'),  # 127
    bytes.fromhex('0000000000000000'),  # 128
    bytes.fromhex('0000000000000000'),  # 129
    bytes.fromhex('0000000000000000'),  # 130
    bytes.fromhex('0000000000000000'),  # 131
    bytes.fromhex('0000000000000000'),  # 132
    bytes.fromhex('0000000000000000'),  # 133
    bytes.fromhex('0000000000000000'),  # 134
    bytes.fromhex('0000000000000000'),  # 135
    bytes.fromhex('0000000000000000'),  # 136
    bytes.fromhex('0000000000000000'),  # 137
    bytes.fromhex('0000000000000000'),  # 138
    bytes.fromhex('0000000000000000'),  # 139
    bytes.fromhex('0000000000000000'),  # 140
    bytes.fromhex('0000000000000000'),  # 141
    bytes.fromhex('0000000000000000'),  # 142
    bytes.fromhex('0000000000000000'),  # 143
    bytes.fromhex('0000000000000000'),  # 144
    bytes.fromhex('0000000000000000'),  # 145
    bytes.fromhex('0000000000000000'),  # 146
    bytes.fromhex('0000000000000000'),  # 147
    bytes.fromhex('0000000000000000'),  # 148
    bytes.fromhex('0000000000000000'),  # 149
    bytes.fromhex('0000000000000000'),  # 150
    bytes.fromhex('0000000000000000'),  # 151
    bytes.fromhex('0000000000000000'),  # 152
    bytes.fromhex('0000000000000000'),  # 153
    bytes.fromhex('0000000000000000'),  # 154
    bytes.fromhex('0000000000000000'),  # 155
    bytes.fromhex('0000000000000000'),  # 156
    bytes.fromhex('0000000000000000'),  # 157
    bytes.fromhex('0000000000000000'),  # 158
    bytes.fromhex('0000000000000000'),  # 159
    bytes.fromhex('0000000000000000'),  # 160
    bytes.fromhex('000000001c141c00'),  # 161
    bytes.fromhex('0704040400000000'),  # 162
    bytes.fromhex('0000000404041c00'),  # 163
    bytes.fromhex('0000000010080400'),  # 164
    bytes.fromhex('0000000c0c000000'),  # 165
    bytes.fromhex('001f011f01020400'),  # 166
    bytes.fromhex('00001f0106040800'),  # 167
    bytes.fromhex('000002040c140400'),  # 168
    bytes.fromhex('0000041f11010600'),  # 169
    bytes.fromhex('00001f0404041f00'),  # 170
    bytes.fromhex('0000021f060a1200'),  # 171
    bytes.fromhex('0000081f090a0800'),  # 172
    bytes.fromhex('0000000e02021f00'),  # 173
    bytes.fromhex('00001e021e021e00'),  # 174
    bytes.fromhex('0000001515010600'),  # 175
    bytes.fromhex('0000001f00000000'),  # 176
    bytes.fromhex('1f01050604040800'),  # 177
    bytes.fromhex('0102040c14040400'),  # 178
    bytes.fromhex('041f111101020400'),  # 179
    bytes.fromhex('001f040404041f00'),  # 180
    bytes.fromhex('021f02060a120200'),  # 181
    bytes.fromhex('081f090909091200'),  # 182
    bytes.fromhex('041f041f04040400'),  # 183
    bytes.fromhex('000f091101020c00'),  # 184
    bytes.fromhex('080f120202020400'),  # 185
    bytes.fromhex('001f010101011f00'),  # 186
    bytes.fromhex('0a1f0a0a02040800'),  # 187
    bytes.fromhex('0018011901021c00'),  # 188
    bytes.fromhex('001f0102040a1100'),  # 189
    bytes.fromhex('081f090a08080700'),  # 190
    bytes.fromhex('0011110901020c00'),  # 191
    bytes.fromhex('000f091503020c00'),  # 192
    bytes.fromhex('021c041f04040800'),  # 193
    bytes.fromhex('0015151501020400'),  # 194
    bytes.fromhex('0e001f0404040800'),  # 195
    bytes.fromhex('0808080c0a080800'),  # 196
    bytes.fromhex('04041f0404081000'),  # 197
    bytes.fromhex('000e000000001f00'),  # 198
    bytes.fromhex('001f010a040a1000'),  # 199
    bytes.fromhex('041f02040e150400'),  # 200
    bytes.fromhex('0202020202040800'),  # 201
    bytes.fromhex('0004021111111100'),  # 202
    bytes.fromhex('10101f1010100f00'),  # 203
    bytes.fromhex('001f010101020c00'),  # 204
    bytes.fromhex('0008140201010000'),  # 205
    bytes.fromhex('041f040415150400'),  # 206
    bytes.fromhex('001f01010a040200'),  # 207
    bytes.fromhex('000e000e000e0100'),  # 208
    bytes.fromhex('00040810111f0100'),  # 209
    bytes.fromhex('0001010a040a1000'),  # 210
    bytes.fromhex('001f081f08080700'),  # 211
    bytes.fromhex('08081f090a080800'),  # 212
    bytes.fromhex('000e020202021f00'),  # 213
    bytes.fromhex('001f011f01011f00'),  # 214
    bytes.fromhex('0e001f0101020400'),  # 215
    bytes.fromhex('1212121202040800'),  # 216
    bytes.fromhex('0004141415151600'),  # 217
    bytes.fromhex('0010101112141800'),  # 218
    bytes.fromhex('001f111111111f00'),  # 219
    bytes.fromhex('001f111101020400'),  # 220
    bytes.fromhex('0018000101021c00'),  # 221
    bytes.fromhex('0412080000000000'),  # 222
    bytes.fromhex('1c141c0000000000'),  # 223
    bytes.fromhex('0000091512120d00'),  # 224
    bytes.fromhex('0a000e010f110f00'),  # 225
    bytes.fromhex('00000e111e111e10'),  # 226
    bytes.fromhex('00000e100c110e00'),  # 227
    bytes.fromhex('0000111111131d10'),  # 228
    bytes.fromhex('00000f1412110e00'),  # 229
    bytes.fromhex('0000060911111e10'),  # 230
    bytes.fromhex('00000f1111110f01'),  # 231
    bytes.fromhex('0000070404140800'),  # 232
    bytes.fromhex('00021a0200000000'),  # 233
    bytes.fromhex('0200060202020202'),  # 234
    bytes.fromhex('0014081400000000'),  # 235
    bytes.fromhex('00040e14150e0400'),  # 236
    bytes.fromhex('08081c081c080f00'),  # 237
    bytes.fromhex('0e00161911111100'),  # 238
    bytes.fromhex('0a000e1111110e00'),  # 239
    bytes.fromhex('0000161911111e10'),  # 240
    bytes.fromhex('00000d1311110f01'),  # 241
    bytes.fromhex('000e111f11110e00'),  # 242
    bytes.fromhex('0000000b151a0000'),  # 243
    bytes.fromhex('00000e11110a1b00'),  # 244
    bytes.fromhex('0a0011111111130d'),  # 245
    bytes.fromhex('1f10080408101f00'),  # 246
    bytes.fromhex('00001f0a0a0a1300'),  # 247
    bytes.fromhex('1f00110a040a1100'),  # 248
    bytes.fromhex('0000111111110f01'),  # 249
    bytes.fromhex('00011e041f040400'),  # 250
    bytes.fromhex('00001f080f091100'),  # 251
    bytes.fromhex('00001f151f111100'),  # 252
    bytes.fromhex('0004001f00040000'),  # 253
    bytes.fromhex('0000000000000000'),  # 254
    bytes.fromhex('1f1f1f1f1f1f1f1f'),  # 255
]
