from flask import Flask, render_template, request, redirect, url_for, session, flash
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, timedelta
import os
import random
import json

app = Flask(__name__)

# Configure SQLite database
basedir = os.path.abspath(os.path.dirname(__file__))
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(basedir, 'flashquiz.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = 'flashquiz-secret-key-2026'

db = SQLAlchemy(app)

# ==================== MODELS ====================

class Topic(db.Model):
    id = db.Column(db.String(36), primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.String(500), default='')
    color = db.Column(db.String(20), default='#3498db')
    icon = db.Column(db.String(50), default='📚')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def card_count(self):
        return FlashCard.query.filter_by(topic_id=self.id).count()
    
    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'color': self.color,
            'icon': self.icon,
            'card_count': self.card_count(),
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M')
        }

class FlashCard(db.Model):
    id = db.Column(db.String(36), primary_key=True)
    topic_id = db.Column(db.String(36), db.ForeignKey('topic.id'), nullable=False)
    front = db.Column(db.String(1000), nullable=False)
    back = db.Column(db.String(1000), nullable=False)
    tags = db.Column(db.String(200), default='')
    difficulty = db.Column(db.Integer, default=3)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_reviewed = db.Column(db.DateTime)
    next_review = db.Column(db.DateTime)
    mastery_level = db.Column(db.Integer, default=0)
    review_count = db.Column(db.Integer, default=0)
    
    topic = db.relationship('Topic', backref=db.backref('cards', lazy=True))
    
    def get_tags_list(self):
        return [t.strip() for t in self.tags.split(',') if t.strip()] if self.tags else []
    
    def to_dict(self):
        return {
            'id': self.id,
            'topic_id': self.topic_id,
            'front': self.front,
            'back': self.back,
            'tags': self.get_tags_list(),
            'difficulty': self.difficulty,
            'mastery_level': self.mastery_level,
            'review_count': self.review_count,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M')
        }

class Quiz(db.Model):
    id = db.Column(db.String(36), primary_key=True)
    topic_id = db.Column(db.String(36), db.ForeignKey('topic.id'))
    name = db.Column(db.String(200), nullable=False)
    quiz_type = db.Column(db.String(50), default='multiple_choice')
    num_questions = db.Column(db.Integer, default=10)
    time_limit = db.Column(db.Integer, default=0)  # in seconds, 0 = no limit
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    topic = db.relationship('Topic', backref=db.backref('quizzes', lazy=True))
    questions = db.relationship('QuizQuestion', backref='quiz', lazy=True, cascade='all, delete-orphan')
    results = db.relationship('QuizResult', backref='quiz', lazy=True)

class QuizQuestion(db.Model):
    id = db.Column(db.String(36), primary_key=True)
    quiz_id = db.Column(db.String(36), db.ForeignKey('quiz.id'), nullable=False)
    card_id = db.Column(db.String(36), db.ForeignKey('flash_card.id'))
    question_text = db.Column(db.String(1000), nullable=False)
    answer = db.Column(db.String(1000), nullable=False)
    options = db.Column(db.String(2000), default='')  # JSON array for multiple choice
    question_type = db.Column(db.String(50), default='multiple_choice')
    points = db.Column(db.Integer, default=1)
    
    card = db.relationship('FlashCard', backref=db.backref('quiz_questions', lazy=True))
    
    def get_options_list(self):
        try:
            return json.loads(self.options) if self.options else []
        except:
            return []

class QuizResult(db.Model):
    id = db.Column(db.String(36), primary_key=True)
    quiz_id = db.Column(db.String(36), db.ForeignKey('quiz.id'))
    score = db.Column(db.Integer, default=0)
    total_questions = db.Column(db.Integer, default=0)
    correct_answers = db.Column(db.Integer, default=0)
    time_taken = db.Column(db.Integer, default=0)  # in seconds
    completed_at = db.Column(db.DateTime, default=datetime.utcnow)
    answers = db.Column(db.Text, default='')  # JSON: {question_id: user_answer}
    
    def get_answers_dict(self):
        try:
            return json.loads(self.answers) if self.answers else {}
        except:
            return {}
    
    def percentage(self):
        if self.total_questions == 0:
            return 0
        return int((self.correct_answers / self.total_questions) * 100)

class UserProgress(db.Model):
    id = db.Column(db.String(36), primary_key=True)
    topic_id = db.Column(db.String(36), db.ForeignKey('topic.id'))
    total_study_time = db.Column(db.Integer, default=0)  # in minutes
    cards_mastered = db.Column(db.Integer, default=0)
    total_reviews = db.Column(db.Integer, default=0)
    last_studied = db.Column(db.DateTime)
    
    topic = db.relationship('Topic', backref=db.backref('progress', uselist=False))

# ==================== HELPER FUNCTIONS ====================

def generate_uuid():
    import uuid
    return str(uuid.uuid4())

# ==================== SPACED REPETITION ====================

