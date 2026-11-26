"""The sounds on the Sense's SD card, as the Hello app named them."""

# Alarm sound id -> name. The ids are the ones Hello's app used.
ALARM_SOUNDS: dict[int, str] = {
    4: "Pulse",
    5: "Dusk",
    6: "Lilt",
    7: "Bounce",
    8: "Celebration",
    9: "Milky Way",
    10: "Waves",
    11: "Lights",
    12: "Echo",
    13: "Drops",
    14: "Twinkle",
    15: "Silver",
    16: "Highlights",
    17: "Ripple",
    18: "Sway",
}


def ringtone_path(sound: int) -> str:
    """Where an alarm sound lives on the Sense's SD card."""
    if 4 <= sound <= 8:
        return f"/RINGTONE/DIG00{sound - 3}.raw"
    if 9 <= sound <= 14:
        return f"/RINGTONE/NEW00{sound - 8}.raw"
    if 15 <= sound <= 18:
        return f"/RINGTONE/ORG00{sound - 14}.raw"
    raise ValueError(f"unknown alarm sound {sound}")


# Sleep sound name -> file on the Sense's SD card, in the order the Hello app listed them.
SLEEP_SOUNDS: dict[str, str] = {
    "Aura": "/SLPTONES/ST010.RAW",
    "Nocturne": "/SLPTONES/ST012.RAW",
    "Morpheus": "/SLPTONES/ST009.RAW",
    "Horizon": "/SLPTONES/ST011.RAW",
    "Cosmos": "/SLPTONES/ST002.RAW",
    "Autumn Wind": "/SLPTONES/ST003.RAW",
    "Fireside": "/SLPTONES/ST004.RAW",
    "Rainfall": "/SLPTONES/ST006.RAW",
    "Forest Creek": "/SLPTONES/ST008.RAW",
    "Brown Noise": "/SLPTONES/ST001.RAW",
    "White Noise": "/SLPTONES/ST007.RAW",
}
