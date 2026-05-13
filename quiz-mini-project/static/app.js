const state = {
  sessionId: null,
  questions: [],
};

const folderInput = document.getElementById("folderInput");
const questionCountInput = document.getElementById("questionCountInput");
const generateButton = document.getElementById("generateButton");
const submitQuizButton = document.getElementById("submitQuizButton");
const statusBox = document.getElementById("statusBox");
const sourceCard = document.getElementById("sourceCard");
const sourceList = document.getElementById("sourceList");
const quizCard = document.getElementById("quizCard");
const quizForm = document.getElementById("quizForm");
const resultCard = document.getElementById("resultCard");
const scoreHeadline = document.getElementById("scoreHeadline");
const scoreSummary = document.getElementById("scoreSummary");
const resultList = document.getElementById("resultList");

async function loadConfig() {
  const response = await fetch("/api/config");
  const data = await response.json();
  folderInput.value = data.defaultFolder;
}

function setStatus(message, isError = false) {
  statusBox.textContent = message;
  statusBox.classList.remove("hidden", "error");
  if (isError) {
    statusBox.classList.add("error");
  }
}

function clearStatus() {
  statusBox.textContent = "";
  statusBox.classList.add("hidden");
  statusBox.classList.remove("error");
}

function toggleWorking(isWorking) {
  generateButton.disabled = isWorking;
  submitQuizButton.disabled = isWorking;
}

function renderSources(sources, warnings) {
  sourceList.innerHTML = "";
  sourceCard.classList.remove("hidden");

  sources.forEach((source) => {
    const sourceItem = document.createElement("article");
    sourceItem.className = "source-item";
    sourceItem.innerHTML = `
      <strong>${source.name}</strong>
      <div class="source-meta">
        <div>ประเภทไฟล์: ${source.type}</div>
        <div>อ่านข้อความได้: ${source.extracted ? "ได้" : "ไม่ได้"}</div>
        <div>จำนวนตัวอักษรที่ดึงได้: ${source.characters}</div>
        <div>ตำแหน่งไฟล์: ${source.path}</div>
        ${source.warning ? `<div>หมายเหตุ: ${source.warning}</div>` : ""}
      </div>
    `;
    sourceList.appendChild(sourceItem);
  });

  if (warnings.length > 0) {
    const warningItem = document.createElement("article");
    warningItem.className = "source-item";
    warningItem.innerHTML = `
      <strong>คำเตือนเพิ่มเติม</strong>
      <div class="source-meta">${warnings.map((warning) => `<div>${warning}</div>`).join("")}</div>
    `;
    sourceList.appendChild(warningItem);
  }
}

function renderQuiz(questions) {
  quizForm.innerHTML = "";
  quizCard.classList.remove("hidden");
  resultCard.classList.add("hidden");

  questions.forEach((question, questionIndex) => {
    const card = document.createElement("article");
    card.className = "question-card";

    const optionsMarkup = question.options
      .map(
        (option, optionIndex) => `
          <label class="option-row">
            <input type="radio" name="question-${questionIndex}" value="${optionIndex}" />
            <span>${option}</span>
          </label>
        `
      )
      .join("");

    card.innerHTML = `
      <div class="question-title">${questionIndex + 1}. ${question.prompt}</div>
      <div class="options-grid">${optionsMarkup}</div>
    `;
    quizForm.appendChild(card);
  });
}

function collectAnswers() {
  return state.questions.map((_, questionIndex) => {
    const selected = document.querySelector(`input[name="question-${questionIndex}"]:checked`);
    return selected ? Number(selected.value) : null;
  });
}

function renderResults(result) {
  resultList.innerHTML = "";
  resultCard.classList.remove("hidden");
  scoreHeadline.textContent = `${result.correctCount} / ${result.totalQuestions} คะแนน (${result.scorePercent}%)`;
  scoreSummary.textContent = result.summary;

  result.details.forEach((detail, index) => {
    const item = document.createElement("article");
    item.className = `result-item ${detail.isCorrect ? "correct" : "incorrect"}`;
    item.innerHTML = `
      <strong>ข้อ ${index + 1}: ${detail.isCorrect ? "ตอบถูก" : "ตอบผิด"}</strong>
      <div class="result-meta">
        <div>${detail.prompt}</div>
        <div>คำตอบที่เลือก: ${detail.selectedOption || "ยังไม่ได้ตอบ"}</div>
        <div>คำตอบที่ถูก: ${detail.correctOption}</div>
        <div>อ้างอิงจากไฟล์: ${detail.source}</div>
      </div>
    `;
    resultList.appendChild(item);
  });
}

async function generateQuiz() {
  clearStatus();
  toggleWorking(true);
  setStatus("กำลังอ่านเอกสารและสร้างแบบทดสอบ...");

  try {
    const response = await fetch("/api/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        folder: folderInput.value.trim(),
        questionCount: Number(questionCountInput.value || 5),
      }),
    });

    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.error || "สร้างข้อสอบไม่สำเร็จ");
    }

    state.sessionId = data.sessionId;
    state.questions = data.questions;
    renderSources(data.sources, data.warnings);
    renderQuiz(data.questions);
    setStatus(`สร้างข้อสอบสำเร็จ ${data.questionCount} ข้อ จากโฟลเดอร์ ${data.folder}`);
  } catch (error) {
    setStatus(error.message, true);
  } finally {
    toggleWorking(false);
  }
}

async function scoreQuiz() {
  if (!state.sessionId) {
    setStatus("ยังไม่มีข้อสอบให้ตรวจ กรุณาสร้าง quiz ก่อน", true);
    return;
  }

  clearStatus();
  toggleWorking(true);
  setStatus("กำลังตรวจคำตอบ...");

  try {
    const response = await fetch("/api/score", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        sessionId: state.sessionId,
        answers: collectAnswers(),
      }),
    });

    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.error || "ตรวจคำตอบไม่สำเร็จ");
    }

    renderResults(data);
    setStatus("ตรวจคำตอบเสร็จแล้ว เลื่อนลงดูผลลัพธ์ได้เลย");
  } catch (error) {
    setStatus(error.message, true);
  } finally {
    toggleWorking(false);
  }
}

generateButton.addEventListener("click", generateQuiz);
submitQuizButton.addEventListener("click", scoreQuiz);
loadConfig().catch(() => {
  setStatus("โหลดค่าเริ่มต้นไม่สำเร็จ แต่ยังสามารถกรอก path เองได้", true);
});
