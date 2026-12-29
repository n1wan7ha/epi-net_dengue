# Icon and share picture

The icon is Sri Lanka, cut into the three bars of an E for EPI-NET, with a drop of standing water whose ripples cross the sun. `icon.py` draws it from the district map (`public/data/districts.geojson`) and writes two files: `icon.svg`, the full square for phones, and `src/app/icon.svg`, the rounded one for browser tabs. It also writes the drawables of the public Android app (`android/dengue/src/main/res/drawable/ic_*.xml`). `share.html` is the picture shown when a link is shared.

To make the PNG files again, open the files in a browser at the wanted size and save a screenshot, or use any SVG tool. Sizes: `public/icons/icon-192.png`, `icon-512.png` (rounded), `maskable-512.png`, `src/app/apple-icon.png` (180, square), `src/app/favicon.ico` (16, 32, 48) and `public/share.png` (1200 x 630).
