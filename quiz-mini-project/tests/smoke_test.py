from __future__ import annotations

import tempfile
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from docx import Document
from PIL import Image, ImageDraw, ImageFont
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from quiz_engine import generate_quiz_from_folder, split_statement


def create_docx(path: Path) -> None:
    document = Document()
    document.add_heading("Science Notes", level=1)
    document.add_paragraph("Photosynthesis converts light energy into chemical energy in plants.")
    document.add_paragraph("Water boils at one hundred degrees Celsius under normal atmospheric pressure.")
    document.save(path)


def create_pdf(path: Path) -> None:
    pdf = canvas.Canvas(str(path))
    pdf.drawString(72, 800, "The Earth revolves around the Sun once every year.")
    pdf.drawString(72, 780, "A triangle has three sides and the sum of its interior angles is 180 degrees.")
    pdf.save()


def create_thai_docx(path: Path) -> None:
    document = Document()
    document.add_paragraph("กรุงเทพมหานครเป็นเมืองหลวงของประเทศไทยและเป็นศูนย์กลางทางเศรษฐกิจที่สำคัญ")
    document.add_paragraph("การสังเคราะห์ด้วยแสงเป็นกระบวนการที่พืชใช้สร้างอาหารจากพลังงานแสงอาทิตย์")
    document.add_paragraph("แม่น้ำเจ้าพระยาเป็นแม่น้ำสายสำคัญที่ไหลผ่านภาคกลางของประเทศไทย")
    document.add_paragraph("ประเทศไทยมีภูมิอากาศแบบร้อนชื้นและมีสามฤดูหลักตลอดทั้งปี")
    document.save(path)


def create_thai_pdf(path: Path) -> None:
    pdfmetrics.registerFont(TTFont("TahomaThai", "C:/Windows/Fonts/tahoma.ttf"))
    pdf = canvas.Canvas(str(path))
    pdf.setFont("TahomaThai", 16)
    pdf.drawString(72, 800, "ประเทศไทยมีภูมิอากาศแบบร้อนชื้นและมีสามฤดูหลักตลอดทั้งปี")
    pdf.drawString(72, 776, "แม่น้ำเจ้าพระยาเป็นแม่น้ำสายสำคัญที่ไหลผ่านภาคกลางของประเทศไทย")
    pdf.save()


def create_scanned_pdf(path: Path) -> None:
    image = Image.new("RGB", (1600, 900), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 54)
    draw.text((80, 120), "Photosynthesis creates food for plants using sunlight.", fill="black", font=font)
    draw.text((80, 220), "The Pacific Ocean is the largest ocean on Earth.", fill="black", font=font)

    with NamedTemporaryFile(suffix=".png", delete=False) as temp_image:
        temp_image_path = Path(temp_image.name)
    image.save(temp_image_path)

    pdf = canvas.Canvas(str(path))
    pdf.drawImage(ImageReader(str(temp_image_path)), 36, 300, width=540, height=300)
    pdf.save()
    temp_image_path.unlink(missing_ok=True)


def main() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        create_docx(temp_path / "lesson.docx")
        create_pdf(temp_path / "lesson.pdf")
        create_thai_docx(temp_path / "thai.docx")
        create_thai_pdf(temp_path / "thai.pdf")
        create_scanned_pdf(temp_path / "scanned.pdf")

        result = generate_quiz_from_folder(temp_path, 3)
        assert result["question_count"] >= 1
        assert result["questions"]

        thai_split = split_statement("กรุงเทพมหานครเป็นเมืองหลวงของประเทศไทยและเป็นศูนย์กลางทางเศรษฐกิจที่สำคัญ")
        assert thai_split is not None
        thai_stem, thai_answer = thai_split
        assert thai_stem.endswith(("ประเทศไทย", "ประเทศไทยและ"))
        assert thai_answer.startswith(("และเป็น", "เป็นศูนย์กลาง"))
        assert not thai_answer.startswith(("ะ", "ี่", "้", "็", "์"))

        thai_result = generate_quiz_from_folder(temp_path, 6)
        thai_questions = [question for question in thai_result["questions"] if "ประเทศไทย" in question["prompt"] or "ภูมิอากาศ" in question["prompt"]]
        assert thai_questions
        for question in thai_questions:
            assert question["prompt"].startswith("จากเอกสาร ข้อใด")
            for option in question["options"]:
                assert not option.startswith(("ะ", "ี่", "้", "็", "์"))
                assert len(option) >= 20
                assert "..." not in option
                assert option.endswith(("สำคัญ", "อาทิตย์", "ประเทศไทย", "ทั้งปี"))

        scanned_result = generate_quiz_from_folder(temp_path, 8)
        scanned_source = next(source for source in scanned_result["sources"] if source["name"] == "scanned.pdf")
        assert scanned_source["extracted"] is True
        assert scanned_source["characters"] > 40
        assert scanned_source["warning"] is None or "OCR" in scanned_source["warning"]

        print("Smoke test passed")
        print(f"Generated {result['question_count']} question(s)")


if __name__ == "__main__":
    main()