def calculate_next_review(card: FlashCard, performance: int) -> datetime:
    """
    Calculate next review date based on spaced repetition algorithm (SM-2 like)
    performance: 0-5 (0=failed, 1=hard, 2=ok, 3=good, 4=easy, 5=very easy)
    """
    if card.review_count == 0:
        # First review - next day
        return datetime.utcnow() + timedelta(days=1)
    
    # Based on performance and current interval
    ef = max(1.3, card.mastery_level / 100 + 0.3)  # Easiness factor (1.3-2.5)
    
    if performance <= 1:  # Failed or Hard
        ef = max(1.3, ef - 0.2)
        interval = 1  # 1 day
    elif performance == 2:  # OK
        interval = card.review_count  # Same as review count in days
    elif performance == 3:  # Good
        interval = card.review_count * 2
        ef = min(2.5, ef + 0.1)
    else:  # Easy or Very Easy
        interval = card.review_count * 3
        ef = min(2.5, ef + 0.15)
    
    # Update mastery level based on performance
    new_mastery = min(100, card.mastery_level + (performance - 2) * 15)
    
    # Save updates
    card.mastery_level = new_mastery
    card.review_count += 1
    card.last_reviewed = datetime.utcnow()
    
    return datetime.utcnow() + timedelta(days=interval)

# ==================== QUIZ GENERATOR ====================

def generate_quiz_questions(topic_id: str, num_questions: int = 10, quiz_type: str = None) -> list:
    """Generate quiz questions from flash cards in a topic"""
    cards = FlashCard.query.filter_by(topic_id=topic_id).all()
    
    if not cards:
        return []
    
    # Select random cards
    selected_cards = random.sample(cards, min(num_questions, len(cards)))
    
    questions = []
    for card in selected_cards:
        q_type = quiz_type or random.choice(['multiple_choice', 'true_false', 'fill_blank'])
        
        if q_type == 'multiple_choice':
            # Create multiple choice with 3 wrong options
            options = [card.back]
            other_cards = [c for c in cards if c.id != card.id]
            if len(other_cards) >= 3:
                wrong_cards = random.sample(other_cards, 3)
                options.extend([w.back for w in wrong_cards])
            else:
                # If not enough cards, duplicate the correct answer
                options.extend([card.back] * (3 - len(other_cards)))
            
            random.shuffle(options)
            
            questions.append({
                'type': 'multiple_choice',
                'question': card.front,
                'answer': card.back,
                'options': options,
                'card_id': card.id
            })
        
        elif q_type == 'true_false':
            # Create true/false by checking if answer contains certain words
            # Simple approach: 50/50 random
            is_true = random.choice([True, False])
            
            if is_true:
                question = card.front
                answer = "True"
            else:
                # Create a false statement by modifying the front
                question = card.front
                answer = "False"
            
            questions.append({
                'type': 'true_false',
                'question': question,
                'answer': answer,
                'card_id': card.id
            })
        
        else:  # fill_blank
            # Create fill-in-the-blank
            # Hide a word from the back as the blank
            back_words = card.back.split()
            if len(back_words) > 1:
                blank_index = random.randint(0, len(back_words) - 1)
                blank_word = back_words[blank_index]
                question = card.front + " (Fill in: " + " ".join(back_words[:blank_index] + ['___'] + back_words[blank_index+1:]) + ")"
                answer = blank_word
            else:
                question = card.front
                answer = card.back
            
            questions.append({
                'type': 'fill_blank',
                'question': question,
                'answer': answer,
                'card_id': card.id
            })
    
    return questions

# ==================== ROUTES ====================

@app.route('/')
def index():
    topics = Topic.query.order_by(Topic.updated_at.desc()).all()
    
    # Get recent activity
    recent_cards = FlashCard.query.order_by(FlashCard.created_at.desc()).limit(5).all()
    recent_quizzes = QuizResult.query.order_by(QuizResult.completed_at.desc()).limit(5).all()
    
    # Calculate stats
    total_topics = Topic.query.count()
    total_cards = FlashCard.query.count()
    total_quizzes = QuizResult.query.count()
    
    return render_template('index.html', 
                         topics=topics, 
                         recent_cards=recent_cards,
                         recent_quizzes=recent_quizzes,
                         total_topics=total_topics,
                         total_cards=total_cards,
                         total_quizzes=total_quizzes)

@app.route('/topics')
def list_topics():
    topics = Topic.query.order_by(Topic.name).all()
    return render_template('topics.html', topics=topics)

@app.route('/topic/create', methods=['GET', 'POST'])
def create_topic():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        description = request.form.get('description', '').strip()
        color = request.form.get('color', '#3498db')
        icon = request.form.get('icon', '📚')
        
        if not name:
            flash('Please enter a topic name', 'error')
            return redirect(url_for('create_topic'))
        
        topic = Topic(
            id=generate_uuid(),
            name=name,
            description=description,
            color=color,
            icon=icon
        )
        db.session.add(topic)
        db.session.commit()
        flash('Topic created successfully!', 'success')
        return redirect(url_for('list_topics'))
    
    return render_template('topic_create.html')

@app.route('/topic/<topic_id>')
def view_topic(topic_id):
    topic = Topic.query.get(topic_id)
    if not topic:
        flash('Topic not found', 'error')
        return redirect(url_for('list_topics'))
    
    cards = FlashCard.query.filter_by(topic_id=topic_id).order_by(FlashCard.mastery_level.desc(), FlashCard.created_at.desc()).all()
    quizzes = Quiz.query.filter_by(topic_id=topic_id).order_by(Quiz.created_at.desc()).all()
    
    # Progress for this topic
    progress = UserProgress.query.filter_by(topic_id=topic_id).first()
    
    return render_template('topic_view.html', topic=topic, cards=cards, quizzes=quizzes, progress=progress)

@app.route('/topic/<topic_id>/edit', methods=['GET', 'POST'])
def edit_topic(topic_id):
    topic = Topic.query.get(topic_id)
    if not topic:
        flash('Topic not found', 'error')
        return redirect(url_for('list_topics'))
    
    if request.method == 'POST':
        topic.name = request.form.get('name', topic.name).strip()
        topic.description = request.form.get('description', topic.description).strip()
        topic.color = request.form.get('color', topic.color)
        topic.icon = request.form.get('icon', topic.icon)
        db.session.commit()
        flash('Topic updated successfully!', 'success')
        return redirect(url_for('view_topic', topic_id=topic_id))
    
    return render_template('topic_edit.html', topic=topic)

