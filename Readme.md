# 🎙️ The Interview Room – AI Interview Coach

An AI-powered interview preparation platform designed to help candidates practise interviews, improve their communication, evaluate their answers, and receive personalized feedback.

The application features an interactive AI interviewer named **Priya**, providing a simulated HR interview experience through voice and video interaction.

---

## 🚀 Project Overview

The Interview Room helps candidates prepare for real-world interviews through an interactive interview simulation.

Users can practise answering interview questions, interact with the AI interviewer, receive answer evaluations, and review interview feedback.

The application supports optional Anthropic Claude API integration for AI-powered follow-up questions and interview reports. Without an API key, users can still practise using predefined questions and basic scoring.

## ✨ Key Features

- **AI Interview Simulation:** Practise HR interviews with an interactive AI interviewer named Priya.
- **Voice Interaction:** Use microphone-based interaction during interview practice.
- **Video Interviews:** Practise interviews using camera and microphone access.
- **Answer Evaluation:** Receive feedback and scoring for interview responses.
- **AI Follow-up Questions:** Generate contextual follow-up questions using Claude integration.
- **Interview Reports:** Review feedback and identify areas for improvement.
- **Fallback Mode:** Use predefined questions and basic scoring without an API key.
- **Interactive Interface:** Browser-based interface for an engaging interview experience.

## 🛠️ Technologies Used

| Technology | Purpose |
|---|---|
| Python | Application development |
| Flask | Backend framework |
| HTML | Web page structure |
| CSS | User interface styling |
| JavaScript | Frontend interactions |
| Anthropic Claude API | Optional AI-powered interactions |

## 📂 Project Structure

```text
AI-Interview-Coach/
│
├── static/
│   └── index.html
│
├── server.py
├── evaluator.py
├── questions.py
├── interviewer.py
├── speech.py
├── video.py
├── resume_parser.py
├── storage.py
├── config.py
├── theme.py
├── utils.py
├── requirements.txt
│
└── README.md
```

The repository also contains additional frontend and application files.

## ⚙️ Installation & Setup

Follow these steps to run the project locally.

### 1. Clone the repository

```bash
git clone https://github.com/haya2090/AI-Interview-Coach.git
```

### 2. Navigate to the project directory

```bash
cd AI-Interview-Coach
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Run the application

```bash
python server.py
```

### 5. Open the application

Open your browser and visit:

```text
http://localhost:5000
```

Use Google Chrome or Microsoft Edge and allow microphone and camera permissions when prompted.

## 🤖 AI Integration

The application supports optional integration with the Anthropic Claude API.

With Claude integration:
- AI-powered follow-up questions can be generated.
- Interview responses can receive AI-powered evaluation.
- Interview feedback reports can be generated.

The API key is optional. Without it, the application uses predefined questions and basic scoring.

## 🔒 API Key Security

- Never upload personal API keys or credentials to GitHub.
- Keep API credentials private.
- Configure your own API key when using optional AI functionality.

## 🎯 Project Objectives

The main objectives of this project are:

- Make interview preparation more interactive and accessible.
- Help candidates practise HR interview questions.
- Improve confidence and communication through practice.
- Provide structured feedback on interview responses.
- Explore the integration of AI capabilities into web applications.

## 📚 Learning Outcomes

While developing this project, I explored:

- Python-based application development.
- Backend development using Flask.
- Frontend and backend integration.
- AI API integration.
- Interactive voice and video functionality.
- Interview question management and answer evaluation.
- Building practical AI-powered web applications.

## 🚧 Project Status

**Currently under development and continuously improving.**

## 👩‍💻 Developer

**Shainaz Khan**

- GitHub: [haya2090](https://github.com/haya2090)
- LinkedIn: [Shainaz Khan](https://linkedin.com/in/shainaz-khan-29a820323)

---

⭐ If you find this project useful, consider giving the repository a star!

**Thank you for visiting The Interview Room – AI Interview Coach.**
