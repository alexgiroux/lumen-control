"""Contenus facultatifs que l'application ne distribue pas (ils appartiennent à Razer) : émoticônes relevées dans Synapse
et images de langue de l'écran du Kraken V4 Pro. Une personne qui possède les siens peut les ranger dans
~/.local/share/lumen-control/extras/ ; sans eux, l'application propose ses propres dessins."""
import ast

import rc_common as rc

DIR = rc.DATA_DIR / "extras"


def table(filename, name, default):
    """Lit « NOM = {...} » ou « NOM = [...] » dans un fichier de données, sans jamais exécuter ce fichier."""
    try:
        tree = ast.parse((DIR / filename).read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == name:
                return ast.literal_eval(node.value)
    except (OSError, SyntaxError, ValueError):
        pass
    return default