@app.route('/topic/<topic_id>/delete', methods=['POST'])
def delete_topic(topic_id):
    topic = Topic.query.get(topic_id)
    if not topic:
        flash('Topic not found', 'error')
        return redirect(url_for('list_topics'))
    
    # Delete all related data
    FlashCard.query.filter_by(topic_id=topic_id).delete()
    Quiz.query.filter_by(topic_id=topic_id).delete()
    UserProgress.query.filter_by(topic_id=topic_id).delete()
    db.session.delete(topic)
    db.session.commit()
    flash('Topic and all its data deleted successfully!', 'success')
    return redirect(url_for('list_topics'))

@app.route('/topic/<topic_id>/cards')
def list_cards(topic_id):
    topic = Topic.query.get(topic_id)
    if not topic:
        flash('Topic not found', 'error')
        return redirect(url_for('list_topics'))
    
    search = request.args.get('search', '')
    tag = request.args.get('tag', '')
    
    query = FlashCard.query.filter_by(topic_id=topic_id)
    
    if search:
        query = query.filter(
            (FlashCard.front.ilike(f'%{search}%')) | 
            (FlashCard.back.ilike(f'%{search}%'))
        )
    
    if tag:
        query = query.filter(FlashCard.tags.ilike(f'%{tag}%'))
    
    cards = query.order_by(FlashCard.mastery_level, FlashCard.created_at.desc()).all()
    
    # Get all tags for this topic
    all_tags = set()
    for card in cards:
        all_tags.update(card.get_tags_list())
    
    return render_template('cards.html', topic=topic, cards=cards, search=search, tag=tag, all_tags=sorted(all_tags))

@app.route('/topic/<topic_id>/card/create', methods=['GET', 'POST'])
def create_card(topic_id):
    topic = Topic.query.get(topic_id)
    if not topic:
        flash('Topic not found', 'error')
        return redirect(url_for('list_topics'))
    
    if request.method == 'POST':
        front = request.form.get('front', '').strip()
        back = request.form.get('back', '').strip()
        tags = request.form.get('tags', '').strip()
        difficulty = int(request.form.get('difficulty', 3))
        
        if not front or not back:
            flash('Please enter both front and back', 'error')
            return redirect(url_for('create_card', topic_id=topic_id))
        
        card = FlashCard(
            id=generate_uuid(),
            topic_id=topic_id,
            front=front,
            back=back,
            tags=tags,
            difficulty=difficulty
        )
        db.session.add(card)
        db.session.commit()
        flash('Flash card created successfully!', 'success')
        return redirect(url_for('list_cards', topic_id=topic_id))
    
    return render_template('card_create.html', topic=topic)

@app.route('/card/<card_id>/edit', methods=['GET', 'POST'])
def edit_card(card_id):
    card = FlashCard.query.get(card_id)
    if not card:
        flash('Card not found', 'error')
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        card.front = request.form.get('front', card.front).strip()
        card.back = request.form.get('back', card.back).strip()
        card.tags = request.form.get('tags', card.tags).strip()
        card.difficulty = int(request.form.get('difficulty', card.difficulty))
        db.session.commit()
        flash('Flash card updated successfully!', 'success')
        return redirect(url_for('list_cards', topic_id=card.topic_id))
    
    return render_template('card_edit.html', card=card)

@app.route('/card/<card_id>/delete', methods=['POST'])
def delete_card(card_id):
    card = FlashCard.query.get(card_id)
    if not card:
        flash('Card not found', 'error')
        return redirect(url_for('index'))
    
    topic_id = card.topic_id
    db.session.delete(card)
    db.session.commit()
    flash('Flash card deleted successfully!', 'success')
    return redirect(url_for('list_cards', topic_id=topic_id))

@app.route('/topic/<topic_id>/study')
def study_cards(topic_id):
    topic = Topic.query.get(topic_id)
    if not topic:
        flash('Topic not found', 'error')
        return redirect(url_for('list_topics'))
    
    # Get cards due for review (spaced repetition)
    now = datetime.utcnow()
    due_cards = FlashCard.query.filter_by(topic_id=topic_id).filter(
        (FlashCard.next_review == None) | (FlashCard.next_review <= now)
    ).order_by(FlashCard.mastery_level, FlashCard.last_reviewed).all()
    
    if not due_cards:
        # If no cards due, get all cards
        due_cards = FlashCard.query.filter_by(topic_id=topic_id).order_by(FlashCard.mastery_level).all()
    
    if not due_cards:
        flash('No flash cards in this topic yet', 'info')
        return redirect(url_for('view_topic', topic_id=topic_id))
    
    # Store current card index in session
    session['study_topic_id'] = topic_id
    session['study_cards'] = [c.id for c in due_cards]
    session['study_index'] = 0
    session['study_shuffled'] = False
    
    return redirect(url_for('study_card'))

@app.route('/topic/<topic_id>/study/random')
def study_random(topic_id):
    topic = Topic.query.get(topic_id)
    if not topic:
        flash('Topic not found', 'error')
        return redirect(url_for('list_topics'))
    
    cards = FlashCard.query.filter_by(topic_id=topic_id).all()
    if not cards:
        flash('No flash cards in this topic yet', 'info')
        return redirect(url_for('view_topic', topic_id=topic_id))
    
    random.shuffle(cards)
    
    session['study_topic_id'] = topic_id
    session['study_cards'] = [c.id for c in cards]
    session['study_index'] = 0
    session['study_shuffled'] = True
    
    return redirect(url_for('study_card'))

