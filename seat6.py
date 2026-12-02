# =====================================================================
# seat6.py - 도서관 열람석 좌석 지킴이 메인 제어 프로그램
#
#  - 초음파 센서로 학생의 착석 여부를 감지하고 좌석 상태를 판단한다.
#  - 상태에 따라 LED(초록/노랑/빨강), 스탠드 LED, 서보모터 깃발을 제어한다.
#  - 반납 대상이 되면 웹캠으로 좌석 사진을 찍는다.
#  - 온습도(HTU21D)와 조도(BH1750) 센서 값을 읽는다.
#  - 좌석 상태를 MQTT(seat/status)로 웹 페이지에 보내고,
#    웹 관리자 페이지의 명령(seat/cmd: 강제 반납, 시간 설정)을 받는다.
#  - 상태가 바뀌면 텔레그램으로 학생/관리자에게 알림을 보낸다.
#
# 좌석 상태(state)
#   EMPTY  : 빈 좌석 (초록 LED)
#   IN_USE : 사용 중 (LED 꺼짐, 어두우면 스탠드 LED 켜짐)
#   OUT    : 외출 중 (노랑 LED) - 사용 중에 스위치를 누르면 시작
#   AWAY   : 자리 비움 경고 (노랑 LED 깜빡임)
#   RETURN : 반납 대상 (빨강 LED, 깃발 올림, 사진 촬영)
# =====================================================================
import RPi.GPIO as GPIO      # LED, 스위치, 초음파 센서 제어
import time, os, json, signal
import cv2                   # 웹캠 촬영 (OpenCV)
import lgpio                 # 서보모터 PWM 제어
import paho.mqtt.client as mqtt
from sensors import read_lux, read_temp, read_humi   # I2C 센서 함수
import tg                    # 텔레그램 알림 함수

# ---------------- GPIO 핀 번호 (BCM) ----------------
TRIG, ECHO = 20, 12                     # 초음파 센서
GREEN, YELLOW, RED, STAND = 5, 6, 13, 19  # 상태 LED 3개 + 스탠드 LED
SW, SERVO = 21, 18                      # 외출 스위치, 서보모터

# ---------------- 동작 기준값 ----------------
FLAG_DOWN, FLAG_UP = 500, 2500   # 서보 펄스 폭(us): 0도(내림), 180도(올림)
SEAT_CM = 50                     # 이 거리(cm) 안에 물체가 있으면 착석으로 판단
# 시간 기준(초). 실제 운영값은 30분/60분/30분이지만 시연을 위해 짧게 둔다.
# 관리자 페이지에서 바꿀 수 있다.
WARN_TIME, RETURN_TIME, OUT_TIME = 10, 20, 15
DARK_LUX = 50                    # 밝기가 이 값(lx)보다 낮으면 스탠드 LED를 켠다
OUT_NOTICE = 5                   # 외출 종료 몇 초 전에 알림을 보낼지 (실제 300초)

# pkill 등으로 종료 신호(SIGTERM)를 받아도 Ctrl+C와 똑같이 정리하고 끝내도록 한다.
def on_term(*a):
    raise KeyboardInterrupt
signal.signal(signal.SIGTERM, on_term)

# ---------------- GPIO 초기화 ----------------
GPIO.setmode(GPIO.BCM)
GPIO.setwarnings(False)
GPIO.setup(TRIG, GPIO.OUT)
GPIO.setup(ECHO, GPIO.IN)
for p in (GREEN, YELLOW, RED, STAND):
    GPIO.setup(p, GPIO.OUT)
    GPIO.output(p, 0)
# 스위치는 내부 풀업 저항 사용: 누르지 않으면 1, 누르면 0
GPIO.setup(SW, GPIO.IN, pull_up_down=GPIO.PUD_UP)

# 서보모터는 lgpio로 제어한다 (RPi.GPIO 소프트웨어 PWM은 떨림이 심했음)
chip = lgpio.gpiochip_open(0)
try:
    lgpio.gpio_claim_output(chip, SERVO)
except Exception as e:
    print("servo claim:", e)

# 반납 사진은 플라스크가 바로 보여 줄 수 있도록 static/photos 에 저장한다
os.makedirs('static/photos', exist_ok=True)

# ---------------- MQTT 설정 ----------------
cmds = []   # 웹에서 받은 명령을 쌓아 두는 목록 (메인 루프에서 꺼내 처리)

def on_message(client, userdata, msg):
    """seat/cmd 토픽으로 JSON 명령이 오면 목록에 넣는다."""
    try:
        cmds.append(json.loads(msg.payload.decode()))
    except Exception as e:
        print("bad cmd:", e)

# paho-mqtt 2.x와 1.x 모두에서 동작하도록 클라이언트를 만든다
try:
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
except AttributeError:
    client = mqtt.Client()
client.on_message = on_message
client.connect('localhost', 1883)   # 라즈베리파이의 mosquitto 브로커
client.subscribe('seat/cmd')
client.loop_start()                  # MQTT 수신을 별도 스레드에서 처리


