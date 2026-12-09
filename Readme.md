# 🎙️ The Interview Room – AI Interview Coach

An AI-powered HR interview preparation application that helps users practise interviews through voice and video, evaluate their answers, and receive feedback.

## 🚀 Project Overview

The Interview Room is an interactive AI HR interview application featuring Priya, an AI interviewer. Users can practise interview questions using their camera and microphone and receive answer evaluations.

The application supports Claude-powered follow-up questions and reports through an optional Anthropic API key. Without an API key, Priya uses predefined questions and a basic scoring mechanism.

## ✨ Key Features

- **Voice & Video Interviews:** Practise interviews using your microphone and camera.
- **AI Interview Evaluation:** Evaluate interview answers.
- **AI Follow-up Questions:** Claude-powered follow-up interactions.
- **Interview Reports:** Generate interview feedback reports.
- **Fallback Mode:** Predefined questions and simple scoring without an API key.
- **Interactive Interface:** Browser-based frontend.

## 🛠️ Technologies Used

- Python
- Flask
- HTML
- CSS
- JavaScript
- Anthropic Claude API

## 📂 Project Structure

```text
AI-Interview-Coach/
│
├── server.py          # Flask application
├── evaluator.py       # Claude follow-ups and reports
├── questions.py       # Interview questions
├── requirements.txt   # Python dependencies
│
└── static/
    └── index.html     # Frontend application
```

## ⚙️ Installation & Setup

### 1. Clone the repository

```bash
git clone https://github.com/haya2090/AI-Interview-Coach.git
cd AI-Interview-Coach
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Start the application

```bash
python server.py
```

### 4. Open in your browser

Visit:

```text
http://localhost:5000
```

Use Chrome or Edge and allow camera and microphone permissions.

### 5. Configure AI functionality

Enter your Anthropic API key on the start screen to enable Claude-powered follow-up questions and reports.

The API key is optional. Without it, the application uses predefined questions and basic scoring.

## 🔒 API Key Security

- Never commit your personal API key to GitHub.
- Use your own API key when running the application.
- Keep credentials private.

## 📌 Project Status

**Currently under development and continuously improving.**

## 👩‍💻 Developer

**Shainaz Khan**

GitHub: https://github.com/haya2090

Project Repository: https://github.com/haya2090/AI-Interview-Coach
