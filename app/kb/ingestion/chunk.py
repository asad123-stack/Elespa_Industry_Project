"""Section-aware chunking and metadata assignment for vehicle technical manuals."""

import re
from typing import List, Dict, Any, Tuple
from langchain_text_splitters import RecursiveCharacterTextSplitter
from app.kb.schema import Chunk, ChunkMetadata, Subsystem, ContentType, DocType, DataOrigin

# Section fallback mappings for pages with content before any explicit ALL-CAPS heading
PAGE_FALLBACK_SECTIONS: Dict[int, str] = {
    3: "INTRODUCTION",
    4: "THE TWO BIG WORDS",
    5: "IMPORTANT WARNINGS",
    7: "LEFT SIDE VIEW",
    8: "RIGHT SIDE VIEW",
    9: "DASHBOARD AND SWITCHGEAR - I",
    10: "DASHBOARD AND SWITCHGEAR - II",
    15: "UNDER-SEAT STORAGE",
    25: "SAFETY CAUTION AND WARNING",
    32: "BRAKING SAFETY",
    34: "OPERATIONAL CAUTIONS",
    36: "PARKING PRECAUTIONS",
    39: "CHARGING VENTILATION",
    41: "CONNECTOR HANDLING CAUTION",
    49: "LEGAL DISCLAIMER",
}


def is_all_caps_heading(line: str) -> bool:
    """Identifies whether a line is an ALL-CAPS section heading (excluding WARNING/CAUTION/VIN)."""
    s = line.strip()
    if not s or s in {"WARNING", "CAUTION", "INDEX", "LED"}:
        return False
    # Exclude pure numbers, VIN masks, or tiny tokens
    if s.isdigit() or len(s) < 3 or s.replace("X", "").strip() == "":
        return False
    letters = [c for c in s if c.isalpha()]
    if not letters:
        return False
    return all(c.isupper() for c in letters)


def extract_sections_from_page(page_text: str, page_num: int) -> List[Tuple[str, str]]:
    """Splits a single page's text into sections based on ALL-CAPS headings.

    Ensures WARNING and CAUTION blocks remain attached to their respective sections.
    """
    lines = page_text.splitlines()
    sections: List[Tuple[str, str]] = []
    default_section = PAGE_FALLBACK_SECTIONS.get(page_num, f"Page {page_num}")

    current_heading: str | None = None
    current_lines: List[str] = []

    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if not line:
            if current_lines:
                current_lines.append("")
            i += 1
            continue

        if is_all_caps_heading(line):
            # Check for multi-line heading
            full_heading = line
            while i + 1 < len(lines) and is_all_caps_heading(lines[i + 1].strip()):
                full_heading += " " + lines[i + 1].strip()
                i += 1

            # Flush previous section if meaningful content exists
            if current_lines:
                content = "\n".join(current_lines).strip()
                if content and len(content) > 15:
                    sections.append((current_heading or default_section, content))

            current_heading = full_heading
            current_lines = []
            i += 1
        else:
            current_lines.append(lines[i])
            i += 1

    # Flush final section on page
    if current_lines:
        content = "\n".join(current_lines).strip()
        if content and len(content) > 15:
            sections.append((current_heading or default_section, content))

    return sections


# Page-specific override map for headings appearing on several pages with different meanings
SECTION_PAGE_OVERRIDE_MAP: Dict[Tuple[str, int], Tuple[Subsystem, ContentType]] = {
    ("PARK ASSISTTM", 14): ("controller", "reference"),
    ("PARK ASSISTTM", 30): ("controller", "procedure"),
}

