from __future__ import annotations

import json
import random
import re
import subprocess
import unicodedata
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from docx import Document
from pypdf import PdfReader

SUPPORTED_EXTENSIONS = {".doc", ".docx", ".pdf"}
THAI_CHAR_PATTERN = re.compile(r"[\u0E00-\u0E7F]")
THAI_LEADING_MARK_PATTERN = re.compile(r"^[\u0E31\u0E34-\u0E3A\u0E47-\u0E4E]+")
THAI_SPLIT_MARKERS = (
    "และ",
    "หรือ",
    "จาก",
    "โดย",
    "เพื่อ",
    "เมื่อ",
    "เพราะ",
    "ซึ่ง",
    "ที่",
    "ใน",
    "บน",
    "ใต้",
    "คือ",
    "เป็น",
    "มี",
    "ใช้",
    "ทำให้",
)
THAI_SUBJECT_MARKERS = ("คือ", "เป็น", "มี", "ใช้", "ทำให้", "หมายถึง")
BASE_DIR = Path(__file__).resolve().parent
WINRT_OCR_SCRIPT = BASE_DIR / "tools" / "pdf_ocr_winrt.ps1"


@dataclass
class SourceDocument:
    path: Path
    text: str
    extracted: bool
    warning: str | None = None


class QuizGenerationError(Exception):
    pass


def generate_quiz_from_folder(folder: str | Path, question_count: int = 5) -> dict[str, Any]:
    folder_path = Path(folder).expanduser()
    if not folder_path.exists() or not folder_path.is_dir():
        raise QuizGenerationError(f"ไม่พบโฟลเดอร์: {folder_path}")

    files = sorted(
        [path for path in folder_path.rglob("*") if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS]
    )
    if not files:
        raise QuizGenerationError("ไม่พบไฟล์ .doc, .docx หรือ .pdf ในโฟลเดอร์ที่เลือก")

    documents: list[SourceDocument] = []
    warnings: list[str] = []
    for file_path in files:
        document = extract_document(file_path)
        documents.append(document)
        if document.warning:
            warnings.append(document.warning)

    extracted_documents = [document for document in documents if document.extracted and document.text]
    if not extracted_documents:
        raise QuizGenerationError("อ่านไฟล์เจอ แต่ไม่สามารถดึงข้อความออกมาใช้สร้างข้อสอบได้")

    candidates = build_candidates(extracted_documents)
    if len(candidates) < 4:
        raise QuizGenerationError(
            "ข้อมูลในเอกสารยังน้อยเกินไปสำหรับสร้างข้อสอบ 4 ตัวเลือก ลองเพิ่มข้อความหรือเพิ่มจำนวนเอกสาร"
        )

    requested_count = max(1, min(int(question_count or 5), 20))
    questions = build_questions(candidates, requested_count)
    if not questions:
        raise QuizGenerationError(
            "ระบบยังสร้างคำถามไม่ได้จากเนื้อหานี้ ลองใช้เอกสารที่มีประโยคยาวขึ้นหรือมีหลายหัวข้อมากขึ้น"
        )

    return {
        "quiz_id": str(uuid.uuid4()),
        "folder": str(folder_path.resolve()),
        "question_count": len(questions),
        "questions": questions,
        "sources": [
            {
                "name": document.path.name,
                "path": str(document.path.resolve()),
                "type": document.path.suffix.lower(),
                "extracted": document.extracted,
                "warning": document.warning,
                "characters": len(document.text),
            }
            for document in documents
        ],
        "warnings": warnings,
    }


