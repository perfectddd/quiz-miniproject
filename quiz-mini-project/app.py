from __future__ import annotations

import json
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from quiz_engine import QuizGenerationError, generate_quiz_from_folder, summarize_score

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DEFAULT_DOCUMENT_DIR = BASE_DIR / "documents"
QUIZ_SESSIONS: dict[str, dict[str, Any]] = {}


class QuizRequestHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, directory=str(STATIC_DIR), **kwargs)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/api/config":
            self.send_json(
                {
                    "defaultFolder": str(DEFAULT_DOCUMENT_DIR.resolve()),
                }
            )
            return

        if self.path == "/":
            self.path = "/index.html"
        return super().do_GET()

    def do_POST(self) -> None:  # noqa: N802
        if self.path == "/api/generate":
            self.handle_generate()
            return
        if self.path == "/api/score":
            self.handle_score()
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def handle_generate(self) -> None:
        payload = self.read_json()
        folder = payload.get("folder") or str(DEFAULT_DOCUMENT_DIR.resolve())
        question_count = payload.get("questionCount", 5)

        try:
            quiz = generate_quiz_from_folder(folder, question_count)
        except QuizGenerationError as exc:
            self.send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        QUIZ_SESSIONS[quiz["quiz_id"]] = quiz
        public_questions = [
            {
                "id": question["id"],
                "prompt": question["prompt"],
                "options": question["options"],
            }
            for question in quiz["questions"]
        ]
        self.send_json(
            {
                "sessionId": quiz["quiz_id"],
                "folder": quiz["folder"],
                "questionCount": quiz["question_count"],
                "questions": public_questions,
                "sources": quiz["sources"],
                "warnings": quiz["warnings"],
            }
        )

    def handle_score(self) -> None:
        payload = self.read_json()
        session_id = payload.get("sessionId")
        answers = payload.get("answers", [])

        if not session_id or session_id not in QUIZ_SESSIONS:
            self.send_json({"error": "ไม่พบ session ของข้อสอบ กรุณาสร้าง quiz ใหม่"}, status=HTTPStatus.BAD_REQUEST)
            return

        quiz = QUIZ_SESSIONS[session_id]
        questions = quiz["questions"]
        if not isinstance(answers, list):
            self.send_json({"error": "รูปแบบคำตอบไม่ถูกต้อง"}, status=HTTPStatus.BAD_REQUEST)
            return

        details: list[dict[str, Any]] = []
        correct_count = 0
        for index, question in enumerate(questions):
            selected_index = answers[index] if index < len(answers) else None
            is_correct = selected_index == question["correct_index"]
            if is_correct:
                correct_count += 1

            selected_option = (
                question["options"][selected_index]
                if isinstance(selected_index, int) and 0 <= selected_index < len(question["options"])
                else None
            )
            details.append(
                {
                    "prompt": question["prompt"],
                    "selectedOption": selected_option,
                    "correctOption": question["options"][question["correct_index"]],
                    "isCorrect": is_correct,
                    "source": question["source"],
                }
            )

        total_questions = len(questions)
        score_percent = round((correct_count / total_questions) * 100) if total_questions else 0
        self.send_json(
            {
                "correctCount": correct_count,
                "totalQuestions": total_questions,
                "scorePercent": score_percent,
                "summary": summarize_score(correct_count, total_questions),
                "details": details,
            }
        )

    def read_json(self) -> dict[str, Any]:
        content_length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(content_length) if content_length else b"{}"
        return json.loads(raw_body.decode("utf-8"))

    def send_json(self, data: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def run_server(port: int = 8000) -> None:
    DEFAULT_DOCUMENT_DIR.mkdir(exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", port), QuizRequestHandler)
    print(f"Quiz app running at http://127.0.0.1:{port}")
    print(f"Default document folder: {DEFAULT_DOCUMENT_DIR.resolve()}")
    server.serve_forever()


if __name__ == "__main__":
    run_server()
