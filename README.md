# Price Drop Alerter

A Python tool that monitors the price of a product on an e-commerce site (like Amazon) and sends notifications when the price drops below a specified threshold.

## Features

- Scrapes product prices from websites
- Configurable check intervals
- Email or desktop notifications
- Logging for monitoring

## Requirements

- Python 3.6+
- Install dependencies: `pip install -r requirements.txt`

## Usage

Run the script with the following arguments. If --url or --threshold are not provided, the script will prompt you to enter them interactively.

```bash
python price_alerter.py --url "https://www.amazon.com/dp/PRODUCT_ID" --threshold 100.0 --interval 2 --method desktop
```

### Web App

Start the website and use the form to configure monitoring and receive notifications.

```bash
python app.py
```

Then open `http://127.0.0.1:5000` in your browser.

### Arguments

- `--url`: The product URL to monitor (optional, will prompt if not provided)
- `--threshold`: The price threshold in dollars (optional, will prompt if not provided)
- `--interval`: Hours between checks (default: 1)
- `--method`: Notification method - 'email' or 'desktop' (default: desktop)
- `--to_email`: Recipient email (required for email method)
- `--from_email`: Sender email (required for email method)
- `--password`: Sender email password (required for email method)

### Examples

#### Desktop Notification
```bash
python price_alerter.py --url "https://www.amazon.com/dp/B08N5WRWNW" --threshold 50.0
```

#### Email Notification
```bash
python price_alerter.py --url "https://www.amazon.com/dp/B08N5WRWNW" --threshold 50.0 --method email --to_email your@email.com --from_email sender@gmail.com --password yourpassword
```

## Notes

- For Amazon, the script attempts to parse the price from the page. If the structure changes, the selector may need adjustment.
- Amazon may block automated requests; consider using a VPN or rotating user agents for production use.
- For Gmail, enable "Less secure app access" or use an app password.
- The script runs indefinitely; use Ctrl+C to stop.

## Disclaimer

Web scraping may violate the terms of service of some websites. Use responsibly and at your own risk.