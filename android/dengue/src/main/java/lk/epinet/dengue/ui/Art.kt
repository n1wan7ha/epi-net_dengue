package lk.epinet.dengue.ui

/** One shape of a drawing: an SVG path with a fill, a line, or water that disappears when cleared. */
class Piece(
    val path: String,
    val fill: Long? = null,
    val line: Long? = null,
    val width: Float = 0f,
    val water: Boolean = false,
)

/** Something in the garden that holds water, and where its ring goes. */
class Spot(val x: Float, val y: Float, val pieces: List<Piece>)

/** The same garden and small pictures as the website (web/src/components/Garden.tsx and Home.tsx). */
object Art {
    val garden = listOf(
        Piece("M605 92a50 50 0 1 0 100 0a50 50 0 1 0 -100 0z", fill = 0xFFF7B733),
        Piece("M560 128c-6-34 40-48 58-24 16-22 58-14 56 14 34-6 44 38 10 40H556c-30-2-28-32 4-30z", fill = 0xEDFFFFFF),
        Piece("M0 330C90 240 170 262 250 226S420 214 520 262s190-30 280 26c260 60 500-30 900 20v250H0z", fill = 0xFF7DBFA6),
        Piece("M0 372c120-70 230-30 340-54s300-30 460 34c300 60 500 0 900 30v178H0z", fill = 0xFF4A9474),
        Piece("M0 412c180-28 520-34 800-6h900v154H0z", fill = 0xFF1F5B43),
        Piece("M0 462c220-34 560-24 800 0h900v98H0z", fill = 0xFFC25A35),
        Piece("M0 512c260-22 540-14 800 4h900v46H0z", fill = 0xFFA8432A),
        Piece("M92 440c-10-110 2-210 34-300l16 6c-28 92-36 188-22 294z", fill = 0xFF7A5233),
        Piece("M134 142C90 92 34 100 4 146c46-20 88-16 130-4z", fill = 0xFF2A7A52),
        Piece("M134 142C100 70 60 44 16 52c50 14 86 44 118 90z", fill = 0xFF2A7A52),
        Piece("M134 142c-4-70 26-112 76-122-36 34-56 70-76 122z", fill = 0xFF2A7A52),
        Piece("M134 142c36-56 92-66 132-34-50-2-90 10-132 34z", fill = 0xFF2A7A52),
        Piece("M134 142c50-14 94 12 104 62-34-34-64-50-104-62z", fill = 0xFF1F5B43),
        Piece("M134 142c-50 0-84 36-84 82 24-40 48-64 84-82z", fill = 0xFF1F5B43),
        Piece("M114 154a12 12 0 1 0 24 0a12 12 0 1 0 -24 0z", fill = 0xFFC98A2F),
        Piece("M136 156a12 12 0 1 0 24 0a12 12 0 1 0 -24 0z", fill = 0xFFA56C1F),
        Piece("M290 262h330v190H290z", fill = 0xFFF8E6BF),
        Piece("M560 262h60v190h-60z", fill = 0xFFD9B678),
        Piece("M250 268 330 166h250l82 102z", fill = 0xFFC4512F),
        Piece("M455 166h125l82 102H455z", fill = 0xFFA33D22),
        Piece("M262 253h388M280 230h352M298 207h315M315 185h280", line = 0x8C8A2F18, width = 3f),
        Piece("M430 318h66v134h-66z", fill = 0xFF1F5B43),
        Piece("M463 318h33v134h-33z", fill = 0xFF17452F),
        Piece("M482 388a4 4 0 1 0 8 0a4 4 0 1 0 -8 0z", fill = 0xFFF7B733),
        Piece("M322 318h74v64h-74zM359 318v64M322 350h74M528 318h64v64h-64zM560 318v64M528 350h64", fill = 0xFF2F6F86, line = 0xFFFFFDF7, width = 6f),
        Piece("M406 452h114v14H406z", fill = 0xFFE8D3A6),
    )