@app.route('/study')
def study_card():
    if 'study_cards' not in session or not session['study_cards']:
        flash('No study session active', 'info')
        return redirect(url_for('index'))
    
    topic_id = session.get('study_topic_id')
    topic = Topic.query.get(topic_id) if topic_id else None
    
    card_ids = session['study_cards']
    current_index = session.get('study_index', 0)
    
    if current_index >= len(card_ids):
        # Study session complete
        return redirect(url_for('study_complete'))
    
    card = FlashCard.query.get(card_ids[current_index])
    if not card:
        # Card was deleted, skip it
        session['study_index'] = current_index + 1
        return redirect(url_for('study_card'))
    
    # Check if we should show front or back
    show_back = session.get(f'study_show_back_{card.id}', False)
    
    return render_template('study.html', 
                         card=card, 
                         topic=topic,
                         current_index=current_index,
                         total_cards=len(card_ids),
                         show_back=show_back)

@app.route('/study/flip', methods=['POST'])
def flip_card():
    card_id = request.form.get('card_id')
    card = FlashCard.query.get(card_id)
    if not card:
        return redirect(url_for('index'))
    
    session[f'study_show_back_{card_id}'] = True
    return redirect(url_for('study_card'))

@app.route('/study/rate', methods=['POST'])
def rate_card():
    card_id = request.form.get('card_id')
    performance = int(request.form.get('performance', 2))  # 0-4 (we'll map to 0-5)
    
    card = FlashCard.query.get(card_id)
    if not card:
        return redirect(url_for('index'))
    
    # Map to 0-5 scale
    performance_mapped = performance + 1
    
    # Calculate next review and update card
    next_review = calculate_next_review(card, performance_mapped)
    card.next_review = next_review
    db.session.commit()
    
    # Move to next card
    session['study_index'] = session.get('study_index', 0) + 1
    session.pop(f'study_show_back_{card_id}', None)
    
    return redirect(url_for('study_card'))

@app.route('/study/complete')
def study_complete():
    if 'study_cards' not in session:
        return redirect(url_for('index'))
    
    topic_id = session.get('study_topic_id')
    topic = Topic.query.get(topic_id) if topic_id else None
    total_cards = len(session.get('study_cards', []))
    
    # Clear study session
    session.pop('study_topic_id', None)
    session.pop('study_cards', None)
    session.pop('study_index', None)
    session.pop('study_shuffled', None)
    
    # Clear all show_back flags
    for key in list(session.keys()):
        if key.startswith('study_show_back_'):
            session.pop(key, None)
    
    return render_template('study_complete.html', topic=topic, total_cards=total_cards)

@app.route('/topic/<topic_id>/quiz/create', methods=['GET', 'POST'])
def create_quiz(topic_id):
    topic = Topic.query.get(topic_id)
    if not topic:
        flash('Topic not found', 'error')
        return redirect(url_for('list_topics'))
    
    cards = FlashCard.query.filter_by(topic_id=topic_id).all()
    if not cards:
        flash('No flash cards in this topic. Add some cards first!', 'error')
        return redirect(url_for('view_topic', topic_id=topic_id))
    
    if request.method == 'POST':
        name = request.form.get('name', f'{topic.name} Quiz')
        quiz_type = request.form.get('quiz_type', 'multiple_choice')
        num_questions = min(int(request.form.get('num_questions', 10)), len(cards))
        time_limit = int(request.form.get('time_limit', 0))
        
        quiz = Quiz(
            id=generate_uuid(),
            topic_id=topic_id,
            name=name,
            quiz_type=quiz_type,
            num_questions=num_questions,
            time_limit=time_limit
        )
        db.session.add(quiz)
        db.session.commit()
        
        # Generate questions
        questions_data = generate_quiz_questions(topic_id, num_questions, quiz_type)
        for q in questions_data:
            question = QuizQuestion(
                id=generate_uuid(),
                quiz_id=quiz.id,
                card_id=q.get('card_id'),
                question_text=q['question'],
                answer=q['answer'],
                options=json.dumps(q.get('options', [])),
                question_type=q['type'],
                points=1
            )
            db.session.add(question)
        
        db.session.commit()
        flash('Quiz created successfully!', 'success')
        return redirect(url_for('take_quiz', quiz_id=quiz.id))
    
    return render_template('quiz_create.html', topic=topic, num_cards=len(cards))

@app.route('/quiz/<quiz_id>/take')
def take_quiz(quiz_id):
    quiz = Quiz.query.get(quiz_id)
    if not quiz:
        flash('Quiz not found', 'error')
        return redirect(url_for('index'))
    
    # Shuffle questions
    questions = list(quiz.questions)
    random.shuffle(questions)
    
    # Store quiz state in session
    session['quiz_id'] = quiz_id
    session['quiz_questions'] = [q.id for q in questions]
    session['quiz_index'] = 0
    session['quiz_answers'] = {}
    session['quiz_start_time'] = datetime.utcnow().timestamp()
    
    return redirect(url_for('quiz_question'))

