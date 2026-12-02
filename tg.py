# =====================================================================
# tg.py - 텔레그램 봇으로 알림 메시지와 사진을 보내는 모듈
#
#  - 봇 토큰(tg_token.txt)과 받을 사람의 chat id(tg_chat.txt)는
#    코드에 직접 쓰지 않고 별도 파일에서 읽는다 (보안).
#  - 텔레그램 Bot API(https://api.telegram.org)에 HTTP 요청을 보낸다.
#  - 전송은 별도 스레드에서 처리해서, 인터넷이 느려도
#    좌석 제어 루프(seat6.py)가 멈추지 않게 한다.
# =====================================================================
import json, threading, urllib.request, uuid, os

DIR = os.path.dirname(os.path.abspath(__file__))
TOKEN = open(os.path.join(DIR, 'tg_token.txt')).read().strip()   # 봇 토큰
CHAT = open(os.path.join(DIR, 'tg_chat.txt')).read().strip()     # 받는 사람 chat id
API = f'https://api.telegram.org/bot{TOKEN}/'


def _post(url, data, ctype):
    """주어진 내용(data)을 POST 방식으로 보낸다."""
    req = urllib.request.Request(url, data=data, headers={'Content-Type': ctype})
    urllib.request.urlopen(req, timeout=15).read()


def _send_text(text):
    """sendMessage API로 글 메시지를 보낸다."""
    body = json.dumps({'chat_id': CHAT, 'text': text}).encode()
    _post(API + 'sendMessage', body, 'application/json')


def _send_photo(path, caption):
    """sendPhoto API로 사진 파일과 설명을 보낸다 (multipart/form-data 형식)."""
    b = uuid.uuid4().hex          # 각 항목을 구분하는 경계 문자열
    parts = []
    # 글 항목: chat_id, caption
    for k, v in (('chat_id', CHAT), ('caption', caption)):
        parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    # 파일 항목: photo
    parts.append(f'--{b}\r\nContent-Disposition: form-data; name="photo"; filename="seat.jpg"\r\n'
                 'Content-Type: image/jpeg\r\n\r\n'.encode())
    parts.append(open(path, 'rb').read())
    parts.append(f'\r\n--{b}--\r\n'.encode())
    _post(API + 'sendPhoto', b''.join(parts), f'multipart/form-data; boundary={b}')


def _run(fn, *a):
    """fn을 백그라운드 스레드에서 실행한다. 실패해도 프로그램은 계속 돈다."""
    def job():
        try:
            fn(*a)
        except Exception as e:
            print('telegram error:', e)
    threading.Thread(target=job, daemon=True).start()


def send(text):
    """글 알림 보내기 (seat6.py에서 사용)."""
    _run(_send_text, text)


def send_photo(path, caption):
    """사진 알림 보내기. 사진이 없으면 글만 보낸다."""
    if path and os.path.exists(path):
        _run(_send_photo, path, caption)
    else:
        send(caption + '\n(사진 없음)')


# 이 파일을 직접 실행하면 테스트 메시지를 보낸다
if __name__ == '__main__':
    _send_text('좌석 지킴이 테스트 메시지입니다.')
    print('보냄')