# Explicit section heading override map: section heading -> (subsystem, content_type)
SECTION_METADATA_MAP: Dict[str, Tuple[Subsystem, ContentType]] = {
    # Page 3
    "INTRODUCTION": ("general", "reference"),
    # Page 4
    "THE TWO BIG WORDS": ("general", "reference"),
    # Page 5
    "• FIRST AND FOREMOST": ("general", "reference"),
    "FIRST AND FOREMOST": ("general", "reference"),
    "• MAINTENANCE IS A MUST": ("general", "maintenance"),
    "MAINTENANCE IS A MUST": ("general", "maintenance"),
    "• NO TINKERING": ("safety", "warning"),
    "NO TINKERING": ("safety", "warning"),
    # Page 7, 8
    "LEFT SIDE VIEW": ("general", "reference"),
    "RIGHT SIDE VIEW": ("general", "reference"),
    # Page 9, 10
    "DASHBOARD AND SWITCHGEAR -  I": ("controller", "reference"),
    "DASHBOARD AND SWITCHGEAR - I": ("controller", "reference"),
    "DASHBOARD AND SWITCHGEAR - II": ("controller", "reference"),
    # Page 11
    "SWITCHGEAR: LEFT-HAND SIDE HORN": ("electrical", "procedure"),
    "TURNING INDICATOR": ("electrical", "procedure"),
    "HIGH BEAM SWITCH": ("electrical", "procedure"),
    "COMBINED BRAKING SYSTEM": ("brakes", "reference"),
    # Page 12
    "JOYSTICK": ("controller", "reference"),
    # Page 13
    "MOTOR STARTER": ("motor", "procedure"),
    "TOGGLE SWITCH": ("controller", "procedure"),
    # Page 14
    "ACCELERATOR GRIP": ("motor", "reference"),
    "FRONT BRAKE LEVER": ("brakes", "reference"),
    # Page 15
    "UNDER-SEAT STORAGE": ("chassis", "caution"),
    # Page 16
    "SCOOTER IDENTIFICATION NUMBER (VIN) / CHASSIS NUMBER": ("chassis", "reference"),
    # Page 17
    "MOTOR SERIAL NUMBER": ("motor", "reference"),
    "KEY CODE NUMBER": ("general", "reference"),
    # Page 18
    "ATHER APPTM APP INSTALLATION": ("general", "procedure"),
    "FAST CHARGING AT ATHER GRID": ("charger", "reference"),
    # Page 20
    "JUST BEFORE YOU GET ON THE SCOOTER THE CHECKLIST": ("general", "procedure"),
    "RECOMMENDED TYRE PRESSURE": ("chassis", "spec"),
    # Page 21
    "THINGS TO KEEP IN MIND STRONG AND SILENT MOTOR": ("motor", "reference"),
    "SUPER RESPONSIVE BRAKES": ("brakes", "procedure"),
    "HYPER QUICK MOTOR": ("motor", "reference"),
    # Page 22
    "GOOD (AND NEW) THINGS TAKE TIME": ("controller", "spec"),
    # Page 23
    "SAFETY AND OPERATING INSTRUCTIONS": ("safety", "caution"),
    # Page 24
    "PRECAUTIONS FOR A SAFE ELECTRIC RIDE": ("safety", "warning"),
    # Page 25
    "SAFETY CAUTION AND WARNING": ("safety", "warning"),
    # Page 26
    "UNLOCK THE HANDLEBAR": ("chassis", "procedure"),
    # Page 27
    "OPEN THE UNDER-SEAT STORAGE": ("chassis", "procedure"),
    # Page 28
    "SWITCH ON THE DISPLAY": ("controller", "procedure"),
    # Page 29
    "ACTIVATE THE MOTOR": ("motor", "procedure"),
    "TOGGLE TO CHANGE RIDING MODE": ("controller", "procedure"),
    # Page 31
    "MAINTAINING SPEED": ("general", "procedure"),
    "SLOWING DOWN AND BRAKING": ("brakes", "procedure"),
    # Page 32
    "BRAKING SAFETY": ("brakes", "caution"),
    # Page 33
    "REGENERATIVE BREAKING": ("brakes", "procedure"),
    "HOW TO ACTIVATE IT?": ("brakes", "procedure"),
    "REGEN DISABLED": ("brakes", "fault_signal"),
    # Page 34
    "OPERATIONAL CAUTIONS": ("controller", "fault_signal"),
    # Page 35
    "TURNING THE SCOOTER OFF AND PARKING STOPPING YOUR SCOOTER": ("general", "procedure"),
    # Page 36
    "PARKING PRECAUTIONS": ("general", "caution"),
    "PARKING": ("chassis", "warning"),
    # Page 38
    "PLUGGING IT IN": ("charger", "procedure"),
    # Page 39
    "CHARGING VENTILATION": ("charger", "procedure"),
    # Page 40
    "UNPLUGGING IT": ("charger", "procedure"),
    # Page 41
    "CONNECTOR HANDLING CAUTION": ("charger", "caution"),
    # Page 42
    "WHAT DOES THE LED SAY?": ("charger", "fault_signal"),
    # Page 44
    "VEHICLE SHUTDOWN HIBERNATION": ("battery", "maintenance"),
    "HOW TO SHUT DOWN": ("battery", "maintenance"),
    # Page 46
    "THINGS TO KEEP IN MIND WHEN NOT IN USE": ("battery", "maintenance"),
    "QUICK CLEAN-UP": ("general", "maintenance"),
    "EXTEND YOUR BATTERY LIFE": ("battery", "maintenance"),
    # Page 47
    "PULLING AND PUSHING": ("general", "caution"),
    # Page 48
    "TROUBLESHOOTING": ("general", "caution"),
    "DISCLAIMER": ("general", "reference"),
    # Page 49
    "LEGAL DISCLAIMER": ("general", "reference"),
}


