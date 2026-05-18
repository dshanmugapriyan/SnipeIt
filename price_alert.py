import sqlite3
import requests
from bs4 import BeautifulSoup
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import time
import schedule
from datetime import datetime

def init_db():
    conn = sqlite3.connect('price_alerts.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  name TEXT NOT NULL,
                  email TEXT NOT NULL UNIQUE,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    c.execute('''CREATE TABLE IF NOT EXISTS alerts
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  user_id INTEGER NOT NULL,
                  product_url TEXT NOT NULL,
                  product_name TEXT,
                  target_price REAL NOT NULL,
                  current_price REAL,
                  is_active INTEGER DEFAULT 1,
                  last_checked TIMESTAMP,
                  is_notified INTEGER DEFAULT 0,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                  FOREIGN KEY (user_id) REFERENCES users (id))''')
    conn.commit()
    conn.close()

def get_amazon_price(url):
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
    }
    try:
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        soup = BeautifulSoup(response.content, 'html.parser')
        
        title = soup.find('span', {'id': 'productTitle'})
        product_name = title.get_text(strip=True) if title else 'Unknown Product'
        
        price_element = soup.find('span', {'class': 'a-price-whole'})
        if not price_element:
            price_element = soup.find('span', {'class': 'a-offscreen'})
        if not price_element:
            price_element = soup.find('span', {'class': 'a-price'})
            
        if price_element:
            price_text = price_element.get_text(strip=True)
            price = float(price_text.replace('$', '').replace(',', ''))
            return product_name, price
        return product_name, None
    except Exception as e:
        print(f"Error fetching price: {e}")
        return None, None

def send_email(gmail_user, gmail_password, recipient, subject, body):
    try:
        msg = MIMEMultipart()
        msg['From'] = gmail_user
        msg['To'] = recipient
        msg['Subject'] = subject
        msg.attach(MIMEText(body, 'plain'))
        
        with smtplib.SMTP_SSL('smtp.gmail.com', 465) as server:
            server.login(gmail_user, gmail_password)
            server.send_message(msg)
        return True
    except Exception as e:
        print(f"Email error: {e}")
        return False

def check_prices(gmail_user, gmail_password):
    conn = sqlite3.connect('price_alerts.db')
    c = conn.cursor()
    c.execute('''SELECT alerts.id, users.email, users.name, alerts.product_url, 
                        alerts.product_name, alerts.target_price
                 FROM alerts
                 JOIN users ON alerts.user_id = users.id
                 WHERE alerts.is_active = 1 AND alerts.is_notified = 0''')
    
    for alert in c.fetchall():
        alert_id, email, name, url, prod_name, target = alert
        print(f"Checking {prod_name or 'product'} for {name}...")
        
        fetched_name, current_price = get_amazon_price(url)
        if current_price is None:
            continue
            
        c.execute('''UPDATE alerts SET current_price = ?, last_checked = ?, 
                     product_name = ? WHERE id = ?''',
                  (current_price, datetime.now(), fetched_name, alert_id))
        
        if current_price <= target:
            subject = f"Price Alert: {fetched_name} reached target price!"
            body = f"""Hi {name},

Your product has reached the target price!

Product: {fetched_name}
Target: ${target:.2f}
Current: ${current_price:.2f}
URL: {url}

Hurry before the price increases!

Happy Shopping,
SnipeIt"""
            
            if send_email(gmail_user, gmail_password, email, subject, body):
                c.execute('''UPDATE alerts SET is_notified = 1, is_active = 0 
                             WHERE id = ?''', (alert_id,))
                print(f"Alert sent to {email}")
        
        conn.commit()
    conn.close()

def main():
    init_db()
    print("Amazon Price Alert System")
    
    print("\nEnter Gmail credentials for sending alerts:")
    gmail_user = input("Gmail Email: ")
    gmail_password = input("Gmail App Password: ")
    
    while True:
        print("\n1. Register for Price Alert")
        print("2. Start Monitoring (hourly checks)")
        print("3. Exit")
        choice = input("Choice: ")
        
        if choice == '1':
            print("\n--- Registration ---")
            name = input("Name: ")
            email = input("Email: ")
            url = input("Amazon Product URL: ")
            try:
                target = float(input("Target Price ($): "))
            except ValueError:
                print("Invalid price")
                continue
                
            conn = sqlite3.connect('price_alerts.db')
            c = conn.cursor()
            c.execute('SELECT id FROM users WHERE email = ?', (email,))
            user = c.fetchone()
            
            if user:
                user_id = user[0]
            else:
                c.execute('INSERT INTO users (name, email) VALUES (?, ?)', (name, email))
                user_id = c.lastrowid
            
            c.execute('''INSERT INTO alerts (user_id, product_url, target_price)
                         VALUES (?, ?, ?)''', (user_id, url, target))
            conn.commit()
            conn.close()
            print("Registered successfully!")
            
        elif choice == '2':
            print("\nMonitoring started (Ctrl+C to stop)...")
            schedule.every(1).hours.do(check_prices, gmail_user, gmail_password)
            check_prices(gmail_user, gmail_password)
            try:
                while True:
                    schedule.run_pending()
                    time.sleep(60)
            except KeyboardInterrupt:
                print("\nMonitoring stopped")
                schedule.clear()
                
        elif choice == '3':
            break

if __name__ == "__main__":
    main()
