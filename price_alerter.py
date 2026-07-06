import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from bs4 import BeautifulSoup
import schedule
import time
try:
    from plyer import notification as plyer_notification
except Exception:
    plyer_notification = None
import smtplib
from email.mime.text import MIMEText
import argparse
import logging

try:
    from sendgrid import SendGridAPIClient
    from sendgrid.helpers.mail import Mail
except ImportError as e:
    logging.warning(f"SendGrid import failed: {e}")
    SendGridAPIClient = None
    Mail = None

try:
    from twilio.rest import Client
except ImportError:
    Client = None

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# Exchange rate: 1 USD = 83 INR (approximate, update as needed)
USD_TO_INR = 83.0

def get_session():
    session = requests.Session()
    retry = Retry(connect=3, backoff_factor=0.5, status_forcelist=[500, 502, 503, 504])
    adapter = HTTPAdapter(max_retries=retry)
    session.mount('http://', adapter)
    session.mount('https://', adapter)
    return session

def get_product_info(url):
    """
    Scrape the price, title, and image from the given URL.
    Supports Amazon and Flipkart.
    """
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
            'Accept-Language': 'en-IN,en;q=0.9',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
        }
        session = get_session()
        response = session.get(url, headers=headers, timeout=15)
        response.raise_for_status()
        soup = BeautifulSoup(response.content, 'html.parser')

        title = ""
        image_url = ""
        price = None

        if 'flipkart.com' in url:
            # --- Title ---
            TITLE_CLASSES = ['B_NuCI', 'VU-Tz5', 'v1zwn26']
            for cls in TITLE_CLASSES:
                tag = soup.find(['span', 'h1'], class_=cls)
                if tag and tag.text.strip():
                    title = tag.text.strip()
                    break

            # --- Image ---
            IMG_CLASSES = ['_396cs4', '_2r_T1I', 'DByuf4', 'q6DClP']
            for cls in IMG_CLASSES:
                img = soup.find('img', class_=cls)
                if img and img.get('src'):
                    image_url = img.get('src')
                    break
            if not image_url:
                for img in soup.find_all('img'):
                    src = img.get('src', '')
                    if 'rukminim' in src or 'fkimg' in src:
                        image_url = src
                        break

            # --- Price: old + new class names ---
            PRICE_CLASSES = ['_30jeq3', 'Nx9bqj', '_16Jk6d', 'CxhGGd', 'hl05eU', 'v1zwn20', 'v1zwn29']
            for cls in PRICE_CLASSES:
                price_div = soup.find(['div', 'span'], class_=cls)
                if price_div:
                    raw = price_div.text.strip()
                    if '\u20b9' in raw:
                        try:
                            price = float(raw.replace('\u20b9', '').replace(',', '').strip())
                            break
                        except ValueError:
                            pass

            # Broad fallback: any short element starting with rupee symbol
            if price is None:
                for tag in soup.find_all(['div', 'span'], class_=True):
                    text = tag.text.strip()
                    if text.startswith('\u20b9') and len(text) < 15:
                        try:
                            price = float(text.replace('\u20b9', '').replace(',', '').strip())
                            break
                        except ValueError:
                            pass

        else:  # Amazon
            title_tag = soup.find(id='productTitle')
            if title_tag:
                title = title_tag.text.strip()

            img_tag = soup.find(id='landingImage')
            if img_tag and img_tag.get('src'):
                image_url = img_tag.get('src')
            elif img_tag and img_tag.get('data-a-dynamic-image'):
                import json
                try:
                    imgs = json.loads(img_tag.get('data-a-dynamic-image'))
                    image_url = list(imgs.keys())[0] if imgs else ""
                except Exception:
                    pass

            is_inr = False
            symbol = soup.find('span', class_='a-price-symbol')
            if symbol and '\u20b9' in symbol.text:
                is_inr = True

            price_whole = soup.find('span', class_='a-price-whole')
            price_fraction = soup.find('span', class_='a-price-fraction')

            if price_whole:
                whole_clean = price_whole.text.replace(',', '').replace('.', '').strip()
                fraction_clean = price_fraction.text.strip() if price_fraction else "00"
                try:
                    price = float(f"{whole_clean}.{fraction_clean}")
                    price = price if is_inr else price * USD_TO_INR
                except ValueError:
                    pass

            # Broad fallback for Amazon
            if price is None:
                for tag in soup.find_all('span', class_=True):
                    text = tag.text.strip()
                    if text.startswith('\u20b9') and len(text) < 15:
                        try:
                            price = float(text.replace('\u20b9', '').replace(',', '').strip())
                            break
                        except ValueError:
                            pass

        if not title:
            meta_title = soup.find('meta', property='og:title')
            title = meta_title['content'] if meta_title else "Unknown Product"
        if not image_url:
            meta_img = soup.find('meta', property='og:image')
            image_url = meta_img['content'] if meta_img else ""

        return {'price': price, 'title': title, 'image_url': image_url}
    except Exception as e:
        logging.error(f"Error fetching product info: {e}")
        return {'price': None, 'title': "Unknown Product", 'image_url': ""}

