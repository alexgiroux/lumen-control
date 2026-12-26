"""Émoticônes de l'écran d'accueil du Kraken V4 Pro.

Dessins originaux de Lumen Control : 8 x 8 cases, une case = un niveau de gris de 1 (noir) à f (blanc), ligne par ligne.
Si la personne a ses propres fichiers (voir rc_extras), ils remplacent cette liste."""
import rc_extras

BUILTIN = [
    ("Heart", "1dd11dd1dddddddddddddddddddddddd1dddddd111dddd11111dd11111111111"),
    ("Star", "111dd111111dd111dddddddd1dddddd111dddd111dddddd11dd11dd1dd1111dd"),
    ("Smile", "11dddd111d1111d1d1d11d1dd111111dd1d11d1dd11dd11d1d1111d111dddd11"),
    ("Sad", "11dddd111d1111d1d1d11d1dd111111dd11dd11dd1d11d1d1d1111d111dddd11"),
    ("Check", "111111111111111d111111ddd1111dd1dd11dd111dddd11111dd111111111111"),
    ("Cross", "dd1111ddddd11ddd1dddddd111dddd1111dddd111dddddd1ddd11ddddd1111dd"),
    ("Music", "111ddddd111ddddd111d111d111d111d111d111d1ddd1ddddddd1ddd1dd111d1"),
    ("Bolt", "1111ddd1111ddd1111ddd1111ddddddd1111ddd1111ddd1111dd11111dd11111"),
    ("Moon", "11dddd111ddd1111ddd11111ddd11111ddd11111dddd11111dddddd111dddd11"),
    ("Sun", "d11dd11d1d1111d111dddd11d1dddd1dd1dddd1d11dddd111d1111d1d11dd11d"),
    ("Pause", "1dd11dd11dd11dd11dd11dd11dd11dd11dd11dd11dd11dd11dd11dd11dd11dd1"),
    ("Coffee", "11d1d1111d1d111111111111dddddd11ddddddd1ddddd1d1ddddddd11dddd111"),
]

EMOJIS = rc_extras.table("rc_kraken_emoji_data.py", "EMOJIS", BUILTIN)
ANIMATIONS = rc_extras.table("rc_kraken_emoji_anim.py", "ANIMATIONS", {})     # nom -> (paramètre, nombre d'images, données)
PREVIEWS = rc_extras.table("rc_kraken_emoji_prev.py", "PREVIEWS", {})