    val spots = listOf(
        Spot(300f, 262f, listOf(
            Piece("M246 262h112v15H246z", fill = 0xFFE9EEF0),
            Piece("M252 262h100v6H252z", water = true),
        )),
        Spot(668f, 392f, listOf(
            Piece("M630 344h76v96h-76z", fill = 0xFF64798A),
            Piece("M630 344a38 12 0 1 0 76 0a38 12 0 1 0 -76 0z", fill = 0xFF2F3F49),
            Piece("M637 344a31 8 0 1 0 62 0a31 8 0 1 0 -62 0z", water = true),
        )),
        Spot(352f, 440f, listOf(
            Piece("M322 424h60l-9 46h-42z", fill = 0xFFE07B45),
            Piece("M356 424h26l-9 46h-17z", fill = 0xFFB9552A),
            Piece("M340 424c-18-30-6-50 10-56 14 10 26 30 10 56z", fill = 0xFF2A7A52),
            Piece("M340 372a10 10 0 1 0 20 0a10 10 0 1 0 -20 0z", fill = 0xFFE23D5B),
            Piece("M312 471a40 8 0 1 0 80 0a40 8 0 1 0 -80 0z", water = true),
        )),
        Spot(212f, 474f, listOf(
            Piece("M156 482a56 29 0 1 0 112 0a56 29 0 1 0 -112 0z", fill = 0xFF1D2624),
            Piece("M156 474a56 27 0 1 0 112 0a56 27 0 1 0 -112 0z", fill = 0xFF36423F),
            Piece("M183 474a29 12 0 1 0 58 0a29 12 0 1 0 -58 0z", water = true),
        )),
        Spot(560f, 480f, listOf(
            Piece("M530 458h60l-9 52h-42z", fill = 0xFFE23D5B),
            Piece("M566 458h24l-9 52h-15z", fill = 0xFFB3203F),
            Piece("M530 458a30 9 0 1 0 60 0a30 9 0 1 0 -60 0z", fill = 0xFFFBD0D8),
            Piece("M536 459a24 6 0 1 0 48 0a24 6 0 1 0 -48 0z", water = true),
        )),
        Spot(440f, 498f, listOf(
            Piece("M402 490a24 22 0 0 0 48 0z", fill = 0xFF6B4426),
            Piece("M406 490a20 6 0 1 0 40 0a20 6 0 1 0 -40 0z", water = true),
            Piece("M442 502a20 18 0 0 0 40 0z", fill = 0xFF56351C),
            Piece("M446 502a16 5 0 1 0 32 0a16 5 0 1 0 -32 0z", water = true),
        )),
    )

    /** Empty water, stop bites, take fever seriously. On a 64 x 64 square. */
    val todo = listOf(
        listOf(
            Piece("M0 32a32 32 0 1 0 64 0a32 32 0 1 0 -64 0z", fill = 0xFFA9DCD8),
            Piece("M18 24h28l-5 26H23z", fill = 0xFFE23D5B),
            Piece("M36 24h10l-5 26h-5z", fill = 0xFFB3203F),
            Piece("M44 16c8 4 12 12 8 20", line = 0xFF2B8FC0, width = 5f),
        ),
        listOf(
            Piece("M0 32a32 32 0 1 0 64 0a32 32 0 1 0 -64 0z", fill = 0xFFF7B733),
            Piece("M24 26h16v28H24z", fill = 0xFF1F5B43),
            Piece("M33 26h7v28h-7z", fill = 0xFF17452F),
            Piece("M27 16h10v10H27z", fill = 0xFFFFFDF7),
            Piece("M43.5 17a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0 -5 0z", fill = 0xFFFFFDF7),
            Piece("M49.5 13a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0 -5 0z", fill = 0xFFFFFDF7),
            Piece("M49.5 21a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0 -5 0z", fill = 0xFFFFFDF7),
        ),
        listOf(
            Piece("M0 32a32 32 0 1 0 64 0a32 32 0 1 0 -64 0z", fill = 0xFFE58D6C),
            Piece("M28 12h9v26a10 10 0 1 1-9 0z", fill = 0xFFFFFDF7),
            Piece("M31 24h3v17a6 6 0 1 1-3 0z", fill = 0xFF7D2015),
        ),
    )
}