def get_price(url):
    info = get_product_info(url)
    return info.get('price')


def send_email(subject, body, to_email, from_email, password, smtp_host='smtp.gmail.com', smtp_ports=None, smtp_user=None):
    """
    Send an email notification.
    If password starts with 'SG.', uses SendGrid API instead of SMTP.
    Returns (True, None) on success, or (False, error_message) on failure.
    """
    if password in ['SG.your-sendgrid-api-key-here', 'your_16_character_app_password']:
        with open('mock_emails.txt', 'a', encoding='utf-8') as f:
            f.write(f"--- MOCK EMAIL ---\nTo: {to_email}\nFrom: {from_email}\nSubject: {subject}\nBody:\n{body}\n\n")
        logging.info("Saved mock email to mock_emails.txt because placeholder credentials are in use.")
        return True, None

    if password and password.startswith('SG.'):
        if SendGridAPIClient and Mail:
            try:
                sg = SendGridAPIClient(password)
                message = Mail(
                    from_email=from_email,
                    to_emails=[to_email],
                    subject=subject,
                    plain_text_content=body
                )
                response = sg.send(message)
                logging.info(f"Email sent via SendGrid API, status: {response.status_code}")
                if response.status_code in [200, 202]:
                    return True, None
                return False, f"SendGrid API error: {response.status_code}"
            except Exception as e:
                logging.error(f"SendGrid API error: {e}")
                return False, f"SendGrid API error: {e}"
        logging.warning("SendGrid package import failed; falling back to SendGrid SMTP.")
        smtp_host = 'smtp.sendgrid.net'
        smtp_ports = [2525, 465, 587]
        smtp_user = 'apikey'

    # Use SMTP
    if smtp_ports is None:
        smtp_ports = [465, 587]
    if smtp_user is None:
        smtp_user = from_email

    msg = MIMEText(body)
    msg['Subject'] = subject
    msg['From'] = from_email
    msg['To'] = to_email

    last_error = None
    for port in smtp_ports:
        try:
            if port == 465:
                server = smtplib.SMTP_SSL(smtp_host, port, timeout=30)
                server.ehlo()
            else:
                server = smtplib.SMTP(smtp_host, port, timeout=30)
                server.ehlo()
                server.starttls()
                server.ehlo()

            server.login(smtp_user, password)
            server.sendmail(from_email, [to_email], msg.as_string())
            server.quit()
            logging.info(f"Email sent successfully via {smtp_host}:{port}.")
            return True, None
        except Exception as e:
            last_error = f"{smtp_host}:{port} error: {e}"
            logging.warning(last_error)
            try:
                server.quit()
            except Exception:
                pass

    logging.error(f"All email send attempts failed: {last_error}")
    return False, last_error


