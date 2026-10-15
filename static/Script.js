// script.js
// ---------
// Wires up the AI Interview Coach page: loads the question bank,
// lets the user pick or write a question, submits the answer to
// /api/evaluate, and renders the structured feedback into the
// margin column.

const state = { questionBank: {} };

const el = (id) => document.getElementById(id);

// -- Setup panel toggle (API key) ------------------------------------
el("setup-toggle").addEventListener("click", () => {
  const panel = el("setup-panel");
  panel.hidden = !panel.hidden;
});

// Persist the API key only for this tab's session (not localStorage,
// not sent anywhere except our own /api/evaluate call).
el("api-key").addEventListener("input", (e) => {
  window.__apiKey = e.target.value.trim();
});

// -- Load question bank ----------------------------------------------
async function loadQuestions() {
  const res = await fetch("/api/questions");
  state.questionBank = await res.json();

  const categorySelect = el("category");
  Object.keys(state.questionBank).forEach((cat) => {
    const opt = document.createElement("option");
    opt.value = cat;
    opt.textContent = cat;
    categorySelect.appendChild(opt);
  });

  populateQuestions(categorySelect.value);
}

function populateQuestions(category) {
  const questionSelect = el("question");
  questionSelect.innerHTML = "";
  (state.questionBank[category] || []).forEach((q) => {
    const opt = document.createElement("option");
    opt.value = q;
    opt.textContent = q;
    questionSelect.appendChild(opt);
  });
}

el("category").addEventListener("change", (e) => populateQuestions(e.target.value));

// -- Evaluate ----------------------------------------------------------
el("evaluate-btn").addEventListener("click", async () => {
  const customQuestion = el("custom-question").value.trim();
  const question = customQuestion || el("question").value;
  const answer = el("answer").value.trim();
  const apiKey = window.__apiKey || "";
  const errorMsg = el("error-msg");

  errorMsg.hidden = true;

  if (!apiKey) {
    return showError("Add your Anthropic API key in Setup (top right) first.");
  }
  if (!question) {
    return showError("Please select or write a question.");
  }
  if (!answer) {
    return showError("Please type an answer to evaluate.");
  }

  const btn = el("evaluate-btn");
  btn.disabled = true;
  btn.textContent = "Evaluating...";

  try {
    const res = await fetch("/api/evaluate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, answer, api_key: apiKey }),
    });
    const data = await res.json();

    if (!res.ok) {
      showError(data.error || "Something went wrong.");
    } else {
      renderResult(data);
    }
  } catch (err) {
    showError("Could not reach the server. Is it running?");
  } finally {
    btn.disabled = false;
    btn.textContent = "Evaluate my answer";
  }
});

function showError(message) {
  const errorMsg = el("error-msg");
  errorMsg.textContent = message;
  errorMsg.hidden = false;
}

function renderResult(data) {
  el("margin-empty").hidden = true;
  el("margin-result").hidden = false;

  el("overall-score").textContent = data.overall_score.toFixed(1);

  const subscores = [
    ["Relevance", data.relevance_score],
    ["Technical", data.technical_score],
    ["Grammar", data.grammar_score],
    ["Completeness", data.completeness_score],
  ];
  el("subscores").innerHTML = subscores
    .map(([label, val]) => `<div class="subscore"><strong>${val.toFixed(1)}</strong>${label}</div>`)
    .join("");

  fillList("strengths-list", data.strengths);
  fillList("weaknesses-list", data.weaknesses);
  fillList("missing-list", data.missing_points);

  const rewriteSection = el("rewrite-section");
  if (data.improved_answer) {
    el("rewrite-text").textContent = data.improved_answer;
    rewriteSection.hidden = false;
  } else {
    rewriteSection.hidden = true;
  }
}

function fillList(id, items) {
  const listEl = el(id);
  listEl.innerHTML = "";
  if (!items || items.length === 0) {
    const li = document.createElement("li");
    li.textContent = "None noted.";
    listEl.appendChild(li);
    return;
  }
  items.forEach((item) => {
    const li = document.createElement("li");
    li.textContent = item;
    listEl.appendChild(li);
  });
}

loadQuestions();