@app.route('/quiz/question')
def quiz_question():
    if 'quiz_id' not in session:
        flash('No quiz in progress', 'error')
        return redirect(url_for('index'))
    
    quiz = Quiz.query.get(session['quiz_id'])
    if not quiz:
        flash('Quiz not found', 'error')
        return redirect(url_for('index'))
    
    question_ids = session.get('quiz_questions', [])
    current_index = session.get('quiz_index', 0)
    
    if current_index >= len(question_ids):
        return redirect(url_for('quiz_complete'))
    
    question = QuizQuestion.query.get(question_ids[current_index])
    if not question:
        # Question was deleted, skip it
        session['quiz_index'] = current_index + 1
        return redirect(url_for('quiz_question'))
    
    # Calculate time remaining
    time_elapsed = datetime.utcnow().timestamp() - session.get('quiz_start_time', 0)
    time_remaining = quiz.time_limit - int(time_elapsed) if quiz.time_limit > 0 else None
    
    return render_template('quiz_question.html',
                         quiz=quiz,
                         question=question,
                         current_index=current_index,
                         total_questions=len(question_ids),
                         time_remaining=time_remaining)

@app.route('/quiz/answer', methods=['POST'])
def submit_answer():
    if 'quiz_id' not in session:
        return redirect(url_for('index'))
    
    question_id = request.form.get('question_id')
    user_answer = request.form.get('answer', '').strip()
    
    # Store answer
    session['quiz_answers'][question_id] = user_answer
    
    # Move to next question
    session['quiz_index'] = session.get('quiz_index', 0) + 1
    
    return redirect(url_for('quiz_question'))

@app.route('/quiz/complete')
def quiz_complete():
    if 'quiz_id' not in session:
        return redirect(url_for('index'))
    
    quiz = Quiz.query.get(session['quiz_id'])
    if not quiz:
        return redirect(url_for('index'))
    
    question_ids = session.get('quiz_questions', [])
    answers = session.get('quiz_answers', {})
    start_time = session.get('quiz_start_time', 0)
    
    # Calculate score
    correct = 0
    total = len(question_ids)
    time_taken = int(datetime.utcnow().timestamp() - start_time)
    
    for q_id in question_ids:
        question = QuizQuestion.query.get(q_id)
        if question:
            user_answer = answers.get(q_id, '').strip()
            if question.question_type == 'multiple_choice':
                # Check if user selected the correct option
                if user_answer == question.answer:
                    correct += 1
            elif question.question_type == 'true_false':
                if user_answer.lower() == question.answer.lower():
                    correct += 1
            else:  # fill_blank
                if user_answer and user_answer.lower() in question.answer.lower():
                    correct += 1
    
    # Save result
    result = QuizResult(
        id=generate_uuid(),
        quiz_id=quiz.id,
        score=correct,
        total_questions=total,
        correct_answers=correct,
        time_taken=time_taken
    )
    db.session.add(result)
    db.session.commit()
    
    # Update progress
    progress = UserProgress.query.filter_by(topic_id=quiz.topic_id).first()
    if progress:
        progress.total_study_time += time_taken // 60
        progress.total_reviews += total
        progress.last_studied = datetime.utcnow()
    else:
        progress = UserProgress(
            id=generate_uuid(),
            topic_id=quiz.topic_id,
            total_study_time=time_taken // 60,
            total_reviews=total,
            last_studied=datetime.utcnow()
        )
        db.session.add(progress)
    db.session.commit()
    
    # Check if this is part of "Take All Quizzes" sequence
    is_all_quizzes_mode = 'all_quizzes' in session
    
    if is_all_quizzes_mode:
        # Store result for this quiz in the sequence
        session['all_quizzes_results'][quiz.id] = {
            'correct': correct,
            'total': total,
            'time_taken': time_taken
        }
        
        # Move to next quiz
        session['current_quiz_index'] = session.get('current_quiz_index', 0) + 1
        
        # Clear single quiz session data but keep all_quizzes data
        session.pop('quiz_id', None)
        session.pop('quiz_questions', None)
        session.pop('quiz_index', None)
        session.pop('quiz_answers', None)
        session.pop('quiz_start_time', None)
        
        # Redirect to next quiz
        return redirect(url_for('take_next_quiz_in_sequence'))
    
    # Clear session
    session.pop('quiz_id', None)
    session.pop('quiz_questions', None)
    session.pop('quiz_index', None)
    session.pop('quiz_answers', None)
    session.pop('quiz_start_time', None)
    
    # Get questions with answers for review
    questions_with_answers = []
    for q_id in question_ids:
        question = QuizQuestion.query.get(q_id)
        if question:
            user_answer = answers.get(q_id, '')
            is_correct = False
            if question.question_type == 'multiple_choice':
                is_correct = user_answer == question.answer
            elif question.question_type == 'true_false':
                is_correct = user_answer.lower() == question.answer.lower()
            else:
                is_correct = user_answer and user_answer.lower() in question.answer.lower()
            
            questions_with_answers.append({
                'question': question,
                'user_answer': user_answer,
                'is_correct': is_correct
            })
    
    return render_template('quiz_complete.html',
                         quiz=quiz,
                         result=result,
                         questions=questions_with_answers)

@app.route('/topic/<topic_id>/quizzes/all')
def show_all_quizzes(topic_id):
    """Show all quizzes for a topic that user can take"""
    topic = Topic.query.get(topic_id)
    if not topic:
        flash('Topic not found', 'error')
        return redirect(url_for('list_topics'))
    
    quizzes = Quiz.query.filter_by(topic_id=topic_id).order_by(Quiz.created_at.desc()).all()
    
    if not quizzes:
        flash('No quizzes available for this topic', 'info')
        return redirect(url_for('view_topic', topic_id=topic_id))
    
    return render_template('quizzes_all.html', topic=topic, quizzes=quizzes)