def extract_document(path: Path) -> SourceDocument:
    suffix = path.suffix.lower()
    try:
        if suffix == ".docx":
            text = extract_docx_text(path)
            return SourceDocument(path=path, text=text, extracted=bool(text))
        if suffix == ".pdf":
            text, warning = extract_pdf_text(path)
            return SourceDocument(path=path, text=text, extracted=bool(text), warning=warning)
        if suffix == ".doc":
            text = extract_doc_text_best_effort(path)
            warning = None
            if text:
                warning = f"{path.name}: ไฟล์ .doc ถูกอ่านแบบ best-effort ผลลัพธ์อาจไม่ครบ แนะนำแปลงเป็น .docx"
            else:
                warning = f"{path.name}: ไฟล์ .doc แบบเก่าดึงข้อความไม่สำเร็จ แนะนำแปลงเป็น .docx ก่อนใช้งาน"
            return SourceDocument(path=path, text=text, extracted=bool(text), warning=warning)
    except Exception as exc:  # pragma: no cover - defensive fallback
        return SourceDocument(path=path, text="", extracted=False, warning=f"{path.name}: อ่านไฟล์ไม่สำเร็จ ({exc})")

    return SourceDocument(path=path, text="", extracted=False, warning=f"{path.name}: ยังไม่รองรับไฟล์ประเภทนี้")


def extract_docx_text(path: Path) -> str:
    document = Document(path)
    chunks: list[str] = []
    for paragraph in document.paragraphs:
        text = normalize_text(paragraph.text)
        if text:
            chunks.append(text)

    for table in document.tables:
        for row in table.rows:
            cells = [normalize_text(cell.text) for cell in row.cells]
            cell_line = " | ".join(cell for cell in cells if cell)
            if cell_line:
                chunks.append(cell_line)

    return "\n".join(chunks).strip()


def extract_pdf_text(path: Path) -> tuple[str, str | None]:
    reader = PdfReader(str(path))
    chunks: list[str] = []
    for page in reader.pages:
        text = normalize_text(page.extract_text() or "")
        if text:
            chunks.append(text)
    direct_text = "\n".join(chunks).strip()
    if is_usable_pdf_text(direct_text):
        return direct_text, None

    ocr_text, ocr_warning = extract_pdf_text_with_winrt_ocr(path)
    if ocr_text:
        return ocr_text, ocr_warning

    return direct_text, ocr_warning


def is_usable_pdf_text(text: str) -> bool:
    normalized = normalize_text(text)
    if len(normalized) >= 80:
        return True
    return normalized.count(" ") >= 8


def extract_pdf_text_with_winrt_ocr(path: Path) -> tuple[str, str | None]:
    if not WINRT_OCR_SCRIPT.exists():
        return "", f"{path.name}: ไม่พบสคริปต์ OCR fallback สำหรับ PDF สแกน"

    command = [
        "powershell",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(WINRT_OCR_SCRIPT),
        "-PdfPath",
        str(path.resolve()),
        "-MaxPages",
        "10",
    ]
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
            check=False,
        )
    except Exception as exc:  # pragma: no cover
        return "", f"{path.name}: OCR fallback เรียกใช้งานไม่สำเร็จ ({exc})"

    if completed.returncode != 0:
        stderr = normalize_text(completed.stderr)
        return "", f"{path.name}: {stderr or 'ไม่สามารถใช้ Windows OCR กับไฟล์ PDF นี้ได้'}"

    stdout = completed.stdout.lstrip("\ufeff").strip()
    if not stdout:
        return "", f"{path.name}: OCR fallback ทำงานแล้ว แต่ไม่ได้ข้อความกลับมา"

    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError:
        return "", f"{path.name}: OCR fallback ส่งข้อมูลกลับมาไม่ถูกต้อง"

    text = normalize_text(payload.get("text", ""))
    language = payload.get("language") or "unknown"
    available_languages = payload.get("availableLanguages") or []
    note = f"Windows OCR ({language})"
    if "th-TH" not in available_languages:
        note += " และเครื่องนี้ยังไม่มี Thai OCR language pack"

    if text:
        return text, f"{path.name}: ใช้ {note} เพื่ออ่าน PDF แบบสแกน"

    return "", f"{path.name}: ลองใช้ {note} แล้ว แต่ยังอ่านข้อความจาก PDF สแกนไม่สำเร็จ"