def measureDistance():
    """초음파 센서로 거리(cm)를 잰다. 반사파가 없으면 -1을 돌려준다."""
    # TRIG 핀에 10us 펄스를 보내 초음파를 발사
    GPIO.output(TRIG, 1)
    time.sleep(0.00001)
    GPIO.output(TRIG, 0)
    # ECHO 핀이 1이 될 때까지 기다림 (50ms 넘으면 실패)
    t0 = time.time()
    while GPIO.input(ECHO) == 0:
        if time.time() - t0 > 0.05:
            return -1
    # ECHO 핀이 1로 유지된 시간 = 초음파 왕복 시간
    s = time.time()
    while GPIO.input(ECHO) == 1:
        if time.time() - s > 0.05:
            return -1
    # 거리 = 왕복 시간 x 음속(34300cm/s) / 2
    return (time.time() - s) * 34300 / 2


def show(g, y, r):
    """초록, 노랑, 빨강 LED를 한 번에 켜고 끈다 (1=켜기, 0=끄기)."""
    GPIO.output(GREEN, g)
    GPIO.output(YELLOW, y)
    GPIO.output(RED, r)


def flag(us):
    """서보모터를 주어진 펄스 폭(us) 위치로 돌려 '반납' 깃발을 올리거나 내린다."""
    print("flag ->", us)
    lgpio.tx_servo(chip, SERVO, us)
    time.sleep(0.6)                      # 서보가 움직일 시간
    try:
        lgpio.tx_servo(chip, SERVO, 0)   # 펄스를 멈춰 떨림을 없앤다
    except Exception:
        pass


def take_photo():
    """웹캠으로 좌석 사진을 찍어 저장하고, 웹에서 쓸 경로를 돌려준다."""
    cam = cv2.VideoCapture(0)
    for _ in range(30):          # 처음 몇 장은 어둡게 나오므로 버린다
        cam.read()
    ok, frame = cam.read()
    cam.release()
    if not ok:                   # 카메라가 없거나 실패하면 None
        return None
    name = time.strftime('static/photos/seat_%Y%m%d_%H%M%S.jpg')
    cv2.imwrite(name, frame)
    return '/' + name            # 예: /static/photos/seat_20261126_120000.jpg


was_pressed = False   # 직전에 스위치가 눌려 있었는지 (한 번 누름을 한 번만 세기 위함)

def wait_and_check_button(sec):
    """sec초 동안 기다리면서 스위치가 새로 눌렸는지 확인한다."""
    global was_pressed
    hit = False
    end = time.time() + sec
    while time.time() < end:
        now_p = GPIO.input(SW) == 0          # 0이면 눌린 상태
        if now_p and not was_pressed:        # 안 눌림 -> 눌림으로 바뀐 순간
            hit = True
        was_pressed = now_p
        time.sleep(0.02)
    return hit


# ---------------- 상태 변수 ----------------
state = 'EMPTY'        # 현재 좌석 상태
absent_since = None    # 자리를 비우기 시작한 시각
out_since = None       # 외출을 시작한 시각
temp = humi = lux = 0  # 최근 센서 값
last_sensor = 0        # 센서를 마지막으로 읽은 시각
blink = 0              # 노랑 LED 깜빡임용
photo = None           # 반납 사진 경로
out_noticed = False    # 외출 종료 전 알림을 이미 보냈는지

flag(FLAG_DOWN)        # 시작할 때 깃발을 내린다