@app.route('/topic/<topic_id>/quizzes/take-all')
def start_take_all_quizzes(topic_id):
    """Start taking all quizzes in a topic"""
    topic = Topic.query.get(topic_id)
    if not topic:
        flash('Topic not found', 'error')
        return redirect(url_for('list_topics'))
    
    quizzes = Quiz.query.filter_by(topic_id=topic_id).order_by(Quiz.created_at.asc()).all()
    
    if not quizzes:
        flash('No quizzes available for this topic', 'info')
        return redirect(url_for('view_topic', topic_id=topic_id))
    
    # Store quiz list in session
    session['all_quizzes'] = [q.id for q in quizzes]
    session['current_quiz_index'] = 0
    session['all_quizzes_topic_id'] = topic_id
    session['all_quizzes_results'] = {}
    
    # Redirect to first quiz
    return redirect(url_for('take_next_quiz_in_sequence'))

@app.route('/quizzes/take-next')
def take_next_quiz_in_sequence():
    """Take the next quiz in the sequence"""
    if 'all_quizzes' not in session or not session['all_quizzes']:
        flash('No quiz sequence in progress', 'info')
        return redirect(url_for('index'))
    
    quiz_ids = session['all_quizzes']
    current_index = session.get('current_quiz_index', 0)
    topic_id = session.get('all_quizzes_topic_id')
    
    if current_index >= len(quiz_ids):
        # All quizzes completed
        return redirect(url_for('all_quizzes_complete'))
    
    quiz_id = quiz_ids[current_index]
    quiz = Quiz.query.get(quiz_id)
    
    if not quiz:
        # Skip deleted quiz
        session['current_quiz_index'] = current_index + 1
        return redirect(url_for('take_next_quiz_in_sequence'))
    
    # Store current quiz info for tracking
    session['current_quiz_id'] = quiz_id
    session['current_quiz_name'] = quiz.name
    
    # Shuffle questions for this quiz
    questions = list(quiz.questions)
    random.shuffle(questions)
    
    # Store quiz state in session
    session['quiz_id'] = quiz_id
    session['quiz_questions'] = [q.id for q in questions]
    session['quiz_index'] = 0
    session['quiz_answers'] = {}
    session['quiz_start_time'] = datetime.utcnow().timestamp()
    
    return redirect(url_for('quiz_question'))

@app.route('/quizzes/all-complete')
def all_quizzes_complete():
    """Show results after completing all quizzes in a sequence"""
    if 'all_quizzes_results' not in session:
        return redirect(url_for('index'))
    
    topic_id = session.get('all_quizzes_topic_id')
    topic = Topic.query.get(topic_id) if topic_id else None
    
    results = session.get('all_quizzes_results', {})
    
    # Calculate totals
    total_correct = 0
    total_questions = 0
    total_time = 0
    
    quiz_results = []
    for quiz_id, result_data in results.items():
        quiz = Quiz.query.get(quiz_id)
        if quiz:
            total_correct += result_data.get('correct', 0)
            total_questions += result_data.get('total', 0)
            total_time += result_data.get('time_taken', 0)
            
            quiz_results.append({
                'quiz': quiz,
                'correct': result_data.get('correct', 0),
                'total': result_data.get('total', 0),
                'time_taken': result_data.get('time_taken', 0),
                'percentage': int((result_data.get('correct', 0) / result_data.get('total', 1) * 100)) if result_data.get('total', 0) > 0 else 0
            })
    
    # Clear session
    session.pop('all_quizzes', None)
    session.pop('current_quiz_index', None)
    session.pop('all_quizzes_topic_id', None)
    session.pop('all_quizzes_results', None)
    session.pop('current_quiz_id', None)
    session.pop('current_quiz_name', None)
    
    overall_percentage = int((total_correct / total_questions * 100)) if total_questions > 0 else 0
    
    return render_template('all_quizzes_complete.html',
                         topic=topic,
                         quiz_results=quiz_results,
                         total_correct=total_correct,
                         total_questions=total_questions,
                         total_time=total_time,
                         overall_percentage=overall_percentage)

@app.route('/progress')
def view_progress():
    topics = Topic.query.all()
    progress_data = []
    
    for topic in topics:
        progress = UserProgress.query.filter_by(topic_id=topic.id).first()
        cards = FlashCard.query.filter_by(topic_id=topic.id).all()
        
        mastered = sum(1 for c in cards if c.mastery_level >= 80)
        total = len(cards)
        
        progress_data.append({
            'topic': topic,
            'progress': progress,
            'mastered': mastered,
            'total': total,
            'mastery_percent': int((mastered / total * 100)) if total > 0 else 0
        })
    
    # Quiz results
    quiz_results = QuizResult.query.order_by(QuizResult.completed_at.desc()).limit(10).all()
    
    return render_template('progress.html', progress_data=progress_data, quiz_results=quiz_results)

@app.route('/quiz/<quiz_id>/delete', methods=['POST'])
def delete_quiz(quiz_id):
    quiz = Quiz.query.get(quiz_id)
    if not quiz:
        flash('Quiz not found', 'error')
        return redirect(url_for('index'))
    
    topic_id = quiz.topic_id
    QuizResult.query.filter_by(quiz_id=quiz_id).delete()
    db.session.delete(quiz)
    db.session.commit()
    flash('Quiz deleted successfully!', 'success')
    return redirect(url_for('view_topic', topic_id=topic_id))

