# 도서관 열람석 좌석 지킴이

라즈베리파이로 도서관 열람석의 사용 여부를 자동으로 관리하는 시스템입니다.
2026-2학기 모바일 스마트 시스템 미니프로젝트로 만들었습니다.

시험 기간 도서관에서는 짐만 두고 자리를 오래 비우는 자리 맡기가 많습니다.
이 시스템은 초음파 센서로 학생이 의자에 실제로 앉아 있는지 확인하고,
오래 비운 좌석은 경고를 보낸 뒤 반납 대상으로 바꿉니다.

![시스템 구성도](docs/system.png)

## 주요 기능

- 초음파 센서로 착석 감지, 50cm 안에 사람이 있으면 사용 중
- 외출 스위치: 누르면 정해진 시간 동안 자리를 비워도 경고하지 않음
- 오래 비우면 자리 비움 경고, 더 지나면 반납 대상
- 반납 대상이 되면 빨강 LED, 서보모터 "반납" 깃발, 웹캠 사진 촬영
- 웹 페이지: 학생용 좌석 현황, 관리자용 반납 사진·강제 반납·기준 시간 설정
- MQTT로 웹 페이지 실시간 갱신
- 텔레그램 봇으로 휴대폰 알림, 반납 대상은 사진과 함께 전송
- 조도 센서: 사용 중이고 어두우면 스탠드 LED 자동 켜짐
- 온습도 센서: 좌석 주변 온도와 습도 표시

## 좌석 상태

| 상태 | 표시 | 바뀌는 조건 |
|---|---|---|
| EMPTY 빈 좌석 | 초록 LED | 앉으면 사용 중 |
| IN_USE 사용 중 | 어두우면 스탠드 LED | 스위치를 누르면 외출, 비운 시간이 경고 기준을 넘으면 자리 비움 |
| OUT 외출 | 노랑 LED, 텔레그램 알림 | 돌아와 앉으면 사용 중, 시간이 끝나면 자리 비움 |
| AWAY 자리 비움 | 노랑 LED 깜빡임, 경고 알림 | 돌아와 앉으면 사용 중, 반납 기준을 넘으면 반납 대상 |
| RETURN 반납 대상 | 빨강 LED, 깃발, 사진 전송 | 관리자 강제 반납 또는 스위치로 빈 좌석 |

실제 운영 기준은 경고 30분, 반납 60분, 외출 30분입니다.
코드에는 시연용으로 10초, 20초, 15초가 들어 있고, 관리자 페이지에서 바꿀 수 있습니다.

## 하드웨어

라즈베리파이 4, HC-SR04 초음파 센서, BH1750 조도 센서, HTU21D 온습도 센서,
SG90 서보모터, LED 4개(초록, 노랑, 빨강, 흰색)와 저항, 택트 스위치, USB 웹캠

| 장치 | 핀 (BCM) |
|---|---|
| 초록 / 노랑 / 빨강 LED | GPIO5 / GPIO6 / GPIO13 |
| 스탠드용 흰색 LED | GPIO19 |
| 초음파 센서 Trig / Echo | GPIO20 / GPIO12 |
| 외출 스위치 | GPIO21, 내부 풀업 |
| 서보모터 | GPIO18 |
| BH1750 (0x23), HTU21D (0x40) | SDA1, SCL1 (I2C) |
| 웹캠 | USB |

![회로도](docs/circuit_diagram.png)

<img src="docs/circuit_photo.jpg" width="360" alt="실제 회로">

## 파일 구성

```
seat6.py          좌석 상태 판단, LED, 서보, 카메라, MQTT, 텔레그램 (메인 프로그램)
sensors.py        I2C 조도, 온습도 센서 읽기
tg.py             텔레그램 봇 알림 (글, 사진)
web.py            플라스크 웹 서버
templates/        학생용, 관리자용 HTML
static/           MQTT로 화면을 갱신하는 자바스크립트
docs/             구성도, 회로도, 사진
```

## 실행 방법

1. I2C를 켜고 센서 주소를 확인합니다.
   ```bash
   sudo raspi-config nonint do_i2c 0
   i2cdetect -y 1      # 23, 40 이 보이면 정상
   ```
2. mosquitto 브로커를 설치하고 웹소켓 포트를 엽니다.
   ```bash
   sudo apt install mosquitto
   sudo tee /etc/mosquitto/conf.d/seat.conf << 'CONF'
   listener 1883
   listener 9001
   protocol websockets
   allow_anonymous true
   CONF
   sudo systemctl restart mosquitto
   ```
3. 파이썬 패키지를 설치합니다.
   ```bash
   sudo apt install python3-flask python3-paho-mqtt python3-opencv python3-lgpio
   ```
4. 텔레그램 봇 토큰과 chat id를 파일로 만듭니다. 두 파일은 `.gitignore`에 들어 있습니다.
   ```bash
   echo "봇_토큰" > tg_token.txt && chmod 600 tg_token.txt
   echo "chat_id" > tg_chat.txt
   ```
5. 좌석 프로그램과 웹 서버를 실행합니다.
   ```bash
   python3 seat6.py &
   python3 web.py
   ```
6. 같은 네트워크의 브라우저에서 `http://<라즈베리파이 IP>:5000` (학생용), `/admin` (관리자용)에 접속합니다.

## 웹 페이지

![웹 페이지](docs/web.jpg)

## 시연 구성

![시연 구성](docs/demo_setup.png)

## 한계와 개선점

- 초음파 센서는 거리만 재기 때문에 의자 위에 놓인 가방과 사람을 구분하지 못합니다.
  의자 압력 센서나 PIR 센서를 추가하거나, 거리 변화가 오래 없으면 사람이 아니라고 보는 방법으로 개선할 수 있습니다.
- HC-SR04의 Echo 출력은 5V이므로, 라즈베리파이 GPIO 보호를 위해 저항 분압으로 3.3V로 낮추는 것이 좋습니다.
- 지금은 좌석 1개, 텔레그램 수신자 1명입니다. 좌석별로 학생의 chat id를 등록하면 여러 좌석으로 늘릴 수 있습니다.
