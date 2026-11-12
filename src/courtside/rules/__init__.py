"""Rule modules. Importing them registers each rule in the global registry."""

from courtside import prescan


def load_rules() -> dict[str, prescan.RuleFn]:
    """Import the rule modules (a no-op after the first call) and return the global registry."""
    from courtside.rules import d1, d2, d4, d5, d7, d13  # noqa: F401

    return prescan._RULES
