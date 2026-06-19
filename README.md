# FlashQuiz - Flash Card & Quiz App

A comprehensive web-based learning application that allows users to create, study, and test their knowledge through flash cards and interactive quizzes organized by topics.

## Features

### 📚 Topic Management
- Create, view, edit, and delete topics
- Organize your learning by subjects
- Custom icons and colors for each topic
- **Export topics** with all flash cards and quizzes to JSON
- **Import topics** from JSON files

### 📇 Flash Card System
- Create Q&A flash cards within topics
- Support for tags and difficulty levels (1-5)
- Track mastery level (0-100%)
- Track review count and last reviewed date
- Search and filter cards by text and tags

### 🔄 Study Modes
- **Spaced Repetition**: Smart algorithm schedules reviews based on your performance
- **Random Mode**: Shuffle cards for varied practice
- **Standard Mode**: Study cards in order
- Rate your understanding with 5 levels: Forgot 😕, Hard 😐, OK 🙂, Good 😊, Easy 😎

### ✅ Quiz System
- **Auto-generate quizzes** from flash cards
- **Multiple quiz types**:
  - Multiple Choice (4 options)
  - True/False
  - Fill-in-the-Blank
- Customizable number of questions
- Optional time limits
- Review answers after completion
- Score tracking and history
- **Take ALL quizzes in a topic** sequentially with combined results
- **View all quizzes** in a beautiful card grid

### 🤖 AI Prompt Generator
- **Generate custom prompts** for AI chatbots (ChatGPT, Claude, etc.)
- Interactive form with inputs for topic details
- One-click copy to clipboard
- Download as TXT file
- **Demo JSON format** included
- **Quick start presets** for common topics

### 📊 Progress Tracking
- Track study sessions per topic
- Monitor mastery levels (0-100%)
- View quiz history and scores
- Statistics dashboard
- Overall and per-topic analytics

## Installation

### Prerequisites
- Python 3.9+
- pip (Python package manager)

### Quick Start

1. **Clone or download the project**
2. **Create a virtual environment**:
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # Windows: .venv\Scripts\activate
   ```
3. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```
4. **Run the application**:
   ```bash
   python app.py
   ```
5. **Open your browser**: `http://localhost:8000`

## Usage Examples

### Taking ALL Quizzes in a Topic
```
1. Go to topic page
2. Click "Take All Quizzes"
3. Complete each quiz in sequence
4. See overall score + individual results
```

### Using AI to Generate Content
```
1. Go to AI Prompt Generator
2. Fill form with topic details
3. Copy prompt to AI chatbot
4. Get JSON output
5. Import into FlashQuiz
```

### Export & Import Topics
```
Export: Topic page → "Export JSON" button
Import: Top menu → "Import" → Upload JSON
```

## Project Structure

```
flashquiz/
├── app.py              # Flask app with all routes
├── requirements.txt     # Dependencies
├── templates/
│   ├── base.html       # Base with navigation
│   ├── index.html      # Home dashboard
│   ├── topics.html     # All topics
│   ├── topic_view.html # Topic with cards & quizzes
│   ├── cards.html      # List cards
│   ├── card_create.html, card_edit.html
│   ├── study.html, study_complete.html
│   ├── quiz_create.html, quiz_question.html, quiz_complete.html
│   ├── quizzes_all.html # View all quizzes
│   ├── all_quizzes_complete.html # All quizzes results
│   ├── import.html     # Import from JSON
│   ├── ai_prompt.html  # AI prompt generator
│   ├── progress.html   # Progress dashboard
│   └── about.html, 404.html, 500.html
├── static/
│   ├── css/style.css    # Stylesheet
│   └── js/app.js        # JavaScript
└── data/
    └── flashquiz.db    # SQLite database
```

## Key Features Deep Dive

### Spaced Repetition
- SM-2 inspired algorithm
- Cards scheduled based on your rating (0-4)
- Mastery level tracks progress (0-100%)
- Automatic next review date calculation

### AI Prompt Generator
- Generates prompts for ChatGPT/Claude
- Includes demo JSON format
- Customizable parameters
- Quick presets for common topics
- Validates format for import

### Take All Quizzes
- Sequential quiz taking
- Progress tracking (Quiz X of Y)
- Combined results at end
- Option to retake all

## JSON Format

**Export/Import format includes:**
- Topic metadata (name, description, color, icon)
- Flash cards (front, back, tags, difficulty)
- Quizzes with questions and options

## Technology

- **Backend**: Flask (Python)
- **Database**: SQLite
- **Frontend**: HTML5, CSS3, JavaScript
- **Port**: 8000 (default)

## License

MIT License

---

**FlashQuiz** - Learn, Study, Test, Track | © 2026
