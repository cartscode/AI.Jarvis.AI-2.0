import logging
import requests
import os
import smtplib
from email.mime.multipart import MIMEMultipart  
from email.mime.text import MIMEText
from typing import Optional
from livekit.agents import function_tool, RunContext
from langchain_community.tools import DuckDuckGoSearchRun

# Google Calendar imports
import datetime
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

# Gmail SMTP Config
SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 587

# Google Calendar Scopes
SCOPES = ["https://www.googleapis.com/auth/calendar"]

# ---------- WEATHER ----------
@function_tool()
async def get_weather(context: RunContext, city: str) -> str:
    try:
        response = requests.get(f"https://wttr.in/{city}?format=3")
        return response.text.strip() if response.status_code == 200 else f"Could not retrieve weather for {city}."
    except Exception as e:
        return f"Error: {e}"

# ---------- WEB SEARCH ----------
@function_tool()
async def search_web(context: RunContext, query: str) -> str:
    try:
        results = DuckDuckGoSearchRun().run(tool_input=query)
        return results
    except Exception as e:
        return f"Search error: {e}"

# ---------- EMAIL ----------
@function_tool()    
async def send_email(context: RunContext, to_email: str, subject: str, message: str, cc_email: Optional[str] = None) -> str:
    try:
        gmail_user = os.getenv("GMAIL_USER")
        gmail_password = os.getenv("GMAIL_APP_PASSWORD")
        if not gmail_user or not gmail_password:
            return "Gmail credentials not configured."

        msg = MIMEMultipart()
        msg["From"] = gmail_user
        msg["To"] = to_email
        msg["Subject"] = subject
        recipients = [to_email]
        if cc_email:
            msg["Cc"] = cc_email
            recipients.append(cc_email)
        msg.attach(MIMEText(message, "plain"))

        server = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
        server.starttls()
        server.login(gmail_user, gmail_password)
        server.sendmail(gmail_user, recipients, msg.as_string())
        server.quit()

        return f"Email sent successfully to {to_email}"
    except Exception as e:
        return f"Email error: {e}"

# ---------- GOOGLE CALENDAR ----------
def get_calendar_service():
    creds = None
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES)
            # Use local server auth (opens browser)
            creds = flow.run_local_server(port=0)
        with open("token.json", "w") as token:
            token.write(creds.to_json())
    return build("calendar", "v3", credentials=creds)

@function_tool()
async def add_event(
    context: RunContext,
    summary: str,
    start_time: str,
    end_time: Optional[str] = None,
    description: Optional[str] = None,
    timezone: str = "Asia/Manila",
) -> str:
    try:
        service = get_calendar_service()

        event = {"summary": summary, "description": description or ""}

        # If input looks like a date (YYYY-MM-DD)
        if len(start_time) == 10 and start_time.count("-") == 2:
            if not end_time:
                # Google requires exclusive end date → +1 day
                from datetime import datetime, timedelta
                end_date = (
                    datetime.strptime(start_time, "%Y-%m-%d") + timedelta(days=1)
                ).strftime("%Y-%m-%d")
            else:
                end_date = end_time
            event["start"] = {"date": start_time}
            event["end"] = {"date": end_date}
        else:
            if not end_time:
                return "Error: end_time is required for datetime events."
            event["start"] = {"dateTime": start_time, "timeZone": timezone}
            event["end"] = {"dateTime": end_time, "timeZone": timezone}

        created = service.events().insert(calendarId="primary", body=event).execute()
        return f"Event created: {created.get('htmlLink')}"
    except Exception as e:
        import traceback
        traceback.print_exc()
        return f"Error adding event: {e}"



@function_tool()
async def list_events(context: RunContext, max_results: int = 5) -> str:
    try:
        service = get_calendar_service()
        now = datetime.datetime.now(datetime.UTC).isoformat()
        events_result = service.events().list(
            calendarId="primary",
            timeMin=now,
            maxResults=max_results,
            singleEvents=True,
            orderBy="startTime"
        ).execute()
        events = events_result.get("items", [])
        if not events:
            return "You have no upcoming events."
        return "Here are your next events:\n" + "\n".join([
            f"{event['start'].get('dateTime', event['start'].get('date'))} - {event['summary']}"
            for event in events
        ])
    except Exception as e:
        return f"Error listing events: {e}"

# ---------- TEST ENTRY POINT ----------
if __name__ == "__main__":
    print("Starting Google Calendar authentication...")
    service = get_calendar_service()
    print("Authentication complete. token.json has been created.\n")

    print("Listing your next 5 upcoming events:")
    try:
        now = datetime.datetime.now(datetime.UTC).isoformat()
        events_result = service.events().list(
            calendarId="primary",
            timeMin=now,
            maxResults=5,
            singleEvents=True,
            orderBy="startTime"
        ).execute()
        events = events_result.get("items", [])
        if not events:
            print("No upcoming events found.")
        else:
            for event in events:
                start = event["start"].get("dateTime", event["start"].get("date"))
                print(f"{start} - {event['summary']}")
    except Exception as e:
        print(f"Error listing events: {e}") 