def extract_doc_text_best_effort(path: Path) -> str:
    raw_bytes = path.read_bytes()
    decoded_versions = [
        raw_bytes.decode("utf-16le", errors="ignore"),
        raw_bytes.decode("cp1252", errors="ignore"),
        raw_bytes.decode("latin1", errors="ignore"),
    ]

    fragments: list[str] = []
    for decoded in decoded_versions:
        cleaned = decoded.replace("\x00", " ")
        for fragment in re.findall(r"[\u0E00-\u0E7FA-Za-z0-9][\u0E00-\u0E7FA-Za-z0-9\s,.:;()\-]{20,}", cleaned):
            normalized = normalize_text(fragment)
            if is_useful_text(normalized):
                fragments.append(normalized)

    unique_fragments: list[str] = []
    seen: set[str] = set()
    for fragment in fragments:
        key = fragment.casefold()
        if key not in seen:
            seen.add(key)
            unique_fragments.append(fragment)

    return "\n".join(unique_fragments[:120]).strip()


def normalize_text(text: str) -> str:
    text = text.replace("\r", "\n")
    text = text.replace("\u200b", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def is_useful_text(text: str) -> bool:
    if len(text) < 24:
        return False
    if text.count(" ") >= 4:
        return True
    return bool(THAI_CHAR_PATTERN.search(text)) and len(text) >= 30


def build_candidates(documents: list[SourceDocument]) -> list[dict[str, str]]:
    candidates: list[dict[str, str]] = []
    seen: set[str] = set()
    for document in documents:
        for statement in split_into_statements(document.text):
            key = statement.casefold()
            if key in seen:
                continue
            seen.add(key)
            candidates.append(
                {
                    "statement": statement,
                    "source": document.path.name,
                }
            )
    return candidates


def split_into_statements(text: str) -> list[str]:
    paragraphs = [chunk.strip() for chunk in re.split(r"\n{2,}", text) if chunk.strip()]
    statements: list[str] = []

    for paragraph in paragraphs:
        paragraph = normalize_text(paragraph)
        pieces = [piece.strip() for piece in re.split(r"(?<=[.!?;])\s+|\n", paragraph) if piece.strip()]
        if len(pieces) <= 1:
            pieces = [paragraph]
        for piece in pieces:
            piece = re.sub(r"\s+", " ", piece).strip(" -")
            if is_useful_text(piece):
                statements.append(piece)
    return statements


def build_questions(candidates: list[dict[str, str]], requested_count: int) -> list[dict[str, Any]]:
    randomizer = random.Random()
    shuffled = candidates[:]
    randomizer.shuffle(shuffled)

    questions: list[dict[str, Any]] = []
    used_stems: set[str] = set()

    for candidate in shuffled:
        statement = candidate["statement"]
        question_payload = build_question_payload(statement, candidates, candidate["source"], randomizer)
        if not question_payload:
            continue

        stem_key = question_payload["prompt"].casefold()
        if stem_key in used_stems:
            continue

        questions.append(question_payload)
        used_stems.add(stem_key)

        if len(questions) >= requested_count:
            break

    return questions


def build_question_payload(
    statement: str,
    candidates: list[dict[str, str]],
    source: str,
    randomizer: random.Random,
) -> dict[str, Any] | None:
    if is_thai_heavy_text(statement):
        return build_thai_question_payload(statement, candidates, source, randomizer)
    return build_general_cloze_question_payload(statement, candidates, source, randomizer)


def build_thai_question_payload(
    statement: str,
    candidates: list[dict[str, str]],
    source: str,
    randomizer: random.Random,
) -> dict[str, Any] | None:
    prompt_hint = create_thai_prompt_hint(statement, randomizer)
    if not prompt_hint:
        return None

    distractors = find_full_statement_distractors(statement, candidates, randomizer)
    if len(distractors) < 3:
        return None

    options = distractors[:3] + [statement]
    randomizer.shuffle(options)
    return {
        "id": str(uuid.uuid4()),
        "prompt": prompt_hint,
        "options": options,
        "correct_index": options.index(statement),
        "answer": statement,
        "source": source,
    }


def build_general_cloze_question_payload(
    statement: str,
    candidates: list[dict[str, str]],
    source: str,
    randomizer: random.Random,
) -> dict[str, Any] | None:
    split_result = split_statement(statement)
    if not split_result:
        return None

    stem, answer = split_result
    distractors = find_distractors(answer, statement, candidates, randomizer)
    if len(distractors) < 3:
        return None

    options = distractors[:3] + [answer]
    randomizer.shuffle(options)
    return {
        "id": str(uuid.uuid4()),
        "prompt": f"เติมข้อความจากเอกสารให้ถูกต้อง: {stem} ...",
        "options": options,
        "correct_index": options.index(answer),
        "answer": answer,
        "source": source,
    }


def create_thai_prompt_hint(statement: str, randomizer: random.Random) -> str | None:
    text = normalize_text(statement)
    if len(text) < 20:
        return None

    focus_phrase = extract_thai_focus_phrase(text)
    if focus_phrase:
        templates = (
            f'จากเอกสาร ข้อใดอธิบาย "{focus_phrase}" ได้ถูกต้องที่สุด',
            f'จากเอกสาร ข้อใดกล่าวถึง "{focus_phrase}" ได้ตรงที่สุด',
        )
        return randomizer.choice(templates)

    split_index = find_thai_split_index(text)
    hint = text[:split_index].strip(" ,;:-")
    if len(hint) < 12:
        hint = text[: min(len(text), 36)].strip(" ,;:-")

    if len(hint) > 44:
        hint = f"{hint[:44].rstrip()}..."
    return f"จากเอกสาร ข้อใดตรงกับหัวข้อนี้มากที่สุด: {hint}"


def extract_thai_focus_phrase(text: str) -> str | None:
    cleaned = normalize_text(text)
    for marker in THAI_SUBJECT_MARKERS:
        marker_index = cleaned.find(marker)
        if marker_index == -1:
            continue
        candidate = cleaned[:marker_index].strip(" ,;:-")
        if 4 <= len(candidate) <= 36 and not THAI_LEADING_MARK_PATTERN.match(candidate):
            return candidate

    split_index = find_thai_split_index(cleaned)
    candidate = cleaned[:split_index].strip(" ,;:-")
    if 6 <= len(candidate) <= 32:
        return candidate
    return None


def find_full_statement_distractors(
    answer_statement: str,
    candidates: list[dict[str, str]],
    randomizer: random.Random,
) -> list[str]:
    answer_length = len(answer_statement)
    pool: list[str] = []
    seen: set[str] = {answer_statement.casefold()}

    for candidate in candidates:
        distractor = candidate["statement"]
        distractor_key = distractor.casefold()
        if distractor_key in seen:
            continue
        if not is_thai_heavy_text(distractor):
            continue
        if len(distractor) < max(20, answer_length // 2):
            continue
        if len(distractor) > max(160, int(answer_length * 1.8)):
            continue
        seen.add(distractor_key)
        pool.append(distractor)

    randomizer.shuffle(pool)
    return pool


def split_statement(statement: str) -> tuple[str, str] | None:
    text = normalize_text(statement)
    if len(text) < 30:
        return None

    word_tokens = text.split()
    if is_thai_heavy_text(text):
        split_index = find_thai_split_index(text)
        stem = text[:split_index].strip(" ,;:-")
        answer = text[split_index:].strip(" ,;:-")
    elif len(word_tokens) >= 8:
        split_index = max(3, min(len(word_tokens) - 2, round(len(word_tokens) * 0.55)))
        stem = " ".join(word_tokens[:split_index]).strip(" ,;:-")
        answer = " ".join(word_tokens[split_index:]).strip(" ,;:-")
    else:
        split_index = max(12, min(len(text) - 10, round(len(text) * 0.55)))
        space_window_start = max(0, split_index - 10)
        space_window_end = min(len(text), split_index + 10)
        nearby_space = text.find(" ", space_window_start, space_window_end)
        if nearby_space != -1:
            split_index = nearby_space
        stem = text[:split_index].strip(" ,;:-")
        answer = text[split_index:].strip(" ,;:-")

    stem, answer = rebalance_orphan_marks(stem, answer)

    if len(stem) < 12 or len(answer) < 8:
        return None

    return stem, answer


def is_thai_heavy_text(text: str) -> bool:
    thai_count = sum(1 for char in text if THAI_CHAR_PATTERN.match(char))
    non_space_count = sum(1 for char in text if not char.isspace())
    if non_space_count == 0:
        return False
    return thai_count >= 8 and (thai_count / non_space_count) >= 0.35


def find_thai_split_index(text: str) -> int:
    target_index = max(12, min(len(text) - 10, round(len(text) * 0.55)))
    marker_candidates: list[tuple[int, int, int]] = []

    for priority, marker in enumerate(THAI_SPLIT_MARKERS):
        start = 0
        while True:
            marker_index = text.find(marker, start)
            if marker_index == -1:
                break
            if 10 <= marker_index <= len(text) - 10:
                marker_candidates.append((abs(marker_index - target_index), priority, marker_index))
            start = marker_index + len(marker)

    if marker_candidates:
        marker_candidates.sort(key=lambda item: (item[0], item[1], item[2]))
        best_distance = marker_candidates[0][0]
        close_candidates = [candidate for candidate in marker_candidates if candidate[0] <= best_distance + 4]
        close_candidates.sort(key=lambda item: (item[1], item[0], item[2]))
        distance, _, best_index = close_candidates[0]
        if distance <= 18:
            return best_index

    return move_to_safe_boundary(text, target_index)


def move_to_safe_boundary(text: str, target_index: int) -> int:
    split_index = max(1, min(len(text) - 1, target_index))
    while split_index < len(text) and unicodedata.combining(text[split_index]) != 0:
        split_index += 1
    while split_index > 1 and unicodedata.combining(text[split_index - 1]) != 0:
        split_index -= 1
    return max(1, min(len(text) - 1, split_index))


def rebalance_orphan_marks(stem: str, answer: str) -> tuple[str, str]:
    while answer and unicodedata.combining(answer[0]) != 0 and stem:
        stem += answer[0]
        answer = answer[1:]
    return stem.strip(), answer.strip()


def find_distractors(
    answer: str,
    original_statement: str,
    candidates: list[dict[str, str]],
    randomizer: random.Random,
) -> list[str]:
    answer_length = len(answer)
    pool: list[str] = []
    seen: set[str] = {answer.casefold()}

    for candidate in candidates:
        if candidate["statement"] == original_statement:
            continue
        split_result = split_statement(candidate["statement"])
        if not split_result:
            continue
        _, distractor = split_result
        distractor_key = distractor.casefold()
        if distractor_key in seen:
            continue
        if len(distractor) < max(8, answer_length // 2):
            continue
        if len(distractor) > max(120, answer_length * 2):
            continue
        seen.add(distractor_key)
        pool.append(distractor)

    randomizer.shuffle(pool)
    return pool


def summarize_score(correct_count: int, total_questions: int) -> str:
    if total_questions <= 0:
        return "ยังไม่มีคะแนน"
    percentage = round((correct_count / total_questions) * 100)
    if percentage >= 80:
        return "ยอดเยี่ยม คุณจับใจความจากเอกสารได้ดีมาก"
    if percentage >= 60:
        return "ทำได้ดี มีบางข้อที่ยังทบทวนจากเอกสารได้อีก"
    if percentage >= 40:
        return "พอใช้ ลองกลับไปอ่านเอกสารอีกรอบแล้วทำใหม่"
    return "ยังต้องทบทวนเนื้อหาเพิ่มเติม แล้วลองทำอีกครั้ง"