try:
    while True:
        now = time.time()

        # 1) 온습도, 조도 센서는 2초마다 읽는다 (I2C 읽기가 느리므로)
        if now - last_sensor >= 2:
            try:
                temp, humi, lux = read_temp(), read_humi(), read_lux()
            except OSError:
                pass   # 읽기 실패 시 이전 값을 그대로 쓴다
            last_sensor = now

        # 2) 착석 여부 판단: 0 이상, 50cm 미만이면 앉아 있음
        d = measureDistance()
        seated = 0 <= d < SEAT_CM

        # 3) 0.5초 동안 스위치 확인 (이 시간이 루프 주기가 된다)
        pressed = wait_and_check_button(0.5)
        now = time.time()

        # 4) 웹 관리자 페이지에서 온 명령 처리
        force_return = False
        while cmds:
            c = cmds.pop(0)
            if c.get('cmd') == 'return':          # 강제 반납
                force_return = True
            elif c.get('cmd') == 'set':           # 기준 시간 변경
                WARN_TIME = int(c.get('warn', WARN_TIME))
                RETURN_TIME = int(c.get('ret', RETURN_TIME))
                OUT_TIME = int(c.get('out', OUT_TIME))
                print('set ->', WARN_TIME, RETURN_TIME, OUT_TIME)

        # 5) 상태 전이 (상태 머신)
        if force_return and state != 'EMPTY':
            # 관리자가 강제 반납 -> 빈 좌석으로 되돌리고 깃발을 내린다
            state = 'EMPTY'
            absent_since = None
            photo = None
            flag(FLAG_DOWN)

        elif state == 'EMPTY':
            # 빈 좌석에 누군가 앉으면 사용 중
            if seated:
                state = 'IN_USE'
                absent_since = None

        elif state == 'IN_USE':
            if pressed:
                # 사용 중에 스위치를 누르면 외출 시작
                state = 'OUT'
                out_since = now
                out_noticed = False
                tg.send(f'[좌석 지킴이] 외출 시작: {OUT_TIME}초 안에 돌아와 주세요.')
            elif seated:
                absent_since = None            # 앉아 있으면 비운 시간 초기화
            else:
                # 자리를 비운 시간을 재고, 경고 시간이 넘으면 AWAY
                if absent_since is None:
                    absent_since = now
                if now - absent_since >= WARN_TIME:
                    state = 'AWAY'
                    tg.send(f'[좌석 지킴이] 자리 비움 경고: {RETURN_TIME - WARN_TIME}초 안에 '
                            f'돌아오지 않으면 좌석이 반납 처리됩니다.')

        elif state == 'AWAY':
            if seated:
                # 경고 중에 돌아오면 다시 사용 중
                state = 'IN_USE'
                absent_since = None
            elif now - absent_since >= RETURN_TIME:
                # 반납 시간이 지나면 반납 대상: 빨강 LED, 깃발 올림, 사진 촬영
                state = 'RETURN'
                show(0, 0, 1)
                flag(FLAG_UP)
                photo = take_photo()
                print('== RETURN: photo', photo, '==')
                # 관리자에게 사진과 함께 알림
                tg.send_photo(photo.lstrip('/') if photo else None,
                              f'[관리자] 1번 좌석 반납 대상 발생 ({time.strftime("%H:%M:%S")})')

        elif state == 'OUT':
            if seated and now - out_since > 3:
                # 외출 버튼을 누르고 3초가 지난 뒤에도 앉아 있으면 외출 취소로 본다
                state = 'IN_USE'
                absent_since = None
            elif now - out_since >= OUT_TIME:
                # 외출 시간이 끝나면 바로 자리 비움 경고 단계로 넘어간다
                state = 'AWAY'
                absent_since = now - WARN_TIME
                tg.send(f'[좌석 지킴이] 외출 시간이 끝났습니다. {RETURN_TIME - WARN_TIME}초 안에 '
                        f'돌아오지 않으면 반납 처리됩니다.')
            elif not out_noticed and OUT_TIME - (now - out_since) <= OUT_NOTICE:
                # 외출 종료 직전 한 번만 알림
                out_noticed = True
                tg.send(f'[좌석 지킴이] 외출 종료 {OUT_NOTICE}초 전입니다.')

        elif state == 'RETURN':
            # (웹 대신) 스위치로도 반납 처리 가능
            if pressed:
                state = 'EMPTY'
                photo = None
                flag(FLAG_DOWN)

        # 6) 상태에 맞게 LED 표시
        blink ^= 1                               # 0과 1을 번갈아
        if state == 'EMPTY':    show(1, 0, 0)    # 초록
        elif state == 'IN_USE': show(0, 0, 0)    # 모두 끔
        elif state == 'OUT':    show(0, 1, 0)    # 노랑
        elif state == 'AWAY':   show(0, blink, 0)  # 노랑 깜빡임
        elif state == 'RETURN': show(0, 0, 1)    # 빨강

        # 사용 중이고 어두우면 스탠드 LED를 켠다
        stand = state == 'IN_USE' and lux < DARK_LUX
        GPIO.output(STAND, 1 if stand else 0)

        # 7) 남은 시간을 계산해 MQTT로 현재 상태를 보낸다
        remain = None
        if state == 'OUT':
            remain = OUT_TIME - (now - out_since)
        elif state == 'AWAY':
            remain = RETURN_TIME - (now - absent_since)
        client.publish('seat/status', json.dumps({
            'state': state, 'dist': round(d, 1),
            'temp': temp, 'humi': humi, 'lux': lux,
            'stand': stand, 'photo': photo,
            'remain': None if remain is None else max(0, int(remain)),
            'warn': WARN_TIME, 'ret': RETURN_TIME, 'out': OUT_TIME,
        }), retain=True)   # retain: 새로 접속한 브라우저도 마지막 상태를 바로 받음

        print(f"{state:7s} 거리 {d:6.1f}cm | 온도 {temp}°C 습도 {humi}% 밝기 {lux}lx")

except KeyboardInterrupt:
    pass
finally:
    # 종료할 때 LED를 모두 끄고 GPIO, MQTT, lgpio 자원을 정리한다
    show(0, 0, 0)
    GPIO.output(STAND, 0)
    GPIO.cleanup()
    client.loop_stop()
    try:
        lgpio.gpiochip_close(chip)
    except Exception:
        pass