def _normalize_heading(heading: str) -> str:
    """Strips leading bullet characters and normalizes whitespace."""
    s = re.sub(r"^[•\s\-\*]+\s*", "", heading).strip()
    return re.sub(r"\s+", " ", s)


def get_section_metadata(
    section: str, page: int | None = None
) -> Tuple[Subsystem, ContentType] | None:
    """Looks up (subsystem, content_type) in explicit override maps."""
    sec = section.strip()
    if page is not None and (sec, page) in SECTION_PAGE_OVERRIDE_MAP:
        return SECTION_PAGE_OVERRIDE_MAP[(sec, page)]
    if sec in SECTION_METADATA_MAP:
        return SECTION_METADATA_MAP[sec]

    norm = _normalize_heading(sec)
    if page is not None and (norm, page) in SECTION_PAGE_OVERRIDE_MAP:
        return SECTION_PAGE_OVERRIDE_MAP[(norm, page)]
    if norm in SECTION_METADATA_MAP:
        return SECTION_METADATA_MAP[norm]

    return None


def _match_subsystem(text: str) -> Subsystem | None:
    """Try to match a subsystem from a single text string (lowered). Returns None if ambiguous."""
    t = text.lower()

    # Charger / charging system — require explicit charger-related terms
    if any(k in t for k in ["ather duo", "ather grid", "charger", "charging port", "charging cable",
                             "connector", "plugging it in", "unplugging", "charge it up"]):
        return "charger"
    # Battery — require explicit battery terms, not just "charge"
    if any(k in t for k in ["battery pack", "battery life", "battery drain", "battery health",
                             "battery temp", "battery ageing", "hibernation", "shutdown mode"]):
        return "battery"
    # Brakes — require explicit braking terms (not just "lever" or "brake lever" in passing)
    if any(k in t for k in ["regenerative brak", "regen", "disc brake", "braking system",
                             "combined braking", "slowing down and braking", "braking safety"]):
        return "brakes"
    # Motor — require explicit motor/drivetrain terms
    if any(k in t for k in ["motor starter", "motor serial", "motor rpm", "drive belt",
                             "pulley", "motor health", "motor on", "motor off",
                             "hyper quick motor", "silent motor", "kickstart"]):
        return "motor"
    # Controller / electronics — dashboard, display, riding modes
    if any(k in t for k in ["dashboard", "deepview", "switchgear", "joystick",
                             "riding mode", "mode change", "park assist", "toggle switch",
                             "eco mode", "eco, ride", "ride and sport"]):
        return "controller"
    # Electrical — lights, horn, indicators
    if any(k in t for k in ["horn", "headlight", "high beam", "indicator lamp",
                             "tail lamp", "turning indicator", "guide-me-home"]):
        return "electrical"
    # Chassis / mechanical body
    if any(k in t for k in ["chassis number", "vin", "identification number",
                             "tyre", "tire pressure", "suspension", "swing arm",
                             "side stand", "under-seat storage", "seat lock",
                             "handlebar", "footrest", "grabrail", "fender",
                             "floating panel", "alloy wheel"]):
        return "chassis"
    # Safety — explicit safety/precaution context
    if any(k in t for k in ["safety and operating", "precautions for a safe",
                             "safety gear", "helmet", "fire", "extinguish",
                             "accident", "high voltage"]):
        return "safety"
    return None