@app.route('/about')
def about():
    return render_template('about.html')

# ==================== ERROR HANDLERS ====================

@app.errorhandler(404)
def page_not_found(e):
    return render_template('404.html'), 404

@app.errorhandler(500)
def internal_error(e):
    db.session.rollback()
    return render_template('500.html'), 500

# ==================== EXPORT/IMPORT ====================

@app.route('/topic/<topic_id>/export')
def export_topic(topic_id):
    """Export topic with all cards and quizzes as JSON"""
    topic = Topic.query.get(topic_id)
    if not topic:
        flash('Topic not found', 'error')
        return redirect(url_for('list_topics'))
    
    # Get all cards for this topic
    cards = FlashCard.query.filter_by(topic_id=topic_id).all()
    
    # Get all quizzes for this topic
    quizzes = Quiz.query.filter_by(topic_id=topic_id).all()
    
    # Build export data
    export_data = {
        'version': '1.0',
        'exported_at': datetime.utcnow().isoformat(),
        'topic': {
            'name': topic.name,
            'description': topic.description,
            'color': topic.color,
            'icon': topic.icon
        },
        'flash_cards': [{
            'front': card.front,
            'back': card.back,
            'tags': card.get_tags_list(),
            'difficulty': card.difficulty
        } for card in cards],
        'quizzes': []
    }
    
    # Add quizzes if any
    for quiz in quizzes:
        quiz_data = {
            'name': quiz.name,
            'quiz_type': quiz.quiz_type,
            'num_questions': quiz.num_questions,
            'time_limit': quiz.time_limit,
            'questions': []
        }
        
        for question in quiz.questions:
            quiz_data['questions'].append({
                'question_text': question.question_text,
                'answer': question.answer,
                'options': question.get_options_list(),
                'question_type': question.question_type,
                'points': question.points
            })
        
        export_data['quizzes'].append(quiz_data)
    
    # Return as JSON file
    from flask import Response
    
    response = Response(
        response=json.dumps(export_data, indent=2, ensure_ascii=False),
        mimetype='application/json',
        headers={'Content-Disposition': f'attachment; filename="flashquiz_{topic.name.lower().replace(" ", "_")}_export.json"'}
    )
    
    return response

@app.route('/topic/import', methods=['GET', 'POST'])
def import_topic():
    """Import topic from JSON file"""
    if request.method == 'POST':
        # Check if file was uploaded
        if 'file' not in request.files:
            flash('No file uploaded', 'error')
            return redirect(url_for('import_topic'))
        
        file = request.files['file']
        if file.filename == '':
            flash('No file selected', 'error')
            return redirect(url_for('import_topic'))
        
        if file and file.filename.endswith('.json'):
            try:
                data = json.loads(file.read().decode('utf-8'))
                
                # Validate data structure
                if 'topic' not in data or 'flash_cards' not in data:
                    flash('Invalid JSON format. Expected topic and flash_cards fields.', 'error')
                    return redirect(url_for('import_topic'))
                
                # Create new topic
                topic_data = data.get('topic', {})
                new_topic = Topic(
                    id=generate_uuid(),
                    name=topic_data.get('name', 'Imported Topic'),
                    description=topic_data.get('description', ''),
                    color=topic_data.get('color', '#3498db'),
                    icon=topic_data.get('icon', '📚')
                )
                db.session.add(new_topic)
                db.session.commit()
                
                # Import flash cards
                flash_cards = data.get('flash_cards', [])
                imported_cards = 0
                for card_data in flash_cards:
                    card = FlashCard(
                        id=generate_uuid(),
                        topic_id=new_topic.id,
                        front=card_data.get('front', ''),
                        back=card_data.get('back', ''),
                        tags=', '.join(card_data.get('tags', [])),
                        difficulty=card_data.get('difficulty', 3)
                    )
                    db.session.add(card)
                    imported_cards += 1
                
                # Import quizzes
                quizzes = data.get('quizzes', [])
                imported_quizzes = 0
                for quiz_data in quizzes:
                    quiz = Quiz(
                        id=generate_uuid(),
                        topic_id=new_topic.id,
                        name=quiz_data.get('name', f'{new_topic.name} Quiz'),
                        quiz_type=quiz_data.get('quiz_type', 'multiple_choice'),
                        num_questions=quiz_data.get('num_questions', 10),
                        time_limit=quiz_data.get('time_limit', 0)
                    )
                    db.session.add(quiz)
                    
                    # Import quiz questions
                    for question_data in quiz_data.get('questions', []):
                        question = QuizQuestion(
                            id=generate_uuid(),
                            quiz_id=quiz.id,
                            question_text=question_data.get('question_text', ''),
                            answer=question_data.get('answer', ''),
                            options=json.dumps(question_data.get('options', [])),
                            question_type=question_data.get('question_type', 'multiple_choice'),
                            points=question_data.get('points', 1)
                        )
                        db.session.add(question)
                    
                    imported_quizzes += 1
                
                db.session.commit()
                
                flash(f'Successfully imported! {imported_cards} cards and {imported_quizzes} quizzes.', 'success')
                return redirect(url_for('view_topic', topic_id=new_topic.id))
                
            except json.JSONDecodeError:
                flash('Invalid JSON file. Please upload a valid JSON export file.', 'error')
            except Exception as e:
                db.session.rollback()
                flash(f'Error importing: {str(e)}', 'error')
        else:
            flash('Please upload a .json file', 'error')
        
        return redirect(url_for('import_topic'))
    
    # Get existing topics for reference
    topics = Topic.query.order_by(Topic.name).all()
    return render_template('import.html', topics=topics)

