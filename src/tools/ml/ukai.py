"""AR PL UKai CN inputs and animation settings."""
from datetime import date

slug = "ukai"
font_id = "UKaiCN"
name = "AR PL UKai CN"
filename = "ar-pl-ukai-cn.svg"
download = (filename, "https://raw.githubusercontent.com/SilentByte/fonts-arphic-ukai/"
            "13f9e1e12f3a46337deeff740b19745f7d572a7b/svg/ar-pl-ukai-cn.svg",
            "326a157c8971fc94c84b3c1aaf7afc35e3892f764d1aed3ff21ca184c2cb86e1")
notice = f"{date.today()}: {name} outlines segmented for animation. Arphic Public License (ARPHICPL.TXT)."
license_file = "ARPHICPL.TXT"


def brush(d, median, unit, measure):
    return measure(d, median, unit), 0