def determine_subsystem(text: str, section: str, page: int | None = None) -> Subsystem:
    """Classifies chunk into a subsystem. Checks explicit override map first, then fallback keyword rules."""
    meta = get_section_metadata(section, page)
    if meta is not None:
        return meta[0]

    # Fallback to keyword rules
    match = _match_subsystem(section) or _match_subsystem(text)
    if match is not None:
        return match

    return "general"


def determine_content_type(text: str, section: str, page: int | None = None) -> ContentType:
    """Assigns semantic content type. Checks explicit override map first, then fallback keyword rules."""
    meta = get_section_metadata(section, page)
    if meta is not None:
        return meta[1]

    body = text.lower()
    heading = section.lower()
    combined = heading + " " + body

    # WARNING / CAUTION blocks — check body text (these keywords appear in content)
    if "warning" in body:
        return "warning"
    if "caution" in body:
        return "caution"

    # Fault signals
    if any(k in combined for k in ["fault in the charger", "error", "glitch",
                                    "red light", "troubleshooting", "technical issue"]):
        return "fault_signal"

    # Specs — quantitative values
    if any(k in combined for k in ["psi", "km/h", " kg", "volts", "amp ",
                                    " 5a", "22l", "15 kg", "30 kg"]):
        return "spec"

    # Maintenance
    if any(k in combined for k in ["maintenance", "inspection", "checklist",
                                    "cleaning", "clean-up", "service ",
                                    "warranty"]):
        return "maintenance"

    # Procedures — step-by-step instructions
    if any(k in combined for k in ["turn the key", "press the", "plug in",
                                    "unplug", "how to", "toggle to",
                                    "switch on", "unlock", "insert the key",
                                    "activate the motor", "stopping your"]):
        return "procedure"

    return "reference"



def is_pro_only(text: str, section: str) -> bool:
    """Checks whether the section or text contains a Pro disclaimer."""
    combined = (section + " " + text).lower()
    return bool(re.search(r"(?:available\s+only\s+with\s+pro|only\s+in\s+pro|available\s+with\s+pro|with\s+pro\b)", combined))


def chunk_pages(
    cleaned_pages: List[Dict[str, Any]],
    source_path: str = "data/raw/2025-450S-QSG.pdf",
    vehicle_model: str = "Ather 450S",
    doc_type: DocType = "owner_manual",
    data_origin: DataOrigin = "real",
    chunk_size: int = 500,
    chunk_overlap: int = 50,
) -> List[Chunk]:
    """Processes cleaned pages into semantic Chunk objects.

    Splits long sections using RecursiveCharacterTextSplitter (~500 chars with overlap).
    Assigns deterministic chunk_ids (e.g. ather450s_p27_01).
    """
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    chunks: List[Chunk] = []

    for page_item in cleaned_pages:
        page_num = page_item["page"]
        page_text = page_item["text"]

        sections = extract_sections_from_page(page_text, page_num)
        page_chunk_idx = 1

        for sec_heading, sec_content in sections:
            # Ensure heading is prepended to content for retrieval context
            if sec_heading and not sec_content.startswith(sec_heading):
                full_text = f"{sec_heading}\n{sec_content}".strip()
            else:
                full_text = sec_content.strip()

            # Split only if text exceeds target chunk size
            if len(full_text) <= chunk_size:
                split_segments = [full_text]
            else:
                split_segments = text_splitter.split_text(full_text)

            for segment in split_segments:
                chunk_id = f"ather450s_p{page_num}_{page_chunk_idx:02d}"
                subsystem = determine_subsystem(segment, sec_heading, page_num)
                content_type = determine_content_type(segment, sec_heading, page_num)
                pro_only = is_pro_only(segment, sec_heading)

                chunk = Chunk(
                    chunk_id=chunk_id,
                    text=segment,
                    metadata=ChunkMetadata(
                        source=source_path,
                        doc_type=doc_type,
                        section=sec_heading,
                        page=page_num,
                        subsystem=subsystem,
                        content_type=content_type,
                        pro_only=pro_only,
                        vehicle_model=vehicle_model,
                        data_origin=data_origin,
                    ),
                )
                chunks.append(chunk)
                page_chunk_idx += 1

    return chunks
