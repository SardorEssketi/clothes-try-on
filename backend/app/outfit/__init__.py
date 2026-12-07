from app.config import slots_config
from app.outfit.rules import Notice, Slot, SlotRules


def get_rules() -> SlotRules:
    return SlotRules(slots_config())


__all__ = ["Notice", "Slot", "SlotRules", "get_rules"]
