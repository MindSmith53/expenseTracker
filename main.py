from fastapi import FastAPI, Request, HTTPException
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
import re
import datetime
import os

app = FastAPI()

# Render stores secret files under /etc/secrets/
SERVICE_ACCOUNT_FILE = "/etc/secrets/service.json"

SPREADSHEET_ID = os.getenv("SHEET_ID")
if not SPREADSHEET_ID:
    raise Exception("SHEET_ID environment variable is missing.")

# Load Google credentials
try:
    creds = Credentials.from_service_account_file(
        SERVICE_ACCOUNT_FILE,
        scopes=["https://www.googleapis.com/auth/spreadsheets"]
    )
except Exception as e:
    print("Failed to load service.json:", e)
    raise e


def append_row(values):
    """Append a row to Google Sheets."""
    try:
        service = build("sheets", "v4", credentials=creds)
        sheet = service.spreadsheets().values().append(
            spreadsheetId=SPREADSHEET_ID,
            range="Sheet1",
            valueInputOption="USER_ENTERED",
            body={"values": [values]},
        )
        sheet.execute()
    except Exception as e:
        print("Google Sheets Append Error:", e)
        raise HTTPException(status_code=500, detail="Failed to append to sheet")


def extract_amount(text: str):
    """Extract monetary amount from message."""
    match = re.search(r"(?i)(?:rs\.?|inr)\s*([\d,]+\.?\d*)", text)
    if not match:
        return 0

    return float(match.group(1).replace(",", ""))


def detect_type(text: str):
    """Determine if message is credit or debit."""
    t = text.lower()

    debit_keywords = ["debited", "spent", "paid", "upi", "withdrawn", "purchase"]
    credit_keywords = ["credited", "received", "deposit"]

    if any(k in t for k in debit_keywords):
        return "debit"
    if any(k in t for k in credit_keywords):
        return "credit"
    return "unknown"


@app.get("/")
def home():
    return {"status": "running"}


@app.post("/sms")
async def sms_webhook(request: Request):
    """Webhook endpoint that receives transaction messages."""
    try:
        data = await request.json()
    except:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    text = data.get("message", "")
    if not text:
        raise HTTPException(status_code=400, detail="Missing 'message' field")

    # Parse data
    amount = extract_amount(text)
    tx_type = detect_type(text)

    now = datetime.datetime.now()
    date = now.strftime("%Y-%m-%d")
    time = now.strftime("%H:%M:%S")

    # Append to Google Sheet
    append_row([date, time, tx_type, amount, text, "", ""])

    return {"status": "ok", "type": tx_type, "amount": amount}
