from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
import sqlite3
import os
import yfinance as yf
import json

app = Flask(__name__)
app.config['SECRET_KEY'] = os.urandom(24)
app.config['DATABASE'] = 'instance/portfolio.db'

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

class User(UserMixin):
    def __init__(self, id, username, email):
        self.id = id
        self.username = username
        self.email = email

def get_db():
    conn = sqlite3.connect(app.config['DATABASE'])
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with app.app_context():
        db = get_db()
        db.execute('''CREATE TABLE IF NOT EXISTS users
                      (id INTEGER PRIMARY KEY AUTOINCREMENT,
                       username TEXT UNIQUE NOT NULL,
                       email TEXT UNIQUE NOT NULL,
                       password TEXT NOT NULL,
                       created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
        
        db.execute('''CREATE TABLE IF NOT EXISTS holdings
                      (id INTEGER PRIMARY KEY AUTOINCREMENT,
                       user_id INTEGER NOT NULL,
                       symbol TEXT NOT NULL,
                       shares REAL NOT NULL,
                       purchase_price REAL NOT NULL,
                       purchase_date DATE NOT NULL,
                       FOREIGN KEY (user_id) REFERENCES users (id))''')
        
        db.execute('''CREATE TABLE IF NOT EXISTS transactions
                      (id INTEGER PRIMARY KEY AUTOINCREMENT,
                       user_id INTEGER NOT NULL,
                       symbol TEXT NOT NULL,
                       transaction_type TEXT NOT NULL,
                       shares REAL NOT NULL,
                       price REAL NOT NULL,
                       transaction_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                       FOREIGN KEY (user_id) REFERENCES users (id))''')
        db.commit()

@login_manager.user_loader
def load_user(user_id):
    db = get_db()
    user_data = db.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()
    if user_data:
        return User(user_data['id'], user_data['username'], user_data['email'])
    return None

@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        
        db = get_db()
        
        if db.execute('SELECT id FROM users WHERE username = ?', (username,)).fetchone():
            flash('Username already exists', 'error')
            return render_template('register.html')
        
        if db.execute('SELECT id FROM users WHERE email = ?', (email,)).fetchone():
            flash('Email already registered', 'error')
            return render_template('register.html')
        
        hashed_password = generate_password_hash(password)
        db.execute('INSERT INTO users (username, email, password) VALUES (?, ?, ?)',
                   (username, email, hashed_password))
        db.commit()
        
        flash('Registration successful! Please log in.', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        db = get_db()
        user_data = db.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
        
        if user_data and check_password_hash(user_data['password'], password):
            user = User(user_data['id'], user_data['username'], user_data['email'])
            login_user(user)
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid username or password', 'error')
    
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    db = get_db()
    holdings = db.execute('''SELECT symbol, SUM(shares) as total_shares, 
                             AVG(purchase_price) as avg_price
                             FROM holdings 
                             WHERE user_id = ? 
                             GROUP BY symbol''', (current_user.id,)).fetchall()
    
    portfolio_data = []
    total_value = 0
    total_cost = 0
    total_dividends = 0
    
    for holding in holdings:
        if holding['total_shares'] > 0:
            stock_info = get_stock_info(holding['symbol'])
            current_price = stock_info['current_price']
            cost_basis = holding['avg_price'] * holding['total_shares']
            current_value = current_price * holding['total_shares']
            gain_loss = current_value - cost_basis
            gain_loss_pct = (gain_loss / cost_basis * 100) if cost_basis > 0 else 0
            
            # Get additional stock data
            day_change = stock_info.get('day_change', 0)
            day_change_pct = stock_info.get('day_change_pct', 0)
            dividend_yield = stock_info.get('dividend_yield', 0)
            pe_ratio = stock_info.get('pe_ratio', 'N/A')
            market_cap = stock_info.get('market_cap', 'N/A')
            week_52_low = stock_info.get('week_52_low', current_price)
            week_52_high = stock_info.get('week_52_high', current_price)
            
            portfolio_data.append({
                'symbol': holding['symbol'],
                'shares': holding['total_shares'],
                'avg_price': holding['avg_price'],
                'current_price': current_price,
                'cost_basis': cost_basis,
                'current_value': current_value,
                'gain_loss': gain_loss,
                'gain_loss_pct': gain_loss_pct,
                'day_change': day_change,
                'day_change_pct': day_change_pct,
                'dividend_yield': dividend_yield,
                'pe_ratio': pe_ratio,
                'market_cap': market_cap,
                'week_52_low': week_52_low,
                'week_52_high': week_52_high
            })
            
            total_value += current_value
            total_cost += cost_basis
            if dividend_yield and dividend_yield != 'N/A':
                total_dividends += current_value * (dividend_yield / 100)
    
    total_gain_loss = total_value - total_cost
    total_gain_loss_pct = (total_gain_loss / total_cost * 100) if total_cost > 0 else 0
    
    # Get recent transactions
    transactions = db.execute('''SELECT * FROM transactions 
                                 WHERE user_id = ? 
                                 ORDER BY transaction_date DESC 
                                 LIMIT 10''', (current_user.id,)).fetchall()
    
    # Prepare chart data
    chart_labels = [h['symbol'] for h in portfolio_data]
    chart_values = [h['current_value'] for h in portfolio_data]
    
    # Calculate portfolio metrics
    portfolio_yield = (total_dividends / total_value * 100) if total_value > 0 else 0
    
    return render_template('dashboard.html', 
                           portfolio=portfolio_data,
                           total_value=total_value,
                           total_cost=total_cost,
                           total_gain_loss=total_gain_loss,
                           total_gain_loss_pct=total_gain_loss_pct,
                           total_dividends=total_dividends,
                           portfolio_yield=portfolio_yield,
                           chart_labels=json.dumps(chart_labels),
                           chart_values=json.dumps(chart_values),
                           transactions=transactions)

@app.route('/add_holding', methods=['POST'])
@login_required
def add_holding():
    symbol = request.form['symbol'].upper()
    shares = float(request.form['shares'])
    purchase_price = float(request.form['purchase_price'])
    purchase_date = request.form['purchase_date']
    
    db = get_db()
    db.execute('''INSERT INTO holdings (user_id, symbol, shares, purchase_price, purchase_date)
                  VALUES (?, ?, ?, ?, ?)''',
               (current_user.id, symbol, shares, purchase_price, purchase_date))
    
    db.execute('''INSERT INTO transactions (user_id, symbol, transaction_type, shares, price)
                  VALUES (?, ?, 'BUY', ?, ?)''',
               (current_user.id, symbol, shares, purchase_price))
    
    db.commit()
    flash('Holding added successfully', 'success')
    return redirect(url_for('dashboard'))

@app.route('/delete_holding/<symbol>', methods=['POST'])
@login_required
def delete_holding(symbol):
    db = get_db()
    db.execute('DELETE FROM holdings WHERE user_id = ? AND symbol = ?', 
               (current_user.id, symbol))
    db.commit()
    flash('Holding removed successfully', 'success')
    return redirect(url_for('dashboard'))

def get_stock_info(symbol):
    """Get comprehensive stock information using yfinance"""
    try:
        stock = yf.Ticker(symbol)
        info = stock.info
        hist = stock.history(period='5d')
        
        current_price = info.get('currentPrice', info.get('regularMarketPrice', 100.00))
        
        # Calculate day change
        if len(hist) >= 2:
            prev_close = hist['Close'].iloc[-2]
            day_change = current_price - prev_close
            day_change_pct = (day_change / prev_close * 100) if prev_close > 0 else 0
        else:
            day_change = 0
            day_change_pct = 0
        
        return {
            'current_price': round(current_price, 2),
            'day_change': round(day_change, 2),
            'day_change_pct': round(day_change_pct, 2),
            'dividend_yield': info.get('dividendYield', 0) * 100 if info.get('dividendYield') else 0,
            'pe_ratio': round(info.get('trailingPE', 0), 2) if info.get('trailingPE') else 'N/A',
            'market_cap': info.get('marketCap', 'N/A'),
            'week_52_low': info.get('fiftyTwoWeekLow', current_price),
            'week_52_high': info.get('fiftyTwoWeekHigh', current_price),
        }
    except Exception as e:
        print(f"Error fetching info for {symbol}: {e}")
        return {
            'current_price': 100.00,
            'day_change': 0,
            'day_change_pct': 0,
            'dividend_yield': 0,
            'pe_ratio': 'N/A',
            'market_cap': 'N/A',
            'week_52_low': 100.00,
            'week_52_high': 100.00,
        }
    
@app.route('/api/performance/<period>')
@login_required
def get_performance_data(period):
    """Get portfolio performance data for different time periods"""
    db = get_db()
    
    # Get all holdings
    holdings = db.execute('''SELECT symbol, SUM(shares) as total_shares, 
                             AVG(purchase_price) as avg_price,
                             MIN(purchase_date) as first_purchase
                             FROM holdings 
                             WHERE user_id = ? 
                             GROUP BY symbol''', (current_user.id,)).fetchall()
    
    if not holdings:
        return jsonify({'labels': [], 'invested': [], 'portfolio': [], 'gain': []})
    
    # Determine date range
    today = datetime.now()
    if period == 'week':
        start_date = today - timedelta(days=7)
        days = 7
    elif period == 'month':
        start_date = today - timedelta(days=30)
        days = 30
    elif period == 'year':
        start_date = today - timedelta(days=365)
        days = 365
    else:  # all
        # Get earliest purchase date
        earliest = min([datetime.strptime(h['first_purchase'], '%Y-%m-%d') for h in holdings])
        start_date = earliest
        days = (today - earliest).days
    
    # Calculate total invested
    total_invested = sum([h['avg_price'] * h['total_shares'] for h in holdings])
    
    # Get current portfolio value
    current_value = 0
    for holding in holdings:
        stock_info = get_stock_info(holding['symbol'])
        current_value += stock_info['current_price'] * holding['total_shares']
    
    # Generate data points
    labels = []
    invested_data = []
    portfolio_data = []
    gain_data = []
    
    step = max(1, days // 30)  # Show max 30 points
    
    for i in range(0, days + 1, step):
        date = start_date + timedelta(days=i)
        labels.append(date.strftime('%b %d' if days <= 90 else '%b %Y'))
        
        progress = i / days if days > 0 else 1
        invested_data.append(round(total_invested, 2))
        portfolio_data.append(round(total_invested + (current_value - total_invested) * progress, 2))
        gain_data.append(round((current_value - total_invested) * progress, 2))
    
    return jsonify({
        'labels': labels,
        'invested': invested_data,
        'portfolio': portfolio_data,
        'gain': gain_data
    })

if __name__ == '__main__':
    if not os.path.exists('instance'):
        os.makedirs('instance')
    init_db()
    app.run(debug=True, host='0.0.0.0', port=8080)