def send_sms(body, to_phone, from_phone, account_sid, auth_token):
    """
    Send an SMS notification using Twilio.
    """
    logging.info(f"Preparing to send SMS to {to_phone}...")
    try:
        client = Client(account_sid, auth_token)
        message = client.messages.create(
            body=body,
            from_=from_phone,
            to=to_phone
        )
        logging.info(f"SMS sent successfully! Message SID: {message.sid}")
    except Exception as e:
        logging.error(f"Failed to send SMS: {e}")

def send_notification(title, message):
    """
    Send a desktop notification.
    """
    try:
        if plyer_notification is None:
            logging.warning("Desktop notifications not available on this platform.")
            return
        plyer_notification.notify(
            title=title,
            message=message,
            app_name='SnipeIt'
        )
        logging.info("Desktop notification sent.")
    except Exception as e:
        logging.error(f"Error sending notification: {e}")

def check_price(url, threshold, notification_method, sms_config=None):
    """
    Check the price and notify if below threshold.
    """
    price = get_price(url)
    if price is not None:
        logging.info(f"Current price: ₹{price:.2f}")
        if price < threshold:
            logging.info(f"Price (₹{price:.2f}) is below threshold (₹{threshold:.2f}). Triggering notification...")
            message = f"Price dropped to ₹{price:.2f}, below threshold ₹{threshold:.2f}!"
            if notification_method == 'sms':
                if sms_config:
                    send_sms(
                        message, 
                        sms_config['to_phone'], 
                        sms_config['from_phone'], 
                        sms_config['account_sid'], 
                        sms_config['auth_token']
                    )
                else:
                    logging.error("SMS config not provided.")
            elif notification_method == 'desktop':
                send_notification("Price Drop Alert", message)
            else:
                logging.error("Invalid notification method.")
        else:
            logging.info("Price is still above threshold. No SMS will be sent.")
    else:
        logging.error("Could not retrieve price.")

def main():
    parser = argparse.ArgumentParser(description='SnipeIt')
    parser.add_argument('--url', help='Product URL to monitor')
    parser.add_argument('--threshold', type=float, help='Price threshold')
    parser.add_argument('--interval', type=int, default=1, help='Check interval in hours')
    parser.add_argument('--method', choices=['sms', 'desktop'], default='desktop', help='Notification method')
    parser.add_argument('--to_phone', help='Recipient phone number (with country code)')
    parser.add_argument('--from_phone', help='Sender Twilio phone number')
    parser.add_argument('--twilio_sid', help='Twilio Account SID')
    parser.add_argument('--twilio_token', help='Twilio Auth Token')

    args = parser.parse_args()

    # Prompt for required arguments if not provided
    if not args.url:
        args.url = input("Enter the product URL to monitor: ").strip()
    if args.threshold is None:
        while True:
            try:
                args.threshold = float(input("Enter the price threshold: ").strip())
                break
            except ValueError:
                print("Please enter a valid number for the threshold.")

    sms_config = None
    if args.method == 'sms':
        if not args.to_phone or not args.from_phone or not args.twilio_sid or not args.twilio_token:
            if not args.to_phone:
                args.to_phone = input("Enter recipient phone number: ").strip()
            if not args.from_phone:
                args.from_phone = input("Enter Twilio phone number: ").strip()
            if not args.twilio_sid:
                args.twilio_sid = input("Enter Twilio Account SID: ").strip()
            if not args.twilio_token:
                args.twilio_token = input("Enter Twilio Auth Token: ").strip()
        sms_config = {
            'to_phone': args.to_phone,
            'from_phone': args.from_phone,
            'account_sid': args.twilio_sid,
            'auth_token': args.twilio_token
        }

    # Schedule the check
    schedule.every(args.interval).hours.do(check_price, url=args.url, threshold=args.threshold, notification_method=args.method, sms_config=sms_config)

    logging.info(f"Starting price monitoring for {args.url} every {args.interval} hours. Threshold: ₹{args.threshold:.2f}")

    # Run immediately once
    check_price(args.url, args.threshold, args.method, sms_config)

    # Keep running
    while True:
        schedule.run_pending()
        time.sleep(60)  # Check every minute

if __name__ == '__main__':
    main()