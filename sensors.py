# =====================================================================
# sensors.py - I2C 센서(조도 BH1750, 온습도 HTU21D) 읽기 함수
#
#  두 센서는 같은 I2C 버스(SDA1=GPIO2, SCL1=GPIO3)에 연결되어 있고
#  주소로 구분한다.  BH1750 = 0x23,  HTU21D = 0x40
#  (확인 명령: i2cdetect -y 1)
#
#  별도 라이브러리 없이 /dev/i2c-1 장치 파일을 직접 열어
#  "명령 1바이트 쓰기 -> 측정 시간 대기 -> 결과 읽기" 순서로 통신한다.
# =====================================================================
import os, fcntl, time

I2C_SLAVE = 0x0703   # 통신할 I2C 장치 주소를 지정하는 ioctl 번호


def i2c_cmd(addr, cmd, n, wait):
    """addr 장치에 cmd를 보내고 wait초 기다린 뒤 n바이트를 읽어 돌려준다."""
    fd = os.open('/dev/i2c-1', os.O_RDWR)
    try:
        fcntl.ioctl(fd, I2C_SLAVE, addr)   # 대상 장치 선택
        os.write(fd, bytes([cmd]))         # 측정 명령 전송
        time.sleep(wait)                   # 센서가 측정할 시간
        return os.read(fd, n)              # 측정 결과 읽기
    finally:
        os.close(fd)


def read_lux():
    """BH1750 조도 센서: 밝기(lx)를 돌려준다."""
    # 0x20 = 고해상도 1회 측정 모드 (측정 시간 약 120~180ms)
    d = i2c_cmd(0x23, 0x20, 2, 0.18)
    # 2바이트 값을 1.2로 나누면 lx 단위 (데이터시트 공식)
    return round(((d[0] << 8) | d[1]) / 1.2, 1)


def read_temp():
    """HTU21D 온습도 센서: 온도(°C)를 돌려준다."""
    # 0xF3 = 온도 측정 (No Hold 모드, 최대 50ms)
    d = i2c_cmd(0x40, 0xF3, 3, 0.06)
    raw = ((d[0] << 8) | d[1]) & 0xFFFC    # 하위 2비트는 상태 비트라 지운다
    return round(-46.85 + 175.72 * raw / 65536, 1)   # 데이터시트 변환식


def read_humi():
    """HTU21D 온습도 센서: 상대습도(%)를 돌려준다."""
    # 0xF5 = 습도 측정 (No Hold 모드, 최대 16ms)
    d = i2c_cmd(0x40, 0xF5, 3, 0.03)
    raw = ((d[0] << 8) | d[1]) & 0xFFFC
    return round(-6 + 125 * raw / 65536, 1)           # 데이터시트 변환식


# 이 파일을 직접 실행하면 1초마다 센서 값을 출력한다 (테스트용)
if __name__ == '__main__':
    try:
        while True:
            print(f"온도 {read_temp()}°C  습도 {read_humi()}%  밝기 {read_lux()} lx")
            time.sleep(1)
    except KeyboardInterrupt:
        pass
