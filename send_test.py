import smtplib, imaplib, email, email.utils, email.policy, sys, time
from email.message import EmailMessage

ME = "ania@uni.pl"
BOT = "narcyz@example.com"

def inbox():
    imap = imaplib.IMAP4("localhost", 3143)
    imap.login(ME, "haslo")
    imap.select("INBOX")
    _, data = imap.search(None, "ALL")
    msgs = []
    for num in data[0].split():
        _, raw = imap.fetch(num, "(RFC822)")
        msgs.append(email.message_from_bytes(raw[0][1], policy=email.policy.default))
    imap.logout()
    return msgs

def show(msg):
    print("-----", msg["Date"], msg["Subject"])
    print(msg.get_body(("plain",)).get_content())

if len(sys.argv) > 1:
    before = len(inbox())
    m = EmailMessage()
    m["From"] = ME
    m["To"] = BOT
    m["Subject"] = "Test"
    m["Message-ID"] = email.utils.make_msgid()
    m.set_content(" ".join(sys.argv[1:]))
    with smtplib.SMTP("localhost", 3025) as s:
        s.send_message(m)
    print("wysłano, czekam na odpowiedź (do 60 s)...")
    for _ in range(30):
        time.sleep(2)
        msgs = inbox()
        if len(msgs) > before:
            show(msgs[-1])
            break
    else:
        print("brak odpowiedzi w 60 s, sprawdź okno hooka albo spróbuj: python send_test.py")
else:
    for m in inbox():
        show(m)