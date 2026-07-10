import os
import pickle
import time
import threading
import sys
import subprocess
from PIL import Image, ImageDraw
import pystray
from pystray import MenuItem as item
from plyer import notification
from googleapiclient.discovery import build
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request

if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']
APP_NAME = "email2noti"
CRED_FILE = os.path.join(BASE_DIR, 'credentials.json')
TOKEN_FILE = os.path.join(BASE_DIR, 'token.pickle')
TARGETS_FILE = os.path.join(BASE_DIR, 'targets.txt')
SEEN_FILE = os.path.join(BASE_DIR, 'seen.pickle')
PLIST_PATH = os.path.expanduser(f'~/Library/LaunchAgents/com.{APP_NAME}.plist')

def create_image():
    image = Image.new('RGB', (64, 64), color=(255, 255, 255))
    dc = ImageDraw.Draw(image)
    dc.rectangle((8, 16, 56, 48), fill=(66, 133, 244), outline=(0, 0, 0))
    dc.polygon([(8, 16), (32, 32), (56, 16)], fill=(234, 67, 53))
    return image

def authenticate():
    creds = None
    if os.path.exists(TOKEN_FILE):
        with open(TOKEN_FILE, 'rb') as token:
            creds = pickle.load(token)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(CRED_FILE):
                notification.notify(title=APP_NAME, message="Нет credentials.json", timeout=5)
                return None
            flow = InstalledAppFlow.from_client_secrets_file(CRED_FILE, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(TOKEN_FILE, 'wb') as token:
            pickle.dump(creds, token)
    return creds

def get_targets():
    if not os.path.exists(TARGETS_FILE):
        with open(TARGETS_FILE, 'w') as f:
            f.write("")
    with open(TARGETS_FILE, 'r') as f:
        return [line.strip().lower() for line in f.readlines() if line.strip()]

def get_seen():
    if os.path.exists(SEEN_FILE):
        with open(SEEN_FILE, 'rb') as f:
            return pickle.load(f)
    return set()

def save_seen(seen):
    with open(SEEN_FILE, 'wb') as f:
        pickle.dump(seen, f)

def check_emails_loop():
    while True:
        try:
            creds = authenticate()
            if not creds:
                time.sleep(60)
                continue
            
            service = build('gmail', 'v1', credentials=creds)
            targets = get_targets()
            seen = get_seen()
            
            if not targets:
                time.sleep(60)
                continue

            results = service.users().messages().list(userId='me', labelIds=['INBOX', 'UNREAD']).execute()
            messages = results.get('messages', [])

            for msg in messages:
                msg_id = msg['id']
                if msg_id not in seen:
                    msg_data = service.users().messages().get(userId='me', id=msg_id, format='metadata').execute()
                    headers = msg_data['payload']['headers']
                    
                    sender = ""
                    subject = "Без темы"
                    
                    for header in headers:
                        if header['name'] == 'From':
                            sender = header['value']
                        if header['name'] == 'Subject':
                            subject = header['value']
                    
                    for target in targets:
                        if target in sender.lower():
                            notification.notify(
                                title=f"Новое письмо от {target}",
                                message=subject,
                                app_name=APP_NAME,
                                timeout=10
                            )
                            break
                    
                    seen.add(msg_id)
            
            save_seen(seen)
        except Exception as e:
            print(e)
        
        time.sleep(30)

def open_targets(icon, item):
    if not os.path.exists(TARGETS_FILE):
        with open(TARGETS_FILE, 'w') as f:
            f.write("")
    subprocess.call(['open', TARGETS_FILE])

def force_auth(icon, item):
    threading.Thread(target=authenticate, daemon=True).start()

def set_autostart(icon, item):
    try:
        if getattr(sys, 'frozen', False):
            path = sys.executable
        else:
            path = os.path.abspath(__file__)
            
        plist_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.{APP_NAME}</string>
    <key>ProgramArguments</key>
    <array>
        <string>{path}</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
</dict>
</plist>"""
        os.makedirs(os.path.dirname(PLIST_PATH), exist_ok=True)
        with open(PLIST_PATH, 'w') as f:
            f.write(plist_content)
        notification.notify(title=APP_NAME, message="Автозапуск включен", timeout=3)
    except Exception as e:
        notification.notify(title=APP_NAME, message="Ошибка автозапуска", timeout=3)

def remove_autostart(icon, item):
    try:
        if os.path.exists(PLIST_PATH):
            os.remove(PLIST_PATH)
        notification.notify(title=APP_NAME, message="Автозапуск выключен", timeout=3)
    except Exception:
        pass

def exit_app(icon, item):
    icon.stop()
    os._exit(0)

def run_tray():
    menu = pystray.Menu(
        item('Войти в Google', force_auth),
        item('Список адресов', open_targets),
        item('Включить автозапуск', set_autostart),
        item('Выключить автозапуск', remove_autostart),
        item('Выход', exit_app)
    )
    icon = pystray.Icon(APP_NAME, create_image(), APP_NAME, menu)
    icon.run()

if __name__ == '__main__':
    threading.Thread(target=check_emails_loop, daemon=True).start()
    run_tray()