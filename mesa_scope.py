"""Additional explicit City of Mesa primary-building descriptions, after official scope filters."""

import re


LIMITED = re.compile(
    r"\b(?:accessory|temporary|adu|guest\s*house|detached garage|remodel|repair|replacement|addition|"
    r"alteration|conversion|tenant space|demolition only|fire damage|site submittal|grading only|partial permit|"
    r"(?:civil|site|foundation|footing|electrical|mechanical|plumbing|utility|concrete|steel|frame|shell package)"
    r"(?:s| work| package| improvements)? only|limited to|restricted to|only includes|only covers|only for|\w+ package only)\b",
    re.I,
)
APARTMENT = re.compile(
    r"^New development of a \d+-story, ([1-9]\d{0,3})-unit, [\d,]+ (?:gross )?SF "
    r"(?:\([\d,]+ net SF\),? )?type [IV-]+[AB]? construction, R-2 occupancy "
    r"(?:multifamily )?apartment building(?: with site improvements\b|\.)", re.I,
)
COMMERCIAL = re.compile(
    r"^(?:"
    r"New development of a \d+-story, \d+-unit, [\d,]+ SF, type [IV-]+[AB]? construction, "
    r"R-1[^.]{0,35} occupancy [\w -]{1,60} hotel\."
    r"|New [\d,]+ SF shell warehouse construction type [IV-]+[AB]? unlimited area building\. Scope is shell building\b"
    r"|New gr[ae]y shell tilt up wall building\. Group [A-Z\d, -]+ occupancies\. Type [IV-]+[AB]? construction\."
    r"|Development of new [\d,]+ SF, type [IV-]+[AB]? construction, M occupancy shell bldg with\b"
    r"|New construction of a [\d,]+ SF, type [IV-]+[AB]? construction, group B occupancy [\w -]{1,60} coffee stand with\b"
    r"|New freestanding [\d,]+ S\.F\. Office (?:&|and) Aircraft Hangar\."
    r")", re.I,
)
ATTACHED = re.compile(r"^New (?:single|one|two|three)-story custom home with [\d,]+ SF livable\b", re.I)


def reviewed_scope(group, description):
    text = " ".join((description or "").split())
    if LIMITED.search(text) or re.search(r"\b(?:site work|site improvements|tenant improvement|shell package) only\b", text, re.I):
        return False
    return bool({"commercial": COMMERCIAL, "apartments": APARTMENT, "attached": ATTACHED}[group].match(text))


def apartment_units(description, reported):
    """Read only a singular new R-2 apartment building's explicit count. No hotel rooms."""
    text = " ".join(description.split())
    count = APARTMENT.match(text)
    if not count or len(re.findall(r"\b\d+[- ]units?\b", text, re.I)) != 1:
        raise RuntimeError("Ambiguous Mesa apartment building unit count")
    units = int(count[1])
    if reported is not None and units != reported:
        raise RuntimeError("Conflicting Mesa apartment building unit count")
    return units