# ==================== PROMPT GENERATION ====================

@app.route('/topic/create/ai-prompt')
def generate_ai_prompt():
    """Generate AI prompt for creating flash cards and quizzes"""
    
    # Demo JSON structure
    demo_json = {
        "topic": {
            "name": "Example Topic",
            "description": "A sample topic to demonstrate the format",
            "color": "#3498db",
            "icon": "📚"
        },
        "flash_cards": [
            {
                "front": "What is the capital of France?",
                "back": "Paris",
                "tags": ["geography", "europe"],
                "difficulty": 2
            },
            {
                "front": "What is the largest planet in our solar system?",
                "back": "Jupiter",
                "tags": ["science", "astronomy"],
                "difficulty": 3
            },
            {
                "front": "What is H2O?",
                "back": "Water",
                "tags": ["chemistry"],
                "difficulty": 1
            }
        ],
        "quizzes": [
            {
                "name": "Example Quiz",
                "quiz_type": "multiple_choice",
                "num_questions": 5,
                "time_limit": 0,
                "questions": [
                    {
                        "question_text": "What is the capital of France?",
                        "answer": "Paris",
                        "options": ["Paris", "London", "Berlin", "Madrid"],
                        "question_type": "multiple_choice",
                        "points": 1
                    },
                    {
                        "question_text": "Is Jupiter the largest planet?",
                        "answer": "True",
                        "question_type": "true_false",
                        "points": 1
                    },
                    {
                        "question_text": "What is H2O? (Fill in the blank)",
                        "answer": "Water",
                        "question_type": "fill_blank",
                        "points": 1
                    }
                ]
            }
        ]
    }
    
    # Format demo JSON as pretty string
    demo_json_str = json.dumps(demo_json, indent=2, ensure_ascii=False)
    
    # Generate prompt
    prompt = f"""You are an expert educator and content creator. I need you to create a comprehensive set of flash cards and quizzes for a topic I want to learn.

REQUIREMENTS:
1. Create a well-structured topic with flash cards (Q&A pairs)
2. Include quizzes based on the flash cards
3. Output MUST be in the EXACT JSON format shown below
4. Each flash card should have: front (question), back (answer), tags (array), difficulty (1-5)
5. Each quiz should have: name, quiz_type (multiple_choice/true_false/fill_blank), questions array
6. Each quiz question should have: question_text, answer, options (for multiple choice), question_type, points

TOPIC DETAILS:
- Topic Name: [YOUR TOPIC NAME]
- Description: [DESCRIBE THE TOPIC]
- Number of flash cards: [SPECIFY NUMBER, e.g., 10, 20, 50]
- Number of quizzes: [SPECIFY NUMBER, e.g., 2, 3]
- Difficulty level: [beginner/intermediate/advanced]

EXAMPLE JSON FORMAT (copy this structure exactly):
{demo_json_str}

IMPORTANT NOTES:
- The JSON must be valid and parseable
- Use real, accurate information for the topic
- Make flash cards clear and concise
- For multiple choice questions, include 4 options (1 correct, 3 incorrect)
- For true/false, the answer must be exactly "True" or "False"
- For fill_blank, create questions where a word or phrase needs to be filled in

Now, please create flash cards and quizzes for: [YOUR TOPIC HERE]"""
    
    return render_template('ai_prompt.html', prompt=prompt, demo_json=demo_json_str)

# ==================== INITIALIZATION ====================

def create_tables():
    with app.app_context():
        db.create_all()
        
        # Create sample data if no topics exist
        if Topic.query.count() == 0:
            # Sample topics
            python_topic = Topic(
                id=generate_uuid(),
                name='Python Programming',
                description='Learn Python programming concepts',
                color='#3776ab',
                icon='🐍'
            )
            math_topic = Topic(
                id=generate_uuid(),
                name='Mathematics',
                description='Math concepts and formulas',
                color='#2e86c1',
                icon='➕'
            )
            db.session.add(python_topic)
            db.session.add(math_topic)
            db.session.commit()
            
            # Sample flash cards for Python
            python_cards = [
                ('What is a Python decorator?', 'A function that takes another function and extends its behavior without explicitly modifying it'),
                ('How do you create a list in Python?', 'Using square brackets: my_list = [1, 2, 3]'),
                ('What does *args mean?', 'Allows a function to accept any number of positional arguments as a tuple'),
                ('What does **kwargs mean?', 'Allows a function to accept any number of keyword arguments as a dictionary'),
                ('How do you install a Python package?', 'Using pip: pip install package_name'),
            ]
            
            for front, back in python_cards:
                card = FlashCard(
                    id=generate_uuid(),
                    topic_id=python_topic.id,
                    front=front,
                    back=back,
                    difficulty=random.randint(1, 5)
                )
                db.session.add(card)
            
            # Sample flash cards for Math
            math_cards = [
                ('What is the Pythagorean theorem?', 'a² + b² = c²'),
                ('What is the formula for area of a circle?', 'π × r²'),
                ('What is the sum of interior angles of a triangle?', '180 degrees'),
                ('What is the value of π (pi)?', 'Approximately 3.14159'),
                ('What is the square root of 144?', '12'),
            ]
            
            for front, back in math_cards:
                card = FlashCard(
                    id=generate_uuid(),
                    topic_id=math_topic.id,
                    front=front,
                    back=back,
                    difficulty=random.randint(1, 5)
                )
                db.session.add(card)
            
            db.session.commit()

# Create tables on startup
create_tables()

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=8000)
